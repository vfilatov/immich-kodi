#!/usr/bin/env bash
# Publish the current plugin version to the Kodi repository
# https://github.com/vfilatov/kodi (served at https://vfilatov.github.io/kodi/).
#
#   ./publish_repo.sh            # build zip, update index, commit and push
#   ./publish_repo.sh --no-push  # same, but only commit locally
#
# KODI_REPO_DIR - local clone of the repository (default: ../kodi, cloned if missing)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
KODI_REPO_DIR="${KODI_REPO_DIR:-$(dirname "$REPO_DIR")/kodi}"
KODI_REPO_URL="https://github.com/vfilatov/kodi.git"
ADDON_ID="plugin.video.immich"

PUSH=1
[ "${1:-}" = "--no-push" ] && PUSH=0

if [ ! -d "$KODI_REPO_DIR/.git" ]; then
    git clone -q "$KODI_REPO_URL" "$KODI_REPO_DIR"
fi
git -C "$KODI_REPO_DIR" pull -q --ff-only

VERSION="$(python3 -I -c 'import sys, xml.etree.ElementTree as ET; print(ET.parse(sys.argv[1]).getroot().get("version"))' "$REPO_DIR/addon.xml")"
DEST="$KODI_REPO_DIR/$ADDON_ID"
ZIP="$DEST/$ADDON_ID-$VERSION.zip"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/$ADDON_ID" "$DEST/resources"
cd "$REPO_DIR"
git ls-files | grep -Ev '^(\.github/|\.gitignore$|[^/]*\.sh$)' | while read -r f; do
    [ -e "$f" ] && cp --parents "$f" "$TMP/$ADDON_ID/"
done
rm -f "$ZIP"
(cd "$TMP" && zip -qr "$ZIP" "$ADDON_ID")
cp resources/icon.png resources/fanart.jpg "$DEST/resources/"

cd "$KODI_REPO_DIR"
python3 -I tools/update_index.py
git add -A
if git diff --cached --quiet; then
    echo "Nothing changed in the Kodi repository."
else
    git commit -q -m "Publish $ADDON_ID $VERSION"
    echo "Committed: $ADDON_ID $VERSION"
fi
if [ "$PUSH" = 1 ]; then
    git push -q origin HEAD
    echo "Pushed: https://vfilatov.github.io/kodi/"
fi
