#!/bin/sh
# Fills in the About-box / Finder metadata in a built Playvior.app:
# display name, version, copyright and category. PyInstaller's command line
# only sets the bundle identifier, so the rest is written into Info.plist here.
#
#   sh packaging/macos/set_metadata.sh dist/Playvior.app <version>
#
# Editing Info.plist invalidates the ad-hoc signature PyInstaller applied
# (Apple Silicon refuses to launch a modified, unsigned-looking bundle), so
# the app is signed again at the end.

set -e

APP="$1"
VERSION="$2"
if [ -z "$APP" ] || [ -z "$VERSION" ]; then
    echo "usage: $0 <path-to-Playvior.app> <version>" >&2
    exit 1
fi

PLIST="$APP/Contents/Info.plist"

# set_key <key> <string value>: update the key, or add it if it is missing.
set_key() {
    /usr/libexec/PlistBuddy -c "Set :$1 $2" "$PLIST" 2>/dev/null \
        || /usr/libexec/PlistBuddy -c "Add :$1 string $2" "$PLIST"
}

set_key CFBundleName "Playvior"
set_key CFBundleDisplayName "Playvior"
set_key CFBundleShortVersionString "$VERSION"
set_key CFBundleVersion "$VERSION"
set_key NSHumanReadableCopyright "'Copyright (C) 2026 Scott Atkins'"
set_key LSApplicationCategoryType "public.app-category.utilities"

plutil -lint "$PLIST"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"
echo "Updated $PLIST"
