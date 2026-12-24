# Ace Boot Studio

Run Boot Studio on Windows, Linux or macOS to assemble an image for another computer. Select the target hardware, choose the boot modes, then choose the release files and a new output filename. The tool verifies the source files and writes an image, a SHA-256 sidecar and a build manifest.

For an x64 build I use `Ace-Network-Installer.img` for Ace Mini, `Ace-installer-preview.iso` for offline modes, or both for a combined menu. Boot Studio preview 4 recognises preview 4 media and checks its pinned SHA-256 digests. The Windows x64, Linux x64, Apple silicon and Intel Mac packages are available with SHA-256 checksums. The Mac previews are unsigned and have passed command-line smoke tests on both architectures. Graphical and removable-drive tests on macOS are still pending. [Boot Studio downloads](https://github.com/AceMedia/ace-os/releases/tag/boot-studio-preview-4) · [Changes](boot-studio-changelog.md) For a board build I need the matching board release manifest and media. [Download preview 4](https://github.com/AceMedia/ace-os/releases/tag/network-installer-preview-4)

## Editions and tools

| Choice | Boot media |
| --- | --- |
| **Ace Mini** | The compact network installer. Pick a Wi-Fi network at boot or use Ethernet. |
| **Ace Lite** | A direct route to the lightweight live desktop. |
| **Ace Full** | The complete live desktop, with persistence and the drive installer available. |
| **Ace Recovery and diagnostics** | File recovery, verification and read-only hardware and system checks. |
| **Everything** or **Custom selection** | Combine compatible entries in one boot menu. |

Choose **Auto-detect x64 UEFI** to let Ace identify compatible devices at boot, or choose a hardware profile such as **Microsoft Surface**. The shared x64 Mini includes Surface support. A profile records the hardware preference in the boot menu and build receipt. The checksum-verified release still determines its download and uses the detected hardware. For a different boot architecture, select the matching native board release and its manifest. For Raspberry Pi, uConsole and Apple silicon, the native release manifest supplies the boot menu. I review its declared modes before export. For x64, I still choose the modes to compose in Boot Studio.

## One USB drive for network and offline boot

I choose **Auto-detect**, then **Everything**, supply both release files and write the verified result to a spare USB drive using the Imager handoff. The UEFI menu offers Wi-Fi and Ethernet network boot alongside the offline desktops, installation, Recovery and diagnostics. **Custom selection** lets me keep just the entries I want. A persistent desktop also needs a configured persistence volume.

Ace Mini boots on compatible x86-64 UEFI hardware from ordinary USB storage. Boot Studio also recognises the original Surface downloads, `Ace-Surface-WiFi.img` and `Ace-Surface-Installer.img`, using their respective published checksums. Flipper Mass Storage can present the same image. I use a board-specific release for a different boot architecture. The combined image shares one boot menu and its files across the selected modes.

## Raspberry Pi Console preview

I build the experimental Pi 4B and Pi 5B Console images from the 64-bit Raspberry Pi OS Lite release dated 3 December 2026. I keep the upstream firmware, device trees and first-boot account setup, then add the Ace console banner and `ace-info`. The builder verifies the original compressed image before editing a disposable copy.

    sudo scripts/build-pi-console-preview.sh 2026-12-03-raspios-trixie-arm64-lite.img.xz pi-4b "$HOME/ace-pi-console-4b"

Use `pi-5b` and a different output directory for a Pi 5B. Keep `manifest.json` beside the resulting image. In Boot Studio, choose Raspberry Pi and open the manifest to review and verify the Console image. The output also includes the package list, source revision and image checksum.

I keep the Pi preview separate from uConsole and x64. The uConsole needs its own carrier and display overlays. Physical boot and first sign-in on either Pi still need a device test. [Upstream 64-bit Lite download](https://www.raspberrypi.com/software/operating-systems/#raspberry-pi-os-64-bit)

## Raspberry Pi Full and Lite previews

On a native ARM64 build host, start with a Pi Console preview and its SHA-256. The graphical builder expands a disposable image file, installs the Ace desktop and LightDM through the image's Debian and Raspberry Pi repositories, and keeps the Raspberry Pi first-account service.

    sudo scripts/build-pi-graphical-preview.sh \
        "$PI_OUTPUT/Ace-Console-pi-5b.img" "$(cut -d ' ' -f 1 "$PI_OUTPUT/SHA256SUMS")" \
        light "$HOME/ace-pi5-lite"

Set `PI_OUTPUT` to the Console build directory. Pass `full` for the full desktop and choose a new output directory. Open the resulting manifest under **Raspberry Pi** in Boot Studio. The package list records which repository versions the build installed.

I verified the Pi 5 Full and Lite checksums and board layouts. I also started the Lite launcher as the first user directly from the built root filesystem with a private X display. The Pi firmware, graphics, sign-in and attached peripherals still need a physical boot.

## uConsole CM5 build track

I identified the test handheld as a Compute Module 5 Lite running Debian 13 with the ClockworkPi carrier overlay. The Pi 5B Console preview uses Raspberry Pi kernel 6.18.65. For a shared Pi OS base, I am evaluating the pinned [uConsole CM5 overlay and DKMS sources](https://github.com/yota9/uconsole-cm5/tree/bf7a0ab55654c96b74d013520e1196d39f66391a). The maintainer reported a stock Pi OS test on 6.18.34. I built all nine modules against the exact 6.18.65 BCM2712 headers inside a disposable copy of the preview root filesystem. All nine reported matching AArch64 kernel version metadata. After indexing the modules with depmod, modprobe's dependency check resolved each carrier driver against the preview's stock module tree.

I extracted the CM5 device tree from the 6.18.65 preview using a read-only image mount. Both pinned overlays compiled with DTC 1.6.1. The carrier overlay merged as supplied. For the offline merge, libfdt rejected the audio overlay until I removed the unused `frag0` label on its fragment body. With that local change, both overlays merged and the resulting tree contained the amplifier and RP1 sound card. I packaged the overlays and modules into a separate uConsole CM5 Console image. The builder checks the base image checksum, kernel metadata and module dependency index before producing its own checksum. Pass the Pi 5B image and its SHA-256, the pinned carrier checkout, the directory containing the nine built modules and a new output directory to `sudo scripts/build-uconsole-cm5-console-preview.sh`. The output still needs a physical boot and a check that the drivers load on the carrier. In Boot Studio, choose uConsole CM5 and open the output manifest to verify the Console image.

On a disposable ARM64 Raspberry Pi OS Trixie build environment, use the Raspberry Pi APT archive for the exact headers. Use two build jobs on a small Pi. The last command assembles an ordinary image file from those modules and the verified Pi 5B preview.

    sudo apt-get update
    sudo apt-get install make git kmod device-tree-compiler fdisk udev \
        linux-headers-6.18.65+rpt-rpi-2712=1:6.18.65-1+rpt1
    git clone https://github.com/yota9/uconsole-cm5.git
    git -C uconsole-cm5 checkout --detach bf7a0ab55654c96b74d013520e1196d39f66391a
    make -j2 -C /usr/src/linux-headers-6.18.65+rpt-rpi-2712 M="$PWD/uconsole-cm5/dkms" modules
    sudo scripts/build-uconsole-cm5-console-preview.sh \
        "$PI5_OUTPUT/Ace-Console-pi-5b.img" "$(cut -d ' ' -f 1 "$PI5_OUTPUT/SHA256SUMS")" \
        "$PWD/uconsole-cm5" "$PWD/uconsole-cm5/dkms" "$HOME/ace-uconsole-cm5"

Set `PI5_OUTPUT` to the Pi 5B builder's output directory first. Keep `manifest.json`, `SHA256SUMS`, `module-resolution.txt` and `build.txt` with the image.

The graphical builder also accepts the verified uConsole CM5 Console image and keeps its carrier settings. I built Lite, verified its board manifest and checksum, and opened the installed launcher from a read-only image with a temporary X display at 1280×720. Tk selected the bundled Press Start 2P and Bricolage Grotesque fonts. The handheld's own panel and input still need testing.

The [ClockworkPi April 2026 kernel recipe](https://github.com/clockworkpi/uConsole/blob/9818c501e9dc9f184db5a7fcdbccf9fa917ba8d1/Code/patch/cm4/20260414/README.md) gives me a pinned 6.12.62 reference for comparing carrier support. I will qualify any Ace build on spare media with the built-in display, backlight, keyboard, trackball, Wi-Fi, speaker and headphones, battery reporting and suspend. The CM4 and CM5 hardware checks are separate.

## Run from source

Use Python 3.11 or newer with Tk. On Debian or Ubuntu, install the distribution's `python3-tk` and `python3-venv` packages. From the repository root, create a virtual environment, activate it and run:

```sh
python -m venv .venv
# POSIX shells
. .venv/bin/activate
# Windows PowerShell
# .\.venv\Scripts\Activate.ps1
python -m pip install -r scripts/requirements-boot-studio-media.txt
python scripts/boot_studio.py
```

Use `--mini PATH` or `--full PATH` to prefill release inputs. For a different release, enter its published SHA-256 on the Image sources screen. To write a verified output to USB, use the optional [native Imager handoff](boot-studio-writer.md).

Set `--flavour mini`, `--flavour lite` or `--flavour full` to preselect an edition.

## Build a native application

Build on the target operating system and architecture with the same Python environment. The spec includes the project logo and filesystem plugins.

```sh
python -m pip install PyInstaller==6.22.3
python -m PyInstaller --noconfirm scripts/boot-studio.spec
```

On Windows, launch `dist/Ace Boot Studio.exe`. On Linux, run `dist/Ace Boot Studio` in a graphical session. On macOS, open `dist/Ace Boot Studio.app`. The macOS recipe produces a local unsigned build. Release builds come from the GitHub workflow described in [Release and sign Ace Boot Studio](boot-studio-release.md).
