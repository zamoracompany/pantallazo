#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"

APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
DESKTOP_FILE="${APPS_DIR}/pantallazo.desktop"
ICON_SRC="${PROJECT_DIR}/assets/pantallazo.svg"
ICON_DEST="${ICON_DIR}/pantallazo.svg"
LAUNCH_SH="${PROJECT_DIR}/scripts/launch.sh"
VENV_PY="${PROJECT_DIR}/.venv/bin/python"

if [[ ! -f "${ICON_SRC}" ]]; then
    echo "Error: no se encontró el icono en ${ICON_SRC}" >&2
    exit 1
fi

mkdir -p "${APPS_DIR}" "${ICON_DIR}"
cp "${ICON_SRC}" "${ICON_DEST}"

cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=Pantallazo
GenericName=Captura de pantalla y anotación
Comment=Captura la pantalla y añade flechas, recuadros, texto y desenfoque al instante
Exec=${LAUNCH_SH} --delay 350
Icon=${ICON_DEST}
Terminal=false
Categories=Graphics;2DGraphics;
Keywords=screenshot;captura;pantallazo;flameshot;anotacion;
StartupNotify=false
Actions=Fullscreen;Tray;Demo;

[Desktop Action Fullscreen]
Name=Capturar pantalla completa
Exec=${LAUNCH_SH} --mode fullscreen --delay 350

[Desktop Action Tray]
Name=Iniciar en bandeja del sistema
Exec=${VENV_PY} -m pantallazo tray

[Desktop Action Demo]
Name=Abrir modo demostración
Exec=${LAUNCH_SH} --demo
EOF

chmod 644 "${DESKTOP_FILE}"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APPS_DIR}" >/dev/null 2>&1 || true
fi

if command -v gtk-update-icon-cache >/dev/null 2>&1 && [[ -f "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/index.theme" ]]; then
    gtk-update-icon-cache -f -t "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor" >/dev/null 2>&1 || true
fi

echo "Pantallazo instalado en el menú de aplicaciones:"
echo "  Lanzador: ${DESKTOP_FILE}"
echo "  Icono:    ${ICON_DEST}"
