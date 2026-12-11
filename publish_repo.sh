#!/usr/bin/env bash
# Regenerate the Kodi repository and publish it to the gh-pages branch of `origin`.
# GitHub Pages serves it at https://<owner>.github.io/<repo>/
#
#   ./publish_repo.sh            # build + commit + push gh-pages
#   ./publish_repo.sh --no-push  # build + commit locally only
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$REPO_DIR"

PUSH=1
[ "${1:-}" = "--no-push" ] && PUSH=0

ORIGIN_URL="$(git remote get-url origin)"
if [[ "$ORIGIN_URL" =~ github\.com[:/]([^/]+)/([^/.]+)(\.git)?$ ]]; then
    OWNER="${BASH_REMATCH[1]}"
    NAME="${BASH_REMATCH[2]}"
else
    echo "origin is not a GitHub repository: $ORIGIN_URL" >&2
    exit 1
fi
BASE_URL="https://${OWNER,,}.github.io/$NAME/"

WORKTREE="$(mktemp -d)"
cleanup() { git worktree remove --force "$WORKTREE" 2>/dev/null || rm -rf "$WORKTREE"; }
trap cleanup EXIT

git fetch -q origin gh-pages 2>/dev/null || true
if git rev-parse -q --verify origin/gh-pages >/dev/null; then
    git worktree add -q -B gh-pages "$WORKTREE" origin/gh-pages
else
    git worktree add -q --detach "$WORKTREE"
    (cd "$WORKTREE" && git checkout -q --orphan gh-pages && git rm -rqf .)
fi

"$REPO_DIR/make_repo.sh" "$BASE_URL" "$WORKTREE"

VERSION="$(python3 -I -c 'import sys, xml.etree.ElementTree as ET; print(ET.parse(sys.argv[1]).getroot().get("version"))' addon.xml)"
cd "$WORKTREE"
git add -A
if git diff --cached --quiet; then
    echo "Nothing changed in the repository site."
else
    git commit -q -m "Publish plugin.video.immich $VERSION"
    echo "Committed gh-pages: plugin.video.immich $VERSION"
fi
if [ "$PUSH" = 1 ]; then
    git push -q origin gh-pages
    echo "Pushed. Kodi repository URL: $BASE_URL"
fi
