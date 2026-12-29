#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(python3 -c "import sys; sys.path.insert(0, '$APP_DIR'); from win_tm import __version__; print(__version__)")"
PKG_NAME="ktaskman"
STAGE="$APP_DIR/dist/${PKG_NAME}_${VERSION}_all"
OUT_DEB="$APP_DIR/dist/${PKG_NAME}_${VERSION}_all.deb"

rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN"
mkdir -p "$STAGE/usr/lib/ktaskman"
mkdir -p "$STAGE/usr/bin"
mkdir -p "$STAGE/usr/share/applications"
mkdir -p "$STAGE/usr/share/icons/hicolor/scalable/apps"

# Copy application sources (excluding pycache)
cp "$APP_DIR/run.py" "$STAGE/usr/lib/ktaskman/"
cp -r "$APP_DIR/win_tm" "$STAGE/usr/lib/ktaskman/"
cp -r "$APP_DIR/assets" "$STAGE/usr/lib/ktaskman/"
find "$STAGE/usr/lib/ktaskman" -type d -name "__pycache__" -exec rm -rf {} +

# Executable wrapper
cat > "$STAGE/usr/bin/ktaskman" <<'EOF'
#!/usr/bin/env bash
exec python3 /usr/lib/ktaskman/run.py "$@"
EOF
chmod 0755 "$STAGE/usr/bin/ktaskman"
chmod 0755 "$STAGE/usr/lib/ktaskman/run.py"

# Icon & Desktop entry
cp "$APP_DIR/assets/icon.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/ktaskman.svg"
sed \
  -e "s|@EXEC@|/usr/bin/ktaskman|g" \
  -e "s|@ICON@|ktaskman|g" \
  "$APP_DIR/ktaskman.desktop.in" > "$STAGE/usr/share/applications/ktaskman.desktop"

# Debian control metadata
cat > "$STAGE/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-pyqt6, python3-psutil
Recommends: lm-sensors, pciutils, policykit-1
Maintainer: KTaskMan Contributors
Description: Windows 11-style Task Manager for KDE Plasma & Linux
 KTaskMan is a lightweight, native PyQt6 system monitor inspired by Windows 11
 Task Manager. Features Processes, Performance (CPU/Memory/Disk/Network/GPU),
 App history, Startup apps, Users, Details, and systemd Services.
 Built with Gemini.
EOF

chmod 0755 "$STAGE/DEBIAN"
chmod 0644 "$STAGE/DEBIAN/control"
chmod 0644 "$STAGE/usr/share/applications/ktaskman.desktop" "$STAGE/usr/share/icons/hicolor/scalable/apps/ktaskman.svg"
find "$STAGE/usr/lib/ktaskman" -type d -exec chmod 0755 {} +
find "$STAGE/usr/lib/ktaskman" -type f -exec chmod 0644 {} +
chmod 0755 "$STAGE/usr/lib/ktaskman/run.py"

dpkg-deb --build --root-owner-group "$STAGE" "$OUT_DEB"
echo "Built package: $OUT_DEB"
