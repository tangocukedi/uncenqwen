#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")/../.."
project="$PWD"
uv_path="$(command -v uv)"
if command -v pnpm >/dev/null; then
    pnpm_command=(pnpm)
else
    pnpm_command=(npm exec --yes --package=pnpm@10.34.9 -- pnpm)
fi

"$uv_path" sync --locked --python 3.12
(
    cd apps/web
    "${pnpm_command[@]}" install --frozen-lockfile
    "${pnpm_command[@]}" build
)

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
ditto apps/web/dist "$bundle/Contents/Resources/Web"
xcrun --sdk macosx swiftc -swift-version 6 -O -module-cache-path "$staging/module-cache" \
    -target "$(uname -m)-apple-macos13.0" apps/macos/Studio.swift \
    -o "$bundle/Contents/MacOS/Studio"
codesign --force --sign - "$bundle"
mkdir -p "$output/Studio.app"
rsync -a --delete "$bundle/" "$output/Studio.app/"
printf 'Built %s\n' "$output/Studio.app"
