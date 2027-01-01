#!/bin/zsh
# Put the interface that belongs to this copy of the code in the app's data folder. Called by install.sh.
#
#   scripts/get-web.sh           download the build CI made for exactly this version of web/
#   scripts/get-web.sh --build   build it here instead (needs Node 22.12 or later)
#
# It is also built here when web/ has local changes or there is no download for it.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
TARGET="${MOSAIC_STATE_DIR:-$HOME/Library/Application Support/Mosaic Photo-Editor}/web"
RELEASES="${MOSAIC_WEB_RELEASES:-https://github.com/kev-williams/mosaic-photo-editor/releases/download}"
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/mosaic/__init__.py")
MODE="${1:-}"
say() { print -P "%F{red}==>%f %B$1%b"; }

TREE=""
if git -C "$REPO" rev-parse -q --verify HEAD:web >/dev/null 2>&1; then
  TREE=$(git -C "$REPO" rev-parse HEAD:web)
  # local changes: the published build is not this code
  [[ -n "$(git -C "$REPO" status --porcelain -- web)" ]] && MODE="--build"
elif [[ -e "$REPO/.git" ]]; then
  MODE="--build"                                  # web/ is not committed yet
fi

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

place() {               # $1 = folder with a complete build; swapped in, so there is never half a copy
  [[ -f "$1/index.html" && -f "$1/mosaic-build.json" ]] || { echo "The interface is incomplete."; return 1; }
  mkdir -p "${TARGET:h}"
  rm -rf "$TARGET.new" "$TARGET.old"
  cp -R "$1" "$TARGET.new"
  echo "$2" > "$TARGET.new/.tree"
  touch "$TARGET.new/mosaic-build.json"           # the app uses the newest copy
  [[ -d "$TARGET" ]] && mv "$TARGET" "$TARGET.old"
  mv "$TARGET.new" "$TARGET"
  rm -rf "$TARGET.old"
}

fetch() {               # $1 = address of the archive, $2 = its name
  curl -fsSL --retry 2 --connect-timeout 15 -o "$WORK/$2" "$1/$2" 2>/dev/null || return 1
  curl -fsSL --retry 2 --connect-timeout 15 -o "$WORK/$2.sha256" "$1/$2.sha256" 2>/dev/null || return 1
  (cd "$WORK" && shasum -a 256 -c "$2.sha256" >/dev/null 2>&1) || { echo "The download is damaged."; return 1; }
  mkdir "$WORK/out"
  tar -xzf "$WORK/$2" -C "$WORK/out"
}

node_ok() { command -v npm >/dev/null 2>&1 && node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>22||(a===22&&b>=12)?0:1)' 2>/dev/null; }

if [[ "$MODE" != "--build" ]]; then
  if [[ -n "$TREE" && "$(cat "$TARGET/.tree" 2>/dev/null)" == "$TREE" && -f "$TARGET/index.html" ]]; then
    exit 0                                        # unchanged
  fi
  say "Downloading the interface"
  if [[ -n "$TREE" ]]; then
    if fetch "$RELEASES/web-builds" "web-$TREE.tar.gz" || fetch "$RELEASES/v$VERSION" "web-$TREE.tar.gz"; then
      place "$WORK/out" "$TREE"; exit 0
    fi
  elif fetch "$RELEASES/v$VERSION" "web-$VERSION.tar.gz"; then       # source ZIP, without git
    place "$WORK/out" "v$VERSION"; exit 0
  fi
  echo "There is no ready-made interface for this version of the code (or no internet connection)."
fi

if node_ok; then
  say "Building the interface (about a minute)"
  (cd "$REPO/web" && npm ci --ignore-scripts --silent --no-fund --no-audit && NEXT_TELEMETRY_DISABLED=1 npm run -s build >/dev/null)
  place "$REPO/web/out" "local"
elif [[ -f "$TARGET/index.html" || -f "$REPO/web/out/index.html" ]]; then
  echo "Keeping the interface that is already installed. If the app says it belongs to another version, try again"
  echo "in a few minutes, or install Node 22.12 or later (brew install node) and run this again."
else
  echo "The interface can't be installed. Check your internet connection and run this again in a few minutes,"
  echo "or install Node 22.12 or later (brew install node) and run this again."
  exit 1
fi
