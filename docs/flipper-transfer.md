# Transfer the Ace USB image to Flipper Zero

Use the Ace **UEFI USB image** and its matching SHA-256 from the build you intend to boot. The Flipper Mass Storage app opens existing disk images from its app-data directory and filters the picker to `.img`. The hybrid ISO already contains the disk layout, so the transfer keeps every byte and gives the file an `.img` name. [Mass Storage file picker](https://github.com/flipperdevices/flipperzero-good-faps/blob/55328b486971e49078a955a7c086e4463fa6843b/mass_storage/scenes/mass_storage_scene_file_select.c) · [App path and suffix](https://github.com/flipperdevices/flipperzero-good-faps/blob/55328b486971e49078a955a7c086e4463fa6843b/mass_storage/mass_storage_app_i.h) · [Flipper app data directories](https://developer.flipper.net/flipperzero/doxygen/example_app_data.html)

## Choose the app for the Flipper

I use **Mass Storage** from the official Flipper catalogue. Its existing-image picker opens a prepared disk image directly. The catalogue selects a build for the connected device. On official F7 firmware 1.5.1 I staged Mass Storage 1.5, API 88.2, as `apps/USB/mass_storage.fap`. I keep the upstream source and licence with my copy of the app. [Official app](https://lab.flipper.net/apps/mass_storage) · [Corresponding source](https://github.com/flipperdevices/flipperzero-good-faps/tree/55328b486971e49078a955a7c086e4463fa6843b/mass_storage)

## Identify an app I already have

I can inspect a local copy or a file on a mounted card before deciding whether to keep a firmware-specific build.

    py -3 scripts/flipper-fap-info.py .\Flipper-staging\apps\USB\mass_storage.fap

The JSON report gives the embedded display name, app version, hardware target, SDK API, ARM EABI version and whole-file SHA-256. The Flipper manifest contains a display name that different builds can share. It has no catalogue app ID or publisher signature. I compare the whole-file digest with a trusted release to identify an exact build. Firmware-specific imports and hardware behaviour still need a separate check. The stock install and audit commands continue to require a pinned catalogue digest. [Flipper manifest format](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/scripts/fbt/elfmanifest.py)

## With a microSD reader

I can run the whole preparation against a normal directory on my PC. These commands also work with a mounted microSD directory. The `--api` value is the Flipper firmware API. I use the matching SDK build from the official F7 catalogue. The example below uses API 88.2.

```powershell
mkdir .\Flipper-staging
py -3 scripts/flipper-image.py inspect .\Ace.iso
py -3 scripts/flipper-image.py install-app --card .\Flipper-staging --api 88.2
py -3 scripts/flipper-image.py copy .\Ace.iso --checksum .\Ace.iso.sha256 --card .\Flipper-staging
py -3 scripts/flipper-image.py audit --card .\Flipper-staging --api 88.2 --checksum .\Ace.iso.sha256
```

`inspect` reads the disk layout and x64 EFI loader before copying. For offline app installation I add `--from-file .\mass_storage.fap`. The tool checks the app against the pinned catalogue digest for the selected API. A different app already on the card is preserved unless I explicitly pass `--replace`.

During long transfers I can see completed bytes, percentage, speed and estimated time for the current pass. The final audit checks the layout, the entire image digest and the app digest independently. I can repeat it after a boot if I suspect the writable image has changed. A pass on a directory or card covers its files. USB enumeration and a Surface boot need the two physical devices.

Close Mass Storage on the Flipper and safely remove its card. Insert the card in the reader. From the Ace repository, run this PowerShell command with the card's actual drive letter and your image paths. The card needs free space for one full image, including when replacing an older one.

```powershell
py -3 scripts/flipper-image.py copy .\ace-uefi-usb-0ba1805.iso --checksum .\ace-uefi-usb-0ba1805.iso.sha256 --card E:\
```

On macOS or Linux, use `python3` and the mounted card directory, for example `--card /Volumes/FLIPPER`. You can supply `--sha256` followed by the expected digest in place of the checksum file. The tool checks the source and reads back the full card copy before publishing `apps_data/mass_storage/Ace-AIO-OS.img`. A matching image can be checked again. Replacing a differing image requires `--replace`. Eject the card through the operating system and reinsert it in the Flipper.

## Resume an image transfer over USB

I close Mass Storage and return to the Flipper desktop, then close qFlipper and Flipper Lab. With Python and pyserial installed, I connect a USB data cable and run:

```sh
python -m pip install pyserial
python scripts/flipper-image.py send-usb Ace.iso --checksum Ace.iso.sha256
```

The sender checks the host image layout and SHA-256 before opening USB. It detects a single Flipper Zero or accepts its serial port with `--port`. On the card it creates `/ext/apps_data/mass_storage/Ace-<full SHA-256>/Ace-AIO-OS.img`. Other builds and the existing image at the root of the picker keep their own paths. The card needs room for one image plus directory entries.

The image appears in the picker during upload. I keep Mass Storage closed until the sender prints **Verified**. I can then open **Select disk image**, enter the digest-specific folder printed by the sender and choose **Ace-AIO-OS.img**.

After an interruption I rerun the same command. The sender recognises its transfer state, reads the entire stored prefix over USB, and checks it against my source before appending. It reads the finished image once, checks the full SHA-256 and records completion with an empty state file. Rerunning against a completed build verifies its contents. A changed completed image or an unrecognised conflicting file is preserved. The only on-card copies are empty files used to reserve names and record state. I keep these small state files with the image. If power failed just after directory creation, the sender can initialise that folder when the Flipper reports it is empty. [Stock storage implementation](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/services/storage/storage_external_api.c)

## With a USB data cable and qFlipper

I measured about 0.20 MB/s writing over the cable on my F7 Flipper. Moving it to a USB 3 port on the PC gave much the same speed. At that rate a 1.9 GB image takes about 2 hours 40 minutes to send, before verification. A microSD reader is the quicker route when I have one handy. [Flipper USB and microSD specifications](https://docs.flipper.net/zero/development/hardware/tech-specs)

1. On the PC, make a byte-for-byte copy of the ISO with a short, identifiable `.img` filename. I use a fresh name for each build so an interrupted upload can never replace my working image. Check that copy against the ISO's published SHA-256.
2. Connect the Flipper with its microSD inserted and close Mass Storage. In qFlipper's **File manager**, open `apps_data/mass_storage` on the SD card. Create the directory if needed. Check that the chosen filename is free before selecting **Upload here**.
3. After the upload has finished, download that exact card file to a different local directory. Check the downloaded copy against the same SHA-256. Keep Mass Storage closed until the upload and check are complete.
4. Close qFlipper. On the Flipper, open **Apps > USB > Mass Storage**, choose **Select disk image**, then pick the verified filename.

For example, with a fresh local filename and an empty read-back directory:

```powershell
[System.IO.File]::Copy((Resolve-Path .\Ace.iso).Path, (Join-Path $PWD 'Ace-build.img'), $false)
py -3 scripts/flipper-image.py verify .\Ace-build.img --checksum .\Ace.iso.sha256
# Download the card copy to .\readback in qFlipper before running this check.
py -3 scripts/flipper-image.py verify .\readback\Ace-build.img --checksum .\Ace.iso.sha256
```

I give the file its final name on the PC. The storage service on stock 1.5.1 and Unleashed 095 implements a rename by copying the file and removing the original. Renaming a large image over the cable can therefore need space for a second copy, even when both names are in the same directory. [Stock firmware storage implementation](https://github.com/flipperdevices/flipperzero-firmware/blob/1.5.1/applications/services/storage/storage_external_api.c) · [Unleashed 095 storage implementation](https://github.com/DarkFlippers/unleashed-firmware/blob/9c6327764c18fc8376b5941aa8bde79fe681fe8f/applications/services/storage/storage_external_api.c) · [qFlipper file manager](https://docs.flipper.net/zero/qflipper)
