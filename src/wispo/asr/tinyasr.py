"""Telegram TinyASR v10 C API. One CPU model serves successive recordings."""

from __future__ import annotations

import ctypes as ct
import json
import os
import time
from pathlib import Path

import numpy as np

from wispo.config import project_root
from wispo.models import TINYASR_VAD

_RATE = 16000


def library_path() -> Path:
    return project_root() / "native/build/libtinyasr.so"


def _bind(path: Path) -> ct.CDLL:
    lib = ct.CDLL(str(path))

    def bind(name, result, *args):
        fn = getattr(lib, "tinyasr_" + name)
        fn.restype = result
        fn.argtypes = args

    ptr, string, size, uint = ct.c_void_p, ct.c_char_p, ct.c_size_t, ct.c_uint32
    bind("version", uint)
    if lib.tinyasr_version() != 10:
        raise RuntimeError("Incompatible TinyASR library. Rebuild with scripts/build_tinyasr.sh")
    bind("load_file", ptr, string, string, string, size)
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
    return lib


def _words(words: list[dict]) -> str:
    return "".join(("" if w.get("join") else " ") + w["text"] for w in words)


class TinyASREngine:
    def __init__(self, model_path: Path, threads: int, lib_path: Path | None = None) -> None:
        self.model_path = model_path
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
        for path in (self.model_path, vad):
            if not path.is_file():
                raise FileNotFoundError(f"Missing {path}. Download tinyasr.en in Settings.")
        if not self.lib_path.is_file():
            raise FileNotFoundError("Missing libtinyasr.so. Run bash scripts/build_tinyasr.sh")
        self._lib = _bind(self.lib_path)
        err = ct.create_string_buffer(1024)
        self._model = self._lib.tinyasr_load_file(
            os.fsencode(self.model_path), os.fsencode(vad), err, len(err)
        )
        if not self._model:
            raise RuntimeError(err.value.decode(errors="replace"))
        self._lib.tinyasr_set_threads(self._model, self.threads)

    def warmup(self) -> None:
        if not self._warmed:
            self.finalize(np.zeros(_RATE // 2, dtype=np.float32))
            self.last_audio_seconds = self.last_infer_seconds = 0.0
            self._warmed = True

    def system_info(self) -> str:
        return f"TinyASR INT4 • CPU • {self.threads} threads • English"

    def finalize(self, audio: np.ndarray) -> str:
        """Run the full-context file pass when the desktop hotkey is released."""
        self.start()
        lib = self._lib
        assert lib is not None
        samples = np.ascontiguousarray(audio, dtype=np.float32).reshape(-1)
        started = time.perf_counter()
        err = ct.create_string_buffer(1024)
        file = lib.tinyasr_file_new(self._model, b"en", 0, err, len(err))
        if not file:
            raise RuntimeError(err.value.decode(errors="replace"))
        pieces = []

        def drain() -> None:
            while data := lib.tinyasr_file_next(file):
                pieces.append(_words(json.loads(data)))

        try:
            for i in range(0, samples.size, _RATE):
                block = samples[i:i + _RATE]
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
            if event["type"] == "commit":
                self.committed = (self.committed + _words(event["words"])).strip()
                self.partial = ""
                changed = True
            elif event["type"] == "partial":
                self.partial = _words(event["open"] + event["tail"]).strip()
                changed = True
        return f"{self.committed} {self.partial}".strip() if changed else ""

    def transcribe_chunk(self, audio: np.ndarray) -> str:
        """Feed only new frames to the CLI's incremental recognizer."""
        self.start()
        assert self._lib is not None
        if not self._session:
            err = ct.create_string_buffer(1024)
            self._session = self._lib.tinyasr_session_new(
                self._model, b"en", None, 0, 0, err, len(err)
            )
            if not self._session:
                raise RuntimeError(err.value.decode(errors="replace"))
            self.last_audio_seconds = self.last_infer_seconds = 0.0
        samples = np.ascontiguousarray(audio, dtype=np.float32).reshape(-1)
        started = time.perf_counter()
        data = self._lib.tinyasr_session_push(self._session, samples.ctypes.data, samples.size)
        self.last_audio_seconds += samples.size / _RATE
        self.last_infer_seconds += time.perf_counter() - started
        return self._events(data)

    def finish_stream(self) -> str:
        if not self._session:
            return ""
        assert self._lib is not None
        started = time.perf_counter()
        try:
            self._events(self._lib.tinyasr_session_finish(self._session))
            return self.committed
        finally:
            self.last_infer_seconds += time.perf_counter() - started
            self.stop()

    def stop(self) -> None:
        if self._session:
            assert self._lib is not None
            self._lib.tinyasr_session_free(self._session)
            self._session = None
        self.committed = self.partial = ""

    def close(self) -> None:
        self.stop()
        if self.loaded:
            assert self._lib is not None
            self._lib.tinyasr_free(self._model)
            self._model = None
        self._warmed = False
