# Ace OS (AIO v3)

This is my planning repo for Ace OS, the AIO v3 operating system. There is no OS code here yet. This is where I set out what I am building, why, and the order I am going to build it in. The code comes later.

## What Ace OS is

Ace OS is a ground-up Linux operating system where the OS itself **is** the uConsole GUI app. Today, on the AIO v2 setup, I boot into Linux and then run `ops_gui` on top of it as an application. With Ace OS that flips around. The GUI app becomes the shell, the compositor and the launcher, and it is the thing I boot straight into. There is no desktop environment underneath it that I have to think about. The app is the system.

I still get a real terminal. Exactly like the current uConsole, I can switch from the GUI into a TTY and back by switching screens, so nothing is hidden from me and I never lose the Linux underneath. The difference is that the graphical face of the machine is mine, built the way I want it, from first boot.

Same kernel family as the uConsole I run now: Raspberry Pi CM4 class hardware. I am not changing architecture. I am building the layer that sits on that kernel and makes the machine behave like my machine.

## Why I am doing this

I have built a lot of separate things. AceHost, the Pi (Ace Pi), the uConsole with its AIO v2 control app, the radios and rails ethos around it. They all work, but they are separate islands and I am the only connective tissue between them. I want one OS that ties the whole lot together, that carries over everything I have learned building those islands, and that does everything I need on whatever hardware I put it on.

AIO v2 is an app that runs on an OS. AIO v3 is the OS. That is the jump.

## The pillars

**1. GUI as the OS.** `ops_gui` becomes the session you boot into: shell, compositor and launcher in one. No separate desktop to fight. The app owns the screen from first boot.

**2. Terminal switching.** A real TTY one screen-switch away, and back to the GUI the same way, just like the uConsole does now. The Linux underneath is always reachable.

**3. Multi-Pi, one image.** It runs on the uConsole, and it runs on other Raspberry Pis including my Ace Pi. One image that adapts to the hardware it finds, rather than a separate build per machine.

**4. SD-card boot.** I can flash it to a spare SD card and test-boot it without touching my current working setup. That is non-negotiable. I need to try it and still have my daily machine intact.

**5. WSL test path.** Wherever it is feasible, I can validate parts of it under Windows Subsystem for Linux as an early dev and test loop, before anything touches real hardware.

**6. Proton gaming.** On suitable hardware it is a proper gaming Linux PC, full Proton and Steam stack. On the handheld it degrades gracefully to what the hardware can do.

**7. Connective and extensible.** One OS that ties my world together, with a plugin surface so I (and, for approved people only, deeper modules) can hook in. Nothing invasive ships by default.

## Release discipline

I run the AIO v2 app on dev, beta and main channels with a clean update path, and I want the OS to mirror that where it fits. Dev for me breaking things, beta for the brave, main for the machine I actually depend on. Image updates with a rollback I trust, so a bad update never bricks the machine I am standing in front of.

## How it relates to aiov2_ctl

- **aiov2_ctl (AIO v2)** is the control app I run today on the uConsole. It assumes an OS beneath it.
- **Ace OS (AIO v3)** promotes that app to the OS itself. The GUI I already know becomes the shell I boot into, and the radios, tools and rails I have wired up become first-class OS services rather than things the app pokes at.

The v2 app is both the prototype and the proof. It already does the hard parts (the GUI, the radio rails, the screen switching) as an app. v3 is me taking what works and rebuilding it as the system, not a guest on the system.

## How this repo is laid out

- `README.md` (this file): the vision and the pillars.
- `PLAN.md`: the order of attack, what unblocks what, and where I am.
- `docs/learnings-carry-over.md`: what I am reusing from AceHost, the Pi and aiov2_ctl, so I do not relearn it.
- GitHub issues: one epic that holds the vision and a checklist, with a sub-issue per workstream.

Planning only for now. When an issue is scoped well enough to build, that is when code starts.
