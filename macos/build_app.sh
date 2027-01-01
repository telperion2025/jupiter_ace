#!/bin/sh
# Copyright (c) 2026 Andrew Christison. MIT licence, see LICENSE.
# Build JupiterAce.app with PyInstaller (run on a Mac; CI does this in
# .github/workflows/macos-app.yml).  Output: dist/JupiterAce.app and
# dist/JupiterAce-macOS-<arch>.zip (the app, the tapes and READ ME).
#
#   python3 -m pip install -r macos/requirements.txt
#   sh macos/build_app.sh
set -eu
cd "$(dirname "$0")/.."

ARCH="$(uname -m)"
rm -rf build/pyinstaller dist

# The bundled resources: SYNTON (8 KB and 16 KB) and the in-house tapes.
# Period material in resources/ stays out of the app.
"${PYTHON:-python3}" -m PyInstaller --noconfirm --clean --windowed \
    --name JupiterAce \
    --osx-bundle-identifier uk.jupiter-ace.emulator \
    --icon "$PWD/macos/icon.png" \
    --workpath build/pyinstaller --specpath build/pyinstaller \
    --paths "$PWD" \
    --collect-submodules ace --collect-submodules z80 \
    --paths "$PWD/macos" --hidden-import gui_check \
    --hidden-import pygame \
    --add-data "$PWD/build/synthetic.rom:build" \
    --add-data "$PWD/build/synthetic-16k.rom:build" \
    --add-data "$PWD/build/rogace.tap:build" \
    --add-data "$PWD/build/diagnostics.tap:build" \
    --add-data "$PWD/build/farhaul.tap:build" \
    --add-data "$PWD/build/fhspike.tap:build" \
    --add-data "$PWD/build/demos/demos.tap:build/demos" \
    --add-data "$PWD/build/games/*.tap:build/games" \
    macos/jupiter_ace_app.py

APP=dist/JupiterAce.app
if [ -d "$APP" ]; then
    # Keep macOS from napping the emulator thread when the window is in
    # the background, then re-sign (ad hoc) after editing the plist.
    plutil -replace NSAppSleepDisabled -bool YES "$APP/Contents/Info.plist"
    plutil -replace NSHumanReadableCopyright -string \
        "Jupiter Ace emulator and SYNTON ROM, MIT licence" \
        "$APP/Contents/Info.plist"
    codesign --force --deep --sign - "$APP"
fi
BIN="$APP/Contents/MacOS/JupiterAce"
if [ ! -x "$BIN" ]; then        # non-Mac hosts build a plain folder
    BIN=dist/JupiterAce/JupiterAce
fi
"$BIN" --boot-check
# The real window, driven through its menus and key bindings (needs a
# display; set NO_GUI_CHECK=1 to skip on a headless machine).
if [ -z "${NO_GUI_CHECK:-}" ]; then
    "$BIN" --gui-check
fi

if [ -d "$APP" ]; then
    STAGE="dist/Jupiter Ace"
    mkdir -p "$STAGE/Tapes/games" "$STAGE/ROMs"
    cp build/synthetic.rom build/synthetic-16k.rom "$STAGE/ROMs/"
    cp -R "$APP" "$STAGE/"
    cp build/rogace.tap build/diagnostics.tap build/farhaul.tap \
       build/fhspike.tap build/demos/demos.tap "$STAGE/Tapes/"
    cp build/games/*.tap "$STAGE/Tapes/games/"
    cp macos/README-mac.txt "$STAGE/READ ME.txt"
    ditto -c -k --sequesterRsrc --keepParent "$STAGE" \
        "dist/JupiterAce-macOS-$ARCH.zip"
    echo "built dist/JupiterAce-macOS-$ARCH.zip"
fi
