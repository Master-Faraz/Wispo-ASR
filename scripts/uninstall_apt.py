#!/usr/bin/env python3
"""Preview or purge the Wispo ASR Debian package and the current user's profile."""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def xdg(name, default):
    path = Path(os.environ.get(name, ""))
    return path if path.is_absolute() else Path.home() / default


def profile_paths():
    config = xdg("XDG_CONFIG_HOME", ".config")
    data = xdg("XDG_DATA_HOME", ".local/share")
    state = xdg("XDG_STATE_HOME", ".local/state")
    cache = xdg("XDG_CACHE_HOME", ".cache")
    folders = [base / "wispo-asr" for base in (config, data, state, cache)]
    files = [
        config / "autostart/com.wispo.ASR.desktop",
        data / "applications/com.wispo.ASR.desktop",
    ]
    for size in (16, 32, 48, 64, 128, 256, 512):
        icons = data / "icons/hicolor" / f"{size}x{size}" / "apps"
        files.extend(
            [icons / "com.wispo.ASR.png", icons / "com.wispo.ASR.Settings.png"]
        )
    return folders, files


def package_present():
    result = subprocess.run(
        ["dpkg-query", "-W", "-f=${db:Status-Status}", "wispo-asr"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode not in (0, 1):
        raise SystemExit(result.stderr.strip())
    return result.returncode == 0 and result.stdout != "not-installed"


def stop_wispo():
    if (
        not os.environ.get("DBUS_SESSION_BUS_ADDRESS")
        and not (
            Path(os.environ.get("XDG_RUNTIME_DIR", "/run/user/" + str(os.getuid())))
            / "bus"
        ).is_socket()
    ):
        return
    service = "org.wispo.ASR.Service"
    query = [
        "gdbus",
        "call",
        "--session",
        "--dest",
        "org.freedesktop.DBus",
        "--object-path",
        "/org/freedesktop/DBus",
        "--method",
        "org.freedesktop.DBus.NameHasOwner",
        service,
    ]
    for attempt in range(80):
        if subprocess.check_output(query, text=True).strip() == "(false,)":
            return
        if attempt == 0:
            subprocess.run(
                [
                    "gdbus",
                    "call",
                    "--session",
                    "--dest",
                    service,
                    "--object-path",
                    "/org/wispo/ASR/Service",
                    "--method",
                    service + ".Quit",
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        time.sleep(0.1)
    raise SystemExit("Wispo ASR is still running. Close it and try again.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="Show what would be removed (default)"
    )
    mode.add_argument(
        "--purge",
        action="store_true",
        help="Permanently remove the package and profile",
    )
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Run as your desktop user. The script invokes sudo only for APT.")

    folders, files = profile_paths()
    for folder in folders:
        if folder.is_symlink():
            continue
        if (
            folder.resolve() in Path(__file__).resolve().parents
            or (folder / ".git").exists()
            or (folder / "pyproject.toml").exists()
        ):
            raise SystemExit(f"Refusing to remove a project directory at {folder}")

    installed = package_present()
    if not installed and Path("/opt/wispo-asr/uninstall.sh").is_file():
        raise SystemExit("Tarball installation detected. Use its own uninstaller.")
    print("Wispo ASR package", "installed" if installed else "already removed")
    print("Current user files selected for removal")
    for path in files + folders:
        if path.exists() or path.is_symlink():
            print(f"  {path}")
    sys.stdout.flush()
    if not args.purge:
        if installed:
            subprocess.run(["apt-get", "-s", "purge", "wispo-asr"], check=True)
        print(
            "Preview only. Use --purge to uninstall and delete the listed profile data."
        )
        return

    stop_wispo()
    if installed:
        subprocess.run(["sudo", "apt-get", "purge", "wispo-asr"], check=True)
        if package_present():
            raise SystemExit("APT did not finish removing Wispo ASR. Profile retained.")
    for path in files:
        path.unlink(missing_ok=True)
    for folder in folders:
        if folder.is_symlink():
            folder.unlink()
        elif folder.is_dir():
            shutil.rmtree(folder)
    print("Wispo ASR and the current user's profile have been removed.")


if __name__ == "__main__":
    try:
        main()
    except (subprocess.CalledProcessError, OSError) as error:
        raise SystemExit(f"Uninstall stopped. {error}") from None
