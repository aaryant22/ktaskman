#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$TARGET_DIR"

sed \
  -e "s|@EXEC@|python3 $APP_DIR/run.py|g" \
  -e "s|@ICON@|$APP_DIR/assets/icon.svg|g" \
  "$APP_DIR/ktaskman.desktop.in" > "$TARGET_DIR/ktaskman.desktop"

chmod +x "$APP_DIR/run.py"
echo "Installed launcher to $TARGET_DIR/ktaskman.desktop"
echo "You can now open 'KTaskMan' from your Application Menu."
