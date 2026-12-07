#!/usr/bin/env bash
# Regenerates the festive theme assets (own work) into src/themes/<id>/assets and refreshes their
# sha256 / bytes in theme.json. Needs Java 17+ and cwebp (libwebp).
#
#   tools/festive/make_festive.sh && python3 tools/build_catalog.py
set -euo pipefail
cd "$(dirname "$0")/../.."
tmp=build/festive
mkdir -p "$tmp"
java tools/festive/MakeFestiveArt.java "$tmp"
python3 tools/festive/make_lottie.py "$tmp"
webp() { cwebp -quiet -q "$3" -alpha_q 100 -m 6 "$1" -o "$2"; }
webp "$tmp/diwali-header.png"           src/themes/diwali/assets/header.webp        82
webp "$tmp/diwali-pattern.png"          src/themes/diwali/assets/pattern.webp       85
webp "$tmp/diwali-pattern-dark.png"     src/themes/diwali/assets/pattern-dark.webp  85
cp "$tmp/diwali-diya.json"              src/themes/diwali/assets/diya.json
webp "$tmp/christmas-header.png"        src/themes/christmas/assets/header.webp     82
webp "$tmp/christmas-pattern.png"       src/themes/christmas/assets/pattern.webp    85
webp "$tmp/christmas-pattern-dark.png"  src/themes/christmas/assets/pattern-dark.webp 85
cp "$tmp/christmas-star.json"           src/themes/christmas/assets/star.json
ls -l src/themes/diwali/assets src/themes/christmas/assets
