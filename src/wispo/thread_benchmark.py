"""Offline TinyASR timings. Run one thread count per isolated worker process."""

from __future__ import annotations

import json
import random
import sys
import time
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import median

from wispo.asr.factory import create_engine
from wispo.cli import read_wav
from wispo.config import AsrConfig, Config

SAMPLE_WAV = Path(__file__).parent / "assets" / "library.wav"
RATE = 16000
REPEATS = 5


@dataclass(frozen=True)
class Result:
    threads: int
    full_ms: int
    finish_ms: int
    cpu_seconds: float


def thread_counts(cores: int, current: int) -> list[int]:
    """Include the slider position and several bounded points across the CPU."""
    limit = max(1, cores)
    choices = (1, 2, 4, 8, 12)
    return sorted({max(1, min(limit, n)) for n in (*choices, current)})


def trial_order(counts: list[int]) -> list[int]:
    # Interleave counts to distribute changes in background load and temperature.
    return [n for _ in range(REPEATS) for n in random.sample(counts, len(counts))]


def median_result(samples: list[Result]) -> Result:
    return Result(
        samples[0].threads,
        round(median(s.full_ms for s in samples)),
        round(median(s.finish_ms for s in samples)),
        round(median(s.cpu_seconds for s in samples), 2),
    )


def winners(results: list[Result], live: bool) -> tuple[Result, Result]:
    """Prefer fewer threads for ties at the displayed precision."""
    fastest = min(results, key=lambda r: (r.finish_ms if live else r.full_ms, r.threads))
    efficient = min(results, key=lambda r: (r.cpu_seconds, r.threads))
    return fastest, efficient


class BenchmarkError(Exception):
    """An actionable failure that is safe to display in Settings."""


def measure(config: Config, path: Path) -> Result:
    try:
        with wave.open(str(path), "rb") as wav:
            frames = wav.getnframes()
            if not RATE <= frames <= RATE * 15:
                raise BenchmarkError("Choose a speech clip between 1 and 15 seconds long.")
            if wav.getnchannels() not in (1, 2) or wav.getsampwidth() != 2 or wav.getframerate() != RATE:
                raise ValueError
        audio = read_wav(path)
        if len(audio) != frames:
            raise ValueError
    except (OSError, EOFError, ValueError, wave.Error) as exc:
        raise BenchmarkError("Choose a readable 16 kHz, 16-bit PCM WAV file.") from exc

    engine = create_engine(config)
    frame = max(1, RATE * config.audio.frame_ms // 1000)
    try:
        engine.start()
        engine.warmup()
        started = time.perf_counter()
        heard = bool(engine.finalize(audio))
        full = time.perf_counter() - started
        if not heard:
            raise BenchmarkError("No speech recognized. Try a WAV in the selected language.")

        # Pace frames like the microphone. CPU time sums work across native
        # threads and excludes time asleep between frames.
        started = time.perf_counter()
        cpu_start = time.process_time()
        for offset in range(0, len(audio), frame):
            end = min(offset + frame, len(audio))
            remaining = started + end / RATE - time.perf_counter()
            if remaining > 0:
                time.sleep(remaining)
            engine.transcribe_chunk(audio[offset:end])
        released = time.perf_counter()
        heard = bool(engine.finish_stream())
        finish = time.perf_counter() - released
        cpu = time.process_time() - cpu_start
        if not heard:
            raise BenchmarkError("Streaming found no speech. Try a different recording.")
        return Result(engine.threads, round(full * 1000), round(finish * 1000), round(cpu, 2))
    finally:
        engine.close()


def main() -> None:
    # Only timings and fixed error messages cross back to GTK. No transcripts,
    # microphone access, settings writes or network requests.
    request = json.load(sys.stdin)
    config = Config(asr=AsrConfig(
        threads=request["threads"],
        tinyasr_language=request["language"],
        tinyasr_candidates=tuple(request["candidates"]),
        automatic_paragraphs=request.get("automatic_paragraphs", False),
    ))
    try:
        result = measure(config, Path(request["wav"]))
    except BenchmarkError as exc:
        print(json.dumps({"error": str(exc)}))
    except (OSError, RuntimeError):
        print(json.dumps({"error": "Could not load TinyASR. Check the selected language packs."}))
    else:
        print(json.dumps(asdict(result)))


if __name__ == "__main__":
    main()
