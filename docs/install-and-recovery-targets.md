# Installation and recovery targets

The Surface is the first Intel PC tablet test. Validate the AMD64 UEFI live image from USB, touch and keyboard, then test the installer against a disposable VM disk before considering internal-drive installation. A live USB starts independently of Windows.

Build separate ARM64 images for supported Raspberry Pi boards. Treat the CM4 uConsole as a distinct profile with its own boot media, display, input and device-tree requirements. Share the desktop, setup and recovery tools across profiles. Treat Intel and Apple silicon MacBooks as separate long-term targets.

Add Quick Tools for drive identification, read-only Windows file browsing, copying to a separate destination, and verification with a copy log. Show disk models and sizes and distinguish source, destination and live media. Test with disposable virtual disks before real data. Handle BitLocker with the recovery key. Hibernated Windows volumes should stay read-only. Test the copy path without allowing writes to the source. If the source has read errors or disconnects, stop ordinary copying and evaluate imaging the drive or professional recovery.

The family-drive workflow is file preservation. Windows boot repair is a separate tool and should require explicit selection before writing to any target.

The desktop should be Ace AIO OS's own Ace Kit-inspired environment. Start with the shell, launcher and layout, then add widgets, settings, notifications and independent tools through small interfaces. The current custom shell runs on X11 and Openbox for the live preview. Treat the window manager as temporary infrastructure while evaluating the minimum components needed for an independent desktop. Keep boot, hardware detection, desktop, recovery and installation independently testable.

The boot medium should offer four routes: Start live, Install to drive, Recovery, and Utilities. Recovery starts with read-only drive identification, browsing and verified backup. Utilities should support system diagnostics and scans. Repairs that write to a device should identify the affected drive and ask for confirmation before making changes. Installation and repair need separate VM tests with disposable target disks.

## VM installation profiles

I can choose Command line, Desktop / Lightweight or Desktop / Full when I install to the disposable VM disk. Each choice explains what it is best suited to. Command line boots to the console, Lightweight boots to the compact launcher and Full uses the desktop setup flow. The profiles currently share the same image contents. I am tracking dependency-aware component selection and a smaller base-only payload in [#27](https://github.com/AceMedia/ace-os/issues/27).
