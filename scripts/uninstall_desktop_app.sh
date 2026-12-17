#!/usr/bin/env bash
set -euo pipefail

APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"

rm -f "${APPS_DIR}/pantallazo.desktop"
rm -f "${ICON_DIR}/pantallazo.svg"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APPS_DIR}" >/dev/null 2>&1 || true
fi

if command -v gtk-update-icon-cache >/dev/null 2>&1 && [[ -f "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/index.theme" ]]; then
    gtk-update-icon-cache -f -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" >/dev/null 2>&1 || true
fi

echo "Acceso directo e icono de Pantallazo eliminados del menú de aplicaciones."
