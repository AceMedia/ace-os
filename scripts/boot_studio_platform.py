# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect and export immutable board-specific release disks without flashing hardware."""
import gzip
import io
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import uuid

from boot_studio_media import ENTRIES, hash_stream

BOARD_ENTRIES = {*ENTRIES, "console"}
from flipper_media import ESP, SECTOR, gpt, read_at, require

MODELS = {"raspberry-pi": ("pi-4b", "pi-5b"), "uconsole-cm4": ("uconsole-cm4",), "uconsole-cm5": ("uconsole-cm5",),
          "apple-silicon": ("asahi-uefi",)}
DTBS = {"pi-4b": ("bcm2711-rpi-4-b", "raspberrypi,4-model-b"),
        "pi-5b": ("bcm2712-rpi-5-b", "raspberrypi,5-model-b"),
        "uconsole-cm5": ("bcm2712-rpi-cm5-cm5io", "raspberrypi,5-compute-module"),
        "uconsole-cm4": ("bcm2711-rpi-cm4", "raspberrypi,4-compute-module")}


def plain_file(path):
    require(path.is_file() and all(not p.is_symlink() for p in (path, *path.parents)),
            "Choose a regular file without symbolic links.")
    return path


def read_board_manifest(manifest, hardware, entries=None):
    """Preview declaration and local image size. export_board checks image bytes and layout."""
    path = plain_file(Path(manifest).absolute())
    require(path.stat().st_size <= 65536, "Board manifest exceeds 64 KiB.")
    with path.open(encoding="utf-8-sig") as source:
        data = json.load(source)
    require(isinstance(data, dict) and type(data.get("schema")) is int and data["schema"] == 1,
            "Unsupported board release manifest.")
    require(hardware in MODELS and data.get("hardware") == hardware and data.get("model") in MODELS[hardware],
            "The release must match the selected board and model.")
    require(data.get("architecture") == "aarch64", "This board release must declare aarch64.")
    apple = hardware == "apple-silicon"
    require(data.get("boot_abi") == ("asahi-u-boot-aa64" if apple else "rpi-firmware-aarch64") and
            data.get("role") == ("prepared-efi-disk" if apple else "sd-disk"),
            "The release declares the wrong firmware ABI or disk role.")
    if hardware in {"uconsole-cm4", "uconsole-cm5"}:
        require(data.get("carrier_stack") == f"clockworkpi-{hardware}", "A matching ClockworkPi carrier stack is required.")
    declared = data.get("entries")
    require(isinstance(declared, list) and declared and all(isinstance(v, str) and v in BOARD_ENTRIES for v in declared)
            and len(set(declared)) == len(declared), "The board release declares invalid boot modes.")
    require(entries is None or set(entries) == set(declared),
            "The board release modes changed. Review the manifest again.")
    filename = data.get("image")
    require(isinstance(filename, str) and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*\.img", filename)
            and not re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])",filename.split(".")[0]), "The image must be a safe sibling .img filename.")
    image = plain_file(path.with_name(filename))
    require(type(data.get("size_bytes")) is int and data["size_bytes"] > 0 and
            data["size_bytes"] % SECTOR == 0 and data["size_bytes"] == image.stat().st_size,
            "Board image byte count differs from the manifest.")
    require(isinstance(data.get("sha256"), str) and re.fullmatch("[0-9a-f]{64}", data["sha256"]),
            "A lowercase release SHA-256 is required.")
    return data


def partitions(stream, size, apple):
    sectors = size // SECTOR
    mbr = read_at(stream, 0, SECTOR)
    require(mbr[510:] == b'\x55\xaa', "Missing partitioned disk boot signature.")
    rows = [mbr[pos:pos+16] for pos in range(446,510,16)]
    if any(r[4] == 238 for r in rows):
        backup, low, high, disk, count, width, table = gpt(stream,1,sectors)
        require(backup == sectors-1 and gpt(stream,backup,sectors)==(1,low,high,disk,count,width,table),
                "Incorrect backup GPT.")
        items=[]
        for off in range(0,len(table),width):
            entry=table[off:off+width]
            if not any(entry[:16]): continue
            first,last=struct.unpack_from("<QQ",entry,32)
            require(low<=first<=last<=high, "Board partition exceeds disk.")
            items.append((first,last,str(uuid.UUID(bytes_le=entry[:16])),off//width+1,str(uuid.UUID(bytes_le=entry[16:32]))))
        fats=[p for p in items if p[2]==ESP or (not apple and p[2]=="ebd0a0a2-b9e5-4433-87c0-68b6b72699c7")]
    else:
        require(not apple, "The prepared Asahi EFI role requires a GPT EFI system partition.")
        items=[]
        for number,row in enumerate(rows,1):
            if not row[4]: continue
            first,length=struct.unpack_from("<II",row,8)
            require(first and length and first+length<=sectors,"Invalid MBR partition bounds.")
            signature=struct.unpack_from("<I",mbr,440)[0]
            items.append((first,first+length-1,row[4],number,f"{signature:08x}-{number:02x}"))
        fats=[p for p in items if p[2] in (1,4,6,11,12,14)]
    ordered=sorted(items)
    require(all(a[1]<b[0] for a,b in zip(ordered,ordered[1:])), "Overlapping board partitions.")
    require(len(fats)==1, "Expected exactly one board boot FAT partition.")
    return fats[0], items


class Partition(io.RawIOBase):
    """A read-only bounded window for the FAT parser."""
    def __init__(self, stream, first, last):
        self.stream=stream; self.start=first*SECTOR; self.size=(last-first+1)*SECTOR; self.pos=0

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, offset, whence=0):
        origin=(0,self.pos,self.size)[whence]
        pos=origin+offset
        require(0<=pos<=self.size, "FAT read outside board partition.")
        self.pos=pos
        return pos

    def read(self, size=-1):
        n=self.size-self.pos if size<0 else min(size,self.size-self.pos)
        result=read_at(self.stream,self.start+self.pos,n); self.pos+=n
        return result


def fat_name(fat,name):
    path="/"
    for part in name.strip("/").split("/"):
        matches=[v for v in fat.listdir(path) if v.casefold()==part.casefold()]
        require(len(matches)==1,f"Missing or ambiguous board boot file {name}.")
        path=path.rstrip("/")+"/"+matches[0]
    require(fat.isfile(path) and fat.getsize(path)>0, f"Empty or missing board boot file {name}.")
    return path


def content(fat,name,limit):
    path=fat_name(fat,name)
    require(fat.getsize(path)<=limit, f"Unexpectedly large boot metadata: {name}")
    return fat.readbytes(path)


def fdt(fat,name,compatible=None):
    data=content(fat,name,8<<20)
    require(len(data)>=40 and data[:4]==b'\xd0\x0d\xfe\xed',"Invalid device tree magic.")
    _, total, tree, strings, _, _, _, _, stringsize, treesize=struct.unpack_from(">10I",data)
    require(40<=total<=len(data) and tree+treesize<=total and strings+stringsize<=total,"Invalid device tree bounds.")
    depth=0; p=tree; end=tree+treesize; matched=False; overlay=False
    while p+4<=end:
        token=struct.unpack_from(">I",data,p)[0];p+=4
        if token==1:
            null=data.find(b'\0',p,end); require(null>=p, "Invalid device tree node.")
            overlay |= depth>0 and data[p:null]==b'__overlay__'
            depth+=1;p=(null+4)&~3
        elif token==2:
            depth-=1; require(depth>=0,"Invalid device tree nesting.")
        elif token==3:
            require(p+8<=end,"Truncated device tree property.")
            n,key=struct.unpack_from(">II",data,p);p+=8
            require(p+n<=end and key<stringsize,"Invalid device tree property length.")
            name_end=data.find(b'\0',strings+key,strings+stringsize)
            require(name_end>=strings+key,"Unterminated device tree property.")
            if compatible and depth==1 and data[strings+key:name_end]==b'compatible':
                matched |= compatible.encode() in data[p:p+n].split(b'\0')
            p=(p+n+3)&~3
        elif token==4: continue
        elif token==9:
            require(depth==0 and (matched if compatible else overlay),"Device tree does not identify the declared board or overlay.")
            return
        else: raise ValueError("Invalid device tree token.")
    raise ValueError("Incomplete device tree.")


def arm_efi(fat):
    name=fat_name(fat,"/EFI/BOOT/BOOTAA64.EFI")
    with fat.openbin(name,"r") as f:
        head=f.read(64)
        require(len(head)==64 and head[:2]==b'MZ',"Invalid AA64 EFI DOS header.")
        offset=struct.unpack_from("<I",head,60)[0]
        require(64<=offset<=fat.getsize(name)-112,"Invalid AA64 EFI PE offset.")
        head=read_at(f,offset,24)
        machine,count=struct.unpack_from("<HH",head,4);length,flags=struct.unpack_from("<HH",head,20)
        require(head[:4]==b'PE\0\0' and machine==0xaa64 and 0<count<=96 and length>=112 and flags&2,
                "A native AArch64 EFI executable is required.")
        opt=read_at(f,offset+24,length)
        require(opt[:2]==b'\x0b\x02' and struct.unpack_from("<H",opt,68)[0]==10,"Expected a PE32+ EFI application.")
        entry=struct.unpack_from("<I",opt,16)[0]
        for i in range(count):
            row=read_at(f,offset+24+length+40*i,40)
            va,n,raw=struct.unpack_from("<III",row,12)
            if struct.unpack_from("<I",row,36)[0]&0x20000000 and va<=entry<va+n and raw+n<=fat.getsize(name):
                return
    raise ValueError("AA64 EFI entry point is outside executable data.")


def inspect_board(stream,data):
    from pyfatfs.PyFatFS import PyFatBytesIOFS
    apple=data["hardware"]=="apple-silicon"
    boot,parts=partitions(stream,data["size_bytes"],apple)
    with PyFatBytesIOFS(Partition(stream,boot[0],boot[1])) as fat:
        embedded=json.loads(content(fat,"/ace/boot-studio.json",65536))
        for key in ("schema","hardware","architecture","boot_abi","role","model","entries"):
            require(embedded.get(key)==data[key], f"Boot partition declaration does not match {key}.")
        if apple:
            arm_efi(fat)
            return "AArch64 EFI application for a machine prepared with Asahi m1n1 and U-Boot"
        model=data["model"]
        sections={"pi-4b":{"all","pi4"}, "pi-5b":{"all","pi5"}, "uconsole-cm4":{"all","pi4","cm4"}, "uconsole-cm5":{"all","pi5","cm5"}}[model]
        raw=content(fat,"/config.txt",1<<20).decode("utf-8-sig")
        active=True; settings={}; overlays=[]
        for line in raw.splitlines():
            line=line.partition("#")[0].strip()
            if line.startswith("[") and line.endswith("]"):
                active=line[1:-1].lower() in sections
            elif active and "=" in line:
                key,val=map(str.strip,line.split("=",1))
                settings[key]=val
                if key=="dtoverlay": overlays.append(val.split(",")[0])
            elif active and line.startswith("include "):
                raise ValueError("Export requires board boot settings in the main config.txt.")
        require(settings.get("arm_64bit","1")=="1","A 64-bit Pi kernel is required.")
        uses_2712 = model in {"pi-5b", "uconsole-cm5"}
        if not uses_2712:
            for name in ("start4.elf","fixup4.dat"): fat_name(fat,"/"+name)
        default_kernel="kernel_2712.img" if uses_2712 else "kernel8.img"
        if uses_2712 and not any(n.casefold()==default_kernel for n in fat.listdir("/")):
            default_kernel="kernel8.img"
        def safe_name(name):
            require(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*",name),"Unsupported Pi firmware filename.")
            return "/"+name
        kernel=fat_name(fat,safe_name(settings.get("kernel",default_kernel)))
        with fat.openbin(kernel,"r") as f:
            hdr=f.read(64)
            if hdr[:2]==b'\x1f\x8b':
                f.seek(0)
                with gzip.GzipFile(fileobj=f, mode="rb") as decompressed: hdr=decompressed.read(64)
        require(hdr[56:60]==b'ARM\x64',"Expected a Linux AArch64 kernel image.")
        dtb,compat=DTBS[model]
        fdt(fat,safe_name(settings.get("device_tree",dtb+".dtb")),compat)
        if data["hardware"]=="uconsole-cm4":
            require(embedded.get("carrier_stack")==data["carrier_stack"] and "devterm-panel-uc" in overlays,
                    "Missing active ClockworkPi uConsole display overlay.")
            fdt(fat,"/overlays/devterm-panel-uc.dtbo")
        if model == "uconsole-cm5":
            require(embedded.get("carrier_stack") == data["carrier_stack"], "The embedded CM5 carrier declaration differs.")
            for overlay in ("uconsole-cm5-base", "uconsole-audio-cm5"):
                require(overlay in overlays, f"Missing active {overlay} overlay.")
                fdt(fat, f"/overlays/{overlay}.dtbo")
        cmdline=content(fat,safe_name(settings.get("cmdline","cmdline.txt")),65536).decode()
        root_args=[w[5:] for w in cmdline.split() if w.startswith("root=")]
        require(len(root_args)==1,"Exactly one board disk root argument is required.")
        found=False
        for first,end,kind,number,partuuid in parts:
            if kind not in (0x83,"0fc63daf-8483-4772-8e79-3d69d8477de4") or (end-first+1)*SECTOR<2048:
                continue
            sb=read_at(stream,first*SECTOR+1024,256)
            if sb[56:58]!=b'\x53\xef':
                continue
            identifiers=(f"/dev/mmcblk0p{number}",f"/dev/sda{number}",f"PARTUUID={partuuid}","UUID="+str(uuid.UUID(bytes=sb[104:120])))
            if root_args[0].lower() in [v.lower() for v in identifiers]:
                found=True;break
        require(found,"The declared root argument must identify an ext filesystem in this board image.")
        return f"AArch64 Linux kernel, {compat} device tree and Linux root partition"


def export_board(output,entries,*,hardware,manifest,progress=None):
    """Copy a matching release byte-for-byte and verify the new ordinary image."""
    data=read_board_manifest(manifest,hardware,entries)
    source=Path(manifest).absolute().with_name(data["image"])
    out=Path(output).absolute()
    require(out.suffix.lower()==".img" and out.parent.is_dir(),"Choose a new .img file in an existing directory.")
    paths=[out,Path(str(out)+".sha256"),Path(str(out)+".json")]
    if any(os.path.lexists(p) for p in paths): raise FileExistsError("An output or receipt already exists.")
    notify=progress or (lambda stage,done,total: None)
    with tempfile.TemporaryDirectory(prefix=".ace-board-",dir=out.parent) as tmp:
        new=Path(tmp)/"disk.img"
        with plain_file(source).open("rb") as f, new.open("xb") as target:
            sha=hash_stream(f,data["size_bytes"],notify,"Copy board release",target)
        require(sha==data["sha256"],"Board release SHA-256 mismatch.")
        with new.open("rb") as f:
            evidence=inspect_board(f,data)
            f.seek(0)
            require(hash_stream(f,data["size_bytes"],notify,"Verify exported board image")==sha,"Board image readback failed.")
        result=dict(data,image=out.name,layout=evidence)
        checksum=Path(tmp)/"checksum"; checksum.write_text(f"{sha}  {out.name}\n",encoding="utf-8")
        receipt=Path(tmp)/"receipt"; receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
        published=[]
        try:
            for src,dst in zip((new,checksum,receipt),paths):
                if os.name=="nt": os.rename(src,dst)
                else:
                    try: os.link(src,dst)
                    except FileExistsError: raise
                    except OSError:
                        with dst.open("xb") as writer,src.open("rb") as reader:
                            published.append(dst)
                            copied=hash_stream(reader,src.stat().st_size,notify,"Publish "+dst.name,writer)
                        if dst==out: require(copied==sha,"Board image publication failed.")
                        continue
                published.append(dst)
        except BaseException:
            for item in published: item.unlink(missing_ok=True)
            raise
    return result
