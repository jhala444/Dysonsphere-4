#!/usr/bin/env bash
# Runner preparation: shared libraries Blender links against, then Blender itself.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NEED="libx11-6 libxrender1 libxfixes3 libxi6 libxkbcommon0 libsm6 libice6 libxext6 libgl1 libegl1 libegl-mesa0 libgl1-mesa-dri"
if ! dpkg -s $NEED >/dev/null 2>&1; then
  sudo apt-get update -qq && sudo apt-get install -y -qq --no-install-recommends $NEED
fi
BIN=$(bash "$ROOT/scripts/fetch_blender.sh" "$ROOT/.cache")
echo "BLENDER=$BIN" >> "$GITHUB_ENV"
"$BIN" --version | head -1
