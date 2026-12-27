#!/bin/sh
# Export only pinned dependencies, never the upstream working tree or tools.
set -eu
src=$(git -C "${1:?pass the path to an EPD-nRF5 git checkout}" rev-parse --show-toplevel)
cd "$(dirname "$0")"
rev=06e5711cab290df9d880582433e6cd35b6e5f48f
if [ -e vendor ]; then
  echo "vendor already exists; move it aside before preparing again" >&2
  exit 1
fi
tmp=$(mktemp -d ./deps.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
git -C "$src" archive --format=tar -o "$PWD/$tmp/deps.tar" "$rev" \
  'GUI/*.h' SDK/17.1.0_ddde560/ ':!SDK/17.1.0_ddde560/dfu' ':!*.hex'
mkdir "$tmp/vendor"
tar -xf "$tmp/deps.tar" -C "$tmp/vendor"
mv "$tmp/vendor" vendor
