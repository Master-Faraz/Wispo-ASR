#!/usr/bin/env bash
set -e

# ==============================================================================
# Wispo ASR Offline Linux x86_64 Installer
# ==============================================================================

if [ "$EUID" -ne 0 ]; then
    echo "Error: This installer must be run with root privileges." >&2
    echo "Usage: sudo ./install.sh" >&2
    exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="/opt/wispo-asr"

# Support running directly from archive root or packaging/tarball/
if [ -d "${SCRIPT_DIR}/src" ]; then
    PAYLOAD_DIR="${SCRIPT_DIR}"
elif [ -d "${SCRIPT_DIR}/../../src" ]; then
    PAYLOAD_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
else
    PAYLOAD_DIR="${SCRIPT_DIR}"
fi

if [ ! -f "${PAYLOAD_DIR}/runtime-python.env" ] || [ ! -f "${PAYLOAD_DIR}/wheels/SHA256SUMS" ]; then
    echo "Error: this archive is missing its offline Python runtime payload." >&2
    exit 1
fi
# shellcheck disable=SC1090
. "${PAYLOAD_DIR}/runtime-python.env"
ACTUAL_PYTHON_VERSION="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"

if [ "${ACTUAL_PYTHON_VERSION}" != "${PYTHON_VERSION}" ]; then
    echo "Error: this Wispo ASR archive requires Python ${PYTHON_VERSION}; found Python ${ACTUAL_PYTHON_VERSION}." >&2
    echo "Install the matching Ubuntu Python runtime, then run this installer again." >&2
    exit 1
fi

echo "==> Checking host GTK bindings..."
if ! python3 -c 'import gi, cairo' >/dev/null 2>&1; then
    echo "Error: PyGObject is missing. On Ubuntu, run:" >&2
    echo "  sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0" >&2
    exit 1
fi
if ! python3 -m ensurepip --version >/dev/null 2>&1; then
    echo "Error: Python venv support is missing. On Ubuntu, run:" >&2
    echo "  sudo apt install python${PYTHON_VERSION}-venv" >&2
    exit 1
fi
if ! (cd "${PAYLOAD_DIR}/wheels" && sha256sum -c SHA256SUMS >/dev/null); then
    echo "Error: a bundled Python wheel failed its integrity check. Download the archive again." >&2
    exit 1
fi

echo "==> Installing Wispo ASR to ${TARGET_DIR}..."

# 1. Create directory structure
mkdir -p "${TARGET_DIR}"
mkdir -p "${TARGET_DIR}/native/build"
mkdir -p /usr/share/applications
mkdir -p /usr/share/icons/hicolor

# 2. Copy application source and assets
echo "==> Copying application payload..."
cp -r "${PAYLOAD_DIR}/src" "${TARGET_DIR}/"
cp "${PAYLOAD_DIR}/wispo.example.yaml" "${TARGET_DIR}/"
cp "${PAYLOAD_DIR}/pyproject.toml" "${TARGET_DIR}/"
cp "${PAYLOAD_DIR}"/{README,CONTRIBUTING,CHANGELOG,SECURITY}.md "${TARGET_DIR}/"
mkdir -p "${TARGET_DIR}/docs" "${TARGET_DIR}/public"
cp "${PAYLOAD_DIR}"/docs/*.md "${TARGET_DIR}/docs/"
cp "${PAYLOAD_DIR}"/public/*.png "${TARGET_DIR}/public/"
cp "${PAYLOAD_DIR}/LICENSE" "${TARGET_DIR}/" 2>/dev/null || true
cp "${PAYLOAD_DIR}/requirements-runtime.txt" "${TARGET_DIR}/"
# Merging wheel directories during an upgrade leaves obsolete packages on disk.
rm -rf "${TARGET_DIR}/wheels"
cp -a "${PAYLOAD_DIR}/wheels" "${TARGET_DIR}/"

cp "${PAYLOAD_DIR}/native/build/libtinyasr.so" "${PAYLOAD_DIR}/native/build/TinyASR-LICENSE" "${TARGET_DIR}/native/build/"

# 3. Install the private Python environment from bundled wheels. No network
# request is made here; this is deliberately not a live pip/PyPI install.
echo "==> Installing bundled Python runtime..."
rm -rf "${TARGET_DIR}/venv"
python3 -m venv --system-site-packages "${TARGET_DIR}/venv"
if ! "${TARGET_DIR}/venv/bin/python" -m pip install \
    --disable-pip-version-check \
    --no-index \
    --no-deps \
    --ignore-installed \
    --find-links "${TARGET_DIR}/wheels" \
    --requirement "${TARGET_DIR}/requirements-runtime.txt"; then
    echo "Error: could not install Wispo ASR's bundled Python dependencies." >&2
    exit 1
fi

# 4. Install launcher wrapper
echo "==> Installing launcher into /usr/bin/wispo-asr..."
if [ ! -f "${PAYLOAD_DIR}/packaging/bin/wispo-asr" ]; then
    echo "Error: packaged launcher is missing." >&2
    exit 1
fi
install -m 755 "${PAYLOAD_DIR}/packaging/bin/wispo-asr" /usr/bin/wispo-asr

# 5. Install icons
echo "==> Generating application icons..."
"${TARGET_DIR}/venv/bin/python" -c "
from pathlib import Path
from PIL import Image

logo = Path('${TARGET_DIR}/src/wispo/assets/logo.png')
if logo.is_file():
    with Image.open(logo) as im:
        for sz in (16, 32, 48, 64, 128, 256, 512):
            out_dir = Path(f'/usr/share/icons/hicolor/{sz}x{sz}/apps')
            out_dir.mkdir(parents=True, exist_ok=True)
            resized = im.resize((sz, sz), Image.Resampling.LANCZOS)
            resized.save(out_dir / 'com.wispo.ASR.png')
            resized.save(out_dir / 'com.wispo.ASR.Settings.png')
" 2>/dev/null || true

# 6. Install Desktop Entry
echo "==> Registering desktop application..."
DESKTOP_SRC=""
if [ -f "${PAYLOAD_DIR}/packaging/com.wispo.ASR.desktop" ]; then
    DESKTOP_SRC="${PAYLOAD_DIR}/packaging/com.wispo.ASR.desktop"
elif [ -f "${PAYLOAD_DIR}/com.wispo.ASR.desktop" ]; then
    DESKTOP_SRC="${PAYLOAD_DIR}/com.wispo.ASR.desktop"
fi

if [ -n "${DESKTOP_SRC}" ]; then
    cp "${DESKTOP_SRC}" /usr/share/applications/com.wispo.ASR.desktop
    chmod 644 /usr/share/applications/com.wispo.ASR.desktop
fi

# 7. Refresh caches
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
fi

# 8. Install uninstaller
if [ -f "${PAYLOAD_DIR}/packaging/tarball/uninstall.sh" ]; then
    cp "${PAYLOAD_DIR}/packaging/tarball/uninstall.sh" "${TARGET_DIR}/uninstall.sh"
    chmod 755 "${TARGET_DIR}/uninstall.sh"
elif [ -f "${PAYLOAD_DIR}/uninstall.sh" ]; then
    cp "${PAYLOAD_DIR}/uninstall.sh" "${TARGET_DIR}/uninstall.sh"
    chmod 755 "${TARGET_DIR}/uninstall.sh"
fi

echo ""
echo "======================================================================"
echo "  Wispo ASR installed successfully!"
echo "  Run 'wispo-asr' in your terminal or launch Wispo ASR from your applications."
echo "  To uninstall: sudo /opt/wispo-asr/uninstall.sh"
echo "======================================================================"
