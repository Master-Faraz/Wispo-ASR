"""Temporary plain-text selection for one Wayland paste.

Pass data on stdin only. Never include clipboard contents in errors or logs.
"""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Callable

_UTF8 = "text/plain;charset=utf-8"


class ClipboardError(RuntimeError):
    pass


def _read(*args: str) -> bytes:
    result = subprocess.run(
        ["wl-paste", *args], capture_output=True, timeout=3,
        env={**os.environ, "LC_ALL": "C"},
    )
    if result.returncode:
        if args == ("--list-types",) and result.stderr.strip() == b"Nothing is copied":
            return b""
        raise ClipboardError("Cannot read the Wayland clipboard")
    return result.stdout


def _snapshot() -> tuple[str, bytes] | None:
    types = _read("--list-types").decode().splitlines()
    if not types:
        return None
    # Restore one useful representation. Prefer files and images over a
    # plain-text description, and avoid requesting arbitrary custom formats.
    for mime in ("x-special/gnome-copied-files", "text/uri-list", "image/png", "image/jpeg",
                 _UTF8, "text/plain", "UTF8_STRING"):
        if mime in types:
            return mime, _read("--no-newline", "--type", mime)
    raise ClipboardError("Cannot safely restore this clipboard format")


def _restore(previous: tuple[str, bytes] | None) -> None:
    if previous is None:
        args, data = ["--clear"], b""
    else:
        mime, data = previous
        args = ["--type", mime]
    # The restored selection's owner forks. It must not inherit a capture pipe.
    subprocess.run(
        ["wl-copy", *args], input=data, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=3, check=True,
    )


def paste_text(text: str, send_paste: Callable[[], None]) -> None:
    """Publish the whole phrase, send Ctrl+V once, then yield to a newer copy."""
    try:
        previous = _snapshot()
        data = text.encode("utf-8")
        # Foreground mode lets us track ownership. The process exits when
        # another app replaces the selection, including a user's new copy.
        with subprocess.Popen(
            ["wl-copy", "--foreground", "--type", _UTF8],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as owner:
            try:
                assert owner.stdin is not None
                owner.stdin.write(data)
                owner.stdin.close()
                # wl-copy needs a compositor round trip. Verify readiness so
                # a startup failure does not paste the previous contents.
                time.sleep(0.06)
                if _read("--no-newline", "--type", _UTF8) != data or owner.poll() is not None:
                    raise ClipboardError("Could not prepare Unicode paste")
                time.sleep(0.03)  # Let the editor regain focus after wl-paste.
                if owner.poll() is not None:
                    raise ClipboardError("Clipboard changed before paste")
                send_paste()
                time.sleep(0.2)  # The editor reads the selection asynchronously.
            finally:
                try:
                    if owner.poll() is None:
                        _restore(previous)
                finally:
                    if owner.poll() is None:
                        owner.terminate()
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        raise ClipboardError("Unicode paste requires wl-clipboard on Wayland") from exc
