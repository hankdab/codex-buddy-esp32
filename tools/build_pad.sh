#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
bundle=RoundPad.app
binary="$bundle/Contents/MacOS/RoundPad"
icon=output/codex/RoundPad.icns
if [ -f "$bundle/Contents/Resources/RoundPad.icns" ] && [ "$binary" -nt "$icon" ] && [ -x "$binary" ] && [ "$binary" -nt buddy/RoundPad.swift ] && [ "$binary" -nt buddy/RoundPad.plist ]; then
    exit 0
fi
mkdir -p .cache/swift-modules "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
cp "$icon" "$bundle/Contents/Resources/RoundPad.icns"
cp buddy/RoundPad.plist "$bundle/Contents/Info.plist"
if [ ! -x "$binary" ] || [ buddy/RoundPad.swift -nt "$binary" ]; then
    swiftc -module-cache-path .cache/swift-modules -O buddy/RoundPad.swift -o "$binary"
fi
codesign -s - --force --identifier local.roundos.RoundPad "$bundle"
codesign --verify --strict "$bundle"
