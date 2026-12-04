# My first Ace AIO OS desktop preview

Ace OS boots on x64 UEFI in the Surface-style VM. I can try Ace Full or the Ace Lite launcher, install to a drive, or open Recovery and Utilities. The full desktop uses Ace pixel type and dithered wallpaper, with Openbox managing the windows.

I tested clean installation, first sign-in, recovery from a read-only NTFS fixture and a signed upgrade that persisted after reboot. The public preview channel currently offers 0.1.17 and optional Ace Media 0.1.0. Both packages match the passing release-version VM run. I can update the desktop from Ace Updates and install the player from Ace Store. [Signed updates](signed-updates.md) · [Release-version VM results](https://github.com/AceMedia/ace-os/actions/runs/47272613604)

I played The Binding of Isaac through GE-Proton in the Windows-hosted VM. This verified gameplay and keyboard input with software rendering. Valve Proton and hardware Vulkan on the Surface are separate checks. The physical Surface also installed the earlier 0.1.12 update through Ace Updates. The Pi, uConsole and Mac builds have separate test tracks. [Gaming evidence](python-and-gaming.md) · [Surface checks](surface-preparation.md)

## My fast WSL development loop

I use WSL 2 with WSLg for a quick check of the desktop widgets and recovery plumbing. From my checkout in the Linux filesystem, I run the check with Python 3.11 or newer and the distro's Tk bindings installed.

```sh
python3 scripts/check-desktop.py
```

The check opens short-lived windows and uses a temporary folder. It exercises the Ace Files details view, light and dark colours, all three wallpaper pixel sizes, settings persistence and SHA-256 verification of a fixture. I ran it on Ubuntu 24.04 under WSLg. I use the same command on Linux with an X11 display.

For boot, login, panel docking, the installer and block-device recovery, I build and boot the x64 image in QEMU. WSLg can show the widgets directly, but its window manager and display are different from Ace's. I use physical hardware for touch, tablet rotation, real displays and the Pi and uConsole radio and device-tree checks. [Image build and VM validation](vm-build-results.md)


## Working with two windows

I can drag a titlebar to the left or right edge of a monitor, or press **Super + Left** or **Super + Right** with the window focused. The Windows key is Super on a PC keyboard. A pinned taskbar keeps its space. With auto-hide enabled, moving the pointer to the docked edge slides the taskbar into view above my apps. The dithered shadow stays on the desktop behind them.

In Ace Files, **Ctrl + Enter** opens a selected folder beside my current view in a separate window and **Ctrl + N** opens another window on my current folder. I can then snap them to opposite sides. Clicking **Name** sorts numbered filenames naturally and keeps my selection. **Ctrl + Z** undoes the last rename in that Files window if the item is still there and the original name is free.

For the Surface live check I open **Task Manager → Capabilities**. **Hardware** lists the power supplies, touchscreens and pen devices Linux can identify. **Graphics → Test Vulkan presentation** opens a rotating cube for up to 60 frames and reports the adapter selected by the sample. The result distinguishes a software renderer from a GPU. I checked both results on the Pi’s X session. With the normal loader configuration, the sample completed on the integrated Broadcom V3D GPU. With only the Mesa software driver enabled for the test process, the sample completed on llvmpipe and reported software rendering. The mixed-device ordering is covered by a test fixture. I still need the same hardware check on the Surface.

## Linux console fallback

The desktop builds enable a real Linux login on VT3 independently of the
desktop session. On a keyboard with access to the Linux display, press
**Ctrl+Alt+F3** to reach it and sign in with a local account. Before switching,
check Diagnostics for the current desktop VT. **Ctrl+Alt+F** followed by that
VT number returns to the desktop. From a VM viewer, send the key combination
to the guest using the viewer controls if the host intercepts it.

The graphical Ace Terminal still runs inside the desktop. A new installation
needs a usable local account before testing authenticated console access.

## Host checks for an installer candidate

I run `bash scripts/check-preview-host.sh` from a Linux checkout with Python Tk, Xvfb, Xauth and X11 input tools installed. It opens a private display so input fixtures never need my normal desktop. GitHub runs the same command on pushes to main and pull requests.

For Recovery I run `gh workflow run ace-recovery-guest.yml --ref main`. It pins the base ISO, stages the Recovery source from that revision and boots a separate guest for NTFS and ext4. Each guest gets a read-only source and a writable ext4 backup image. I check both serial logs for interruption cleanup, rejection of a corrupted backup and an unchanged source checksum. [Passing NTFS and ext4 run](https://github.com/AceMedia/ace-os/actions/runs/47238165272)

I record the installer image hash and boot that exact candidate in a UEFI guest before releasing it. I review a disposable target, cancel once and compare its hash. I then install to a disposable target, detach the live media and sign in with the new account. I check Recovery with a hardware read-only fixture and a separate writable backup, then verify the backup and confirm the source hash. I record Utilities, networking and signed updates separately. The physical Surface remains its own check in #39.


### Exact installer gate

From the repository, I start the release-version VM check with
`gh workflow run ace-surface-release-candidate.yml -f development_build=false`.
The workflow runs the host-safe checks against the requested source revision
before it starts the VM. I check the host report and the candidate’s
`build.txt`, `installer.sha256` and `desktop.sha256` against the source and
files I intend to release. The guest checks optical
and USB boot, cancellation, Recovery on a read-only NTFS source, clean
installation, first sign-in and a signed update that persists after reboot.

To keep the exact offline ISO from a passing run, I add `-f installer_artifact=true`
and download the `surface-offline-installer` artefact. I run
`sha256sum -c SHA256SUMS` inside it and compare the installer digest with
`installer.sha256` from the guest evidence. Build and test records stay with
the source revision. A separately built ISO needs its own VM check.

The temporary test signing key is scoped to the guest. The production archive
still needs to be signed with the preview key and verified over HTTPS before
I advertise the update. I record the Surface hardware results under #39.

## Local MCP system information

Point an MCP client's stdio configuration at `/usr/bin/ace-mcp`. To try it
from a source checkout, run `python3` with the absolute path to
`prototype/ace_mcp.py` as its argument.

The `ace_system_info` tool returns the base OS, architecture, running kernel,
Ace edition and installed desktop version. It runs locally over standard input
and output without a listening port or a model service.


### Ace Mini VM evidence

The Mini tests exercise edition selection over the VM's wired connection. The
guest downloads a checksum-pinned live filesystem, opens the matching installer
profile and uses a disposable target.

| Edition | Install and sign-in run |
| --- | --- |
| Ace Full | [47239697978](https://github.com/AceMedia/ace-os/actions/runs/47239697978) |
| Ace Lite | [47240261670](https://github.com/AceMedia/ace-os/actions/runs/47240261670) |
| Command line | [47241960034](https://github.com/AceMedia/ace-os/actions/runs/47241960034) |

The experimental shutdown helper released the live image before
[power-off](https://github.com/AceMedia/ace-os/actions/runs/47259140478),
[restart](https://github.com/AceMedia/ace-os/actions/runs/47260152493) and
[halt](https://github.com/AceMedia/ace-os/actions/runs/47260156981). Hardware
Wi-Fi onboarding and booting these editions on a physical device have their
own acceptance checks.
