# Ace OS

**A modular Linux desktop you can take with you.**

Start a live session from USB, install a desktop that suits your hardware, or keep a dedicated drive for recovery and diagnostics. Ace OS pairs a Debian 13 base with its own desktop, Ace Kit pixel styling and tools for everyday work.

[Explore Ace OS](https://os.acemedia.ninja/) · [Download boot media](https://os.acemedia.ninja/#downloads) · [Create a USB with Ace Boot Studio](https://os.acemedia.ninja/features/boot-studio/)

[![Ace Full 0.1.22 desktop with live widgets, the panel and clock](docs/media/0.1.22/installed-desktop.webp)](docs/preview-tour.md)

[See the desktop and Recovery gallery](https://os.acemedia.ninja/preview-gallery/) · [Read the illustrated preview tour](docs/preview-tour.md)

## Choose your edition

| Edition | Best for | How to get started |
| --- | --- | --- |
| **Ace Mini** | A compact x64 UEFI installer that downloads the verified live release over Wi-Fi or Ethernet | [Download the Ace Mini image](https://github.com/AceMedia/ace-os/releases/download/network-installer-preview-4/Ace-Network-Installer.img) · [SHA-256](https://github.com/AceMedia/ace-os/releases/download/network-installer-preview-4/Ace-Network-Installer.img.sha256) |
| **Ace Lite** | A lightweight desktop and app launcher for a smaller session | [Download the offline ISO](https://github.com/AceMedia/ace-os/releases/download/network-installer-preview-4/Ace-installer-preview.iso) and choose the lightweight live session |
| **Ace Full** | The complete desktop with the taskbar, searchable apps, windows, widgets, Ace Files and Ace Store | [Download the offline ISO](https://github.com/AceMedia/ace-os/releases/download/network-installer-preview-4/Ace-installer-preview.iso) and choose the full live session |
| **Ace Recovery and diagnostics** | Read-only file browsing, verified backup and hardware or system checks | Use the offline ISO or create a dedicated recovery image in Boot Studio |

The offline ISO's [SHA-256 file](https://github.com/AceMedia/ace-os/releases/download/network-installer-preview-4/Ace-installer-preview.iso.sha256) covers both live desktop choices and the recovery toolkit.

Already running the AMD64 preview? **Ace OS 0.1.28** is available in Ace Updates. Choose **Check Ace channel**, then **Install Ace update**. The download links above are for boot media. [Signed update verification](docs/signed-updates.md)

## Make the boot drive you need

**Ace Boot Studio** makes media for individual editions or combines compatible entries in one boot menu. Choose **Auto-detect x64 UEFI** for the shared PC image, or select a target such as Microsoft Surface. Raspberry Pi and the CM4 uConsole use matching native board release media.

[Boot Studio downloads for Windows, Linux and macOS](https://github.com/AceMedia/ace-os/releases/tag/boot-studio-preview-5) · [Boot Studio changes](docs/boot-studio-changelog.md) · [Boot Studio guide](docs/boot-studio.md) · [Ace Mini network guide](docs/wifi-bootstrap.md) · [Installation and recovery](docs/install-and-recovery-targets.md)

## Make the desktop yours

- **Work with files.** Browse local folders and drives, open previews and handle ZIP archives in Ace Files.
- **Set up your workspace.** Choose a theme, position the panel, add widgets and layer live system stats over your wallpaper.
- **Find apps.** Explore the Debian catalogue in Ace Store. Steam, Proton and IGA are available through the supported desktop routes.
- **Keep Ace current.** Open Ace Updates to check the signed channel on an installed system.

## Preview and hardware support

The downloadable preview targets x86-64 UEFI PCs. The Surface is the first physical tablet being tested. Check the hardware guide for tested configurations and the roadmap for wider board support. The [VM results](docs/vm-build-results.md) record boot, installation and recovery checks separately from physical hardware results.

[Hardware profiles](https://os.acemedia.ninja/features/hardware-profiles/) · [Surface preparation](docs/surface-preparation.md) · [Roadmap](PLAN.md)

## Build and contribute

Work from Windows, macOS or Linux. The contribution guide covers VM and browser previews, coding agents and MCP. The roadmap tracks device profiles, desktop modules, gaming and further system services.

[Contribution guide](CONTRIBUTING.md) · [Source and build results](docs/vm-build-results.md) · [Issues](https://github.com/AceMedia/ace-os/issues)

## Licence

Ace OS is free software. The source in this repository is licensed under the [GNU General Public License, version 3 or later](LICENSE). Bundled fonts and the libraries built into Ace Boot Studio keep their own licences, listed in the [third-party notices](THIRD-PARTY-NOTICES.md). The Ace name and logos identify builds from Ace Media. The licence does not grant trademark rights.

The Boot Studio downloads are not code-signed yet, so Windows and macOS warn before opening them. Check a download against its SHA-256 file. [Code signing policy](docs/code-signing-policy.md) · [Release and signing steps](docs/boot-studio-release.md)
