#!/usr/bin/env bash
# Build an installable Kodi zip: ../plugin.video.immich-<version>-<YYYYMMDD-HHMM>.zip
# Uses the current working tree (including uncommitted changes) of tracked files.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
OUT_DIR="${1:-$(dirname "$REPO_DIR")}"
ADDON_ID="plugin.video.immich"

VERSION="$(sed -n 's/.*<addon[^>]*version="\([^"]*\)".*/\1/p; /<addon/,/>/s/^[[:space:]]*version="\([^"]*\)".*/\1/p' "$REPO_DIR/addon.xml" | head -n1)"
[ -n "$VERSION" ] || { echo "Cannot read version from addon.xml" >&2; exit 1; }
STAMP="$(date +%Y%m%d-%H%M)"
ZIP="$OUT_DIR/$ADDON_ID-$VERSION-$STAMP.zip"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/$ADDON_ID"

cd "$REPO_DIR"
git ls-files | grep -Ev '^(\.github/|\.gitignore$|build\.sh$|make_repo\.sh$|repository/)' | while read -r f; do
    [ -e "$f" ] && cp --parents "$f" "$TMP/$ADDON_ID/"
done

(cd "$TMP" && zip -qr "$ZIP" "$ADDON_ID")
echo "$ZIP"
