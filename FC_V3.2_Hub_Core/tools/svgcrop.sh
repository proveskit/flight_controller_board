#!/bin/sh
# svgcrop.sh in.svg out.png x y w h [px_width]  (mm, sheet coords)
sed -E "s/viewBox=\"[^\"]*\"/viewBox=\"$3 $4 $5 $6\"/; s/width=\"[0-9.]+mm\"/width=\"$5mm\"/; s/height=\"[0-9.]+mm\"/height=\"$6mm\"/" "$1" > /tmp/_crop.svg
rsvg-convert -w ${7:-1600} /tmp/_crop.svg -o "$2"
