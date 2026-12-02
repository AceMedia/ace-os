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

## With a USB data cable and qFlipper

1. Keep the microSD in the Flipper. Close the Mass Storage app, connect the USB data cable and open qFlipper. In **File manager**, open the SD card and the `apps_data/mass_storage` directory. Create missing directories with **New folder**.
2. Verify your original ISO using the command below. In qFlipper, **Upload here** uploads the ISO under its original filename. Choose a fresh upload filename if that name already exists. Leave the older working `.img` in place during the upload.
3. When the upload finishes, select that ISO in qFlipper and use **Download** to save it into a separate local folder. Run the second command against the downloaded copy. Both checks must return the expected SHA-256.
4. In qFlipper, rename any existing `Ace-AIO-OS.img` to a free backup name, then rename the verified upload to `Ace-AIO-OS.img`. Close qFlipper before opening **Mass Storage** on the Flipper. Select the existing image from its file picker. The card file is `/ext/apps_data/mass_storage/Ace-AIO-OS.img` in firmware paths.

```powershell
py -3 scripts/flipper-image.py verify .\ace-uefi-usb-0ba1805.iso --checksum .\ace-uefi-usb-0ba1805.iso.sha256
py -3 scripts/flipper-image.py verify .\readback\ace-uefi-usb-0ba1805.iso --checksum .\ace-uefi-usb-0ba1805.iso.sha256
```

qFlipper provides the USB transfer, download and rename on Windows, macOS and Linux. Allow time for two full transfers or use a card reader. Physical Flipper transfer and boot require an on-device test. [Official qFlipper file manager guide](https://docs.flipper.net/zero/qflipper)
