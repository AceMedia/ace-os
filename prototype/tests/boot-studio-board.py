"""Structural fixtures only. These tiny images are never presented as native releases."""
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from pyfatfs.PyFat import PyFat
from pyfatfs.PyFatFS import PyFatFS
from boot_studio_media import OFFSET, gpt_headers
from boot_studio_platform import DTBS, export_board, read_board_manifest



def dtb(compatible=None):
    def word(n): return struct.pack(">I",n)
    def pad(b): return b+bytes((-len(b))%4)
    tree=word(1)+bytes(4)
    if compatible:
        b=compatible.encode()+bytes(1)
        tree+=word(3)+word(len(b))+word(0)+pad(b)
    else:
        tree+=word(1)+pad(b'fragment@0\0')+word(1)+pad(b'__overlay__\0')+word(2)+word(2)
    tree+=word(2)+word(9)
    strings=b'compatible\0'
    return struct.pack(">10I",0xd00dfeed,56+len(tree)+len(strings),56,56+len(tree),40,17,16,0,len(strings),len(tree))+bytes(16)+tree+strings


def arm_pe(machine):
    pe=bytearray(1024)
    pe[:2]=b'MZ';struct.pack_into("<I",pe,60,128);pe[128:132]=b'PE\0\0'
    struct.pack_into("<HH",pe,132,machine,1)
    struct.pack_into("<HH",pe,148,240,2)
    struct.pack_into("<H",pe,152,0x20b)
    struct.pack_into("<I",pe,168,4096)
    struct.pack_into("<H",pe,220,10)
    struct.pack_into("<III",pe,404,4096,64,512)
    struct.pack_into("<I",pe,428,0x20000020)
    return bytes(pe)


def fixture(folder,hardware,model,variant=""):
    apple=hardware=="apple-silicon"
    data={"schema":1,"hardware":hardware,"model":model,"architecture":"aarch64","entries":["full"],
          "boot_abi":"asahi-u-boot-aa64" if apple else "rpi-firmware-aarch64",
          "role":"prepared-efi-disk" if apple else "sd-disk"}
    if hardware in {"uconsole-cm4", "uconsole-cm5"}:
        data["carrier_stack"] = f"clockworkpi-{hardware}"
    image=folder/"native.img";image.touch()
    size=(40 if apple else 8)<<20
    fmt=PyFat(offset=OFFSET);fmt.mkfs(str(image),fat_type=32 if apple else 16,size=size,label="BOARD");fmt.close()
    with PyFatFS(str(image),offset=OFFSET) as fat:
        fat.makedirs('/ace');fat.writebytes('/ace/boot-studio.json',json.dumps(data).encode())
        if apple:
            fat.makedirs('/EFI/BOOT');fat.writebytes('/EFI/BOOT/BOOTAA64.EFI',arm_pe(0x8664 if variant=="x64" else 0xaa64))
        else:
            cfg="arm_64bit=1\n"
            if hardware=="uconsole-cm4":
                cfg+=("[none]\n" if variant=="ignored-overlay" else "")+"dtoverlay=devterm-panel-uc\n"
                fat.makedirs('/overlays');fat.writebytes('/overlays/devterm-panel-uc.dtbo',dtb())
            if hardware == "uconsole-cm5":
                fat.makedirs("/overlays")
                cfg += "[cm5]\n"
                for overlay in ("uconsole-cm5-base", "uconsole-audio-cm5"):
                    if variant == "ignored-audio" and overlay == "uconsole-audio-cm5":
                        cfg += "[none]\n"
                    cfg += f"dtoverlay={overlay}\n"
                    fat.writebytes(f"/overlays/{overlay}.dtbo", dtb())
            fat.writebytes('/config.txt',cfg.encode());fat.writebytes('/cmdline.txt',b'root=/dev/mmcblk0p2 rw')
            k=bytearray(128);k[56:60]=b'ARM\x64'
            kernel = '/kernel_2712.img' if model == 'uconsole-cm5' else '/kernel8.img'
            fat.writebytes(kernel,gzip.compress(bytes(k), mtime=0) if model == 'pi-4b' else bytes(k))
            name,compat=DTBS[model]
            fat.writebytes('/'+name+'.dtb',dtb(compat if variant!="other-board" else "wrong,board"))
            for name in ("start4.elf","fixup4.dat"): fat.writebytes('/'+name,b'fixture')
    if apple: gpt_headers(image,size)
    else:
        first=OFFSET//512;next_part=first+size//512
        mbr=bytearray(512);mbr[510:]=b'\x55\xaa'
        for idx,(kind,lba,n) in enumerate([(6,first,size//512),(0x83,next_part,4096)]):
            struct.pack_into("<B3sB3sII",mbr,446+16*idx,0,bytes(3),kind,bytes(3),lba,n)
        with image.open("r+b") as stream:
            stream.write(mbr);stream.truncate((next_part+4096)*512)
            stream.seek(next_part*512+1080);stream.write(b'\x53\xef')
    data.update(image=image.name,size_bytes=image.stat().st_size)
    with image.open("rb") as f: data["sha256"]=hashlib.file_digest(f,"sha256").hexdigest()
    manifest=folder/"manifest.json";manifest.write_text(json.dumps(data))
    return manifest


class BoardImport(unittest.TestCase):
    def check_one(self,hardware,model,variant=""):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp); manifest=fixture(folder,hardware,model,variant);out=folder/"result.img"
            if variant:
                with self.assertRaises(ValueError):export_board(out,["full"],hardware=hardware,manifest=manifest)
                self.assertFalse(out.exists());return
            result=export_board(out,["full"],hardware=hardware,manifest=manifest)
            self.assertEqual(result["sha256"],json.loads(manifest.read_text())["sha256"])
            self.assertEqual(out.stat().st_size,result["size_bytes"])
            with self.assertRaises(FileExistsError):export_board(out,["full"],hardware=hardware,manifest=manifest)
            self.assertEqual(read_board_manifest(manifest, hardware)["entries"], ["full"])
            with self.assertRaises(ValueError):read_board_manifest(manifest,hardware,["mini"])
            data=json.loads(manifest.read_text());data["image"]="../native.img";manifest.write_text(json.dumps(data))
            with self.assertRaises(ValueError):read_board_manifest(manifest,hardware,["full"])

    def test_tampered_image_and_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);manifest=fixture(folder,"raspberry-pi","pi-4b")
            image=folder/"native.img"
            with image.open("r+b") as stream:
                stream.seek(-1,2);stream.write(b"X")
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                export_board(folder/"out.img",["full"],hardware="raspberry-pi",manifest=manifest)
            self.assertFalse((folder/"out.img").exists())
            try: (folder/"linked.img").symlink_to(image)
            except OSError: return  # Windows may disallow creating symbolic links.
            data=json.loads(manifest.read_text());data["image"]="linked.img"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"symbolic links"):
                read_board_manifest(manifest,"raspberry-pi",["full"])

    def test_pi_4_and_5(self):
        self.check_one("raspberry-pi","pi-4b");self.check_one("raspberry-pi","pi-5b")
        self.check_one("raspberry-pi","pi-4b","other-board")
    def test_cm4_carrier(self):
        self.check_one("uconsole-cm4","uconsole-cm4");self.check_one("uconsole-cm4","uconsole-cm4","ignored-overlay")
    def test_cm5_carrier(self):
        self.check_one("uconsole-cm5", "uconsole-cm5")
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            manifest = fixture(folder, "uconsole-cm5", "uconsole-cm5", "ignored-audio")
            with self.assertRaisesRegex(ValueError, "Missing active uconsole-audio-cm5"):
                export_board(folder / "out.img", ["full"], hardware="uconsole-cm5", manifest=manifest)
            self.assertFalse((folder / "out.img").exists())

    def test_prepared_apple_efi(self):
        self.check_one("apple-silicon","asahi-uefi");self.check_one("apple-silicon","asahi-uefi","x64")


if __name__=="__main__":unittest.main()
