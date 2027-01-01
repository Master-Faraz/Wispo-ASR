"""Desktop entry and icon installation for the background service.

Installs a .desktop file and application icons under ~/.local/share/ so
the service can be launched from the system application launcher without
a terminal.
"""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from wispo.paths import data_home

# GNOME matches a running window to this file name. The dock icon and the
# recording badge both use it.
APP_ID = "com.wispo.ASR"
DESKTOP_ID = f"{APP_ID}.desktop"
SERVICE_NAME = "org.wispo.ASR.Service"
SERVICE_PATH = "/" + SERVICE_NAME.replace(".", "/")
ICON_SIZES = (512, 256, 128, 64, 48, 32, 16)
_BACKGROUND_ARGS = " service --background"


def find_logo_path(root: Path | str | None = None) -> Path | None:
    candidates: list[Path] = []
    if root:
        r = Path(root)
        candidates.extend([
            r / "src" / "wispo" / "assets" / "logo.png",
            r / "logo.png",
        ])
    here = Path(__file__).resolve().parent
    candidates.extend([
        here / "assets" / "logo.png",
        here.parent.parent / "logo.png",
    ])
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def install_icons(root: Path | str | None = None, icons_base: Path | None = None) -> list[Path]:
    logo = find_logo_path(root)
    if not logo or not logo.is_file():
        return []
    base = icons_base or (data_home() / "icons" / "hicolor")
    installed: list[Path] = []
    app_names = (APP_ID, f"{APP_ID}.Settings")

    try:
        from PIL import Image

        with Image.open(logo) as im:
            for sz in ICON_SIZES:
                out_dir = base / f"{sz}x{sz}" / "apps"
                out_dir.mkdir(parents=True, exist_ok=True)
                resized = im.resize((sz, sz), Image.Resampling.LANCZOS)
                for name in app_names:
                    out_file = out_dir / f"{name}.png"
                    resized.save(out_file, format="PNG")
                    installed.append(out_file)
    except Exception:
        import shutil

        out_dir = base / "512x512" / "apps"
        out_dir.mkdir(parents=True, exist_ok=True)
        for name in app_names:
            out_file = out_dir / f"{name}.png"
            shutil.copy2(logo, out_file)
            installed.append(out_file)

    try:
        subprocess.run(["gtk-update-icon-cache", "-q", "-t", str(base)], check=False, timeout=3)
    except (OSError, subprocess.TimeoutExpired) as exc:
        logging.getLogger(__name__).debug("Icon cache refresh unavailable (%s)", type(exc).__name__)

    return installed


def desktop_entry_text(
    python: str,
    root: str,
    icon_name: str = APP_ID,
    name: str = "Wispo ASR",
    command: str | None = None,
    *,
    background: bool = False,
) -> str:
    if command is None:
        executable = python.replace("%", "%%")
        if any(char.isspace() for char in executable):
            executable = f'"{executable}"'
        command = f"{executable} -m wispo"
    if background:
        command += _BACKGROUND_ARGS
    return (
        "[Desktop Entry]\n"
        f"Name={name}\n"
        "Comment=Hold the shortcut to dictate into the focused window\n"
        f"Exec={command}\n"
        f"Path={root}\n"
        f"Icon={icon_name}\n"
        "Terminal=false\n"
        "Type=Application\n"
        "Categories=Utility;\n"
        "StartupNotify=false\n"
        f"StartupWMClass={APP_ID}\n"
    )


def install_desktop_entry(
    python: str,
    root: str,
    directory: Path | None = None,
    command: str | None = None,
) -> Path:
    folder = directory or (data_home() / "applications")
    folder.mkdir(parents=True, exist_ok=True)
    try:
        install_icons(root)
    except Exception as exc:
        # A failed optional icon export should leave the launcher usable.
        logging.getLogger(__name__).warning("Could not install desktop icons (%s)", type(exc).__name__)
    path = folder / DESKTOP_ID
    entry_text = desktop_entry_text(python, root, command=command)
    path.write_text(entry_text, encoding="utf-8")

    return path


def autostart_path() -> Path:
    from wispo.paths import config_dir

    return config_dir().parent / "autostart" / DESKTOP_ID


def read_autostart() -> tuple[bool, bool]:
    """Return whether startup is enabled and whether it opens in the background."""
    path = autostart_path()
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return path.is_file(), False
    background = any(line.startswith("Exec=") and line.rstrip().endswith(_BACKGROUND_ARGS) for line in lines)
    return True, background


def set_autostart(enabled: bool, *, background: bool = False) -> None:
    import os
    import sys
    import tempfile

    from wispo.config import project_root

    path = autostart_path()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    command = "/usr/bin/wispo-asr" if os.environ.get("WISPO_ASR_PACKAGED") else None
    entry = desktop_entry_text(sys.executable, str(project_root()), command=command, background=background)
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        temp = Path(work) / path.name
        temp.write_text(entry, encoding="utf-8")
        temp.replace(path)
