#!/usr/bin/env bash
set -euo pipefail

if ! command -v gsettings >/dev/null 2>&1; then
    echo "Error: gsettings no está disponible." >&2
    exit 1
fi

CUSTOM_PATH="/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/pantallazo/"
STATE_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/pantallazo"
STATE_FILE="${STATE_DIR}/prev_gnome_screenshot_ui"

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
    items = [x for x in ast.literal_eval(raw) if x != target]

print(repr(items))
PY
)"

gsettings set org.gnome.settings-daemon.plugins.media-keys custom-keybindings "${UPDATED_LIST}"

SCHEMA="org.gnome.settings-daemon.plugins.media-keys.custom-keybinding:${CUSTOM_PATH}"
gsettings reset "${SCHEMA}" name || true
gsettings reset "${SCHEMA}" command || true
gsettings reset "${SCHEMA}" binding || true

if [[ -f "${STATE_FILE}" ]]; then
    PREV_VAL="$(cat "${STATE_FILE}")"
    gsettings set org.gnome.shell.keybindings show-screenshot-ui "${PREV_VAL}"
    rm -f "${STATE_FILE}"
else
    gsettings set org.gnome.shell.keybindings show-screenshot-ui "['Print']"
fi

echo "Atajo original de Ubuntu restaurado y configuración de Pantallazo eliminada."
