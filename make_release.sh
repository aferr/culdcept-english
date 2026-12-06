#!/bin/sh
# Source tarball of the committed tree: make_release.sh [version]
set -e
cd "$(dirname "$0")"
v=${1:-$(git describe --tags --always)}
[ -z "$(git status --porcelain)" ] || { echo "uncommitted changes" >&2; exit 1; }
mkdir -p dist
git archive --format=tar.gz --prefix="culdcept-english-$v/" -o "dist/culdcept-english-$v.tar.gz" HEAD
echo "dist/culdcept-english-$v.tar.gz"
