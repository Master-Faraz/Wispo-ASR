#!/usr/bin/env bash
set -e

# ==============================================================================
# Wispo ASR Offline Tarball Uninstaller
# ==============================================================================

if [ "$EUID" -ne 0 ]; then
    echo "Error: This uninstaller must be run with root privileges." >&2
    echo "Usage: sudo /opt/wispo-asr/uninstall.sh" >&2
    exit 1
fi

echo "==> Uninstalling Wispo ASR..."

# 2. Remove launcher wrapper
rm -f /usr/bin/wispo-asr

# 4. Remove desktop entry
rm -f /usr/share/applications/com.wispo.ASR.desktop

# 5. Remove icons
for sz in 16 32 48 64 128 256 512; do
    rm -f "/usr/share/icons/hicolor/${sz}x${sz}/apps/com.wispo.ASR.png"
    rm -f "/usr/share/icons/hicolor/${sz}x${sz}/apps/com.wispo.ASR.Settings.png"
done

# 6. Refresh caches
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
fi

# 7. Remove installation payload
rm -rf /opt/wispo-asr

echo "==> Wispo ASR uninstalled cleanly."
