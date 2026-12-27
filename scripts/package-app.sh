#!/bin/sh
# Pack a release for the updater and scripts/get-app.sh:
#   scripts/package-app.sh <git tree> <folder>
# makes <folder>/mosaic-<version>.tar.gz (that code with the built interface), update.json and
# install-mosaic.sh. Build web/ first. Used by release.sh.
set -eu
REPO="$(cd "$(dirname "$0")/.." && pwd)"
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/mosaic/__init__.py")
NAME="mosaic-$VERSION.tar.gz"
[ -f "$REPO/web/out/mosaic-build.json" ] || { echo "Build web/ first: npm run build"; exit 1; }
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$2" "$WORK/app/web"
git -C "$REPO" archive -o "$WORK/code.tar" "$1"
tar -xf "$WORK/code.tar" -C "$WORK/app"
rm -rf "$WORK/app/web" "$WORK/app/tests" "$WORK/app/docker" "$WORK/app/.github" "$WORK/app/.githooks"
mkdir "$WORK/app/web"
cp -R "$REPO/web/out" "$WORK/app/web/out"
echo "$VERSION" > "$WORK/app/RELEASE"
COPYFILE_DISABLE=1 tar -czf "$2/$NAME" -C "$WORK/app" .
cp "$REPO/scripts/get-app.sh" "$2/install-mosaic.sh"
python3 - "$VERSION" "$2/$NAME" "$REPO/CHANGELOG.md" "$2/update.json" <<'PY'
import hashlib, json, re, sys
version, archive, changelog, out = sys.argv[1:]
data = open(archive, "rb").read()
text = open(changelog, encoding="utf-8").read().split(f"## [{version}]", 1)[1]
text = re.split(r"\n## \[", text)[0].partition("\n")[2]
notes = []
for line in re.sub(r"\n +(?![ -])", " ", text).splitlines():      # join wrapped lines
    line = re.sub(r"[*`]{1,2}", "", line)
    if line.startswith("### "):
        notes.append({"title": line[4:].strip(), "items": []})
    elif re.match(r" *- ", line) and notes:
        notes[-1]["items"].append(re.sub(r"^ *- ", "", line).strip())
json.dump({"version": version, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
           "notes": [n for n in notes if n["items"]]}, open(out, "w"), indent=1)
PY
echo "Packed $2/$NAME"
