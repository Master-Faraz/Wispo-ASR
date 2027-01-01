"""Telegram TinyASR v10 C API. One CPU model serves successive recordings."""

from __future__ import annotations

import ctypes as ct
import json
import os
import time
from pathlib import Path

import numpy as np

from wispo.asr.packs import LANGUAGES, TINYASR_LID, TINYASR_PAR, TINYASR_VAD
from wispo.config import project_root
from wispo.models import language_file

_RATE = 16000
_PACK_NAMES = {filename for _, filename in LANGUAGES.values()}


class TinyParError(RuntimeError):
    """The optional paragraph pack could not be used."""


def _float_samples(block: np.ndarray) -> np.ndarray:
    if block.dtype == np.int16:
        return block.astype(np.float32) * (1.0 / 32768.0)
    return np.ascontiguousarray(block, dtype=np.float32)


def library_path() -> Path:
    return project_root() / "native/build/libtinyasr.so"


def installed_languages(folder: Path) -> list[str]:
    """First writing system for each spoken language, matching TinyLID."""
    files = {p.name for p in folder.glob("*.tzf") if p.is_file() and p.stat().st_size}
    candidates = {}
    for code, (_, filename) in LANGUAGES.items():
        if filename in files:
            key = code if code.startswith("ku-") else code.replace("_", "-").split("-")[0]
            candidates.setdefault(key, code)
    return list(candidates.values())


def _bind(path: Path) -> ct.CDLL:
    lib = ct.CDLL(str(path))

    def bind(name, result, *args):
        fn = getattr(lib, name if name.startswith("tinylid_") else "tinyasr_" + name)
        fn.restype = result
        fn.argtypes = args

    ptr, string, size, uint = ct.c_void_p, ct.c_char_p, ct.c_size_t, ct.c_uint32
    bind("version", uint)
    if lib.tinyasr_version() != 10:
        raise RuntimeError("Incompatible TinyASR library. Rebuild with scripts/build_tinyasr.sh")
    bind("load_file", ptr, string, string, string, size)
    bind("set_para", ct.c_int, ptr, ptr, size, string, size)
    bind("set_threads", None, ptr, uint)
    bind("free", None, ptr)
    bind("file_new", ptr, ptr, string, uint, string, size)
    bind("file_push", None, ptr, ptr, size)
    bind("file_next", string, ptr)
    bind("file_finish", None, ptr)
    bind("file_free", None, ptr)
    bind("session_new", ptr, ptr, string, ptr, uint, ct.c_int, string, size)
    bind("session_push", string, ptr, ptr, size)
    bind("session_finish", string, ptr)
    bind("session_free", None, ptr)
    bind("tinylid_load", ptr, string, size)
    bind("tinylid_set_threads", None, ptr, uint)
    bind("tinylid_set_vad", ct.c_int, ptr, string, size)
    bind("tinylid_speech", ct.c_int64, ptr, ptr, size, ptr)
    bind("tinylid_detect", ct.c_int, ptr, ptr, size, string, string, size, ptr)
    bind("tinylid_free", None, ptr)
    return lib


def _words(words: list[dict]) -> str:
    return "".join(("" if w.get("join") else " ") + w["text"] for w in words)


class TinyASREngine:
    def __init__(
        self, model_path: Path, threads: int, lib_path: Path | None = None, *,
        language: str = "en", candidates: tuple[str, ...] = (),
        automatic_paragraphs: bool = False,
    ) -> None:
        self.language = language
        self.candidates = candidates
        self.automatic_paragraphs = automatic_paragraphs
        if language != "auto" and model_path.name in _PACK_NAMES:
            model_path = model_path.with_name(language_file(language))
        self.model_path = model_path
        self._active_path: Path | None = None
        self._lid = None
        self._pending: list[np.ndarray] = []
        self._pending_samples = 0
        self._next_check = 3 * _RATE
        self.last_language: str | None = None
        self.lib_path = lib_path or library_path()
        self.threads = max(1, min(threads, os.cpu_count() or 1))
        self._lib: ct.CDLL | None = None
        self._model = None
        self._session = None
        self._warmed = False
        self.last_audio_seconds = self.last_infer_seconds = 0.0
        self.committed = self.partial = ""

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def start(self) -> None:
        if self.loaded:
            return
        vad = self.model_path.with_name(TINYASR_VAD)
        if self.language == "auto":
            available = self._candidates()
            if not available:
                raise FileNotFoundError("Download a recognition pack for the selected languages.")
            self.model_path = self.model_path.with_name(language_file(available[0]))
        for path in (self.model_path, vad):
            if not path.is_file():
                raise FileNotFoundError(f"Missing {path.name}. Download the TinyASR pack in Settings.")
        if not self.lib_path.is_file():
            raise FileNotFoundError("Missing libtinyasr.so. Run bash scripts/build_tinyasr.sh")
        self._lib = _bind(self.lib_path)
        try:
            if self.language == "auto":
                data = self.model_path.with_name(TINYASR_LID).read_bytes()
                self._lid = self._lib.tinylid_load(data, len(data))
                if not self._lid:
                    raise RuntimeError("Invalid TinyLID model")
                self._lib.tinylid_set_threads(self._lid, self.threads)
                vad_data = vad.read_bytes()
                if self._lib.tinylid_set_vad(self._lid, vad_data, len(vad_data)) != 0:
                    raise RuntimeError("Could not load Silero VAD for language detection")
            self._load_pack(self.model_path)
        except Exception:
            self.close()
            raise

    def _load_pack(self, path: Path) -> None:
        """Keep only the last used recognizer resident between recordings."""
        if self._active_path == path:
            return
        assert self._lib is not None and not self._session
        err = ct.create_string_buffer(1024)
        model = self._lib.tinyasr_load_file(
            os.fsencode(path), os.fsencode(path.with_name(TINYASR_VAD)), err, len(err)
        )
        if not model:
            raise RuntimeError(err.value.decode(errors="replace"))
        try:
            self._lib.tinyasr_set_threads(model, self.threads)
            if self.automatic_paragraphs:
                self._configure_paragraphs(model, True)
        except Exception:
            self._lib.tinyasr_free(model)
            raise
        if self._model:
            self._lib.tinyasr_free(self._model)
        self._model = model
        self._active_path = path

    def _configure_paragraphs(self, model, enabled: bool) -> None:
        # TinyASR copies the small TPAR buffer. A null pointer disables it.
        try:
            data = self.model_path.with_name(TINYASR_PAR).read_bytes() if enabled else None
        except OSError as exc:
            raise TinyParError("Could not read the TinyPar pack") from exc
        if enabled and not data:
            raise TinyParError("Empty TinyPar pack")
        err = ct.create_string_buffer(1024)
        if not self._lib.tinyasr_set_para(model, data, len(data) if data else 0, err, len(err)):
            raise TinyParError(f"Could not configure TinyPar: {err.value.decode(errors='replace')}")

    def set_automatic_paragraphs(self, enabled: bool) -> None:
        if self._session or self._pending:
            raise RuntimeError("Finish dictation before changing automatic paragraphs")
        if self._model and self.automatic_paragraphs != enabled:
            self._configure_paragraphs(self._model, enabled)
        self.automatic_paragraphs = enabled

    def set_threads(self, count: int) -> None:
        """Apply a thread-only change between utterances without reloading weights."""
        if self._session or self._pending:
            raise RuntimeError("Finish dictation before changing CPU threads")
        count = max(1, min(count, os.cpu_count() or 1))
        if self._model:
            self._lib.tinyasr_set_threads(self._model, count)
        if self._lid:
            self._lib.tinylid_set_threads(self._lid, count)
        self.threads = count

    def _candidates(self) -> list[str]:
        available = installed_languages(self.model_path.parent)
        if self.candidates:
            return [code for code in available if code in self.candidates]
        return available

    def _recognition_language(self, samples: np.ndarray) -> bytes | None:
        if self.language != "auto":
            self.last_language = self.language
            return self.language.encode()
        assert self._lib is not None and self._lid
        self.last_language = None
        candidates = self._candidates()
        if not candidates:
            raise RuntimeError("Download a TinyASR language pack first")
        codes = ",".join(candidates).encode()
        output = ct.create_string_buffer(32)
        # Check later blocks too if the recording starts with prolonged silence.
        for pos in range(0, samples.size, 30 * _RATE):
            block = _float_samples(samples[pos:pos + 30 * _RATE])
            rc = self._lib.tinylid_detect(
                self._lid, block.ctypes.data, block.size, codes, output, len(output), None
            )
            if rc < 0:
                raise RuntimeError("TinyLID detection failed")
            if rc == 1:
                code = output.value.decode()
                if code not in candidates:
                    raise RuntimeError("TinyLID returned an unavailable language")
                self._load_pack(self.model_path.with_name(language_file(code)))
                self.last_language = code
                return output.value
        return None

    def _buffer_for_detection(self, samples: np.ndarray) -> np.ndarray | None:
        """Wait for speech, retaining a bounded prefix for one exact replay."""
        assert self._lib is not None
        self._pending.append(samples)
        self._pending_samples += samples.size
        if self._pending_samples < self._next_check:
            return None
        prefix = np.concatenate(self._pending)
        speech = np.empty_like(prefix)
        count = self._lib.tinylid_speech(self._lid, prefix.ctypes.data, prefix.size, speech.ctypes.data)
        if count < 0:
            raise RuntimeError("TinyLID voice detection failed")
        if count == 0:
            # Keep pre-roll for a word that may have just started.
            self._pending = [prefix[-_RATE:].copy()]
            self._pending_samples = self._pending[0].size
            self._next_check = 3 * _RATE
            return None
        if count < 2 * _RATE and prefix.size < 6 * _RATE:
            self._next_check = prefix.size + _RATE
            return None
        self._pending.clear()
        self._pending_samples = 0
        return prefix

    def warmup(self) -> None:
        if not self._warmed:
            self.finalize(np.zeros(_RATE // 2, dtype=np.float32))
            self.last_audio_seconds = self.last_infer_seconds = 0.0
            self._warmed = True

    def system_info(self) -> str:
        code = self.last_language or self.language
        label = LANGUAGES[code][0] if code in LANGUAGES else "Auto"
        return f"TinyASR INT4 • CPU • {self.threads} threads • {label}"

    def finalize(self, audio: np.ndarray) -> str:
        """Transcribe a complete recording with the native file API."""
        self.start()
        lib = self._lib
        assert lib is not None
        samples = np.asarray(audio).reshape(-1)
        started = time.perf_counter()
        err = ct.create_string_buffer(1024)
        language = self._recognition_language(samples)
        if not language or not samples.size:
            self.last_audio_seconds = samples.size / _RATE
            self.last_infer_seconds = time.perf_counter() - started
            return ""
        file = lib.tinyasr_file_new(self._model, language, 0, err, len(err))
        if not file:
            raise RuntimeError(err.value.decode(errors="replace"))
        pieces = []

        def drain() -> None:
            while data := lib.tinyasr_file_next(file):
                pieces.append(_words(json.loads(data)))

        try:
            for i in range(0, samples.size, _RATE):
                block = _float_samples(samples[i:i + _RATE])
                lib.tinyasr_file_push(file, block.ctypes.data, block.size)
                drain()
            lib.tinyasr_file_finish(file)
            drain()
            return "".join(pieces).strip()
        finally:
            lib.tinyasr_file_free(file)
            self.last_audio_seconds = samples.size / _RATE
            self.last_infer_seconds = time.perf_counter() - started

    def _events(self, data: bytes) -> str:
        changed = False
        for event in json.loads(data):
            if event["type"] in ("commit", "replace"):
                # TinyPar revises the entire session once at release.
                prefix = self.committed if event["type"] == "commit" else ""
                self.committed = (prefix + _words(event["words"])).strip()
                self.partial = ""
                changed = True
            elif event["type"] == "partial":
                self.partial = _words(event["open"] + event["tail"])
                changed = True
        return (self.committed + self.partial).strip() if changed else ""

    def transcribe_chunk(self, audio: np.ndarray) -> str:
        """Push fresh frames once, including pauses for Silero and end-of-turn detection."""
        self.start()
        assert self._lib is not None
        samples = np.ascontiguousarray(audio, dtype=np.float32).reshape(-1)
        if not samples.size:
            return ""
        if not self._session and not self._pending:
            self.last_audio_seconds = self.last_infer_seconds = 0.0
            self.last_language = None
        self.last_audio_seconds += samples.size / _RATE
        started = time.perf_counter()
        try:
            if not self._session:
                if self._lid:
                    samples = self._buffer_for_detection(samples)
                    if samples is None:
                        return ""
                language = self._recognition_language(samples)
                if not language:
                    return ""
                err = ct.create_string_buffer(1024)
                # Low CPU mode keeps beam search for the final pass.
                self._session = self._lib.tinyasr_session_new(
                    self._model, language, None, 0, 1, err, len(err)
                )
                if not self._session:
                    raise RuntimeError(err.value.decode(errors="replace"))
            data = self._lib.tinyasr_session_push(self._session, samples.ctypes.data, samples.size)
            return self._events(data)
        finally:
            self.last_infer_seconds += time.perf_counter() - started

    def finish_stream(self) -> str:
        try:
            if not self._session:
                # A short auto-detected recording may end before the first check.
                return self.finalize(np.concatenate(self._pending)) if self._pending else ""
            assert self._lib is not None
            started = time.perf_counter()
            self._events(self._lib.tinyasr_session_finish(self._session))
            self.last_infer_seconds += time.perf_counter() - started
            return self.committed
        finally:
            self.stop()

    def stop(self) -> None:
        """Release per-recording state while keeping the active model warm."""
        self._pending.clear()
        self._pending_samples = 0
        self._next_check = 3 * _RATE
        if self._session:
            assert self._lib is not None
            self._lib.tinyasr_session_free(self._session)
            self._session = None
        self.committed = self.partial = ""

    def close(self) -> None:
        """Free the session before the model it references."""
        self.stop()
        if self.loaded:
            assert self._lib is not None
            self._lib.tinyasr_free(self._model)
            self._model = None
            self._active_path = None
        if self._lid:
            assert self._lib is not None
            self._lib.tinylid_free(self._lid)
            self._lid = None
        self._warmed = False
