#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/../.."
project="$PWD"
uv_path="$(command -v uv)"
"$uv_path" sync --locked --python 3.12

output="$project/artifacts/macos"
mkdir -p "$output"
staging="$(mktemp -d "$output/.build.XXXXXX")"
trap 'rm -rf "$staging"' EXIT
bundle="$staging/Studio.app"
mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
cp apps/macos/Studio.icns "$bundle/Contents/Resources/Studio.icns"
cp apps/macos/Info.plist "$bundle/Contents/Info.plist"
plutil -insert StudioProjectDirectory -string "$project" "$bundle/Contents/Info.plist"
plutil -insert StudioUVPath -string "$uv_path" "$bundle/Contents/Info.plist"
cp apps/web/public/baseline-sample.png "$bundle/Contents/Resources/"
xcrun --sdk macosx swiftc -swift-version 6 -O -module-cache-path "$staging/module-cache" \
    -target "$(uname -m)-apple-macos13.0" apps/macos/*.swift \
    -o "$bundle/Contents/MacOS/Studio"
codesign --force --sign - "$bundle"
mkdir -p "$output/Studio.app"
rsync -a --delete "$bundle/" "$output/Studio.app/"
printf 'Built %s\n' "$output/Studio.app"
