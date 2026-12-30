"""Per-user storage shared by the source and packaged launchers."""

import os
from pathlib import Path


def _xdg(variable: str, fallback: str) -> Path:
    path = Path(os.environ.get(variable, ""))
    return path if path.is_absolute() else Path.home() / fallback


def data_home() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share")


def model_dir() -> Path:
    return data_home() / "wispo-asr" / "models" / "tinyasr"


def config_dir() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config") / "wispo-asr"


def state_dir() -> Path:
    path = _xdg("XDG_STATE_HOME", ".local/state") / "wispo-asr"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path
