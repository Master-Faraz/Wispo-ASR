"""Manage one shortcut hold from microphone start to final text.

Streaming sends frames to a native session. Deferred recognition retains
PCM until release. Both paths share pause filtering and spoken formatting.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from wispo.asr.factory import create_engine
from wispo.asr.tinyasr import TinyParError
from wispo.audio.buffer import AudioRing
from wispo.audio.capture import AudioCapture
from wispo.audio.sources import resolve_mic
from wispo.audio.vad import EnergyVad
from wispo.config import Config
from wispo.processing.formatting import format_spoken


@dataclass
class Partial:
    text: str
    committed: str
    partial: str
    audio_seconds: float
    infer_seconds: float


@dataclass
class Final:
    text: str
    audio_seconds: float
    infer_seconds: float


class TranscriptionApp:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.engine = create_engine(config)
        self._streaming = False
        mic = resolve_mic(config.audio.device)
        self.capture = AudioCapture(
            device=mic.alsa_device,
            sample_rate=config.audio.sample_rate,
            frame_ms=config.audio.frame_ms,
            pipewire_target=mic.pipewire_target,
            description=mic.description,
        )
        self.vad = EnergyVad(
            sample_rate=config.audio.sample_rate,
            frame_ms=config.audio.frame_ms,
            rms_threshold=config.vad.rms_threshold,
            noise_multiplier=config.vad.noise_multiplier,
            hangover_ms=config.vad.hangover_ms,
            highpass_hz=config.vad.highpass_hz,
        )
        preroll_samples = int(config.audio.sample_rate * config.vad.preroll_ms / 1000)
        self.preroll = AudioRing(max(1, preroll_samples))
        self._recording = False
        self._in_speech = False
        self._pcm = bytearray()
        self.last_audio_level: float = 0.0

    @property
    def _utterance(self) -> np.ndarray:
        return np.frombuffer(self._pcm, dtype=np.int16)

    def load_model(self, warmup: bool = True) -> None:
        try:
            self.engine.start()
        except TinyParError:
            # Keep dictation usable if the optional pack was removed or damaged.
            logging.warning("TinyPar unavailable. Starting without automatic paragraphs.")
            self.engine.set_automatic_paragraphs(False)
            self.engine.start()
            self.config = replace(self.config, asr=replace(self.config.asr, automatic_paragraphs=False))
        if warmup:
            self.engine.warmup()
            self._prime_audio()

    def _prime_audio(self) -> None:
        if not getattr(self, "_audio_warmed", False):
            try:
                self.capture.start()
                self.capture.read(timeout=0.1)
                self._audio_warmed = True
            except (RuntimeError, OSError):
                pass
            finally:
                self.capture.stop()
                self.capture.drain()

    def reload_model(
        self,
        config: Config,
        on_progress: Callable[[int, str, str], None] | None = None,
    ) -> None:
        """Switch between recordings. Restore the old model if the new load fails."""
        if self._recording:
            raise RuntimeError("Finish recording before switching models")
        if self.engine.loaded and self.engine.language == config.asr.tinyasr_language and (
            self.engine.language != "auto" or self.engine.candidates == config.asr.tinyasr_candidates
        ):
            paragraphs = config.asr.use_tinypar
            if self.engine.automatic_paragraphs != paragraphs:
                self.engine.set_automatic_paragraphs(paragraphs)
            self.engine.set_threads(config.asr.threads)
            self.config = config
            return
        engine = create_engine(config)
        try:
            if on_progress:
                on_progress(35, "Loading language pack", config.asr.tinyasr_language)
            engine.start()
            if on_progress:
                on_progress(65, "Warming up", "TinyASR on CPU")
            engine.warmup()
        except Exception:
            engine.close()
            raise
        self.engine.close()
        self.engine, self.config = engine, config
        self._prime_audio()
        if on_progress:
            on_progress(100, "Engine Ready", engine.system_info())

    def update_audio_device(self, device_name: str) -> None:
        """Switch audio capture device on the fly."""
        try:
            self.capture.stop()
        except Exception:
            pass
        mic = resolve_mic(device_name)
        self.capture = AudioCapture(
            device=mic.alsa_device,
            sample_rate=self.config.audio.sample_rate,
            frame_ms=self.config.audio.frame_ms,
            pipewire_target=mic.pipewire_target,
            description=mic.description,
        )
        self._audio_warmed = False

    def update_vad(
        self,
        rms_threshold: float,
        noise_multiplier: float,
        hangover_ms: int,
        highpass_hz: float,
    ) -> None:
        """Update VAD parameters in-place without restarting."""
        self.vad.update_settings(
            rms_threshold=rms_threshold,
            noise_multiplier=noise_multiplier,
            hangover_ms=hangover_ms,
            highpass_hz=highpass_hz,
        )

    def start_recording(self) -> None:
        self.load_model(warmup=True)
        self._reset_utterance()
        self.last_audio_level = 0.0
        self._streaming = self.config.streaming.tinyasr_live
        self.capture.start()
        self._recording = True

    def stop_recording(self, *, discard: bool = False) -> str:
        """Stop the microphone and return the current phrase. The model stays loaded."""
        try:
            if not self._recording:
                return ""
            # Stop the producer first. Frames already captured belong to this
            # recording, and nothing should keep the microphone open during decode.
            self.capture.stop()
            leftovers = self.capture.drain()
            if discard:
                return ""
            if leftovers:
                self._held_frames(leftovers, self._streaming)
            final = self._finish_utterance() if self._in_speech else None
            return final.text if final else ""
        finally:
            self.engine.stop()
            self._recording = False
            self._reset_utterance()

    def read_once(
        self,
        force_speech: bool = False,
        transcribe: bool = True,
    ) -> Partial | Final | None:
        """Pull one microphone frame and maybe return a new partial or a final phrase.

        force_speech keeps one utterance open for the entire shortcut hold.
        Optional pause filtering never commits the phrase before release.
        transcribe controls whether intermediate chunk inference is executed.
        """
        if not self._recording:
            raise RuntimeError("start_recording() before read_once()")
        frame = self.capture.read()
        extra_frames = self.capture.drain()
        combined = np.concatenate([frame, *extra_frames]) if extra_frames else frame
        if combined.size:
            self.last_audio_level = float(np.sqrt(np.mean(combined ** 2)))
        if force_speech:
            if self.config.vad.filter_pauses:
                return self._held_frames([frame, *extra_frames], transcribe)
            return self._held_frames([combined], transcribe)
        frames = [frame, *extra_frames] if extra_frames else [frame]
        result: Partial | Final | None = None
        for f in frames:
            was_speech = self._in_speech
            is_speech = self.vad.process(f)
            if is_speech and not was_speech:
                self._begin_utterance()
            if is_speech:
                partial = self._on_speech(f, opening=not was_speech, transcribe=transcribe)
                if partial is not None:
                    result = partial
            elif was_speech:
                final = self._finish_utterance()
                if final is not None:
                    result = final
            else:
                self.preroll.write(f)
        return result

    def _held_frames(self, frames: list[np.ndarray], transcribe: bool) -> Partial | None:
        self._streaming = transcribe
        if self.config.vad.filter_pauses:
            # Keep the leading edge of each word. During long pauses pass silence
            # for elapsed frames so TinyASR can still detect sentence boundaries.
            audible = []
            for frame in frames:
                if self.vad.process(frame):
                    if len(self.preroll):
                        audible.append(self.preroll.snapshot())
                        self.preroll.clear()
                    audible.append(frame)
                else:
                    overflow = len(self.preroll) + frame.size - self.preroll.capacity
                    if overflow > 0 and (self._in_speech or audible):
                        audible.append(np.zeros(overflow, dtype=np.float32))
                    self.preroll.write(frame)
            frames = audible
        if not frames:
            return None
        combined = frames[0] if len(frames) == 1 else np.concatenate(frames)
        self._in_speech = True
        return self._on_speech(combined, opening=False)

    def _begin_utterance(self) -> None:
        self._in_speech = True
        self._pcm = bytearray()

    def _on_speech(
        self,
        frame: np.ndarray,
        opening: bool,
        transcribe: bool = True,
    ) -> Partial | None:
        # The preroll is the audio from just before the detector flipped.
        # It is sent once, ahead of the frame that crossed the threshold.
        if opening:
            pre = self.preroll.snapshot()
            self.preroll.clear()
            if pre.size:
                frame = np.concatenate((pre, frame))
            self._streaming = transcribe
        if not self._streaming:
            # ALSA gives us 16-bit PCM. Keep that precision, with a single
            # contiguous buffer and no full-size concatenation on release.
            pcm = np.clip(frame * 32768.0, -32768, 32767).astype(np.int16)
            self._pcm.extend(memoryview(pcm).cast("B"))
            return None
        text = self.engine.transcribe_chunk(frame)
        if not text:
            return None
        return Partial(
            text, self.engine.committed, self.engine.partial,
            self.engine.last_audio_seconds, self.engine.last_infer_seconds,
        )

    def _finish_utterance(self) -> Final | None:
        if self._streaming:
            phrase = self.engine.finish_stream()
        else:
            audio = self._utterance
            phrase = self.engine.finalize(audio) if audio.size >= 0.3 * self.config.audio.sample_rate else ""
        self._reset_utterance()
        if phrase and self.config.streaming.smart_formatting:
            language = self.engine.last_language or self.config.asr.tinyasr_language
            phrase = format_spoken(phrase, language)
        return Final(phrase, self.engine.last_audio_seconds, self.engine.last_infer_seconds) if phrase else None

    def _reset_utterance(self) -> None:
        self._streaming = False
        self._in_speech = False
        self._pcm = bytearray()
        self.vad.reset()
        self.preroll.clear()
