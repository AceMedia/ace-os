# Python packages and gaming

The AMD64 Console, Lightweight and Full image builds include Debian's
`python3-venv` package. Create a user-owned environment with
`python3 -m venv .venv`, then use `.venv/bin/python -m pip install PACKAGE`.
This makes pip available per project while keeping system Python under APT.

I can use `ace-pip PACKAGE` from an activated project virtual environment
on Console, Lightweight and Full. The command uses the active Python and keeps
system Python under APT. In a checkout, I can run
`python prototype/python_packages.py PACKAGE` with the same environment active.
The desktop's existing `python -m desktop.capabilities` command still works
from `/opt/ace-os` or the checkout's `prototype` directory.

The AMD64 live image does not enable piwheels.
Use `--piwheels PACKAGE` only on supported 32-bit Raspberry Pi OS with the
matching system Python. The check covers Bookworm/Python 3.11 and Trixie/Python
3.13. The piwheels path accepts binary packages only. The normal path uses pip
without adding piwheels. Verify the Pi path on hardware before putting it in a
Pi image. See https://www.piwheels.org/faq.html.

Steam and Proton are an optional AMD64 desktop feature. The launcher shows
Steam when the client exists. The Capabilities window reports whether Steam and
a DRM render node are visible. A render node alone does not prove hardware
Vulkan, compatible 32-bit drivers, or game performance. On a real candidate,
check Vulkan and the graphics drivers first, then run Steam and a representative
Proton game with a persistent game library. See
https://github.com/ValveSoftware/Proton/wiki/Requirements.

## What I've checked in the VM

I've got Steam's data and GE-Proton 11-16 on the separate 96 GiB Steam disk. My 64 GiB desktop disk showed roughly 62 GiB free, and the Steam disk showed roughly 89 GiB free on the checked boot.

I started a small Win32 app through GE-Proton and umu in the bottom-taskbar preview. It opened a native Windows message box in Ace and exited with code 0. A signed-in Steam game is the next check. The VM currently uses software rendering.

To repeat the Windows app check, I build the fixture with MinGW and run it from a graphical session with umu installed and the chosen Proton build available:

```sh
x86_64-w64-mingw32-gcc -municode -mwindows prototype/tests/proton-smoke.c -o /tmp/ace-proton-smoke.exe
scripts/proton-smoke.sh /path/to/proton /tmp/ace-proton-smoke.exe
```

The script uses a temporary Wine prefix. I can point it at a different umu-run executable with the `ACE_UMU_RUNNER` environment variable.

## The Steam client in QEMU

I tested the KVM preview with the host CPU model. I can select the CPU model with `ACE_VM_CPU` if I need to compare virtual CPU models. The stable Steam client hit repeated web helper graphics crashes in this software-rendered VM. Valve's public beta reached its loading screen with `steam -cef-disable-gpu` and then logged the same graphics crash. Its IPv4 connectivity check passed. I'm keeping the local Windows app smoke test and the Steam account and game checks separate.

## A working sign-in screen

I got the actual Steam sign-in screen to load in my persistent QEMU VM on Valve's public beta. I switched the virtual display to standard VGA and started Steam with its usual command. The previous VirtIO display tests had stalled or crashed. For this preview I launch with `ACE_VM_GPU=VGA`. I still need to sign in and run a game through Proton.

## My first Steam game test

I chose The Binding of Isaac from my Steam library because it was a small download. Steam pulled down 297.4 MB for the game and 239.4 MB for Steam Linux Runtime 4.0 onto the separate Steam disk.

I forced GE-Proton 11-16 for this game. The tool's registered name is `GE-Proton11-16-x86_64`. Once I used that exact name, Steam accepted the Windows install. I launched it from Steam, checked that Proton was running `Isaac.exe`, and used the keyboard to get through to the main menu. I left the game open there without starting a new run.

This is a first launch and input check in the software-rendered VM. I still need to test gameplay performance on hardware.

## Playing a run in the VM

I went back into Isaac on the same GE-Proton 11-16 setup and played several short attempts in Basement I. I used WASD to move, the arrow keys to fire, and went through doors into combat. Enemies and damage updated during play. I also checked that I could replay after dying, pause with Escape and resume the same run.

I checked sound at the Windows output boundary. QEMU had an unmuted stereo playback stream, and a 24-second capture from that stream contained non-silent 44.1 kHz stereo audio during the playtest. I checked that the VM was sending audio to Windows. I did not judge speaker playback or measure frame rate.

I left a fresh run paused in the starting room with full health, ready to resume.

## Fresh desktop installations

I can tick **Steam** under **Ace Full**. I recommend starting with the Valve Proton Steam provides, then selecting it per game under **Properties → Compatibility** if needed. Steam owns the default and per-game settings. GE-Proton is an optional alternative. My previous Isaac test used GE-Proton 11-16. I use the upstream release and its checksum when adding it to Steam, then restart the client. [Valve Proton](https://github.com/ValveSoftware/Proton#introduction) · [GE-Proton](https://github.com/GloriousEggroll/proton-ge-custom#native)

I also want to offer Nexus Launcher for supported Xbox PC, Microsoft Store and PC Game Pass titles. The upstream AMD64 Linux AppImage is available as a separate download. Nexus uses its own runtime and Microsoft sign-in, so I want to verify the install and a game in Ace before bundling it. [Nexus Launcher](https://github.com/domsvoboda/nexus-launcher) · [Nexus Runtime](https://github.com/domsvoboda/nexus-runtime/releases)

## Gaming options in the installer

When I tick **Steam** under **Ace Full**, my first Steam launch from Ace Start asks Steam to install Valve Proton Experimental. I can reopen **Valve Proton setup** from Start to retry. Steam handles the download and the choice of compatibility tool.

**GE-Proton** is a separate tick that requires Steam. I open **GE-Proton setup** to download and verify GE-Proton 11-16, then restart Steam and select it under the game properties. **Nexus Launcher** is independent of Steam. Its first launch downloads and verifies the upstream AMD64 AppImage. Nexus handles Xbox PC compatibility, runtime setup and Microsoft sign-in.


### December VM checks

I installed the full desktop with all three gaming choices selected and booted from the virtual disk. On my signed-in preview, Steam downloaded Valve Proton Experimental and listed it alongside GE-Proton. I tried The Binding of Isaac with GE-Proton. Steam marked it as running, but I did not get a playable window.

I also installed Nexus on its own and reached the first-run setup screen from Ace Start. I bundled Debian's NSS and NSPR libraries to fix the clean-install launch. Nexus detected that the desktop had no Secret Service keyring, so Microsoft sign-in and Xbox gameplay still need testing.

### Choosing gaming apps

When I select **Steam** in the full desktop installer, I see what Valve Proton is for and get a separate GE-Proton recommendation. Steam can run Linux-native games directly. I leave GE-Proton unchecked unless I need it for a particular Windows game. The installer also suggests tools that go together, such as Audacity for Kdenlive projects, and leaves those choices up to me.

On an installed desktop, Ace checks for an existing Steam compatibility choice before starting Steam, Big Picture or Gaming Mode. If Steam has created its configuration and there is no global tool selected, Ace offers Valve Proton Experimental as the default. My existing global and per-game settings stay in place. The **Valve Proton setup** entry asks Steam to download the tool if I want to get it ready manually. GE-Proton setup writes to the same Steam library that Ace detects and is available after restarting Steam.

### Valve Proton retest

I brought the Windows preview back up with the same persistent desktop and Steam disks. Steam kept my sign-in and library. I selected Valve Proton Experimental for The Binding of Isaac and checked the game log for the Experimental 11.0 runner and the Windows executable. The opening sequence rendered in its own window. I cleared the temporary game launch flags after the check. This run confirms the Valve launch and rendering in my VGA VM. Gameplay and sound on Valve's runner are still separate checks.

### Local installs and Steam menus in my VM

Steam offered to stream Shredder's Revenge from my Windows PC. Clicking This device closed the dropdown without changing the action. I opened the local install with `steam steam://install/1361510` inside Ace and Steam installed the game to my VM's Steam disk.

I enabled **Steam → Settings → Interface → Advanced → Enable context menu focus compatibility mode** in the VM. I then switched another title from Stream to Install using the dropdown and opened its Properties through the library's right-click menu. [Valve's Linux issue tracker](https://github.com/ValveSoftware/steam-for-linux/issues/9273)


## Browser graphics

Open **Capabilities → Test WebGPU and WebGL** to check the current default
browser. The local page verifies a WebGPU compute result and a pixel readback
in WebGL 2 and WebGL 1. It reports each result independently, shows the
renderer when the browser exposes it, and identifies known software renderers
and WebGPU fallback adapters. It sends no results over the network.

For a browser or driver comparison, open the same local page in each browser.
The installed page is at `/opt/ace-os/desktop/browser-graphics.html`. Keep
browser graphics settings at their defaults for the first run and record the
browser version, driver and adapter alongside the results. A VM or software
adapter can pass these compatibility checks. Compare game performance and
hardware acceleration separately on each target device.

## Gamescope session preview

On an Ace desktop with Steam and Gamescope available, exit desktop Steam and
select **Gaming Mode** from Start. The same session is available from the
terminal with `python3 /opt/ace-os/ace-gaming.py session`. This opens Steam Big Picture
fullscreen in a nested Gamescope session. Quit Steam from Big Picture to
return to Ace. The launcher leaves a running desktop Steam session alone.

I still need to test this with a real GPU, controller, sound and a Steam game
using Proton. [Valve's Gamescope documentation](https://github.com/ValveSoftware/gamescope)
covers the nested compositor and graphics requirements.


### Ace VM gaming check

The signed-in Steam desktop client launched the original Binding of Isaac
(App ID 113200) via the configured Proton runtime. I started a run and
checked horizontal movement and firing in the first room.

I also unpacked Gamescope 3.16.22 from Debian Trixie backports into a
temporary directory in that guest and tried its nested X11 launch.
It selected Mesa llvmpipe, found no DRM format modifiers and failed on
`VK_EXT_physical_device_drm`. The QEMU VGA preview exposed a DRM card but no
render node. Gamescope needs another graphics path for this VM. The desktop
Steam game run uses its own rendering path. Start offers Steam's native Big
Picture when Gamescope or an accessible DRM render node is unavailable.
I ran the updated helper against the signed-in Steam client in the VM. It
opened the fullscreen library and showed Isaac as the current game. I
verified gameplay in the desktop Steam session separately.


### Vulkan preview on a Linux host

The standard Windows/WSL preview uses VGA and software Vulkan. I checked
the Windows Radeon RX 7800 XT host through WSL. WSL exposed `/dev/dxg` and
had no Linux DRM render node. Its QEMU 8.2 build also failed to load the
virtio GPU GL module. I kept the existing preview and Steam disk in place.

On a Linux host with a working QEMU Venus build and an accessible hardware
render node, the launcher can opt in to the Vulkan path:

```bash
ACE_VM_GPU=venus ACE_VM_RENDER_NODE=/dev/dri/renderD128 ACE_VM_WEB_PORT=6089 \
    ACE_VM_DIR=/path/to/separate-test-vm bash scripts/preview-vm.sh /path/to/ace.iso
```

I use a separate test directory and attach separate writable Steam storage
for that VM. I check which Vulkan device the guest sees before starting
Gamescope. The launcher checks the host prerequisites before it opens a
disk or starts the preview proxy. Actual Gamescope and Isaac on Venus
still need a compatible host to verify.


### Native Linux Gamescope checks

Run `python3 /opt/ace-os/ace-gaming.py check` on the candidate desktop.
It reports the available Steam and Gamescope commands and groups the
Vulkan DRM and foreign-queue extensions by device. I then run a native
Vulkan sample inside Gamescope before trying Steam or using game saves.
From a graphical desktop with Gamescope and Debian’s vulkan-tools installed,
I run `python3 /opt/ace-os/ace-gaming.py smoke`. This opens a nested window
and asks vkcube to render 60 frames. The command waits up to 20 seconds
and checks both the client and compositor exit status. The probe uses a temporary
status file and runs independently of Steam.
The extension report alone does not establish that Gamescope can open a
window.

I checked my ARM64 Pi and uConsole without changing their installed
packages. The Pi's V3D supported the DRM extensions but lacked foreign
queues, and Gamescope 3.11 stopped at Vulkan device creation. The newer
uConsole V3D exposed all three checked extensions. Gamescope 3.16.22
reported no primary DRM node with the Wayland backend and failed Vulkan
device creation with SDL/X11. Both tests used `vkcube`. On the Pi, standalone vkcube completed a finite run on the existing
X display. The smoke command reported that Gamescope exited before vkcube
completed, matching the compositor’s Vulkan device creation error.
The Steam and Proton run still needs a reachable x86-64 Linux desktop with a compatible
Vulkan driver.

### Shredder’s Revenge and the 0.1.15 installer

I checked the exact signed 0.1.15 desktop package in the signed-in Steam VM.
Steam fetched the Windows files for app 1361510 after I selected Valve Proton
Experimental. The Proton log identified Experimental 11.0 and the Windows
`TMNT.exe`. The VGA preview reached a black fullscreen window, then DXVK
reported a submission timeout. I retried with Valve’s WineD3D OpenGL option.
That reached a white window and still did not reach playable gameplay. This
result applies to the software-rendered VM. I still need to test it on a GPU.

Separately, I rebuilt the installer and selected Steam and the optional
GE-Proton on a disposable 20 GiB disk. GE-Proton started unchecked and became
available after I ticked Steam. I verified the installed Steam package and
both Proton setup launchers from the resulting disk. GE-Proton’s runtime is
a separate first-use download. The VM had originally stopped at the firmware
shell on disk-only boot. Giving the installed disk an explicit QEMU boot
priority brought it straight into Ace setup without the ISO.

### GE-Proton first use on the fresh install

I opened **GE-Proton setup** from Ace Start on the fresh 20 GiB install.
It downloaded the pinned x86-64 GE-Proton 11-16 archive, verified the
checksum and installed it. I then completed the Steam client bootstrap.
Steam logged that it registered `GE-Proton11-16-x86_64` and loaded its
manifest before sign-in.

I checked the available hosts for the Shredder’s Revenge follow-up. The
Windows machine exposes its Radeon RX 7800 XT to WSLg through D3D12
OpenGL, but its Vulkan probe reported llvmpipe and its QEMU virtio GL
module failed to load. The reachable x86-64 Linux server exposes a
framebuffer and has no render node. The Pi and uConsole are ARM64.
The Valve Proton game retest still needs access to a GPU-accelerated
x86-64 Linux session.


### Surface hardware check

On the Surface running 0.1.15, open **Device Capabilities → Graphics** and
record the Vulkan device type, GPU name and driver. Run **Test Vulkan
presentation** in that same desktop session. A software-only result or a
failed presentation leaves the hardware check open.

Once presentation passes, use Steam's local library and set
**Shredder's Revenge → Properties → Compatibility** to Valve's Proton
Experimental. Record the runtime version and whether a stage is playable
with local input and audible sound. Keep the Steam sign-in, if prompted,
on the device running the game. Record these results under physical
Surface acceptance (#39), separately from the QEMU results above.
