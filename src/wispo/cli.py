"""Wispo ASR desktop, download and diagnostic commands."""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
import wave
from dataclasses import replace
from pathlib import Path

import numpy as np
import psutil

from wispo.application import Partial, TranscriptionApp
from wispo.asr.factory import create_engine
from wispo.asr.packs import LANGUAGES
from wispo.config import Config, load_config
from wispo.metrics import (
    cpu_model,
    peak_rss_mb,
    process_rss_mb,
    ram_total_gb,
)
from wispo.models import download_model


def _asr_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument(
        "--tinyasr-language", metavar="CODE",
        help="Use an installed TinyASR language (e.g. hi, en, es) or auto for this command.",
    )


def _asr_config(parser: argparse.ArgumentParser, args: argparse.Namespace) -> Config:
    config = load_config(args.config)
    asr = config.asr
    if args.tinyasr_language:
        code = args.tinyasr_language
        if code != "auto" and code not in LANGUAGES:
            parser.error(f"Unknown TinyASR language {code}")
        asr = replace(asr, tinyasr_language=code)
    return replace(config, asr=asr)


def transcribe_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hold a key, speak, and print the transcript.")
    _asr_options(parser)
    parser.add_argument(
        "--key",
        default="leftctrl",
        help="Key to hold while speaking (leftctrl, rightctrl, rightalt, leftalt, space).",
    )
    parser.add_argument(
        "--inject",
        action="store_true",
        help="Type the finished sentence into the focused window. Hold Ctrl and the Windows key.",
    )
    args = parser.parse_args(argv)
    config = _asr_config(parser, args)

    from wispo.hotkey.linux import HoldChord, HoldKey, OverviewKey

    app = TranscriptionApp(config)
    keyboard = None
    overview = None
    dictionary = None
    print(app.engine.system_info())
    print(f"Mic: {app.capture.description}")
    print()
    if args.inject:
        from wispo.injection.portal import PortalError, PortalKeyboard
        from wispo.processing.dictionary import DictionaryProcessor

        keyboard = PortalKeyboard()
        dictionary = DictionaryProcessor(config.dictionary)
        print("Opening the input session. Allow the permission dialog if GNOME shows one.")
        try:
            keyboard.open()
        except PortalError as exc:
            print(f"Input session failed: {exc}", file=sys.stderr)
            return 1
        print("Input session ready. The finished sentence is typed into the focused window.")
        print()
        hotkey_keys = {k.lower() for k in config.hotkey.keys}
        if hotkey_keys == {"super"}:
            overview = OverviewKey()
            try:
                overview.start()
            except (OSError, subprocess.CalledProcessError) as exc:
                print(f"Could not move the overview key aside: {exc}", file=sys.stderr)
                overview = None
        else:
            overview = None
    hold = None
    recording = False
    try:
        print("Loading and warming up model...")
        started = time.perf_counter()
        app.load_model(warmup=True)
        print(f"Model ready in {time.perf_counter() - started:.2f}s")
        print(app.engine.system_info().strip())
        print()
        if args.inject:
            hold = HoldChord(config.hotkey.keys)
            hold.start()
            print(f"Hold {hold.description}, then speak.")
            print("Release to type the finished sentence.")
            print("The sentence is not printed here. Press Ctrl+C to quit.")
        else:
            hold = HoldKey(args.key)
            hold.start()
            print(f"Hold {args.key} and speak. Release it to finish.")
            print("Keep holding for about a second to see a partial line. Press Ctrl+C to quit.")
        print()
        while True:
            if hold.held.is_set():
                if not recording:
                    app.start_recording()
                    recording = True
                    print()
                    print("Recording...")
                event = app.read_once(force_speech=True, transcribe=config.streaming.tinyasr_live)
                # The terminal shows live previews. --inject types only the final text.
                if keyboard is None and isinstance(event, Partial) and event.text:
                    print(f"[partial] {event.text}", flush=True)
            elif recording:
                text = app.stop_recording()
                recording = False
                if keyboard is not None:
                    _inject_final(keyboard, text, dictionary)
                    print(f"Hold {hold.description} to talk again.")
                else:
                    _print_final(text)
                    print(f"Hold {args.key} to talk again.")
            else:
                hold.held.wait(timeout=0.25)
    except KeyboardInterrupt:
        print()
        if recording:
            text = app.stop_recording()
            if keyboard is not None:
                _inject_final(keyboard, text, dictionary)
            else:
                _print_final(text)
        return 0
    finally:
        if hold is not None:
            hold.stop()
        app.capture.stop()
        app.engine.close()
        if overview is not None:
            overview.stop()
        if keyboard is not None:
            keyboard.close()


def _print_final(text: str) -> None:
    print()
    print("Final:")
    print(text or "(no speech heard)")
    print()


def _inject_final(keyboard, text: str, dictionary=None, *, on_failure=None) -> bool:
    import logging

    if not text or text.strip() in ("[BLANK_AUDIO]", "[blank_audio]"):
        logging.info("no speech heard to inject")
        return False
    if dictionary is not None:
        text = dictionary.process(text)
    try:
        keyboard.insert(text)
        logging.info("text injected successfully")
        return True
    except Exception as exc:
        # Injection errors can include characters from the user's dictation.
        logging.error("could not type the sentence (%s)", type(exc).__name__)
        if on_failure is not None:
            on_failure(text)
        return False


def benchmark_main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure model load, memory, and RTF.")
    _asr_options(parser)
    parser.add_argument("--stream", action="store_true", help="Measure TinyASR streaming and release time.")
    parser.add_argument(
        "--wav",
        type=Path,
        required=True,
        help="Path to a 16 kHz, 16-bit PCM WAV file (mono or stereo).",
    )
    args = parser.parse_args(argv)
    config = _asr_config(parser, args)
    audio = read_wav(args.wav)

    idle_rss = process_rss_mb()
    engine = create_engine(config)
    load_started = time.perf_counter()
    try:
        engine.start()
    except (FileNotFoundError, RuntimeError) as exc:
        parser.error(str(exc))
    load_seconds = time.perf_counter() - load_started
    model_rss = process_rss_mb()

    cpu = psutil.Process()
    cpu.cpu_percent(interval=None)
    infer_started = time.perf_counter()
    if args.stream:
        frame = max(1, config.audio.sample_rate * config.audio.frame_ms // 1000)
        for offset in range(0, len(audio), frame):
            engine.transcribe_chunk(audio[offset:offset + frame])
        released = time.perf_counter()
        text = engine.finish_stream()
        release_ms = (time.perf_counter() - released) * 1000
    else:
        text = engine.finalize(audio)
    infer_seconds = time.perf_counter() - infer_started
    cpu_percent = cpu.cpu_percent(interval=None)
    audio_seconds = audio.size / config.audio.sample_rate
    rtf = infer_seconds / audio_seconds if audio_seconds else 0.0

    print("Wispo ASR Benchmark")
    print("──────────────────────────────")
    print()
    print("Hardware")
    print(f"CPU: {cpu_model()}")
    print(f"RAM: {ram_total_gb():.0f} GB")
    print()
    print("TinyASR INT4 on CPU")
    print(f"Model load:       {load_seconds:.2f} s")
    print(f"Idle RAM:         {idle_rss:.0f} MB")
    print(f"Model RAM:        {max(0.0, model_rss - idle_rss):.0f} MB")
    print(f"Peak RAM:         {peak_rss_mb():.0f} MB")
    print(f"CPU utilization:  {cpu_percent:.0f} %")
    print(f"RTF:              {rtf:.2f}")
    print(f"Audio:            {audio_seconds:.2f} s")
    print(f"Infer:            {infer_seconds * 1000:.0f} ms")
    if args.stream:
        print(f"Stream finish:    {release_ms:.0f} ms")
    print()
    print("Transcript:")
    print(text or "(empty)")
    print()
    print(engine.system_info().strip())
    engine.close()
    return 0


def read_wav(path: Path) -> np.ndarray:
    """Load a 16-bit PCM wav and return 16 kHz mono float32."""
    if not path.is_file():
        raise FileNotFoundError(path)
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        sample_width = handle.getsampwidth()
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    if sample_width != 2:
        raise ValueError(f"{path} must be 16-bit PCM")
    if rate != 16000:
        raise ValueError(f"{path} must be 16000 Hz, got {rate}")
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels == 2:
        audio = audio.reshape(-1, 2).mean(axis=1)
    elif channels != 1:
        raise ValueError(f"{path} must be mono or stereo")
    return np.ascontiguousarray(audio, dtype=np.float32)


def download_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Download language packs or the automatic detector.")
    parser.add_argument("codes", nargs="*", metavar="CODE", help="Language codes, or auto for TinyLID")
    parser.add_argument("--list", action="store_true", help="List all language and writing-system codes")
    args = parser.parse_args(argv)
    if args.list:
        for code, (label, _) in LANGUAGES.items():
            print(f"{code:20} {label}")
        return 0
    include_tinypar = load_config().asr.automatic_paragraphs
    for code in args.codes or ["en"]:
        if code != "auto" and code not in LANGUAGES:
            parser.error(f"Unknown language {code}. Use download --list for available codes.")
        print(download_model(code, include_tinypar=include_tinypar))
    return 0


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)

    # Bare `wispo-asr` command launches the desktop background service
    if not args_list:
        from wispo.service import main as service_main

        return service_main([])

    if args_list[0] in ("-v", "--version", "version"):
        from importlib.metadata import version as get_pkg_version

        ver = "0.2.0"
        try:
            ver = get_pkg_version("wispo-asr")
        except Exception:
            pass
        print(f"Wispo ASR v{ver}")
        return 0

    parser = argparse.ArgumentParser(
        prog="wispo-asr",
        description="Wispo ASR - Local offline speech transcription service for Linux",
    )
    parser.add_argument(
        "command",
        choices=("service", "settings", "transcribe", "benchmark", "download"),
        help="Command to run (default: service)",
    )
    parser.add_argument("rest", nargs=argparse.REMAINDER)
    args = parser.parse_args(args_list)

    if args.command == "service":
        from wispo.service import main as service_main

        return service_main(args.rest)
    elif args.command == "settings":
        from wispo.settings import main as settings_main

        return settings_main(args.rest)
    elif args.command == "download":
        return download_main(args.rest)
    elif args.command == "transcribe":
        return transcribe_main(args.rest)
    elif args.command == "benchmark":
        return benchmark_main(args.rest)
    return 0


if __name__ == "__main__":
    sys.exit(main())

