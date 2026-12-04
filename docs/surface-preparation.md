# Ace AIO OS on Surface

An earlier Ace live preview booted on a physical Intel Surface and joined its Wi-Fi network. I have tested x64 UEFI installation and standalone disk boot on virtual hardware. Installation of this release on the physical Surface still awaits confirmation.

## First live boot

1. Charge the Surface and check the exact model and **System type** in Windows. This image targets x64 UEFI PCs. An ARM64 Surface needs a separate image.
2. In PowerShell, run `Get-FileHash -Algorithm SHA256 .\name-of-image.iso` with the downloaded filename and compare the hash with its accompanying `.sha256` file. Keep the Surface recovery media and Windows recovery key available. Select an expendable USB stick in Rufus, then write the Ace ISO using **DD Image mode** to preserve the tested partition layout. This overwrites that USB stick. [Debian USB imaging](https://wiki.debian.org/XorrisoDdTarget) · [Rufus FAQ](https://github.com/pbatard/rufus/wiki/FAQ)
3. With the Surface off, insert the USB. Hold **Volume Down**, tap Power, and release Volume Down when the spinning dots appear. Windows Advanced startup also offers **Use a device**. [Microsoft Surface USB boot](https://support.microsoft.com/en-us/surface/drivers-firmware/boot-surface-from-a-usb-device)
4. Select **Live – full desktop** for the first hardware run. Check touch, keyboard, display and orientation, Wi-Fi, sound, battery reporting, shutdown and reboot. The stock kernel is the first test. Use the exact model to check where Surface-specific drivers may be needed. [Linux Surface device matrix](https://github.com/linux-surface/linux-surface/wiki/Supported-Devices-and-Features)

## What I check in the live session

I record the Surface model and the kernel version from `uname -r`. In **Ace Task Manager → Capabilities**, the Vulkan row shows the device, driver-reported device type and API version. In Ace Terminal I can run `vulkaninfo --summary` for the full list. If it lists a GPU, I can use the matching GPU number in `vkcube --gpu_number 0 --c 120` to check that the driver can present frames. A CPU entry such as llvmpipe means software rendering. I also try sleep and wake with touch and the Type Cover before calling the tablet usable.

I booted the `469f09b` USB image in QEMU with Microsoft-enrolled OVMF. Ace Setup appeared, and Linux reported `SecureBoot = 1` and `SetupMode = 0` in its EFI variables. I check the live session on the exact model before choosing an internal drive.

## Check the installed network connection

I open the network icon beside the clock to see the connection name, Wi-Fi signal and the IPv4 or IPv6 addresses for each interface. I can copy an individual address or the full connection summary from that menu. **Network settings** opens the Wi-Fi chooser and saved connections. The menu and clipboard actions passed a Debian 13 Tk test in both themes. I still need to check them with the physical Surface radio and the connection carried over from setup.

## Can I boot this from a Flipper Zero?

I copy the verified `Ace-Network-Installer.img` to `/ext/apps_data/mass_storage/` on the microSD. In **Apps → USB → Mass Storage → Select disk image**, I choose that file and connect the Flipper to the powered-off Surface with a USB data cable. I follow the Volume Down and Power steps above, choose Wi-Fi and select my network. I keep the Flipper connected until the desktop opens.

Each Mini live boot downloads the desktop again. [Wi-Fi bootstrap guide](wifi-bootstrap.md) · [Mass Storage app](https://lab.flipper.net/apps/mass_storage)

## Before switching the internal drive

Before replacing Windows, I verify my backup and keep the recovery media and BitLocker recovery key on a separate device. In Ace Setup I review the drive model, capacity and existing partitions, select the profile and apps, and enter the drive-specific erase confirmation. Installation replaces all partitions on that drive. After shutdown I disconnect the boot media and start the Surface from its internal drive. Standalone boot on this physical tablet remains to be confirmed.

Keep the family disk workflow separate. The tested Recovery path mounts a plain NTFS source read-only, copies to a separate ext4 destination, and verifies hashes. BitLocker, a disk with read errors, and Windows boot repairs need separate validation.
