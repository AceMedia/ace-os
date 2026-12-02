# Compose Ace x86-64 boot media

Install `scripts/requirements-boot-studio-media.txt` in a Python 3.11+ environment. Boot Studio can run the composer without elevated privileges on Windows, macOS or Linux. Select release files and their SHA-256 digests from the same trusted release catalogue. Output is a new GPT disk image with one FAT32 EFI system partition. A neighbouring JSON receipt records source hashes, boot choices and payload hashes, and the SHA-256 sidecar covers the whole image.

```sh
python scripts/boot_studio_media.py Ace-rescue.img --entries mini recovery \
  --hardware surface-x64 --full-iso Ace-full.iso --full-sha256 FULL_RELEASE_DIGEST \
  --mini-image Ace-mini.img --mini-sha256 MINI_RELEASE_DIGEST
```

Use `--preset mini`, `full`, `recovery` or `everything` for standard menus. Use `--entries` to order individual boot choices. Mini includes Wi-Fi and Ethernet. Offline recovery, diagnostics and desktop sessions use a shared live filesystem. Selecting installer adds the release's console payload, size metadata and offline application packages. Persistent desktop can use a separate volume labelled `ACE_DESKTOP_RW`. The composer verifies each file after reading it back from the finished FAT filesystem.

The `hardware` argument defaults to `auto`. Choices are `pc-intel`, `pc-amd`, `pc-nvidia`, `surface-x64`, `steam-deck` and `intel-mac`. Surface prefers network boot when selected. Steam Deck prefers the full desktop when selected. The preference is recorded in `/ace/boot-studio.json` and passed as `ace.hardware=` on the kernel command line. Hardware probing remains active. ARM machines need their own native release media.

The Python entry point is `compose(output, entries, *, full_iso=None, full_sha256=None, mini_image=None, mini_sha256=None, hardware="auto", progress=None)`. A progress callback receives the phase string, completed bytes and total bytes for that phase. The return value is the receipt dictionary. Existing images and receipts are preserved.
