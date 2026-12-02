#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
install -d "$1"
cd "$1"
grub-mkfont -s 16 -r 32-126 -o ace.pf2 "$repo/prototype/brand/press-start-2p.ttf"
# Keep the menu area quiet. The logo and accent sit above the first entry.
convert -size 800x600 xc:'#1b1d1e' -fill '#222526' -draw 'rectangle 0,0 799,111' \
    -fill '#f39510' -draw 'rectangle 0,112 799,114' \
    \( "$repo/prototype/brand/logo.png" -filter point -resize 144x84 \) \
    -geometry +46+12 -composite -depth 8 PNG24:ace.png
cat >theme.cfg <<'EOF'
insmod gfxmenu
loadfont /boot/grub/ace.pf2
set theme=/boot/grub/ace-theme.txt
export theme
EOF
cat >ace-theme.txt <<'EOF'
title-text: ""
title-font: "Press Start 2P Regular 16"
title-color: "#f39510"
desktop-image: "ace.png"
desktop-color: "#1b1d1e"
+ label {
  left = 30%
  top = 8%
  text = "ACE AIO OS"
  color = "#edece8"
  font = "Press Start 2P Regular 16"
}
+ boot_menu {
  left = 6%
  top = 24%
  width = 90%
  height = 58%
  item_font = "Press Start 2P Regular 16"
  item_color = "#edece8"
  selected_item_color = "#f39510"
  item_height = 32
  item_padding = 4
}
+ label {
  left = 6%
  top = 90%
  id = "__timeout__"
  text = "Starting in %d seconds"
  color = "#a9afad"
  font = "Press Start 2P Regular 16"
}
EOF
