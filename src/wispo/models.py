"""Downloadable ASR models and their local runtime files."""

from __future__ import annotations

import gzip
import hashlib
import shutil
import tempfile
import threading
import urllib.request
from pathlib import Path

from wispo.asr.packs import LANGUAGES, PACK_FILES, TINYASR_LID, TINYASR_VAD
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


def language_download_size(code: str) -> int:
    return sum(PACK_FILES[name][0] for name in (language_file(code), TINYASR_VAD)
               if not _present(model_dir() / name))


def _present(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def download_model(
    language: str = "en",
    progress=None,
    cancel_event: threading.Event | None = None,
) -> Path:
    """Verify compressed files before atomically publishing a pack and shared VAD."""
    dest = model_dir() / language_file(language)
    dest.parent.mkdir(parents=True, exist_ok=True)
    missing = [p for p in (dest, dest.with_name(TINYASR_VAD)) if not _present(p)]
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
        with tempfile.TemporaryDirectory(dir=dest.parent) as directory:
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
    return dest
