#!/usr/bin/env bash
# Generate a Kodi add-on repository (static site) for plugin.video.immich.
#
#   ./make_repo.sh <BASE_URL> [OUT_DIR]
#
# BASE_URL - where OUT_DIR will be served from, e.g. https://USER.github.io/immich-kodi/
# OUT_DIR  - output directory (default: ./dist/repo). Existing add-on zips in it are
#            kept, so older versions stay available for rollback in Kodi.
#
# Layout produced (what Kodi expects):
#   addons.xml, addons.xml.md5
#   <addon id>/<addon id>-<version>.zip  (+ icon/fanart for Kodi's add-on browser)
#   repository.immich-kodi-<version>.zip  (copy at the root, for "Install from zip")
#   index.html                            (links, so Kodi's file manager can browse it)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
BASE_URL="${1:?Usage: $0 <BASE_URL> [OUT_DIR]}"
[[ "$BASE_URL" == */ ]] || BASE_URL="$BASE_URL/"
OUT_DIR="$(mkdir -p "${2:-$REPO_DIR/dist/repo}" && cd "${2:-$REPO_DIR/dist/repo}" && pwd)"

PLUGIN_ID="plugin.video.immich"
REPO_ID="repository.immich-kodi"
REPO_VERSION="1.0.0"   # bump only when repository/addon.xml.in changes

addon_version() {
    python3 -I -c 'import sys, xml.etree.ElementTree as ET; print(ET.parse(sys.argv[1]).getroot().get("version"))' "$1"
}

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# --- plugin zip (tracked files from the working tree) ---
PLUGIN_VERSION="$(addon_version "$REPO_DIR/addon.xml")"
mkdir -p "$TMP/$PLUGIN_ID"
cd "$REPO_DIR"
git ls-files | grep -Ev '^(\.github/|\.gitignore$|build\.sh$|make_repo\.sh$|repository/)' | while read -r f; do
    [ -e "$f" ] && cp --parents "$f" "$TMP/$PLUGIN_ID/"
done
mkdir -p "$OUT_DIR/$PLUGIN_ID/resources"
rm -f "$OUT_DIR/$PLUGIN_ID/$PLUGIN_ID-$PLUGIN_VERSION.zip"
(cd "$TMP" && zip -qr "$OUT_DIR/$PLUGIN_ID/$PLUGIN_ID-$PLUGIN_VERSION.zip" "$PLUGIN_ID")
cp resources/icon.png resources/fanart.jpg "$OUT_DIR/$PLUGIN_ID/resources/"

# --- repository add-on zip ---
mkdir -p "$TMP/$REPO_ID"
sed -e "s|@BASE_URL@|$BASE_URL|g" -e "s|@REPO_VERSION@|$REPO_VERSION|g" \
    repository/addon.xml.in > "$TMP/$REPO_ID/addon.xml"
cp repository/icon.png "$TMP/$REPO_ID/"
mkdir -p "$OUT_DIR/$REPO_ID"
rm -f "$OUT_DIR/$REPO_ID/$REPO_ID-$REPO_VERSION.zip"
(cd "$TMP" && zip -qr "$OUT_DIR/$REPO_ID/$REPO_ID-$REPO_VERSION.zip" "$REPO_ID")
cp repository/icon.png "$OUT_DIR/$REPO_ID/"
cp "$OUT_DIR/$REPO_ID/$REPO_ID-$REPO_VERSION.zip" "$OUT_DIR/"

# --- addons.xml + md5 ---
python3 -I - "$OUT_DIR/addons.xml" "$TMP/$PLUGIN_ID/addon.xml" "$TMP/$REPO_ID/addon.xml" <<'EOF'
import sys
out, *sources = sys.argv[1:]
parts = []
for path in sources:
    text = open(path, encoding="utf-8").read()
    if text.lstrip().startswith("<?xml"):
        text = text.split("?>", 1)[1]
    parts.append(text.strip())
with open(out, "w", encoding="utf-8") as f:
    f.write('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n')
    f.write("\n\n".join(parts))
    f.write("\n</addons>\n")
EOF
(cd "$OUT_DIR" && md5sum addons.xml | cut -d' ' -f1 > addons.xml.md5)

# --- index.html (browsable from Kodi's file manager and a web browser) ---
cat > "$OUT_DIR/index.html" <<EOF
<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Immich Kodi Repository</title></head>
<body>
<h1>Immich Kodi Repository</h1>
<p>Kodi: Add-ons &rarr; Install from zip file &rarr; this source &rarr; $REPO_ID-$REPO_VERSION.zip</p>
<ul>
<li><a href="$REPO_ID-$REPO_VERSION.zip">$REPO_ID-$REPO_VERSION.zip</a></li>
</ul>
</body></html>
EOF
touch "$OUT_DIR/.nojekyll"

echo "Repository generated in $OUT_DIR"
echo "  $PLUGIN_ID $PLUGIN_VERSION"
echo "  $REPO_ID $REPO_VERSION (base URL: $BASE_URL)"
