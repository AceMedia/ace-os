# Compose Ace x86-64 boot media

Install `scripts/requirements-boot-studio-media.txt` in a Python 3.11+ environment. Boot Studio can run the composer without elevated privileges on Windows, macOS or Linux. Select release files and their SHA-256 digests from the same trusted release catalogue. Output is a new GPT disk image with one FAT32 EFI system partition. A neighbouring JSON receipt records source hashes, boot choices and payload hashes, and the SHA-256 sidecar covers the whole image.

```sh
python scripts/boot_studio_media.py Ace-rescue.img --entries mini recovery \
  --hardware surface-x64 --full-iso Ace-full.iso --full-sha256 FULL_RELEASE_DIGEST \
  --mini-image Ace-mini.img --mini-sha256 MINI_RELEASE_DIGEST
```

Use `--preset mini` for Ace Mini, `lite` for Ace Lite, `full` for Ace Full, `recovery` for the recovery toolkit, or `everything` for the combined menu. Use `--entries` to order individual boot choices. Mini includes Wi-Fi and Ethernet. Offline recovery, diagnostics and desktop sessions use a shared live filesystem. Selecting installer adds the release's console payload, size metadata and offline application packages. Persistent desktop can use a separate volume labelled `ACE_DESKTOP_RW`. The composer verifies each file after reading it back from the finished FAT filesystem.

The `hardware` argument defaults to `auto`. Choices are `pc-intel`, `pc-amd`, `pc-nvidia`, `surface-x64`, `steam-deck` and `intel-mac`. Surface prefers network boot when selected. Steam Deck prefers the full desktop when selected. The preference is recorded in `/ace/boot-studio.json` and passed as `ace.hardware=` on the kernel command line. Hardware probing remains active. ARM machines need their own native release media.

The Python entry point is `compose(output, entries, *, full_iso=None, full_sha256=None, mini_image=None, mini_sha256=None, hardware="auto", progress=None)`. A progress callback receives the phase string, completed bytes and total bytes for that phase. The return value is the receipt dictionary. Existing images and receipts are preserved.

## Import a native board release

Boot Studio can preview and export a separately published board image. Obtain its manifest and image from the same trusted release distributor. The SHA-256 binds the local image to the supplied manifest. The manifest alone does not authenticate a distributor. Export preserves the source bytes, board-specific boot stack and complete menu. The selected entry set must match exactly.

Place the JSON manifest beside its uncompressed raw disk image. The image filename is a plain sibling name. The native image's FAT boot partition must contain `/ace/boot-studio.json` with matching `schema`, `hardware`, `architecture`, `boot_abi`, `role`, `model`, `entries` and, for uConsole, `carrier_stack`. This declaration is part of the release image. The external manifest adds the image filename, integer byte size and lowercase SHA-256.

| Hardware | Accepted models | Boot ABI | Disk role | Structural checks |
| --- | --- | --- | --- | --- |
| `raspberry-pi` | `pi-4b`, `pi-5b` | `rpi-firmware-aarch64` | `sd-disk` | FAT config, native 64-bit kernel, compatible board device tree and a matching ext root partition. Pi 4 firmware files are also required. |
| `uconsole-cm4` | `uconsole-cm4` | `rpi-firmware-aarch64` | `sd-disk` | Adds `carrier_stack: clockworkpi-uconsole-cm4`, active ClockworkPi display override and a valid `devterm-panel-uc.dtbo`. |
| `apple-silicon` | `asahi-uefi` | `asahi-u-boot-aa64` | `prepared-efi-disk` | GPT EFI partition and an AArch64 PE32+ EFI application with a valid executable entry. Requires an existing Asahi m1n1/U-Boot environment on the Mac. |

All listed board releases use `architecture: aarch64`. Source releases and physical board tests are separate requirements. This importer ships structural test fixtures only. The current Pi importer accepts a direct mainstream boot configuration and identifies the ext root by PARTUUID, UUID, /dev/mmcblk0pN or /dev/sdaN. A release using a different boot stack requires its own validated adapter.

For the board-specific firmware requirements see the [Raspberry Pi firmware documentation](https://www.raspberrypi.com/documentation/computers/config_txt.html), [ClockworkPi CM4 image notes](https://github.com/clockworkpi/uConsole/wiki/How-uConsole-CM4-OS-image-made) and [Asahi U-Boot documentation](https://asahilinux.org/docs/sw/u-boot/).
