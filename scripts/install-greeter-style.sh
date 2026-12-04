#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
target=$1
style="$repo/prototype/brand/greeter"
install -Dm644 "$style/gtk.css" "$target/usr/share/themes/Ace-Greeter/gtk-3.0/gtk.css"
install -Dm644 "$style/ace-os-wordmark.svg" "$target/usr/share/themes/Ace-Greeter/gtk-3.0/ace-os-wordmark.svg"
install -Dm644 "$style/sign-in.png" "$target/usr/share/backgrounds/ace-os/sign-in.png"
install -Dm644 "$style/ace-greeter.conf" "$target/etc/lightdm/lightdm-gtk-greeter.conf.d/60-ace-style.conf"

install -d "$target/usr/share/fonts/truetype/ace-os" "$target/usr/share/doc/ace-os-desktop"
install -m644 "$repo"/prototype/brand/{bricolage,press-start-2p}.ttf "$target/usr/share/fonts/truetype/ace-os/"
install -m644 "$repo"/prototype/brand/OFL-*.txt "$target/usr/share/doc/ace-os-desktop/"
