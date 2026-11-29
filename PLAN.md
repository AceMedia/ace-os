# Ace OS build plan

This is the order I am going to attack Ace OS in, and what unblocks what. It is a living document. As workstreams land I will tick them here and in the epic issue.

## Where I am

Planning. Repo created, vision written, workstreams scoped as issues. No OS code yet. The next real step is the base image, because almost everything else sits on top of it.

## The order of attack

I am building this in layers, bottom up, because each layer is the ground the next one stands on. The one exception is the WSL path, which I want running early and in parallel so I can iterate on the GUI without reaching for an SD card every time.

### Phase 0: foundations (unblocks everything)
1. **Base image and kernel.** Pick the base, lock the kernel family to the uConsole's, get the device tree and overlays right for the hardware. Nothing else is real until this boots.
2. **Boot and SD imaging.** A reproducible image build and a flash-to-SD workflow, so I can test-boot on a spare card without touching my daily setup. This is the safety net for all later work.

### Phase 1: the machine becomes mine (the core idea)
3. **GUI as shell.** `ops_gui` as the session I boot into: compositor, launcher, recovery. This is the heart of the whole project.
4. **Terminal and TTY switching.** Switch from the GUI to a real terminal and back, like the uConsole does now. Needed before I would trust the GUI-as-shell on a machine I depend on, because it is my escape hatch.

### Phase 2: it goes everywhere
5. **Hardware variants.** Make the one image adapt across the uConsole and other Pis including Ace Pi. Hardware abstraction so I am not maintaining a build per machine.
6. **Connectivity and radios.** Promote the uConsole rails ethos (GPS, LoRa and mesh, SDR, Wi-Fi, Bluetooth) to first-class OS services rather than app-level pokes.

### Phase 3: it does the big jobs
7. **Gaming layer.** Proton and Steam, the GPU and driver story, applied where the hardware suits it (desktop-class rather than handheld).
8. **Extensibility, plugins and config.** A plugin surface and a config model, with a capability and approval gate so approved people can build deeper modules. Nothing deep ships by default.

### Phase 4: I can live on it
9. **Release channels and updates.** Dev, beta and main, image updates and a rollback I trust. This is what turns a thing I test-boot into a thing I run.

### Running alongside, from early on
- **WSL dev and test path.** Stand this up during Phase 0 and 1 so I can iterate on the GUI and the plumbing under WSL before each change has to go near real hardware.
- **Learnings carry-over.** Keep `docs/learnings-carry-over.md` current as I lift patterns from AceHost, the Pi and aiov2_ctl, so the knowledge moves with the project.

## What unblocks what

- Base image unblocks everything. It is step one for a reason.
- SD imaging unblocks safe testing of every later layer.
- GUI as shell unblocks terminal switching, and both together are the minimum that makes this feel like Ace OS rather than a themed Linux.
- Hardware variants and the radio services can go in parallel once the GUI shell is stable, because they touch different parts.
- Gaming and plugins are later: they matter, but they do not block the core identity of the OS.
- Release channels come once there is something worth shipping on channels.

## How I will know a layer is done

Each workstream issue carries its own "how it is tested" section. In general: it boots, it survives a reboot, I can get to a terminal, and a bad state is recoverable from the SD card without losing my daily machine. If a layer cannot pass that bar it is not done, it is in progress.
