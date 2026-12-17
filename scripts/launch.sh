#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." && pwd)"
VENV_PY="${PROJECT_DIR}/.venv/bin/python"

if [[ ! -x "${VENV_PY}" ]]; then
    echo "Error: no se encontró el entorno virtual en ${VENV_PY}." >&2
    echo "Ejecuta primero la instalación descrita en README.md." >&2
    exit 1
fi

exec "${VENV_PY}" -m pantallazo capture "$@"
