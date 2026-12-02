# Boot the Surface preview from a Flipper or USB drive

The network bootstrap presents an x64 UEFI disk to the computer through the Flipper Mass Storage app. Its ESP contains the release's signed Debian shim, GRUB and Linux kernel. A compact initramfs asks for Wi-Fi, downloads the live desktop into RAM and checks its exact length and SHA-256 before handing it to Debian live-boot. Keep the Flipper connected until the desktop has started. The desktop download happens again at each boot.

I download **Ace-Surface-Installer.img** (49 MiB) and check it against the SHA-256 published on the release page. On the Flipper I put the image in `/ext/apps_data/mass_storage/`, open Mass Storage and select it. On a powered-off Intel Surface I hold volume down, tap Power and release volume down when the Surface logo appears. [Get the preview from GitHub Releases](https://github.com/AceMedia/ace-os/releases/tag/surface-installer-preview-2)

I pick a network using the Type Cover. The Surface downloads the 1,724,764,160-byte desktop filesystem straight from GitHub over HTTPS. The installer follows the secure release-asset redirect, checks the exact size and SHA-256, then starts the live system. For offline setup I download `Ace-installer-preview.iso` from the same release. I can install the bundled apps offline. Selecting an app marked **Internet required** downloads and verifies its Debian packages before the installer erases the selected drive.

If the download fails, **r** retries over the same connection. Wi-Fi details for the current network stay in RAM during setup. A rejected password prompts for a replacement. Switching networks or choosing **Forget** clears the retained details. After a successful download the live desktop can reconnect using a temporary NetworkManager profile in RAM. When I start a disk installation while this profile is active, the installer saves that one connection for my installed system. NetworkManager can reconnect on first boot. The saved keyfile is readable only by root. If certificate verification reports a bad clock, **t** lets me correct UTC before retrying.

## Build the mini installer

On an x86-64 Debian or Ubuntu build machine I need root, initramfs-tools in the source live system, kernel ISO support, mtools, util-linux, squashfs-tools, grub-script-check, OpenSSL and Python 3. The builder uses a private mount namespace. It can use squashfuse_ll if the host kernel lacks the SquashFS compression used in the release. Its temporary directory needs a native Linux filesystem and several GiB free if an unpacked fallback is necessary.

With the matching preview ISO, this command builds the GitHub version using Debian's public CA bundle. The builder checks the source filesystem against the pinned release digest before making the image.

    sudo scripts/build-netboot-image.sh Ace-installer-preview.iso Ace-Surface-Installer.img

For a different release, pass its HTTPS payload URL and trusted filesystem SHA-256 explicitly. A final public CA file is available for private test hosts. The initramfs stores the URL, byte count, digest and build time. It can advance a stale live-session clock before checking the server certificate. Keep a trusted copy of the finished boot image because its configuration is editable.

The default boot entry waits for late Wi-Fi devices and follows interface renames. Press **d** at the network prompt for driver and radio details. Ethernet is available from GRUB and the network picker. The Surface needs enough memory for the compressed desktop and the running live session.

The early drivers cover Marvell USB, PCIe and SDIO, including USB8797 and PCIe8897 firmware, plus selected Intel 7265, 8265, 9000, AX200 and AX201 firmware. USB HID and common Surface keyboard drivers are included. On the retry prompt, press **u** for the offline signed firmware companion. Attach the companion as a separate FAT USB volume labelled ACE_WIFI. It is checked against the embedded public key, running kernel and pinned release. A new kernel driver requires an updated bootstrap. Actual wireless connectivity and input depend on the Surface model.


## Optional early touchscreen keyboard

For an experimental Surface touchscreen build, set ACE_NETBOOT_TOUCH_DEB to a local copy of Debian's buffyboard 3.5.1+dfsg-2 amd64 package. Pass the variable through sudo with --preserve-env=ACE_NETBOOT_TOUCH_DEB. The builder checks its pinned SHA-256 and uses the live release's own Debian libraries. The touch helper starts when the firmware identifies a Surface, the local framebuffer console is active and udev reports a touchscreen. A Type Cover or USB keyboard remains available throughout.
