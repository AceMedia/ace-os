# Ace AIO OS on Surface

An earlier Ace live preview booted on a physical Intel Surface and joined its Wi-Fi network. I have tested x64 UEFI installation and standalone disk boot on virtual hardware. I also installed an earlier preview on my Surface and upgraded it to 0.1.12 through Ace Updates. I track each new installer and update separately from that result.

## Test an existing installation

1. Connect to Wi-Fi. Open **Ace Updates**, choose **Check Ace channel**, and install the offered desktop update. If prompted, apply the desktop refresh and confirm that the taskbar and windows return. Check the installed version in Ace Updates.
2. If Ace Updates offers an IGA update, install it, close any old IGA windows and reopen IGA from Start. Open a regular website and check that pages scroll and links open.
3. Check the Wi-Fi menu and signal, the volume slider and mute, the light and dark theme switch, and touch and Type Cover input. Repeat a click and a light tap on the same target before changing the trackpad preset.
4. In **Device Capabilities > Graphics**, run **Test Vulkan presentation**. If **Copy graphics report** is available, use it to capture the renderer for the hardware report. In Steam, record what happens when Shredder’s Revenge is launched locally with Valve Proton.
5. Record the Surface model, Ace OS and IGA versions, and the first step that failed. Add hardware findings to [issue #39](https://github.com/AceMedia/ace-os/issues/39) and Type Cover measurements to [issue #50](https://github.com/AceMedia/ace-os/issues/50).

## First live boot

1. Charge the Surface and check the exact model and **System type** in Windows. This image targets x64 UEFI PCs. An ARM64 Surface needs a separate image.
2. In PowerShell, run `Get-FileHash -Algorithm SHA256 .\name-of-image.iso` with the downloaded filename and compare the hash with its accompanying `.sha256` file. Keep the Surface recovery media and Windows recovery key available. Select an expendable USB stick in Rufus, then write the Ace ISO using **DD Image mode** to preserve the tested partition layout. This overwrites that USB stick. [Debian USB imaging](https://wiki.debian.org/XorrisoDdTarget) · [Rufus FAQ](https://github.com/pbatard/rufus/wiki/FAQ)
3. With the Surface off, insert the USB. Hold **Volume Down**, tap Power, and release Volume Down when the spinning dots appear. Windows Advanced startup also offers **Use a device**. [Microsoft Surface USB boot](https://support.microsoft.com/en-us/surface/drivers-firmware/boot-surface-from-a-usb-device)
4. Select **Live – full desktop** for the first hardware run. Check touch, keyboard, display and orientation, Wi-Fi, sound, battery reporting, shutdown and reboot. The stock kernel is the first test. Use the exact model to check where Surface-specific drivers may be needed. [Linux Surface device matrix](https://github.com/linux-surface/linux-surface/wiki/Supported-Devices-and-Features)

## What I check in the live session

I record the Surface model and the kernel version from `uname -r`. In **Ace Task Manager → Capabilities**, the Vulkan row shows the device, driver-reported device type and API version. In Ace Terminal I can run `vulkaninfo --summary` for the full list. If it lists a GPU, I can use the matching GPU number in `vkcube --gpu_number 0 --c 120` to check that the driver can present frames. A CPU entry such as llvmpipe means software rendering. I also try sleep and wake with touch and the Type Cover before calling the tablet usable.

I booted the `469f09b` USB image in QEMU with Microsoft-enrolled OVMF. Ace Setup appeared, and Linux reported `SecureBoot = 1` and `SetupMode = 0` in its EFI variables. I check the live session on the exact model before choosing an internal drive.

## Measure a Type Cover click jump

In **Settings > Input**, I select the Type Cover touchpad and copy its current
device settings. In **Pointer click test**, I place the pointer on the crosshair,
press the pad without intentionally moving it, then release. I repeat this
several times and compare with light taps. The newer test reports the distance
from the crosshair at both press and release, plus the movement between them.
That helps show whether the jump happens while applying pressure before the
click registers.

I take a first reading with the existing settings, then try **Steady tap
preset** and apply it. If movement is worse, I restore the driver defaults or
restore the previous values from the device settings I copied. I record the Surface model, Ace version, device name,
click method and distances with [issue #50](https://github.com/AceMedia/ace-os/issues/50).
The private X11 fixture verifies the distances displayed by the test. The
Type Cover still needs a physical test.

## Check hardware Vulkan and Valve Proton

On the installed Surface I record the Ace version, kernel, GPU and driver. In **Device Capabilities > Graphics**, I run the Vulkan presentation test and record the renderer that presented the sample. A hardware GPU and a software renderer can appear in the device list together. [Khronos Vulkan Tools](https://github.com/KhronosGroup/Vulkan-Tools)

When Device Capabilities shows **X11 OpenGL**, I record its renderer, version and acceleration status as a separate result. A working Vulkan presentation can coexist with an OpenGL startup failure, which matters when checking IGA or another app that starts with a GLX context. I also record whether the session is running on the tablet itself or in QEMU.

In Steam I open **Properties > Compatibility** for Shredder’s Revenge and select a Valve Proton version. I install to **This device** and start a local game. I record the Proton version, title screen, gameplay, controls and sound separately. To capture the renderer, I put the following in **Properties > General > Launch Options** for one run:

```text
DXVK_HUD=devinfo,api PROTON_LOG=1 %command%
```

If the game uses DXVK, its overlay shows the GPU, driver and Direct3D feature level. If the overlay is absent or the game fails to open, I check `steam-1361510.log` in my home folder for the renderer and any errors. I record the renderer as unconfirmed if neither source identifies it. I restore my previous launch options afterwards and share only the relevant log lines with personal paths removed. This game check is still open on the Surface. [DXVK overlay options](https://github.com/doitsujin/dxvk#hud) · [Valve Proton runtime options](https://github.com/ValveSoftware/Proton#runtime-config-options)

## Check the installed network connection

I open the network icon beside the clock to see the connection name, Wi-Fi signal and the IPv4 or IPv6 addresses for each interface. I can copy an individual address or the full connection summary from that menu. **Network settings** opens the Wi-Fi chooser and saved connections. The menu and clipboard actions passed a Debian 13 Tk test in both themes. I still need to check them with the physical Surface radio and the connection carried over from setup.

## Can I boot this from a Flipper Zero?

I copy the verified `Ace-Network-Installer.img` to `/ext/apps_data/mass_storage/` on the microSD. In **Apps → USB → Mass Storage → Select disk image**, I choose that file and connect the Flipper to the powered-off Surface with a USB data cable. I follow the Volume Down and Power steps above, choose Wi-Fi and select my network. I keep the Flipper connected until the desktop opens.

Each Mini live boot downloads the desktop again. [Wi-Fi bootstrap guide](wifi-bootstrap.md) · [Mass Storage app](https://lab.flipper.net/apps/mass_storage)

## Before switching the internal drive

Before replacing Windows, I verify my backup and keep the recovery media and BitLocker recovery key on a separate device. In Ace Setup I review the drive model, capacity and existing partitions, select the profile and apps, and enter the drive-specific erase confirmation. Installation replaces all partitions on that drive. After shutdown I disconnect the boot media and start the Surface from its internal drive. For each installer build I record whether the Surface starts from the internal drive with the boot media detached.

Keep the family disk workflow separate. The tested Recovery path mounts a plain NTFS source read-only, copies to a separate ext4 destination, and verifies hashes. BitLocker, a disk with read errors, and Windows boot repairs need separate validation.
