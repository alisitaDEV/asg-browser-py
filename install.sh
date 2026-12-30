#!/usr/bin/env bash
# Installer ASG Browser. Jalankan sebagai user biasa: bash install.sh
set -euo pipefail

if [ "$(id -u)" -eq 0 ]; then
    echo "Jangan pakai sudo. Jalankan: bash install.sh" >&2
    exit 1
fi

SRC="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
APP_DIR="$HOME/Apps/asg-browser"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
DESKTOP_FILE="$DESKTOP_DIR/asg-browser.desktop"

# Cek file sebelum memasang apa pun
PY_FILE="$SRC/assets/asg-browser.py"
ICON_FILE="$SRC/assets/asg-browser.png"
[ -f "$ICON_FILE" ] || ICON_FILE="$SRC/asg-browser.png"
for file in "$PY_FILE" "$ICON_FILE"; do
    if [ ! -f "$file" ]; then
        echo "File tidak ditemukan: $file" >&2
        exit 1
    fi
done

echo "==> Memasang kebutuhan (perlu password sudo)"
if command -v apt-get >/dev/null; then
    sudo apt-get update || echo "Peringatan: apt update gagal sebagian, lanjut."
    sudo apt-get install -y python3 python3-pyqt6 python3-pyqt6.qtwebengine libxcb-cursor0
elif command -v dnf >/dev/null; then
    sudo dnf install -y python3 python3-pyqt6 python3-pyqt6-webengine xcb-util-cursor
elif command -v pacman >/dev/null; then
    sudo pacman -S --needed --noconfirm python python-pyqt6 python-pyqt6-webengine xcb-util-cursor
else
    echo "Distro belum didukung. Pasang PyQt6 dan PyQt6 WebEngine secara manual." >&2
    exit 1
fi

/usr/bin/python3 -c "from PyQt6.QtWebEngineWidgets import QWebEngineView" \
    || { echo "PyQt6 WebEngine gagal dimuat." >&2; exit 1; }

echo "==> Menyalin aplikasi ke $APP_DIR"
mkdir -p "$APP_DIR" "$DESKTOP_DIR"
# Disalin (bukan dipindah) agar folder installer bisa dipakai lagi
install -m 755 "$PY_FILE" "$APP_DIR/asg-browser.py"
install -m 644 "$ICON_FILE" "$APP_DIR/asg-browser.png"

echo "==> Membuat menu aplikasi"
cat > "$DESKTOP_FILE" <<DESKTOP
[Desktop Entry]
Type=Application
Name=ASG Browser
Comment=Browser sederhana dengan privasi tinggi
Exec=/usr/bin/python3 "$APP_DIR/asg-browser.py"
Icon=$APP_DIR/asg-browser.png
Terminal=false
Categories=Network;WebBrowser;
StartupWMClass=asg-browser
DESKTOP
chmod 644 "$DESKTOP_FILE"
command -v update-desktop-database >/dev/null && update-desktop-database "$DESKTOP_DIR" || true

echo "Selesai. Cari \"ASG Browser\" di menu aplikasi."
