# Ace AIO OS Quick Tools

The first module is a command-line live recovery tool. It inventories disks, lists paths on a read-only NTFS or ext4 source, copies regular files to a fresh Ace-Backup directory on a separate ext4 disk, and verifies file contents and the file list against a SHA-256 manifest. The verification command needs only the backup disk. A backup stops if Ace-Backup already exists.

Commands, from a privileged shell in the live environment:

    /opt/ace-os/quick_tools.py devices
    /opt/ace-os/quick_tools.py browse --source /dev/disk/by-label/ACE_FAKE_WIN
    /opt/ace-os/quick_tools.py backup --source /dev/disk/by-label/ACE_FAKE_WIN --destination /dev/disk/by-label/ACE_FAKE_BACKUP
    /opt/ace-os/quick_tools.py verify --destination /dev/disk/by-label/ACE_FAKE_BACKUP

The VM build uses two disposable virtual disks and runs these commands automatically with an explicit QEMU opt-in. Pass `ntfs` or `ext4` as the third argument to `scripts/build-quick-tools-vm.sh` to choose the source filesystem. Both source images are attached read-only at the virtual hardware boundary. The ext4 source mounts without replaying its journal. The test modifies a copied file, expects verification to reject it, restores it, verifies again and compares the source disk hash before and after. This is a file backup, with no support yet for BitLocker, NTFS alternate streams and Windows permissions, filesystem repair, or failing media. Graphical Recovery and VM installation have since been tested separately.

Graphical VM result: selected Recovery - back up Windows files in GRUB, detected the synthetic NTFS and ext4 drives, listed both files using Browse, copied using Copy and verify, then verified again using Verify backup. The host confirmed both output files and the source image SHA-256 remained unchanged. The same ISO was separately booted without the recovery disks, through the normal entry and setup, into Desktop Layout.

Use the Recovery VM launcher to reopen the completed fixture for browse and verify. The existing Ace-Backup is preserved. To rerun the copy with a clean destination, build a new disposable fixture directory with scripts/build-recovery-vm.sh. The graphical broker is available in Recovery mode and accepts operations only from the live session user. Real drive support, installation, repair and broader diagnostics are not validated by this test.

The graphical Recovery screen also offers **Check ext4 read-only** for an
unmounted source. The CLI equivalent is
`/opt/ace-os/quick_tools.py check --source /dev/DEVICE`. This runs the ext4
metadata check without mounting the drive or applying fixes. A successful
check is separate from backup verification or a hardware health test.
