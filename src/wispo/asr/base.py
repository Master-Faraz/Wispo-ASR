"""Shared lifecycle for native speech recognition engines."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np


class ASREngine(Protocol):
    model_path: Path
    last_audio_seconds: float
    last_infer_seconds: float

    @property
    def loaded(self) -> bool: ...

    def start(self) -> None: ...
    def warmup(self) -> None: ...
    def system_info(self) -> str: ...

    def transcribe_chunk(self, audio: np.ndarray) -> str:
        """Recognize a window, or fresh samples for a streaming engine."""

    def finalize(self, audio: np.ndarray) -> str:
        """Transcribe a complete recording without unloading the model."""

    def stop(self) -> None:
        """Discard any recording state while keeping the model loaded."""

    def close(self) -> None:
        """Free all native resources."""


@runtime_checkable
class StreamingEngine(ASREngine, Protocol):
    """Streaming engines own their transcript and receive each sample once."""

    committed: str
    partial: str

    def finish_stream(self) -> str: ...
