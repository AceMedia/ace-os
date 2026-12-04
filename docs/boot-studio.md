# Ace Boot Studio

Run Boot Studio on Windows, Linux or macOS to assemble an image for another computer. Select the target hardware, choose the boot modes, then choose the release files and a new output filename. The tool verifies the source files and writes an image, a SHA-256 sidecar and a build manifest.

For an x64 build I use `Ace-Network-Installer.img` for Ace Mini, `Ace-installer-preview.iso` for offline modes, or both for a combined menu. Boot Studio recognises these release files and checks their pinned SHA-256 digests. For a board build I need the matching board release manifest and media. [Download the release files](https://github.com/AceMedia/ace-os/releases/tag/network-installer-preview-3)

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

On Windows, launch `dist/Ace Boot Studio.exe`. On Linux, run `dist/Ace Boot Studio` in a graphical session. On macOS, open `dist/Ace Boot Studio.app`. The macOS recipe produces a local unsigned build.
