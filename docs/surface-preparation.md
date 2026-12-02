# Ace AIO OS on Surface

The x86-64 UEFI preview has booted as a virtual USB mass-storage device in QEMU. The GUI installer accepted a designated empty QEMU disk and produced a bootable system. The Surface itself is still untested.

## First live boot

1. Charge the Surface and check the exact model and **System type** in Windows. This image targets x64 UEFI PCs. An ARM64 Surface needs a separate image.
2. In PowerShell, run `Get-FileHash -Algorithm SHA256 .\name-of-image.iso` with the downloaded filename and compare the hash with its accompanying `.sha256` file. Keep the Surface recovery media and Windows recovery key available. Select an expendable USB stick in Rufus, then write the Ace ISO using **DD Image mode** to preserve the tested partition layout. This overwrites that USB stick. [Debian USB imaging](https://wiki.debian.org/XorrisoDdTarget) · [Rufus FAQ](https://github.com/pbatard/rufus/wiki/FAQ)
3. With the Surface off, insert the USB. Hold **Volume Down**, tap Power, and release Volume Down when the spinning dots appear. Windows Advanced startup also offers **Use a device**. [Microsoft Surface USB boot](https://support.microsoft.com/en-us/surface/drivers-firmware/boot-surface-from-a-usb-device)
4. Select **Live – full desktop** for the first hardware run. Check touch, keyboard, display and orientation, Wi-Fi, sound, battery reporting, shutdown and reboot. The stock kernel is the first test. Use the exact model to check where Surface-specific drivers may be needed. [Linux Surface device matrix](https://github.com/linux-surface/linux-surface/wiki/Supported-Devices-and-Features)

## What I check in the live session

I record the Surface model and the kernel version from `uname -r`. In **Ace Task Manager → Capabilities**, the Vulkan row shows the device, driver-reported device type and API version. In Ace Terminal I can run `vulkaninfo --summary` for the full list. If it lists a GPU, I can use the matching GPU number in `vkcube --gpu_number 0 --c 120` to check that the driver can present frames. A CPU entry such as llvmpipe means software rendering. I also try sleep and wake with touch and the Type Cover before calling the tablet usable.

I booted the `7d552eb` live USB in QEMU with Microsoft-enrolled OVMF. Ace Setup appeared, and Linux reported `SecureBoot = 1` and `SetupMode = 0` in its EFI variables. The Surface has its own firmware and trust settings. I’m keeping its first test in live mode.

## Can I boot this from a Flipper Zero?

I haven’t shipped an Ace Flipper app or booted this image on a Surface using a Flipper. The upstream USB Mass Storage app can serve disk images from microSD over USB. Its guide describes creating images up to 64 MB on the device and warns about transfer speed. It doesn’t establish that my full Ace image will boot that way. I’m using a USB stick for the Surface and tracking the Flipper experiment separately. [Flipper Mass Storage documentation](https://github.com/flipperdevices/flipperzero-good-faps/blob/55328b486971e49078a955a7c086e4463fa6843b/mass_storage/.catalog/README.md) · [Ace imaging work](https://github.com/AceMedia/ace-os/issues/2)

## Before switching the internal drive

The installer in this preview accepts designated empty QEMU disks. Replacing Windows requires a hardware installer and a successful live session on the exact Surface. The installed-disk bootloader has a separate signing path to validate before I offer a Secure Boot installation on hardware.

Keep the family disk workflow separate. The tested Recovery path mounts a plain NTFS source read-only, copies to a separate ext4 destination, and verifies hashes. BitLocker, a disk with read errors, and Windows boot repairs need separate validation.
