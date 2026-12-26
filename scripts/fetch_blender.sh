#!/usr/bin/env bash
# Put the exact Blender build from config/assets.json in $1 and print the binary path.
# download.blender.org sometimes answers 403 to hosted CI runners, so official
# mirrors are tried too; the pinned SHA-256 decides what is accepted.
# BLENDER_URL (optional) is tried first, e.g. a release asset in your own repo.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="${1:-$ROOT/.cache}"
mkdir -p "$DEST"
read -r SHA NAME < <(python3 -c "import json;b=json.load(open('$ROOT/config/assets.json'))['blender'];print(b['sha256'],b['archive'])")
ARCHIVE="$DEST/$NAME"
ok() { [ -f "$ARCHIVE" ] && echo "$SHA  $ARCHIVE" | sha256sum -c --status; }
if ! ok; then
  URLS=$(python3 -c "import json;print('\n'.join(json.load(open('$ROOT/config/assets.json'))['blender']['urls']))")
  for url in ${BLENDER_URL:-} $URLS; do
    echo "[fetch] $url" >&2
    if curl -fL --proto '=https' --retry 3 --retry-all-errors --connect-timeout 20 -o "$ARCHIVE" "$url" && ok; then break; fi
    rm -f "$ARCHIVE"
  done
fi
ok || { echo "::error::could not obtain $NAME with the pinned checksum from any source" >&2; exit 1; }
BIN="$DEST/${NAME%.tar.xz}/blender"
[ -x "$BIN" ] || tar -xf "$ARCHIVE" -C "$DEST"
echo "$BIN"
