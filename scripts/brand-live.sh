#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
source_iso=$(realpath "$1")
target=$(realpath -m "$2")
[[ ! -e "$target" ]]
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
xorriso -osirrox on -indev "$source_iso" -extract /live/filesystem.squashfs base.sqfs -extract /boot/grub grub -extract /sha256sum.txt original.sha
unsquashfs -processors 8 -d root base.sqfs
install -m644 "$repo"/prototype/{setup,shell}.py root/opt/ace-os/
install -d root/opt/ace-os/desktop
install -m644 "$repo"/prototype/desktop/{theme,chrome,pixel_keys}.py root/opt/ace-os/desktop/
install -d root/opt/ace-os/brand root/usr/local/share/fonts/ace-os
install -m644 "$repo/prototype/brand/logo.png" root/opt/ace-os/brand/
install -m644 "$repo"/prototype/brand/*.ttf root/usr/local/share/fonts/ace-os/
sed -i 's@/opt/ace-os/shell.py@/opt/ace-os/setup.py@' root/etc/xdg/openbox/autostart
mksquashfs root filesystem.squashfs -comp zstd -Xcompression-level 8 -processors 8 -no-progress
grub-mkfont -s 16 -r 32-126 -o grub/ace.pf2 "$repo/prototype/brand/press-start-2p.ttf"
convert -size 800x600 xc:'#1a1b1e' -fill '#2a2b30' -draw "$(python3 -c 'import random; r=random.Random(3); print(" ".join(f"rectangle {x},{y} {x+2},{y+2}" for x in range(0,800,7) for y in range(0,600,7) if r.random()<0.19))')" "$repo/prototype/brand/logo.png" -geometry +565+40 -composite -depth 8 PNG24:grub/ace.png
cat >grub/theme.cfg <<'EOF'
insmod gfxmenu
loadfont /boot/grub/ace.pf2
set theme=/boot/grub/ace-theme.txt
export theme
EOF
cat >grub/ace-theme.txt <<'EOF'
title-text: "ACE AIO OS"
title-font: "Press Start 2P Regular 16"
title-color: "#f39510"
desktop-image: "ace.png"
desktop-color: "#1a1b1e"
+ boot_menu {
  left = 8%
  top = 34%
  width = 84%
  height = 48%
  item_font = "Press Start 2P Regular 16"
  item_color = "#eeeef0"
  selected_item_color = "#f39510"
  item_height = 34
  item_padding = 8
}
+ label {
  left = 9%
  top = 86%
  id = "__timeout__"
  text = "Starting in %d seconds"
  color = "#a9aab2"
  font = "Press Start 2P Regular 16"
}
EOF
sed -i '/^set default/a set timeout=15' grub/config.cfg
sed -i '/^insmod play/,$d' grub/config.cfg
sed -i '/^source \/boot\/grub\/theme.cfg/d; /^terminal_output gfxterm/a source /boot/grub/theme.cfg' grub/config.cfg
sed -i '/^terminal_output gfxterm/a if loadfont /boot/grub/ace.pf2; then\n    set gfxterm_font="Press Start 2P Regular 16"\nfi' grub/config.cfg
sed -i 's/Live system (amd64)/Start Ace AIO OS/; s/Live system (amd64 fail-safe mode)/Ace AIO OS recovery boot/; s/boot=live components live-config/quiet loglevel=3 boot=live components live-config/g; s/Utilities\.\.\./Ace AIO OS utilities/; 1a\ shift=0' grub/grub.cfg
sed -i '/^ shift=0$/d' grub/grub.cfg
# Keep the live-media integrity manifest aligned with the files replaced below.
grep -vE ' (\*| )?(\./)?(live/filesystem\.squashfs|boot/grub/(config|theme|grub)\.cfg)$' original.sha > sha256sum.txt
mkdir live
mv filesystem.squashfs live/
sha256sum ./live/filesystem.squashfs >>sha256sum.txt
(cd grub; sha256sum config.cfg theme.cfg grub.cfg ace.pf2 ace.png ace-theme.txt) | sed 's@  @  ./boot/grub/@' >>sha256sum.txt
xorriso -indev "$source_iso" -outdev "$target" -volid ACE_AIO_OS -boot_image any replay \
 -map live/filesystem.squashfs /live/filesystem.squashfs \
 -map grub/config.cfg /boot/grub/config.cfg -map grub/grub.cfg /boot/grub/grub.cfg \
 -map grub/theme.cfg /boot/grub/theme.cfg -map grub/ace.pf2 /boot/grub/ace.pf2 \
 -map grub/ace.png /boot/grub/ace.png -map grub/ace-theme.txt /boot/grub/ace-theme.txt -map sha256sum.txt /sha256sum.txt -commit
sha256sum "$target"
