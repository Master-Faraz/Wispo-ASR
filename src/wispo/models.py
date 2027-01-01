"""Download shared TinyASR files into the user profile.

Verify compressed bytes before extraction and publish each finished file
atomically so a cancelled download cannot look like an installed model.
"""

from __future__ import annotations

import gzip
import hashlib
import shutil
import tempfile
import threading
import urllib.request
from pathlib import Path

from wispo.asr.packs import LANGUAGES, PACK_FILES, TINYASR_LID, TINYASR_PAR, TINYASR_VAD
from wispo.paths import model_dir

_TINYASR_URL = "https://huggingface.co/TelegramMessenger/TinyASR/resolve/0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239/models"


def language_file(code: str) -> str:
    if code == "auto":
        return TINYASR_LID
    if code not in LANGUAGES:
        raise ValueError(f"Unknown TinyASR language: {code}")
    return LANGUAGES[code][1]


def language_installed(code: str) -> bool:
    return all(_present(model_dir() / name) for name in (language_file(code), TINYASR_VAD))


def tinypar_installed() -> bool:
    return _present(model_dir() / TINYASR_PAR)


def download_tinypar(cancel_event: threading.Event | None = None) -> Path:
    return _download_files((TINYASR_PAR,), None, cancel_event)


def _pack_files(code: str, include_tinypar: bool) -> tuple[str, ...]:
    files = (language_file(code), TINYASR_VAD)
    return files + (TINYASR_PAR,) if include_tinypar else files


def language_download_size(code: str, *, include_tinypar: bool = False) -> int:
    return sum(PACK_FILES[name][0] for name in _pack_files(code, include_tinypar)
               if not _present(model_dir() / name))


def _present(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def download_model(
    language: str = "en",
    progress=None,
    cancel_event: threading.Event | None = None,
    *,
    include_tinypar: bool = False,
) -> Path:
    return _download_files(_pack_files(language, include_tinypar), progress, cancel_event)


def _download_files(names: tuple[str, ...], progress, cancel_event: threading.Event | None) -> Path:
    """Verify each compressed file before atomically publishing it."""
    folder = model_dir()
    folder.mkdir(parents=True, exist_ok=True)
    missing = [folder / name for name in names if not _present(folder / name)]
    total = sum(PACK_FILES[p.name][0] for p in missing)
    written = 0

    def check_cancelled() -> None:
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Download cancelled by user")

    for path in missing:
        check_cancelled()
        digest = hashlib.sha256()
        request = urllib.request.Request(
            f"{_TINYASR_URL}/{path.name}.gz", headers={"User-Agent": "wispo-asr"}
        )
        with tempfile.TemporaryDirectory(dir=folder) as directory:
            download = Path(directory) / "download.gz"
            tmp = Path(directory) / path.name
            with urllib.request.urlopen(request, timeout=60) as response, download.open("wb") as out:
                while True:
                    check_cancelled()
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    digest.update(chunk)
                    written += len(chunk)
                    if progress:
                        progress(written, total)
            if digest.hexdigest() != PACK_FILES[path.name][1]:
                raise RuntimeError(f"Checksum mismatch for {path.name}")
            with gzip.open(download, "rb") as source, tmp.open("wb") as out:
                shutil.copyfileobj(source, out)
            check_cancelled()
            tmp.replace(path)
    return folder / names[0]
