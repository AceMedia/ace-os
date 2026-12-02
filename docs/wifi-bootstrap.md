# Build the Ace OS network bootstrap

The network bootstrap presents an x64 UEFI disk to the computer through the Flipper Mass Storage app. Its ESP contains the release's signed Debian shim, GRUB and Linux kernel. A compact initramfs asks for Wi-Fi, downloads the live desktop into RAM and checks its exact length and SHA-256 before handing it to Debian live-boot. Keep the Flipper connected until the desktop has started. The desktop download happens again at each boot.

On an x86-64 Debian or Ubuntu build machine I need root, initramfs-tools in the source live system, kernel ISO support, mtools, util-linux, squashfs-tools, grub-script-check, OpenSSL and Python 3. The builder uses a private mount namespace. It can use squashfuse_ll if the host kernel lacks the SquashFS compression used in the release. Its temporary directory needs a native Linux filesystem and several GiB free if an unpacked fallback is necessary.

Obtain the SHA-256 of the release's live/filesystem.squashfs from a trusted source and serve those exact bytes. The ISO's whole-file checksum identifies a different file. On a private LAN I pass the public CA certificate used by the HTTPS server. The server must present a certificate valid for the hostname or IP address in the URL. Build as follows, substituting a new output path and the actual values.

    sudo scripts/build-netboot-image.sh Ace.iso https://server.example/releases/build/filesystem.squashfs "$SQUASHFS_SHA256" Ace-network.img public-ca.pem

Omit the final argument for a server trusted by Debian's CA bundle. The build verifies the source SquashFS against the supplied digest. The generated initramfs embeds the URL, size, SHA-256, a UTC build-time floor and the optional CA. The preview uses the build time to bring an older live-session clock forward before HTTPS, while a newer clock keeps its current value. The private certificate still has to validate for the release server. Verify the completed bootstrap image against its separately obtained whole-image SHA-256. The stock shim and kernel support Secure Boot. The release digest and boot configuration are carried in editable boot media, so retain a trusted copy of the bootstrap.

Put the resulting image on the Flipper using a verified transfer and select it in Mass Storage. Boot the x64 computer's USB UEFI entry. The default menu entry starts the Wi-Fi picker. A Type Cover or USB keyboard can enter the network details. The picker waits for a late wireless adapter and follows interface renames during startup. Press d at the network prompt for a driver and radio status summary. Ethernet is available from GRUB or the picker’s retry prompt. On a private LAN the chosen network must be able to reach the release server. The graphical desktop needs RAM for the compressed payload as well as its working memory.

The early drivers cover Marvell USB, PCIe and SDIO, including USB8797 and PCIe8897 firmware, plus selected Intel 7265, 8265, 9000, AX200 and AX201 firmware. USB HID and common Surface keyboard drivers are included. On the retry prompt, press **u** for the offline signed firmware companion. Attach the companion as a separate FAT USB volume labelled ACE_WIFI. It is checked against the embedded public key, running kernel and pinned release. A new kernel driver requires an updated bootstrap. Actual wireless connectivity and input depend on the Surface model.


## Optional early touchscreen keyboard

For an experimental Surface touchscreen build, set ACE_NETBOOT_TOUCH_DEB to a local copy of Debian's buffyboard 3.5.1+dfsg-2 amd64 package. Pass the variable through sudo with --preserve-env=ACE_NETBOOT_TOUCH_DEB. The builder checks its pinned SHA-256 and uses the live release's own Debian libraries. The touch helper starts when the firmware identifies a Surface, the local framebuffer console is active and udev reports a touchscreen. A Type Cover or USB keyboard remains available throughout.
