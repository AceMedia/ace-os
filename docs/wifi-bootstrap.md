# Network installer for x64 UEFI

Ace Mini is the compact Wi-Fi or Ethernet installer. Boot Studio can use it on its own or alongside Ace Lite, Ace Full and recovery tools on compatible x64 UEFI media. Use **Auto-detect x64 UEFI** for the shared release, or pick a matching hardware profile in [Boot Studio](boot-studio.md).

In Ace Mini preview 4, choose **Ace Lite**, **Ace Full** or **Command line** after connecting and before downloading. The graphical installer starts with that choice selected, and you can still change it during disk review. All three still share a verified x64 download.

I booted the public preview 4 image over emulated Ethernet in three UEFI VMs. Each VM downloaded the public payload over HTTPS and opened Ace Setup with the expected profile. In Ace Full I also opened drive and account review, then cancelled and checked that the disposable target stayed blank. The Surface Wi-Fi path still needs a hardware check. [Hosted Mini results](https://github.com/AceMedia/ace-os/actions/runs/47282885208)


I can start the network installer from an ordinary USB drive or a Flipper Zero running Mass Storage. The mini image includes the signed Debian shim, GRUB and Linux kernel. I need a compatible x64 UEFI computer, a supported Wi-Fi or Ethernet adapter and enough memory to run the downloaded system.

1. I download **Ace-Network-Installer.img** and check its SHA-256 against the published checksums. [Network installer release](https://github.com/AceMedia/ace-os/releases/tag/network-installer-preview-4)
2. For USB I write the image to a spare drive and select it in the computer’s UEFI boot menu. To include both network and offline boot choices I combine the mini with `Ace-installer-preview.iso` in Boot Studio. [Boot Studio guide](boot-studio.md)
3. On a Flipper Zero I copy the image file to `/ext/apps_data/mass_storage/` and select it in **Apps → USB → Mass Storage**. On my powered-off Intel Surface I hold Volume Down, tap Power and release Volume Down when the logo appears. I keep the Flipper connected until the live system starts.

I choose Wi-Fi or Ethernet. The mini downloads the 1,726,472,192-byte filesystem from the pinned GitHub release over HTTPS and checks its length and SHA-256. For offline setup I boot the full ISO or an offline entry on my combined drive. Apps marked **Internet required** download and verify their Debian packages before the installer erases the selected disk.

If the download fails, **r** retries over the same connection. Wi-Fi details for the current network stay in RAM during setup. A rejected password prompts for a replacement. Switching networks or choosing **Forget** clears the retained details. After a successful download the live desktop can reconnect using a temporary NetworkManager profile in RAM. When I start a disk installation while this profile is active, the installer saves that one connection for my installed system. NetworkManager can reconnect on first boot. The saved keyfile is readable only by root. If certificate verification reports a bad clock, **t** lets me correct UTC before retrying.

## Build the mini installer

On an x86-64 Debian or Ubuntu build machine I need root, initramfs-tools in the source live system, kernel ISO support, mtools, util-linux, squashfs-tools, grub-script-check, OpenSSL and Python 3. The builder uses a private mount namespace. It can use squashfuse_ll if the host kernel lacks the SquashFS compression used in the release. Its temporary directory needs a native Linux filesystem and several GiB free if an unpacked fallback is necessary.

With the matching preview ISO, this command builds the GitHub version using Debian's public CA bundle. The builder checks the source filesystem against the pinned release digest before making the image.

    sudo scripts/build-netboot-image.sh Ace-installer-preview.iso Ace-Network-Installer.img

For a different release, pass its HTTPS payload URL and trusted filesystem SHA-256 explicitly. A final public CA file is available for private test hosts. The initramfs stores the URL, byte count, digest and build time. It can advance a stale live-session clock before checking the server certificate. Keep a trusted copy of the finished boot image because its configuration is editable.

The default boot entry waits for late Wi-Fi devices and follows interface renames. Press **d** at the network prompt for driver and radio details. Ethernet is available from GRUB and the network picker. Mini keeps the whole compressed download in RAM while the live system runs. Choosing Lite or Command line still uses the shared download, so it does not lower the initial memory requirement. Mini preview 4 reports the required and available memory before it starts downloading. If memory is short, boot the offline ISO from a USB drive.

The early drivers cover Marvell USB, PCIe and SDIO, including USB8797 and PCIe8897 firmware, plus selected Intel 7265, 8265, 9000, AX200 and AX201 firmware. USB HID and common Surface keyboard drivers are included. On the retry prompt, press **u** for the offline signed firmware companion. Attach the companion as a separate FAT USB volume labelled ACE_WIFI. It is checked against the embedded public key, running kernel and pinned release. A new kernel driver requires an updated bootstrap. The Wi-Fi adapter and input hardware determine which of these drivers the computer uses.


## Stage a Mini release from a verified offline installer

I run the Surface release check with `installer_artifact=true`, then pass its
successful run ID and the intended GitHub release tag to the Mini staging workflow:

    gh workflow run ace-mini-release.yml -f surface_run=RUN_ID -f release_tag=RELEASE_TAG

The workflow checks the offline ISO against the VM evidence, extracts its exact
`filesystem.squashfs`, and builds Mini with the SHA-256 and HTTPS URL of that
payload. It boots the staged image in a 768 MiB Secure Boot VM and checks that the
offline guidance appears before a download. It saves the image, payload and
checksums together. The hosted path is a separate check after the release assets
are available. I boot Mini again with enough RAM to confirm the exact HTTPS
download reaches Ace Setup and carries through my chosen edition.

## Check a Mini build in a VM

I can run the **Ace Mini network boot** workflow on the revision I want to check:

    gh workflow run ace-mini-boot.yml --ref main

To install an edition to a disposable disk and check first sign-in, run it with
`-f install=true -f install_profile=full`. Use `light` for Ace Lite or
`console` for Command line.

The workflow pins the source ISO hash, stages the installer source from the chosen revision and builds a Mini image. QEMU boots it with Secure Boot and serves the test payload on its own network. The VM takes the Ethernet fallback and checks Ace Full, Ace Lite and Command line in separate boots.

The default power-off test checks that Mini releases its RAM-backed live medium, SquashFS mount and backing loop. To exercise another shutdown action, use `-f exit_action=reboot` or `-f exit_action=halt`.

The evidence bundle contains the source revision, Mini and payload hashes, profile outcomes, screenshots, HTTP requests and guest logs. The Ace Full case also opens the disk and account review on a disposable 16 GiB disk and checks for writes after cancelling.

This run covers the rebuilt test image and Ethernet path. Published release media, a completed disk installation, first sign-in, and Wi-Fi and touch on physical hardware each need their own results.

### Verified Mini installations

I booted the three installation profiles in separate x64 UEFI VMs with Secure Boot. Each used the Ethernet fallback, verified the shared download, installed onto a disposable disk and signed in with the account created during setup.

| Profile | Verified after detaching Ace Mini |
| --- | --- |
| Ace Full | The full desktop opened. [VM evidence](https://github.com/AceMedia/ace-os/actions/runs/47239697978) |
| Ace Lite | The lightweight application launcher opened. [VM evidence](https://github.com/AceMedia/ace-os/actions/runs/47240261670) |
| Command line | The installed console accepted the account and reported its ordinary user ID. [VM evidence](https://github.com/AceMedia/ace-os/actions/runs/47241960034) |

## Optional early touchscreen keyboard

For an experimental Surface touchscreen build, set ACE_NETBOOT_TOUCH_DEB to a local copy of Debian's buffyboard 3.5.1+dfsg-2 amd64 package. Pass the variable through sudo with --preserve-env=ACE_NETBOOT_TOUCH_DEB. The builder checks its pinned SHA-256 and uses the live release's own Debian libraries. The touch helper starts when the firmware identifies a Surface, the local framebuffer console is active and udev reports a touchscreen. A Type Cover or USB keyboard remains available throughout.

### Installed edition checks

I installed **Ace Full**, **Ace Lite** and **Command line** from the same public Preview 4 network image onto separate disposable disks. With the Mini media detached, I signed in to the Full desktop, the Lite launcher and the command-line console. The guests downloaded over emulated Ethernet. The physical Surface Wi-Fi and Flipper boot checks are still open. [Clean-install and sign-in results](https://github.com/AceMedia/ace-os/actions/runs/47282958703)
