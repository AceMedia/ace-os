# Update early Wi-Fi firmware offline

Choose **u** in the Ace boot network picker to load a signed firmware companion from a separate FAT volume labelled `ACE_WIFI`. Put its `ace-firmware` directory at the volume root. Keep the boot device connected and attach the companion through another port or a hub. The bootstrap mounts the companion read-only, checks the release signing key, kernel version and pinned root filesystem digest, verifies each permitted firmware file, and retries matching Wi-Fi devices. Updates live in RAM for the current boot.

For a new kernel or driver module, use a replacement Ace bootstrap image with the corresponding release checksum. The firmware companion carries device firmware only. A hardware keyboard or Type Cover is needed to enter a Wi-Fi password on the early text console.

## Prepare a companion

Maintainers select licensed firmware from a verified distribution package for the intended driver and keep its licence with the distribution. Run the signing tool where the dedicated private key is held. For example:

```sh
python3 sign-firmware.py --kernel 6.12.117+deb13-amd64 \
  --release-sha256 676613a16cb53edcafa29736bd21771b8e48725cd4c08b8560b224cc79327c12 \
  --private-key ~/.local/share/ace-netboot-signing/firmware.key \
  --firmware-root /path/to/extracted/firmware --output ./ace-firmware \
  mrvl/usb8797_uapsta.bin
```

Copy the resulting directory to the labelled FAT volume. Supply the matching public RSA-3072 key as `/etc/ace-netboot/firmware-key.pem` at bootstrap build time. The SHA-256 fingerprint of this release's DER-encoded public key is `5aada82e137c0ac52cd2bdbbe3081797fd9dfcd53b6cb09c5d4269f44d5eca45`.

The bootstrap Wi-Fi menu supports scanning, rescan, hidden SSID, WPA2 Personal, WPA3 Personal where the adapter supports SAE, and open networks. Ethernet requires explicit selection. Credentials are used only until the verified root filesystem is downloaded. Desktop networking can ask for a fresh connection after boot.
