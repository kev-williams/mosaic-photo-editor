#!/bin/zsh
# Install Mosaic Photo-Editor from the latest GitHub release. The app then offers new versions itself.
# Run this in Terminal:
#
#   /bin/zsh -c "$(curl -fsSL https://github.com/kev-williams/mosaic-photo-editor/releases/latest/download/install-mosaic.sh)"
#
# Options, after a last word such as "install":  --no-ai  leaves out the AI features,  --yes  doesn't ask.
# It downloads the app into ~/Library/Application Support/Mosaic Photo-Editor/app and runs its installer.
# Running it again repairs or updates the app. Photos, settings and history are not touched.
set -euo pipefail
APP_NAME="Mosaic Photo-Editor"
SUPPORT="$HOME/Library/Application Support/$APP_NAME"
RELEASES="${MOSAIC_RELEASES:-https://github.com/kev-williams/mosaic-photo-editor/releases}"
APP="$SUPPORT/app"

fail() { echo "$1" >&2; exit 1; }
[[ "$(uname)" == "Darwin" ]] || fail "This installer is for macOS."
if pgrep -f "$HOME/.*$APP_NAME.*/launcher.py" >/dev/null; then
  fail "Mosaic Photo-Editor is open. Quit it first (Cmd+Q), then run this again."
fi

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
echo "Downloading $APP_NAME"
curl -fsSL --retry 2 -o "$WORK/update.json" "$RELEASES/latest/download/update.json" ||
  fail "The download can't be reached. Check your internet connection and try again."
VERSION=$(plutil -extract version raw -o - "$WORK/update.json")
SUM=$(plutil -extract sha256 raw -o - "$WORK/update.json")
[[ "$VERSION" =~ '^[0-9]+\.[0-9]+\.[0-9]+$' ]] || fail "The download information can't be read."
curl -fL --progress-bar --retry 2 -o "$WORK/app.tar.gz" "$RELEASES/download/v$VERSION/mosaic-$VERSION.tar.gz"
[[ "$(shasum -a 256 "$WORK/app.tar.gz" | cut -d' ' -f1)" == "$SUM" ]] || fail "The download is damaged. Try again."

mkdir -p "$SUPPORT"
rm -rf "$SUPPORT/app.new"
mkdir "$SUPPORT/app.new"
tar -xzf "$WORK/app.tar.gz" -C "$SUPPORT/app.new"
[[ "$(cat "$SUPPORT/app.new/RELEASE")" == "$VERSION" ]] || fail "The download is incomplete. Try again."
rm -rf "$APP" "$SUPPORT/update"                # only code and unfinished updates; data is kept next to them
mv "$SUPPORT/app.new" "$APP"
"$APP/scripts/install.sh" "$@"
