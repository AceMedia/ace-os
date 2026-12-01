# Ace OS build plan

This is the order I am going to attack Ace OS in, and what unblocks what. It is a living document. As workstreams land I will tick them here and in the epic issue.

## Where I am

The AMD64 preview rebuilds in WSL from the pinned Debian 13 base and boots under QEMU UEFI over both virtual DVD and USB. The boot menu offers full live desktop, lightweight launcher, persistent mode, VM-only installation, Recovery and read-only Utilities. Ace owns the workspace, panel, launcher, settings, file browser, Store and widgets. Openbox provides X11 window management during development. The persistent Store installs from the Debian snapshot and has passed install, reboot, remove and reinstall checks.

The graphical installer partitioned a designated empty GPT/ext4 VM disk. The disk booted under UEFI with its ISO detached. First-run setup selected the full layout and the installed VM returned directly to that layout after reboot. Recovery verified the copied files and preserved the fake NTFS source byte-for-byte. The Surface live boot, physical target selection, Secure Boot and normal user account setup are open. The ongoing desktop VM has a 48 GiB persistence disk and a separate 96 GiB Steam library. Steam reaches sign-in, and a small independent Win32 app has run under GE-Proton. Steam game launch and hardware-accelerated rendering still need testing.

Pi and CM4/uConsole images, the AIO application integration, Mac hardware, and update and rollback also remain open.

## The relationship to remember

Ace OS does not replace AceHost. AceHost is the hosting and it stays. Ace OS is the local and device OS, and the two coexist. There is always a developer build with the extra bits that I run myself. The plan below is for the local OS.

## The order of attack

Bottom up, because each layer is the ground the next one stands on. Two tracks run alongside from the start: the WSL dev path, and the assessment and carry-over work.

### Phase 0: know what I have, and set up to iterate
1. **Assess AceHost and the Ace Pi.** Go through what I already run and configure, and capture what Ace OS should reuse. This feeds everything.
2. **WSL dev and test path.** Stand this up early so I can iterate on the GUI and plumbing before each change goes near hardware.

### Phase 1: foundations (unblocks everything)
3. **Base image and kernel.** Use the PC kernel and UEFI for the AMD64 Surface and PC profile. Keep the known uConsole kernel family, device tree and overlays in its separate ARM profile. Keep both bases small.
4. **Boot, SD and USB imaging.** A reproducible image build small enough to live on a USB stick, and a flash-to-SD workflow, so I can test-boot without touching my daily setup.
5. **Python ecosystem support.** Make as much of the Python ecosystem work as possible, PyWheels especially, because so much of what I build needs it.

### Phase 2: the machine becomes mine
6. **GUI as shell.** `ops_gui` as the session I can boot into: the AIO rails GUI as the face of the machine.
7. **Profiles and modes.** Full desktop experience, and a device and kiosk mode that boots straight into the rails GUI, configurable per device.
8. **Terminal and TTY switching.** Switch from the GUI to a real terminal and back, like the uConsole does now. My escape hatch.
9. **Visual identity and branding.** The Ace Media brand throughout: logo, the acemedia.ninja and acemedia.host styling, the uConsole GUI styling.

### Phase 3: it goes everywhere
10. **Hardware variants.** One image adapting across the uConsole, Ace Pi and other Pis.
11. **Alternative platforms.** macOS and MacBook on both Apple Silicon and Intel (Intel first, Apple Silicon harder), and the Steam Deck as an alternative OS.
12. **AIO v3 rails (Flipper Zero class).** Research what Flipper Zero class hardware does and plan the v3 rails around it, with room for new rails. Design and plan only, no offensive capability ships.
13. **Connectivity and radios as OS services.** Promote the uConsole rails ethos (GPS, LoRa and mesh, SDR, Wi-Fi, Bluetooth) to first-class OS services.

### Phase 4: it connects my world
14. **Clustering and shared processing.** Multiple Pis coexist and share processing, extending to a PC when needed.
15. **Network detection of rail devices.** Detect uConsole and rail devices on the network and offer their UI and connection across the whole network.
16. **Near-term bridge.** In the current uConsole app, before Ace OS: a local server and web UI with full parity that streams the GUI to a browser for remote control. A stepping stone, doable now.

### Phase 5: it does the big jobs
17. **Gaming layer.** Steam fullscreen, Big Picture, gamescope and Proton, applied where the hardware suits it, and on the Steam Deck.
18. **Extensibility, plugins and config.** A plugin surface and config model with a capability and approval gate. Nothing deep ships by default.
19. **Native AI assistant.** A first-class, OS-wide assistant running a lightweight local model (LFM2.5 as default, others pluggable), local-first and offline-capable, acting on the machine and rails through the service boundaries and the same confirm, no-offensive and Allow-sending gates, with a battery and brown-out gate for heavy prompts.
20. **IGA browser.** If it grows into a fuller browser, its default home points at my own sites and work, not client-facing sites.

### Phase 6: I can live on it
20. **Release channels and updates.** Dev, beta and main, image updates and a rollback I trust, plus the standing developer build.

### Running alongside, from early on
- **Ace Pi backup.** Back up the Ace Pi this is planned on into its own separate private repo, so its setup can be rolled out onto another device. Scope confirmed (dotfiles, selected /etc, systemd units and crontabs, nginx and apache config, and the /var/www/html stack config), and sensitive files are encrypted into the repo rather than committed in the clear.
- **Learnings carry-over.** Keep `docs/learnings-carry-over.md` current as I lift patterns across, so the knowledge moves with the project.

## What unblocks what

- Assessing AceHost and the Ace Pi feeds the base image, the services and the carry-over doc.
- Base image unblocks everything on the OS side. SD and USB imaging unblock safe testing of every later layer.
- GUI as shell unblocks profiles, terminal switching and branding.
- Hardware variants and the radio and rail services can go in parallel once the GUI shell is stable.
- Clustering and network detection build on the services and the networked mindset the near-term bridge proves.
- Gaming, plugins, the assistant and the browser are later: they matter, but they do not block the core identity of the OS. The assistant leans on the radio services and the extensibility work, since it acts through those boundaries.
- Release channels come once there is something worth shipping on channels.

## How I will know a layer is done

Each workstream issue carries its own "how it is tested" section. In general: it boots, it survives a reboot, I can get to a terminal, the image stays small enough for its target, and a bad state is recoverable from the SD card without losing my daily machine. If a layer cannot pass that bar it is not done, it is in progress.
