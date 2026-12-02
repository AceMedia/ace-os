# Ace AIO OS on Surface

The x86-64 UEFI preview has booted as a virtual USB mass-storage device in QEMU. The GUI installer accepted a designated empty QEMU disk and produced a bootable system. The Surface itself is still untested.

## First live boot

1. Charge the Surface and check the exact model and **System type** in Windows. This image targets x64 UEFI PCs. An ARM64 Surface needs a separate image.
2. In PowerShell, run `Get-FileHash -Algorithm SHA256 .\name-of-image.iso` with the downloaded filename and compare the hash with its accompanying `.sha256` file. Keep the Surface recovery media and Windows recovery key available. Select an expendable USB stick in Rufus, then write the Ace ISO using **DD Image mode** to preserve the tested partition layout. This overwrites that USB stick. [Debian USB imaging](https://wiki.debian.org/XorrisoDdTarget) · [Rufus FAQ](https://github.com/pbatard/rufus/wiki/FAQ)
3. With the Surface off, insert the USB. Hold **Volume Down**, tap Power, and release Volume Down when the spinning dots appear. Windows Advanced startup also offers **Use a device**. [Microsoft Surface USB boot](https://support.microsoft.com/en-us/surface/drivers-firmware/boot-surface-from-a-usb-device)
4. Select **Live – full desktop** for the first hardware run. Check touch, keyboard, display and orientation, Wi-Fi, sound, battery reporting, shutdown and reboot. The stock kernel is the first test. Use the exact model to check where Surface-specific drivers may be needed. [Linux Surface device matrix](https://github.com/linux-surface/linux-surface/wiki/Supported-Devices-and-Features)

## What I check in the live session

I record the Surface model and the kernel version from `uname -r`. In **Ace Task Manager → Capabilities**, the Vulkan row shows the device, driver-reported device type and API version. In Ace Terminal I can run `vulkaninfo --summary` for the full list. If it lists a GPU, I can use the matching GPU number in `vkcube --gpu_number 0 --c 120` to check that the driver can present frames. A CPU entry such as llvmpipe means software rendering. I also try sleep and wake with touch and the Type Cover before calling the tablet usable.

I booted the Flipper-staged `0ba1805` image as a live USB in QEMU with Microsoft-enrolled OVMF. Ace Setup appeared, and Linux reported `SecureBoot = 1` and `SetupMode = 0` in its EFI variables. The Surface has its own firmware and trust settings. I’m keeping its first test in live mode.

## Can I boot this from a Flipper Zero?

I’ve prepared the official Mass Storage app and a verified copy of the Ace image for the Flipper’s microSD. Open **Apps → USB → Mass Storage → Select disk image**, choose **Ace-AIO-OS.img**, then connect the Flipper to the powered-off Surface using a USB data cable. Follow the Volume Down and Power steps above and choose **Live – full desktop**. Keep the Flipper connected and the app open until the Surface has shut down. The stock app allows host writes, so keep the original ISO and checksum on the PC.

I tested the staged image in a VM with USB mass storage and Secure Boot. Enumeration on a physical Flipper and a live boot on the Surface are still to be checked. [My transfer and verification guide](flipper-transfer.md) · [Mass Storage app](https://lab.flipper.net/apps/mass_storage) · [Ace imaging work](https://github.com/AceMedia/ace-os/issues/2)

## Before switching the internal drive

The installer in this preview accepts designated empty QEMU disks. Replacing Windows requires a hardware installer and a successful live session on the exact Surface. The installed-disk bootloader has a separate signing path to validate before I offer a Secure Boot installation on hardware.

Keep the family disk workflow separate. The tested Recovery path mounts a plain NTFS source read-only, copies to a separate ext4 destination, and verifies hashes. BitLocker, a disk with read errors, and Windows boot repairs need separate validation.
