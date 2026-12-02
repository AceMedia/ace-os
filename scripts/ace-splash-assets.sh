#!/bin/bash
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
theme=$1
font="$repo/prototype/brand/press-start-2p.ttf"
install -d "$theme"
install -m644 "$repo"/prototype/brand/{ace.plymouth,ace.script,logo.png} "$theme/"
convert -background none -fill '#edece8' -font "$font" \
    -pointsize 17 label:'ACE AIO OS' PNG32:"$theme/title.png"
tails=('#705024' '#504b40' '#434846' '#555a57')
leads=('#f39510' '#b69e79' '#a9afad' '#898f8c')
symbols=(0 1 Z 7 / + 2 H X)
for index in "${!tails[@]}"; do
    glyphs=()
    for row in {0..6}; do
        colour=${tails[index]}
        if (( row == 6 )); then colour=${leads[index]}; fi
        glyphs+=(-fill "$colour" -annotate "+1+$((row * 17 + 11))" "${symbols[(row * 2 + index) % 9]}")
    done
    convert -size 13x120 xc:none -font "$font" -pointsize 9 +antialias \
        "${glyphs[@]}" PNG32:"$theme/drop-$index.png"
done
