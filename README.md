# Pantallazo

Aplicación rápida de captura de pantalla y anotación en tiempo real inspirada en **Flameshot**, optimizada para **Ubuntu 26.04 LTS (Wayland / GNOME)** y diseñada con una arquitectura limpia lista para **X11** y **Windows**.

---

## Características implementadas

- **Captura fluida sin parpadeos:** congela la pantalla instantáneamente usando `org.freedesktop.portal.Screenshot` en Wayland (con fallbacks para `grim`, `gnome-screenshot` y `QScreen.grabWindow` para X11/Windows).
- **Modos de captura:** selección de región con ajuste fino mediante 8 tiradores y movimiento del recuadro, pantalla completa o monitor específico.
- **9 herramientas de anotación en tiempo real:**
  - Seleccionar y mover anotaciones existentes (`V`), con borrado (`Delete`/`Backspace`)
  - Flecha direccional (`A`, `Shift` ajusta a 45°)
  - Rectángulo (`R`, `Shift` fuerza cuadrado)
  - Elipse / círculo (`E`, `Shift` fuerza círculo)
  - Lápiz / trazo libre suavizado (`P`)
  - Resaltador semitransparente (`H`)
  - Texto inline editable sobre la captura (`T`)
  - Pixelado de zonas sensibles (`X`)
  - Desenfoque suave de zonas sensibles (`B`)
- **Deshacer / Rehacer (`Ctrl+Z` / `Ctrl+Y` / `Ctrl+Shift+Z`)** mediante patrón Command.
- **Selector de color** (8 colores rápidos + selector RGB completo) y **grosor de trazo** (slider o rueda del ratón).
- **Acciones rápidas de salida:** copiar al portapapeles (`Ctrl+C` o `Enter`), guardado con diálogo (`Ctrl+S`), guardado rápido PNG con marca de tiempo (`Ctrl+Shift+S` en `~/Pictures/Pantallazo`) y cancelar (`Esc`).
- **Modo bandeja (`tray`) + IPC local:** permite que la tecla `Imprimir pantalla` abra la captura al instante y mantiene el portapapeles activo en Wayland.

---

## Arquitectura de carpetas

```text
pantallazo/
├── pyproject.toml                   # Configuración del paquete y entrypoint CLI
├── requirements.txt                 # Dependencias Python
├── README.md
├── assets/
│   └── pantallazo.svg               # Icono de la aplicación para escritorio Ubuntu
├── scripts/
│   ├── launch.sh                    # Lanzador directo para atajo de teclado
│   ├── install_desktop_app.sh       # Instala Pantallazo en el menú de aplicaciones
│   ├── uninstall_desktop_app.sh     # Elimina el acceso directo del menú
│   ├── install_ubuntu_shortcut.sh   # Asigna la tecla Print en GNOME (Ubuntu 26)
│   └── uninstall_ubuntu_shortcut.sh # Restaura el atajo nativo de Ubuntu
├── src/pantallazo/
│   ├── __init__.py
│   ├── __main__.py                  # Permite `python -m pantallazo`
│   ├── config.py                    # Paleta de colores, grosores, rutas e IPC
│   ├── app.py                       # CLI, servidor IPC y coordinador de sesión
│   ├── capture/
│   │   ├── base.py                  # Contrato CaptureBackend y CaptureMode
│   │   ├── qt_backend.py            # Captura multi-monitor Qt (X11 / Windows)
│   │   ├── wayland_portal.py        # Portal D-Bus Wayland + fallbacks grim/CLI
│   │   └── __init__.py              # Autodetección de backend, --demo y --image
│   ├── annotations/
│   │   ├── base.py                  # Clase base AnnotationItem y utilidades 2D
│   │   ├── shapes.py                # Arrow, Rect, Ellipse, Freehand, Highlighter
│   │   ├── text.py                  # TextItem con contraste automático
│   │   ├── privacy.py               # PixelateItem y BlurItem sobre captura real
│   │   ├── history.py               # Command + HistoryStack (Undo/Redo)
│   │   └── __init__.py
│   ├── export/
│   │   ├── renderer.py              # Composición HiDPI final a PNG
│   │   ├── actions.py               # Portapapeles (wl-copy/Qt) y guardado PNG
│   │   └── __init__.py
│   └── ui/
│       ├── icons.py                 # Iconos vectoriales generados con QPainter
│       ├── selection.py             # Gestor de selección y 8 tiradores
│       ├── toolbar.py               # Barra flotante de herramientas y estilos
│       ├── overlay.py               # Lienzo overlay fullscreen sin parpadeos
│       ├── tray.py                  # Icono de bandeja del sistema
│       └── __init__.py
└── tests/                           # Suite de pruebas unitarias e integración
```

---

## Dependencias

### Python
- **Python >= 3.11** (probado en Ubuntu 26.04 con Python 3.14)
- **PyQt6 >= 6.6.0** (incluye `QtWidgets`, `QtGui`, `QtDBus`, `QtNetwork`)

### Sistema (Ubuntu 26.04)
- `xdg-desktop-portal` y `xdg-desktop-portal-gnome` (ya incluidos por defecto en Ubuntu Desktop).
- `wl-clipboard` (**recomendado** en Wayland para que el contenido copiado al portapapeles persista incluso si se cierra la aplicación):

```bash
sudo apt update && sudo apt install -y wl-clipboard
```

---

## Instalación y ejecución paso a paso

### 1. Crear entorno virtual e instalar dependencias

```bash
cd /home/clemente/Descargas/pantallazo
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

*(Si ya usas `uv`, el entorno `.venv` ya queda listo con `PyQt6` y `pytest` instalados.)*

### 2. Probar la aplicación sin tocar el sistema (Modo Demo)

Ideal para probar todas las herramientas de selección y anotación al instante:

```bash
.venv/bin/python -m pantallazo capture --demo
```

### 3. Capturar la pantalla real

```bash
# Selección de región (modo por defecto)
.venv/bin/python -m pantallazo

# Pantalla completa directamente
.venv/bin/python -m pantallazo capture --mode fullscreen

# Monitor específico (índice 0, 1, ...)
.venv/bin/python -m pantallazo capture --mode monitor --screen 0

# Editar una imagen existente
.venv/bin/python -m pantallazo capture --image /ruta/a/imagen.png

# Esperar 350 ms antes de capturar (útil desde menús)
.venv/bin/python -m pantallazo capture --delay 350
```

### 4. Instalar o desinstalar en el menú de aplicaciones de Ubuntu

Para que **Pantallazo** aparezca en «Mostrar aplicaciones» / Actividades con su icono y acciones rápidas (clic derecho: *Pantalla completa*, *Bandeja del sistema*, *Modo demostración*):

```bash
./scripts/install_desktop_app.sh
```

Para eliminarlo del menú de aplicaciones:

```bash
./scripts/uninstall_desktop_app.sh
```

### 5. Ejecutar en bandeja del sistema (recomendado para uso diario)

```bash
.venv/bin/python -m pantallazo tray
```

Cuando la bandeja está activa, cualquier ejecución de `pantallazo` o del atajo `Print` se comunica por IPC local para abrir la captura de forma instantánea.

---

## Configurar el botón "Imprimir pantalla" (`Print`) en Ubuntu 26.04

### Opción A: Automática con el script incluido

```bash
./scripts/install_ubuntu_shortcut.sh
```

Este script:
1. Guarda la configuración actual de `org.gnome.shell.keybindings show-screenshot-ui` y desactiva el capturador por defecto de GNOME para liberar la tecla `Print`.
2. Registra un atajo personalizado en GNOME apuntando a `scripts/launch.sh` sin borrar otros atajos que ya tuvieras.

Para deshacer el cambio y volver al capturador nativo de Ubuntu:

```bash
./scripts/uninstall_ubuntu_shortcut.sh
```

### Opción B: Manual desde Configuración de GNOME

1. Abre **Configuración → Teclado → Ver y personalizar atajos → Capturas de pantalla**.
2. Cambia o desactiva el atajo **"Hacer una captura de pantalla de forma interactiva"** (`Impr Pant`).
3. Ve a **Atajos personalizados** y pulsa **+**.
4. Nombre: `Pantallazo`
5. Comando: `/home/clemente/Descargas/pantallazo/scripts/launch.sh`
6. Atajo: pulsa la tecla `Impr Pant` (`Print`).

---

## Atajos dentro del editor

| Tecla / Acción | Función |
|---|---|
| `V` | Seleccionar / mover anotaciones |
| `A` | Flecha (`Shift` alinea a 45°) |
| `R` | Rectángulo (`Shift` cuadrado) |
| `E` | Elipse (`Shift` círculo) |
| `P` | Lápiz libre |
| `H` | Resaltador semitransparente |
| `T` | Texto inline (`Enter` confirma, `Esc` descarta) |
| `X` | Pixelado de zona sensible |
| `B` | Desenfoque de zona sensible |
| `Rueda del ratón` | Aumentar o reducir grosor / tamaño |
| `Ctrl+Z` | Deshacer |
| `Ctrl+Y` / `Ctrl+Shift+Z` | Rehacer |
| `Delete` / `Backspace` | Eliminar la anotación seleccionada |
| `Ctrl+A` | Seleccionar toda la pantalla |
| `Ctrl+C` o `Enter` | Copiar al portapapeles y cerrar |
| `Ctrl+S` | Guardar como PNG (con diálogo) |
| `Ctrl+Shift+S` | Guardado rápido en `~/Pictures/Pantallazo/` |
| `Esc` o clic derecho | Cancelar |

---

## Ejecutar pruebas automatizadas

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/pytest -v
```

---

## Portabilidad futura a Windows

La arquitectura ya separa la captura (`capture/`) del resto de la aplicación:
- En **Windows**, `create_capture_backend()` selecciona automáticamente `QtScreenCaptureBackend` (`QScreen.grabWindow(0)` con soporte multi-monitor y escalado DPI).
- `QClipboard` y `QSystemTrayIcon` funcionan de forma nativa en Windows sin herramientas externas.
- Solo faltará registrar el hotkey global `VK_SNAPSHOT` (`PrintScreen`) mediante `RegisterHotKey` de Win32 (`ctypes.windll.user32`) o `pynput`/`keyboard`, y empaquetar con **PyInstaller** o **Nuitka** en un `.exe`.
