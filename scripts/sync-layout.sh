#!/usr/bin/env bash
# Copies the display layout, the standby and logo drawing, the font and the emoji pictures from the main repo, so the
# dashboard card breaks text exactly like the pager. Run after layout changes in circlecast.
#   scripts/sync-layout.sh [path to the circlecast repo, default ../circlecast]
set -euo pipefail
main="${1:-../circlecast}"
dest="$(cd "$(dirname "$0")/.." && pwd)/custom_components/circlecast/frontend"
web="$main/backend/src/web"
test -f "$web/shared/circle-layout.js" || { echo "No circlecast repo at $main" >&2; exit 1; }

cp "$web/shared/circle-layout.js" "$web/shared/pager-display.js" "$web/shared/JetBrainsMono-SemiBold.woff2" "$dest/"
cp "$main/firmware/fonts/OFL.txt" "$dest/JetBrainsMono-OFL.txt"
mkdir -p "$dest/emoji"
cp "$web"/emoji/emoji-*.svg "$dest/emoji/"
cp "$main/brand/emoji/twemoji/LICENSE-GRAPHICS" "$dest/emoji/"
echo "Synced from $(git -C "$main" describe --tags --always 2>/dev/null || echo "$main")"
