# Installation and recovery targets

The Surface is the first Intel PC tablet test. Validate the AMD64 UEFI live image from USB, touch and keyboard, then test the installer against a disposable VM disk before considering internal-drive installation. A live USB starts independently of Windows.

Build separate ARM64 images for supported Raspberry Pi boards. Treat the CM4 uConsole as a distinct profile with its own boot media, display, input and device-tree requirements. Share the desktop, setup and recovery tools across profiles. Treat Intel and Apple silicon MacBooks as separate long-term targets.

Add Quick Tools for drive identification, read-only Windows file browsing, copying to a separate destination, and verification with a copy log. Show disk models and sizes and distinguish source, destination and live media. Test with disposable virtual disks before real data. Handle BitLocker with the recovery key. Hibernated Windows volumes should stay read-only. Test the copy path without allowing writes to the source. If the source has read errors or disconnects, stop ordinary copying and evaluate imaging the drive or professional recovery.

The family-drive workflow is file preservation. Windows boot repair is a separate tool and should require explicit selection before writing to any target.

The desktop should be Ace AIO OS's own Ace Kit-inspired environment. Start with the shell, launcher and layout, then add widgets, settings, notifications and independent tools through small interfaces. The current custom shell runs on X11 and Openbox for the live preview. Treat the window manager as temporary infrastructure while evaluating the minimum components needed for an independent desktop. Keep boot, hardware detection, desktop, recovery and installation independently testable.

The boot medium should offer four routes: Start live, Install to drive, Recovery, and Utilities. Recovery starts with read-only drive identification, browsing and verified backup. Utilities should support system diagnostics and scans. Repairs that write to a device should identify the affected drive and ask for confirmation before making changes. Installation and repair need separate VM tests with disposable target disks.

## VM installation profiles

I build the Command line profile from a separate Debian console filesystem. It has its own kernel, networking, package manager and shell tools, with no graphical session in that payload. The console starts with my ASCII Ace mark and a compact system overview. Run `ace-info` to show it again. I included `btm`, `rg`, `jq`, `tmux`, `curl`, `less` and `nano` in the defaults.

On Ace Lite and Ace Full, the installer shows compatible optional apps and recommendations below the selected profile. The table estimates fit using architecture, available memory and a render-device check. The review adds the measured base payload and selected package estimates, and shows the target capacity before partitioning. Lightweight and Full currently share the same desktop payload. Unmeasured extras, filesystem overhead and future downloads can add more space. It does not benchmark games or guarantee performance. Full can include Steam or IGA. The installer bundles the selected apps and dependency packages for offline installation. Network status shows local routing readiness and can pick up a wired link while a connection comes up. The Python row shows whether piwheels is eligible on the platform.

I can select bundled apps or choose from six optional Debian downloads. The installer verifies downloaded packages before erasing the selected drive. The x64 installer accepts eligible UEFI targets after I review their partitions and confirm the drive identity. The designated empty QEMU fixture remains available for testing. [Installer issue #27](https://github.com/AceMedia/ace-os/issues/27)

## Boot from a USB drive

Use **Ace Mini** to download the live release over Wi-Fi or Ethernet. Use **Ace Lite** for the lightweight live desktop and **Ace Full** for the full desktop. Ace Recovery and diagnostics are toolkit entries available independently of the desktop profile. [Choose or combine boot media with Boot Studio](boot-studio.md)

Check the preview ISO against its SHA-256 file. Use a boot-image writer with a spare USB drive and select that drive in the PC UEFI boot menu. Check the device before flashing because the writer replaces the USB contents. See the Surface preparation guide for the device-specific checks.

| Ace boot menu | Use it to |
| --- | --- |
| **Live - full desktop** | Try Ace Full and its tools directly from the USB. |
| **Live - lightweight launcher** | Start Ace Lite, the lower-memory session. |
| **Live - persistent desktop** | Keep changes with a configured Ace persistence volume. |
| **Recovery - back up files** | Open a plain NTFS or ext4 source read-only, copy to a separate writable drive and verify the backup. |
| **Ace AIO OS utilities** | Run a read-only system report or check the boot media. |
| **Install Ace OS to a drive** | Review an eligible drive, choose a profile and apps, and confirm before replacing its partitions. |

I start with a verified backup before attempting repairs. Windows boot repair, BitLocker access and repair writes to real drives need dedicated validation.

On my Windows QEMU preview I installed Command line and Full desktop onto separate disposable disks and booted each with the ISO detached. The console booted to `multi-user.target`, reported a network route and ran `btm -V`. LightDM, Xorg and Openbox were absent. Full installed Calculator Plus, IGA and Steam from the selected plan, then reached the desktop. I opened the corrected standalone IGA build on that installed VM. I also booted the image as an emulated USB drive and opened graphical Recovery from the Ace menu.

### System diagnostics from Recovery

I can open **System diagnostics** from Recovery to check boot timing, failed services, the live root mount and detected drives. Closing the report returns me to Recovery. **Check filesystem read-only** checks the selected partition separately.

In my live VM I opened the system report, returned to Recovery, and copied and verified files without changing the source NTFS disk. Separate disposable-drive tests also passed with ext4 and detected deliberate corruption in a backup. [Live graphical test](https://github.com/AceMedia/ace-os/actions/runs/47280916750) · [NTFS and ext4 tests](https://github.com/AceMedia/ace-os/actions/runs/47280734901)
