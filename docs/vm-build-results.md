# Ace AIO OS VM validation

## Files, edge docking and hardware checks, 2 December 2026

I booted the `0a4b915` x64 USB image in the Windows-hosted VM with Secure Boot and integrity lockdown. All 440 media checks passed. I used Super + Left on Ace Files and dragged Device capabilities to the right edge. Their 640-pixel frames shared the 1280-pixel display and kept the pinned taskbar visible. I also tried the auto-hide reveal, open menus and clicks in the shadow at all four edges.

I tested numeric file sorting with selection retained, undoing a rename and opening another Files window. The live guest reported no battery, touchscreen or pen. The 60-frame Vulkan presentation test completed using llvmpipe. I tested power and input classification with fixtures and the graphics sample on a Pi with V3D as well.

The Windows copy staged for the Flipper is 1,915,027,456 bytes with SHA-256 `88b871a044431822fd93591079fe20b1da372267b876d6ae277b3de2a6250fd6`. The layout, x64 EFI executable, full-image digest and F7 API 88.2 app passed the kit audit. Physical transfer and Surface boot still need the devices. [Flipper verification guide](flipper-transfer.md)

## Surface and Flipper USB preview, 2 December 2026

I built the x64 USB preview from `469f09b`. The image is 1,915,027,456 bytes. Its SHA-256 is `4ee8dc62ae263e5506946d8abdf78d35de4adee4603cc6c1c7189110953a0076`. All 440 media checks passed. I booted the USB image with Microsoft-enrolled OVMF and found Secure Boot enabled, setup mode off, kernel lockdown in integrity mode and zero failed units. I opened Settings from Start, clicked each of the six tabs in dark and light mode, and checked widths of 360, 470, 680 and 941 pixels.

I staged the same bytes as `apps_data/mass_storage/Ace-AIO-OS.img` on Windows and checked the copy by reading it back. I also staged the catalogue Mass Storage 1.5 app for F7 API 88.2. Physical transfer, USB enumeration and the Surface boot are the remaining device checks. [Flipper transfer](flipper-transfer.md) · [Surface live test](surface-preparation.md)

## Arc installer USB preview, 2 December 2026

I booted the x86-64 preview from emulated USB storage using OVMF and KVM. I saw the Ace GRUB menu, the Plymouth symbol rain and the graphical installer. The serial login showed the Ace ASCII logo before I signed in. The system reported `running` with zero failed systemd units.

I checked all 440 entries in the media manifest and hashed the copy on Windows. The image built from `7d552eb` is 1,915,027,456 bytes. Its SHA-256 is `88c5f264727537cf0dd3f901430c4d95f00c80f83c8504380147f0a6ef340ba6`. This is a remaster of my existing preview and carries its offline app bundles.

I used a separate 12 GiB blank virtual disk to check the installer. I also exercised its profile switch, focus, scrolling and confirmation cancellation at 640 × 480, 800 × 600 and 1280 × 800. I still need to test the physical Surface. I’m tracking the busy live-media loopback warning at power-off in [#43](https://github.com/AceMedia/ace-os/issues/43).

## Boot and setup

The x64 Debian 13 preview boots under QEMU with UEFI and KVM on the Windows machine. The image has an El Torito boot entry and a GPT EFI System Partition. Both virtual optical and virtual USB boot paths reached Ace's graphical session. GRUB offers the full live desktop, the lightweight launcher, persistent live mode, an installer for a designated empty VM target, Recovery and Utilities. The default selects the full desktop unless the persistent disk label is present.

The Ace logo and pixel font appear in GRUB, the Plymouth dither animation and first-run setup. The UEFI firmware screen precedes these. Setup detects the VM, x86-64, UEFI and available memory. Continue opens the selected layout. Testing covered fresh and persistent desktops, the separate lightweight mode, and a 640×480 setup.

## Desktop and scale

Ace owns the X11 workspace, panel, file browser, searchable apps, settings, sound, widgets and Store. Openbox provides window management. The panel stayed available above a maximized Store. File checks covered copy into a separate folder, rename, and moving a test file to Trash. System Monitor displayed processes and sampled CPU and memory. The workspace supervisor restarted the Ace shell after its process was terminated in the VM.

The SDL preview preserves proportions. Measured 4:3, 16:10 and 16:9 frames in the Windows preview. The maximized window had a 2548×1407 drawing surface and displayed a 1920×1080 guest at about 2501×1407 with narrow side bars. A separate upright 896×1440 lightweight guest layout rendered correctly. These tests cover the recorded guest and preview sizes.

## Installed disk and Store

The graphical installer created GPT, EFI and ext4 partitions on a designated disposable 12 GiB QEMU disk. The system booted from that disk with the ISO detached. First-run preferences and a Store-installed Calculator Plus survived reboot. In the persistent live VM the Store also passed removal and reinstallation, and Firefox ESR opened the Ace Kit website.

The installed VM uses a development account and UEFI fallback loader. Hardware target selection, the permanent account setup, Secure Boot and an OS update and rollback workflow need their own validation.

## Recovery and diagnostics

Recovery listed plain NTFS files read-only, copied them into a separate ext4 target and verified SHA-256. The source image checksum matched before and after. On the exact release, Recovery copied three test files, including a 16 MiB file, and the independent host check matched all three files against the backup manifest. A retry against an existing backup was refused. A separate test with an undersized destination failed without publishing a verified backup. The final image rejected that fixture before copying, gave a readable error, and left the ext4 destination empty. Diagnostics reported no failed services on the checked boot and identified the read-only source separately from the destination. On the final image the Utilities entry reported zero failed services and identified the USB medium. The separate in-boot integrity entry rebooted after the check, and the definitive release verification was the independent 280-entry manifest check.

The current Recovery scope is plain NTFS file preservation. BitLocker and Windows boot repair need separate work before using them on a real drive.

## Gaming and sound

The persistent VM has 48 GiB of desktop storage and a separate 96 GiB Steam disk. Steam reached sign-in. The test environment ran a compiled Win32 fixture under GE-Proton 11-16 via umu and returned exit code 0. The VM exposes software Vulkan, so a Steam game and hardware performance are still unverified. The Radeon and Intel launch paths must be tested on actual capable hardware.

The installed guest recognised the emulated HDA output. Ace Settings played a test tone through PipeWire and QEMU wrote non-silent 44.1 kHz stereo samples. The sound check covers emulated output.

## Rebuilding

Use `scripts/build-preview-release.sh` as root with a fresh output directory. Set `ACE_BASE_ISO` to reuse a known base during development. Without it the recipe starts with Debian live-build. The source is held in the local Windows WSL checkout at `/home/shane/src/ace-os`. The build pin is Debian 13 trixie, snapshot `20261130T000000Z`, on this AMD64 preview. Build and behaviour repeatability are separate from byte-for-byte reproducibility.

Raspberry Pi, the CM4/uConsole and Mac deployment require separate platform work. The Surface live test and installation depend on the exact model and architecture.

## Release artifact

The clean build completed from Debian live-build. The delivered file is `Ace-AIO-OS-x64-UEFI-Preview.iso` (1,202,847,744 bytes). SHA-256 is `fa1b169ba6d394b6866590e0f4c1b74ac69af390a8648c5a38cb1b20ff79d602`. All 280 internal manifest entries matched. The copy in Windows matched the WSL build. The exact release booted from an emulated USB and reached the full desktop after Continue. The same release installed onto a second disposable disk, passed GPT verification and booted with the virtual USB removed.

Python 3.13 created a venv and ran its own pip 25.1.1. The Pi package index profile remains hardware-dependent.

The Windows desktop launcher opens the local noVNC preview on port 6088. The viewer can reconnect to the running VM. In the Windows browser, the 1920×1080 desktop occupied about 1314×739 within a 1348×739 viewport. The same viewer opened Ace Store and launched the installed Calculator Plus. The preview advertises 1920×1080 to the guest to avoid an extra startup mode switch. An earlier VirtIO startup went black until a guest console switch refreshed the display. The final preview boot reached the desktop without that step. Only loopback is exposed and QEMU's display socket stays inside WSL. Ace's guest shutdown remains the way to close the VM. The original native SDL viewer remains available for the live and installed test launchers. See [noVNC embedding settings](https://github.com/novnc/noVNC/blob/master/docs/EMBEDDING.md).

## Capturing the current preview

Use the [Surface release candidate workflow](../.github/workflows/ace-surface-release-candidate.yml) for current AMD64 captures. Open the successful run for the revision being published and download its surface-vm-evidence artifact. Keep the run link and commit with the images so a reader can identify the tested build.

Use setup.png for the live chooser, installer-review.png for the drive review, installed-greeter.png for sign-in, and installed-desktop.png for the first installed session. The files and settings screenshots show each theme, while recovery-verified.png shows the result of copying and verifying a backup. Inspect the pictures before publication for draw errors, temporary credentials and machine-specific identifiers. Keep the native 1280 × 800 framing and use lossless WebP for the web copies if it reduces the download.

Label these as VM captures. The read-only NTFS recovery fixture, virtual disk, emulated input and guest display each have their own scope. Surface touch, Type Cover, Wi-Fi and hardware Vulkan results belong in the physical trial record.

### Windows live check for 0.1.22

I downloaded the offline ISO from the successful 0.1.22 release run and checked its SHA-256 on the Windows host. I booted that ISO in native QEMU using UEFI, with no target disk attached. I saw the branded boot menu and matrix splash, switched to the working text console, then returned to the graphical chooser. I selected Try Ace Full with Enter and reached the live desktop at 1280 × 800. The panel, clock and widgets were visible. The console switch was part of this Windows run, so this result does not establish an uninterrupted graphical hand-off on that host.

### Live media shutdown trial

I tested the experimental shutdown helper on an x86-64 UEFI VM with the installer ISO attached as a read-only optical drive. After cancelling installer review and opening Ace Full, I powered off through ACPI. The guest released the live root, ISO mount and backing loop before kernel power-off. The disposable installation target still matched its blank reference. The same run verified Recovery against an unchanged NTFS source and confirmed the signed desktop update after reboot. [Optical VM logs and evidence](https://github.com/AceMedia/ace-os/actions/runs/47300730717)

I also ran the separate Ace Mini VM suite after changing the shared SquashFS cleanup order. The Full, Lite and Console selections passed. A hybrid ISO attached as USB storage and a physical Surface are separate test cases. [Ace Mini VM results](https://github.com/AceMedia/ace-os/actions/runs/47300520557)

The USB-backed baseline reproduced the busy live mount and loop warnings at shutdown. Its Recovery session verified the backup without changing the read-only NTFS source, then opened Ace Lite and reached kernel power-off. [USB baseline logs](https://github.com/AceMedia/ace-os/actions/runs/47302468673)

### Native Terminal from the live installer

I opened Utilities from the live chooser, selected Terminal and ran a shell command in the native Ace Terminal window. The test capture shows the command and its output below the system status display. The same development candidate verified the signed desktop update after reboot. [Native Terminal VM results](https://github.com/AceMedia/ace-os/actions/runs/47303377463)

### Signed desktop preview 0.1.23

I tested the exact 0.1.23 desktop package in an AMD64 VM. The clean installation and first sign-in passed, the test archive rejected modified metadata, and the signed upgrade from 0.1.22 remained installed after reboot. I signed in to a second account and returned to the first session with its Accounts window still open. I signed the tested package on my Pi, then verified the public signature, package index and package bytes over HTTPS. The IGA browser and revised installer media have separate release checks. [Exact desktop verification](https://github.com/AceMedia/ace-os/actions/runs/47305882180)

### Uninterrupted Windows cold boots

I repeated the 0.1.22 installer boot in native Windows QEMU with fresh UEFI variables and no target disk. The checksum-verified image was attached as read-only USB media. The first run used SDL and reached the chooser without input, then opened Ace Full when I selected it. The second used a headless display and also reached the chooser without input. The headless capture still showed the splash at 85 seconds and showed the chooser by 139 seconds. Both used QEMU software emulation. The separate WHPX probe did not complete its monitor check. [Windows boot issue](https://github.com/AceMedia/ace-os/issues/51)

### Debian shutdown helper on installer media

I ran the same installer service and signed Debian BusyBox staging path in the optical and USB QEMU guests. Both released the live root, medium and backing loop before power-off without the earlier busy warnings. The Recovery check left its NTFS source unchanged. A physical USB boot remains a separate test. [Shared installer shutdown results](https://github.com/AceMedia/ace-os/actions/runs/47308377423)

### Exact 0.1.24 offline installer candidate

The [retained AMD64 installer artefact](https://github.com/AceMedia/ace-os/actions/runs/47310600606/artifacts/15829811988) includes the ISO and its SHA-256 file. The tested image SHA-256 is `0ef3533a68ba05428e2f9aae5e1b0599d3f6d8bfc7490552e432d5f20593c24d`. I verified optical and USB shutdown with Debian's static BusyBox, Recovery against an unchanged NTFS source, account switching and the signed upgrade from 0.1.23 after reboot. [Full VM logs](https://github.com/AceMedia/ace-os/actions/runs/47310600606)

This artefact is for installer testing. Ace Updates still offers 0.1.23. The installer shutdown fix has its own VM evidence, and the official IGA browser and physical hardware have separate test records.

I also downloaded that exact ISO to Windows and matched its SHA-256 before booting it as read-only USB media in native QEMU. The guest reached the chooser without input. After ACPI power-off, the serial log confirmed release of the live root, medium and backing loop, followed by kernel power-off. This guest used software emulation and had no installation disk attached.
