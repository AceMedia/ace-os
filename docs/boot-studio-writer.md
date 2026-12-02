# Write a Boot Studio image

Install Raspberry Pi Imager using its [official downloads](https://www.raspberrypi.com/software/). Boot Studio checks the local raw image's byte count and SHA-256 against the selected build, then opens Imager with a local catalogue containing that file.

1. Choose **64-bit UEFI PC**, then **Ace OS**. Check the displayed filename.
2. Insert the intended USB drive. Select it by model and capacity, leaving **Exclude system drives** enabled. Back up files you want to keep.
3. Review the destination and confirm erasure in Imager. Allow verification to finish before removing the drive. Keep Boot Studio open and the source image in place until writing finishes.

Windows may ask for administrator consent. Linux installations may require the official Imager authorisation helper. Cancelling before the final write confirmation leaves the destination intact.

See the [Raspberry Pi Imager documentation](https://www.raspberrypi.com/documentation/computers/imager.html) for native drive selection and verification.
