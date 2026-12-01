# Ace AIO OS on Surface

The x86-64 UEFI preview has booted as a virtual USB mass-storage device in QEMU. The GUI installer accepted a designated empty QEMU disk and produced a bootable system. The Surface itself is still untested.

## First live boot

1. Charge the Surface and check the exact model and **System type** in Windows. This image targets x64 UEFI PCs. An ARM64 Surface needs a separate image.
2. Keep the Surface recovery media and Windows recovery key available. Select an expendable USB stick in Rufus, then write the Ace ISO using **DD Image mode** to preserve the tested partition layout. This overwrites that USB stick. [Debian USB imaging](https://wiki.debian.org/XorrisoDdTarget) · [Rufus FAQ](https://github.com/pbatard/rufus/wiki/FAQ)
3. With the Surface off, insert the USB. Hold **Volume Down**, tap Power, and release Volume Down when the spinning dots appear. Windows Advanced startup also offers **Use a device**. [Microsoft Surface USB boot](https://support.microsoft.com/en-us/surface/drivers-firmware/boot-surface-from-a-usb-device)
4. Select **Live – full desktop** for the first hardware run. Check touch, keyboard, display and orientation, Wi-Fi, sound, battery reporting, shutdown and reboot. The stock kernel is the first test. Use the exact model to check where Surface-specific drivers may be needed. [Linux Surface device matrix](https://github.com/linux-surface/linux-surface/wiki/Supported-Devices-and-Features)

## Before switching the internal drive

The installer in this preview accepts designated empty QEMU disks. Replacing Windows requires a hardware installer and a successful live session on the exact Surface. Secure Boot compatibility is still unverified for this image.

Keep the family disk workflow separate. The tested Recovery path mounts a plain NTFS source read-only, copies to a separate ext4 destination, and verifies hashes. BitLocker, a disk with read errors, and Windows boot repairs need separate validation.
