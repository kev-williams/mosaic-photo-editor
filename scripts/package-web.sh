#!/bin/sh
# Pack the built interface (web/out) for the installer:
#   scripts/package-web.sh <git tree hash of web/> <folder>
# makes <folder>/web-<hash>.tar.gz and its SHA-256 file. Used by CI and release.sh.
set -eu
REPO="$(cd "$(dirname "$0")/.." && pwd)"
NAME="web-$1.tar.gz"
[ -f "$REPO/web/out/mosaic-build.json" ] || { echo "Build web/ first: npm run build"; exit 1; }
mkdir -p "$2"
# COPYFILE_DISABLE: no macOS "._" files in the archive
COPYFILE_DISABLE=1 tar -czf "$2/$NAME" -C "$REPO/web/out" .
cd "$2"
if command -v sha256sum >/dev/null 2>&1; then sha256sum "$NAME"; else shasum -a 256 "$NAME"; fi > "$NAME.sha256"
echo "Packed $2/$NAME"
