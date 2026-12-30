"""Downloadable ASR models and their local runtime files."""

from __future__ import annotations

import gzip
import hashlib
import shutil
import threading
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from wispo.asr.packs import LANGUAGES, PACK_FILES as _TINYASR_FILES, TINYASR_LID, TINYASR_VAD

TINYASR_MODEL = "tinyasr.en"
_TINYASR_URL = "https://huggingface.co/TelegramMessenger/TinyASR/resolve/0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239/models"
_TINYASR_PACK = LANGUAGES["en"][1]
_WHISPER_CPP = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main"


def _whisper_cpp(name: str) -> str:
    return f"{_WHISPER_CPP}/ggml-{name}.bin"


@dataclass(frozen=True)
class ModelSpec:
    name: str
    size: str
    url: str
    backend: str = "whisper_cpp"

    @property
    def relative_path(self) -> Path:
        return self.path_for_language("en")

    def path_for_language(self, code: str) -> Path:
        if self.backend == "tinyasr":
            # Auto starts with the base pack and loads others on demand.
            return Path("models/tinyasr") / (_TINYASR_PACK if code == "auto" else language_file(code))
        return Path("models") / f"ggml-{self.name}.bin"


# Sizes are the verified published and on-disk file sizes, shown before download.
CATALOG: tuple[ModelSpec, ...] = (
    ModelSpec(TINYASR_MODEL, "35 MB", f"{_TINYASR_URL}/{_TINYASR_PACK}.gz", "tinyasr"),
    ModelSpec("tiny.en", "75 MB", _whisper_cpp("tiny.en")),
    ModelSpec("base.en", "142 MB", _whisper_cpp("base.en")),
    ModelSpec("small.en", "466 MB", _whisper_cpp("small.en")),
    ModelSpec("medium.en", "1.5 GB", _whisper_cpp("medium.en")),
    ModelSpec("large-v3-turbo-q5_0", "548 MB", _whisper_cpp("large-v3-turbo-q5_0")),
    ModelSpec("large-v3-turbo", "1.5 GB", _whisper_cpp("large-v3-turbo")),
    ModelSpec(
        "distil-small.en",
        "321 MB",
        "https://huggingface.co/distil-whisper/distil-small.en/resolve/main/ggml-distil-small.en.bin",
    ),
    ModelSpec(
        "distil-medium.en",
        "758 MB",
        "https://huggingface.co/distil-whisper/distil-medium.en/resolve/main/ggml-medium-32-2.en.bin",
    ),
    ModelSpec(
        "distil-large-v3",
        "1.5 GB",
        "https://huggingface.co/distil-whisper/distil-large-v3-ggml/resolve/main/ggml-distil-large-v3.bin",
    ),
    ModelSpec(
        "distil-large-v3.5",
        "1.45 GB",
        "https://huggingface.co/distil-whisper/distil-large-v3.5-ggml/resolve/main/ggml-model.bin",
    ),
)

DEFAULT_MODEL = "base.en"


def model_names() -> tuple[str, ...]:
    return tuple(spec.name for spec in CATALOG)


def catalog_size(name: str) -> str:
    return model_spec(name).size


def model_spec(name: str) -> ModelSpec:
    for spec in CATALOG:
        if spec.name == name:
            return spec
    raise ValueError(f"unknown model {name!r}")


def model_path(name: str, root: Path | None = None) -> Path:
    from wispo.config import project_root, runtime_data_root

    storage_root = root or runtime_data_root() or project_root()
    return storage_root / model_spec(name).relative_path


def _assets(spec: ModelSpec, path: Path) -> list[tuple[Path, str]]:
    if spec.backend == "tinyasr":
        return [(p, f"{_TINYASR_URL}/{p.name}.gz") for p in (path, path.with_name(TINYASR_VAD))]
    return [(path, spec.url)]


def language_file(code: str) -> str:
    if code == "auto":
        return TINYASR_LID
    if code not in LANGUAGES:
        raise ValueError(f"Unknown TinyASR language: {code}")
    return LANGUAGES[code][1]


def language_installed(code: str, root: Path | None = None) -> bool:
    path = model_path(TINYASR_MODEL, root)
    return _present(path.with_name(language_file(code))) and _present(path.with_name(TINYASR_VAD))


def language_download_size(code: str) -> int:
    return _TINYASR_FILES[language_file(code)][0]


def _present(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


def installed_models(root: Path | None = None) -> list[tuple[str, int]]:
    found = []
    for spec in CATALOG:
        files = _assets(spec, model_path(spec.name, root))
        if all(_present(path) for path, _ in files):
            found.append((spec.name, sum(path.stat().st_size for path, _ in files)))
    return found


def download_model(
    name: str,
    root: Path | None = None,
    progress=None,
    cancel_event: threading.Event | None = None,
    *,
    language: str | None = None,
) -> Path:
    """Publish complete files atomically. TinyASR expects uncompressed weights and VAD."""
    spec = model_spec(name)
    dest = model_path(name, root)
    if language is not None:
        if name != TINYASR_MODEL:
            raise ValueError("Language packs are available for TinyASR only")
        dest = dest.with_name(language_file(language))
    dest.parent.mkdir(parents=True, exist_ok=True)
    missing = [(path, url) for path, url in _assets(spec, dest) if not _present(path)]
    total = sum(_TINYASR_FILES[p.name][0] for p, _ in missing) if spec.backend == "tinyasr" else 0
    written = 0

    def check_cancelled() -> None:
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Download cancelled by user")

    for path, url in missing:
        check_cancelled()
        tmp = path.with_name(path.name + ".partial")
        compressed = spec.backend == "tinyasr"
        download = tmp.with_suffix(".gz.partial") if compressed else tmp
        digest = hashlib.sha256() if compressed else None
        request = urllib.request.Request(url, headers={"User-Agent": "wispo"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response, download.open("wb") as out:
                total = total or int(response.headers.get("Content-Length") or 0)
                while True:
                    check_cancelled()
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    if digest:
                        digest.update(chunk)
                    written += len(chunk)
                    if progress:
                        progress(written, total)
            if not _present(download):
                raise RuntimeError(f"Download of {path.name} was empty")
            if digest:
                if digest.hexdigest() != _TINYASR_FILES[path.name][1]:
                    raise RuntimeError(f"Checksum mismatch for {path.name}")
                with gzip.open(download, "rb") as source, tmp.open("wb") as out:
                    shutil.copyfileobj(source, out)
            check_cancelled()
            tmp.replace(path)
        finally:
            if compressed:
                download.unlink(missing_ok=True)
            tmp.unlink(missing_ok=True)
    return dest
