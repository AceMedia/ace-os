# Ace AIO OS

I can boot the x64 installer from a Flipper Zero or USB drive. Ace Mini downloads the live system over Wi-Fi or Ethernet. The full ISO carries the desktop for offline use and installation. [Download the x64 network installer](https://github.com/AceMedia/ace-os/releases/tag/network-installer-preview-3) · [Boot instructions](docs/wifi-bootstrap.md)

| Edition or tool | What it does |
| --- | --- |
| **Ace Mini** | Start the compact x64 UEFI network installer. Choose Wi-Fi or Ethernet to download the verified release. |
| **Ace Lite** | Run the lightweight desktop and app launcher. |
| **Ace Full** | Run the complete desktop with a panel, windows, widgets, Ace Files and Ace Store. |
| **Ace Recovery and diagnostics** | Recover and verify files or inspect hardware and services from a bootable toolkit. |

Boot Studio can create media for individual editions or combine compatible entries. Choose Auto-detect for a shared x64 UEFI release or select a hardware profile. ARM boards use matching native release media. [Boot Studio guide](docs/boot-studio.md)


I'm building Ace AIO OS as a modular Linux system for my PCs and smaller devices. This x86-64 UEFI preview is based on Debian 13. I can try either desktop, back up files in graphical Recovery, run diagnostics, or replace the contents of an eligible drive after reviewing the partitions and confirming its identity.

## Contribute

[Start here](CONTRIBUTING.md) to work from Windows, Linux or a Mac, run Ace in a browser preview, and use coding agents or MCP with the repo.

## Boot, recover or diagnose from USB

Use the first Ace menu to choose Live, Recovery, Utilities or Install. For personal files, start with Recovery and use a separate drive for the verified backup. [USB boot and recovery guide](docs/install-and-recovery-targets.md#boot-from-a-usb-drive)

## Try the x64 preview

- Use the full desktop for the panel, search, widgets, App Store and working windows. The persistent live mode keeps desktop settings and installed apps on a separate virtual disk.
- Use the lightweight launcher for a low-memory test, Recovery to copy and verify files from a read-only source, or Utilities for a read-only device and service report.
- Run `scripts/build-preview-release.sh` as root with a new output directory. See [VM validation and build details](docs/vm-build-results.md), [Recovery](docs/quick-tools.md) and [Surface preparation](docs/surface-preparation.md).

[PLAN.md](PLAN.md) tracks the longer-term desktop, hardware and modular service work.

## What Ace OS is

Ace OS is a ground-up, lightweight Linux operating system that I fully control, build and configure myself, based on everything I have already built. It is the local and device OS for my world: desktops, handhelds and the Pis I run at home. The full desktop has its own Ace workspace. On the uConsole, the longer-term goal is to bring the existing `ops_gui` controls into a device profile that boots straight into the rails interface.

I still get a real terminal. Exactly like the current uConsole, I can switch from the GUI into a TTY and back by switching screens, so nothing is hidden from me and I never lose the Linux underneath.

## How it relates to AceHost (important)

Ace OS does **not** replace AceHost. AceHost stays, and it is the hosting. Ace OS is the local and device OS that runs on the machines in front of me, and the two coexist. Ace OS complements AceHost for my own personal and developer build before anything goes public: there is always a developer build, the one with the extra bits, that I run myself.

Part of building Ace OS is going and assessing what I have already set up on AceHost and on the Ace Pi this is being planned on, and learning from both. The OS should be the distilled, portable version of the good decisions already living on those machines, not a fresh guess.

## Why I am doing this

I have built a lot of separate things. AceHost, the Pi (Ace Pi), the uConsole with its AIO v2 control app, the radios and rails ethos around it. They all work, but they are separate islands and I am the only connective tissue between them. I want one lightweight OS that ties the local side of my world together, that carries over everything I have learned, and that I control top to bottom.

AIO v2 is an app that runs on an OS. AIO v3 is the OS. That is the jump.

## Two ways it runs

Configurable per device:

- **Full desktop.** A proper desktop experience when the machine is a desktop or a laptop.
- **Device and kiosk mode.** Boots straight into the AIO rails GUI (today's `ops_gui`), for the uConsole and appliance-style machines.

Both keep the screen-switch to a real terminal and back, like the current uConsole.

## Where it boots

Small and lightweight is a requirement, not a nice-to-have, because of where it has to fit:

- A separate **SD card**, so I can test-boot without touching my daily setup.
- A **USB stick**, which means the image has to stay small enough to live and run from a USB stick.
- **Various Raspberry Pis**, including the uConsole and the Ace Pi.
- **macOS and a MacBook**, both Apple Silicon and Intel (Intel is the easier path and likely lands first, Apple Silicon is harder and comes after).
- The **Steam Deck** as an alternative OS.
- **WSL** as an early dev and test path wherever that is feasible.

It should support as much of the Python ecosystem as possible, PyWheels especially, because so much of what I build leans on it.

## The pillars

**1. Mine, lightweight, under my control.** Built and configured by me, from my own stuff, assessing AceHost and the Ace Pi and learning from them. Lean by default.

**2. GUI as the OS.** `ops_gui` as the session I can boot into: the AIO rails GUI as the face of the machine.

**3. Desktop or kiosk, per device.** A full desktop experience, or boot straight into the rails GUI, configurable per machine.

**4. Terminal switching.** A real TTY one screen-switch away and back, like the uConsole now.

**5. Boots anywhere small.** SD, USB stick, Pis, macOS, Steam Deck, WSL for dev. Small image.

**6. AIO v3 rails.** The next hardware generation is based on Flipper Zero class hardware. Plan the rails around what that does (sub-GHz, NFC, RFID, infrared, iButton, GPIO) with room for new rails later. Research and plan only, no offensive capability ships.

**7. Gaming.** Steam fullscreen, Big Picture, gamescope and Proton, so it doubles as a gaming OS and runs on the Steam Deck.

**8. Connective across the network.** Clustering so Pis share processing and extend to a PC, and network detection so the OS finds my rail devices and offers their UI across the whole network.

**9. Extensible.** A plugin surface and config model, with a capability and approval gate so approved people can build deeper modules. Nothing deep ships by default.

**10. A native assistant.** A first-class, OS-wide AI assistant running a lightweight local model, local-first and offline-capable, with the same confirm-before-acting, no-offensive-capability posture as the rails.

**11. My own brand and browser.** Ace Media visual identity throughout, and if the IGA browser grows into a fuller browser its default home points at my own sites and work.

**12. Release discipline.** Dev, beta and main channels with a clean update path and a rollback I trust, plus the standing developer build with the extra bits.

## Visual identity

The preview takes its dark surfaces, Ace pixel branding and dither patterns from Ace Kit. The uConsole interface informs the lightweight device profile. The brand assets live on my box (the sites are under `/var/www/html`, the logos at `acemedia.host/ace-logo.svg` and `acemedia.host/ace-logo-pixel.svg`, brand marks under `acemedia.host/assets/icons/`). The core palette is deep navy `#10233a`, mid blue `#336699` and the orange accent `#f39510` on white.

## The browser

The [IGA Browser website](https://iga.acemedia.ninja) is the public home for the browser. The optional IGA package uses the [shared IGA Browser](https://github.com/AceMedia/iga-browser) at the pinned revision in `scripts/bundle-iga.sh`. In Ace OS, IGA opens acemedia.ninja by default. New tabs have shortcuts to my own sites. Ace OS packages the browser and its Debian Qt WebEngine dependency for offline installation.

If I build or expand the IGA browser into a fuller browser for the OS, its default homepage and suggestions point at my **own** projects, websites and work: acemedia.ninja, acemedia.host and my own sites. Client work that I host counts as my own work and points at my site. It does **not** default to the client-facing sites themselves (not Paddy Power News, not the IG or Egbert Taylor sites). My website is the default.

## The assistant

Ace OS has a native AI assistant as a first-class, OS-wide capability, not a feature buried in one app. It runs a lightweight local model on the device (LiquidAI LFM2.5 2.6B Q4_K_M is the starting default, and I like it), with other local or remote models pluggable through a thin interface. It is local-first and works offline, reaching out only when I have chosen a remote model and allowed it.

It can act on the machine and the rails, but always through the same safety posture as everything else here: honest and confirm before acting, no offensive capability, receive-only on the rails with an explicit Allow-sending step, and rail-arbitration so it waits its turn for a radio. A battery and brown-out gate keeps a heavy prompt from flattening the device. It reaches the system and rails only through the OS service boundaries (so it sits alongside the radios and the plugin surface), never by a back door. In the current AIO v2 app this is going in as a chat tab; in Ace OS it is promoted to an OS service any surface can summon.

## A near-term bridge (before Ace OS)

Separate from the OS and doable now in the current uConsole app: a local server and web UI with full parity that streams the current GUI into a web UI, so the uConsole can be controlled remotely from a browser. I am capturing it here as a planned bridge deliverable because it is a stepping stone to the connective, networked side of Ace OS.

## How this repo is laid out

- `README.md` (this file): the vision and the pillars.
- `PLAN.md`: the order of attack, what unblocks what, and where I am.
- `docs/learnings-carry-over.md`: what I am reusing and the assessment of AceHost and the Ace Pi.
- GitHub issues: one epic that holds the vision and a checklist, with a sub-issue per workstream.

Planning only for now. When an issue is scoped well enough to build, that is when code starts.
