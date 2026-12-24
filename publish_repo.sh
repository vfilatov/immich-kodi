#!/usr/bin/env bash
# Publish the plugin to the Kodi repository https://github.com/vfilatov/kodi
# (served at https://vfilatov.github.io/kodi/). Installed copies in Kodi update
# themselves only when the version in addon.xml grows, so every release needs a bump.
#
#   ./publish_repo.sh --bump     # bump patch version (1.0.1 -> 1.0.2), commit, publish
#   ./publish_repo.sh            # publish the version already in addon.xml
#   ./publish_repo.sh --auto     # bump only if the code differs from the published version
#   ./publish_repo.sh --no-push  # build and commit locally, push nothing
#
# The zip is built from the committed HEAD, never from uncommitted files.
# KODI_REPO_DIR - local clone of the repository (default: ../kodi, cloned if missing)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
KODI_REPO_DIR="${KODI_REPO_DIR:-$(dirname "$REPO_DIR")/kodi}"
KODI_REPO_URL="https://github.com/vfilatov/kodi.git"
ADDON_ID="plugin.video.immich"

PUSH=1 BUMP=0 AUTO=0
for arg in "$@"; do
    case "$arg" in
        --no-push) PUSH=0 ;;
        --bump) BUMP=1 ;;
        --auto) AUTO=1 ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

cd "$REPO_DIR"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "Uncommitted changes in $REPO_DIR: commit them first." >&2
    exit 1
fi

read_version() {
    python3 -I -c 'import sys, xml.etree.ElementTree as ET; print(ET.parse(sys.argv[1]).getroot().get("version"))' addon.xml
}
VERSION="$(read_version)"

bump() {
    NEW="$(python3 -I -c 'import sys; p = sys.argv[1].split("."); p[-1] = str(int(p[-1]) + 1); print(".".join(p))' "$VERSION")"
    # replace only the version attribute of the <addon> element
    python3 -I - "$VERSION" "$NEW" <<'EOF'
import re, sys
old, new = sys.argv[1], sys.argv[2]
text = open("addon.xml", encoding="utf-8").read()
text, n = re.subn(r'(<addon\b[^>]*?\bversion=")' + re.escape(old) + '"', r"\g<1>" + new + '"', text, count=1)
if n != 1:
    sys.exit("Cannot find the version attribute in addon.xml")
open("addon.xml", "w", encoding="utf-8").write(text)
EOF
    git commit -q -m "Release $NEW" addon.xml
    VERSION="$NEW"
    echo "Bumped version to $VERSION"
}
if [ "$BUMP" = 1 ]; then bump; fi

if [ ! -d "$KODI_REPO_DIR/.git" ]; then
    git clone -q "$KODI_REPO_URL" "$KODI_REPO_DIR"
fi
git -C "$KODI_REPO_DIR" pull -q --ff-only

DEST="$KODI_REPO_DIR/$ADDON_ID"
ZIP="$DEST/$ADDON_ID-$VERSION.zip"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$DEST/resources"
export_head() {
    rm -rf "$TMP/new" && mkdir "$TMP/new"
    git archive --format=tar --prefix="$ADDON_ID/" HEAD | tar -x -C "$TMP/new"
    rm -rf "$TMP/new/$ADDON_ID/.github" "$TMP/new/$ADDON_ID/.gitignore" "$TMP/new/$ADDON_ID"/*.sh
}
export_head

if [ -e "$ZIP" ]; then
    mkdir "$TMP/old"
    unzip -q "$ZIP" -d "$TMP/old"
    if diff -rq "$TMP/old" "$TMP/new" >/dev/null; then
        echo "$ADDON_ID $VERSION is already published with the same content."
    elif [ "$AUTO" = 1 ]; then
        bump
        ZIP="$DEST/$ADDON_ID-$VERSION.zip"
        export_head
        (cd "$TMP/new" && zip -qr "$ZIP" "$ADDON_ID")
        echo "Built $ZIP"
    else
        echo "$ADDON_ID $VERSION is already published with different content." >&2
        echo "Kodi will not pick up the change: run ./publish_repo.sh --bump" >&2
        exit 1
    fi
else
    (cd "$TMP/new" && zip -qr "$ZIP" "$ADDON_ID")
    echo "Built $ZIP"
fi
cp resources/icon.png resources/fanart.jpg "$DEST/resources/"

if [ "$PUSH" = 1 ]; then
    git push -q origin HEAD
    git tag -f "v$VERSION" >/dev/null
    git push -q -f origin "v$VERSION"
fi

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
    echo "Pushed: https://vfilatov.github.io/kodi/ (Kodi picks it up within a day, or at once via Add-ons > Check for updates)"
fi
