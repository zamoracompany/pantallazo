#!/usr/bin/env bash
set -euo pipefail

if ! command -v gsettings >/dev/null 2>&1; then
    echo "Error: gsettings no está disponible (este script es para GNOME / Ubuntu)." >&2
    exit 1
fi

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
LAUNCH_CMD="${SCRIPT_DIR}/launch.sh"
CUSTOM_PATH="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/pantallazo/"
STATE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/pantallazo"
STATE_FILE="${STATE_DIR}/prev_gnome_screenshot_ui"

mkdir -p "${STATE_DIR}"
if [[ ! -f "${STATE_FILE}" ]]; then
    gsettings get org.gnome.shell.keybindings show-screenshot-ui > "${STATE_FILE}"
fi

# Liberar la tecla Print del selector nativo de GNOME
gsettings set org.gnome.shell.keybindings show-screenshot-ui "[]"

# Añadir la ruta sin sobrescribir otros atajos personalizados existentes
CURRENT_LIST="$(gsettings get org.gnome.settings-daemon.plugins.media-keys custom-keybindings)"
UPDATED_LIST="$(
    /usr/bin/python3 - "${CURRENT_LIST}" "${CUSTOM_PATH}" <<'PY'
import ast
import sys

raw = sys.argv[1].strip()
target = sys.argv[2]

if raw.startswith("@as"):
    items = []
else:
    items = list(ast.literal_eval(raw))

if target not in items:
    items.append(target)

print(repr(items))
PY
)"

gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "${UPDATED_LIST}"

SCHEMA="org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:${CUSTOM_PATH}"
gsettings set "${SCHEMA}" name "Pantallazo (Captura y anotación)"
gsettings set "${SCHEMA}" command "${LAUNCH_CMD}"
gsettings set "${SCHEMA}" binding "Print"

echo "Atajo configurado correctamente:"
echo "  Tecla:   Print (Imprimir pantalla)"
echo "  Comando: ${LAUNCH_CMD}"
echo "Para revertir al comportamiento original de Ubuntu, ejecuta:"
echo "  ${SCRIPT_DIR}/uninstall_ubuntu_shortcut.sh"
