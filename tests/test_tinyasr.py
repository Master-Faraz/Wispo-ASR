import gzip
import hashlib
import io
import threading
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pytest

from wispo import models
from wispo.application import TranscriptionApp
from wispo.asr.device import DeviceInfo
from wispo.asr.factory import create_engine
from wispo.asr.tinyasr import TinyASREngine, library_path
from wispo.asr.whisper_cpp import WhisperCppEngine
from wispo.audio.sources import MicTarget
from wispo.cli import read_wav
from wispo.config import AsrConfig, Config, load_config, project_root, save_user_settings
from wispo.models import TINYASR_MODEL, TINYASR_VAD, download_model, installed_models, model_path


def tiny_config(**kwargs):
    return Config(asr=AsrConfig(
        backend="tinyasr", model=TINYASR_MODEL, model_path=str(model_path(TINYASR_MODEL)), **kwargs
    ))


@pytest.mark.parametrize("preference", ["auto", "sycl", "cpu"])
@pytest.mark.parametrize("whisper", ["small.en", "distil-small.en"])
def test_switch_keeps_whisper_preferences(tmp_path, preference, whisper):
    path = tmp_path / "wispo.yaml"
    path.write_text(f"asr:\n  device: {preference}\n  gpu_device: 1\n  language: fr\n")
    save_user_settings(path, TINYASR_MODEL, [])
    cfg = load_config(path)
    assert cfg.asr.model_path == "models/tinyasr/en-ru-uk.tzf"
    assert cfg.asr.effective_quantization == "int4"
    with patch("wispo.asr.device._cached_gpu_name", side_effect=AssertionError("GPU probe")):
        engine, device = create_engine(cfg, DeviceInfo("sycl", "Arc", True))
    assert isinstance(engine, TinyASREngine)
    assert device.backend == "cpu"
    assert cfg.asr.device == preference
    save_user_settings(path, whisper, [])
    cfg = load_config(path)
    assert cfg.asr.model_path == f"models/ggml-{whisper}.bin"
    assert cfg.asr.effective_quantization == "fp16"
    with patch("wispo.asr.device._cached_gpu_name", return_value="Arc"):
        engine, device = create_engine(cfg)
    assert isinstance(engine, WhisperCppEngine)
    assert engine.use_gpu == device.use_gpu == (preference != "cpu")
    assert engine.language == "fr" and engine.gpu_device == 1


def test_download_verifies_decompresses_and_requires_both_files(monkeypatch, tmp_path):
    pack = model_path(TINYASR_MODEL, tmp_path)
    vad = pack.with_name(TINYASR_VAD)
    files = {pack.name: gzip.compress(b"model"), vad.name: gzip.compress(b"silero")}
    monkeypatch.setattr(models, "_TINYASR_FILES", {
        name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in files.items()
    })
    progress = Mock()
    with patch("urllib.request.urlopen", side_effect=[io.BytesIO(data) for data in files.values()]):
        assert download_model(TINYASR_MODEL, tmp_path, progress) == pack
    size = sum(map(len, files.values()))
    assert progress.call_args.args == (size, size)
    assert pack.read_bytes() == b"model"
    assert vad.read_bytes() == b"silero"
    assert installed_models(tmp_path) == [(TINYASR_MODEL, 11)]
    vad.unlink()
    assert installed_models(tmp_path) == []
    with patch("urllib.request.urlopen", return_value=io.BytesIO(b"corrupt")):
        with pytest.raises(RuntimeError, match="Checksum"):
            download_model(TINYASR_MODEL, tmp_path)
    assert list(pack.parent.iterdir()) == [pack]
    with patch("urllib.request.urlopen", return_value=io.BytesIO(files[vad.name])) as get:
        download_model(TINYASR_MODEL, tmp_path)
    get.assert_called_once()
    assert vad.read_bytes() == b"silero"


def test_cancelled_download_never_publishes_partial_file(tmp_path):
    cancel = threading.Event()
    with patch("urllib.request.urlopen", return_value=io.BytesIO(b"data")):
        with pytest.raises(InterruptedError):
            download_model(TINYASR_MODEL, tmp_path, lambda *_: cancel.set(), cancel)
    assert not list(model_path(TINYASR_MODEL, tmp_path).parent.iterdir())


def test_failed_reload_restores_previous_engine(tmp_path):
    with patch("wispo.application.resolve_mic", return_value=MicTarget("default", None, "Test")), \
            patch("wispo.application.AudioCapture"):
        app = TranscriptionApp(Config(asr=AsrConfig(device="cpu")))
    old = app.engine
    old.start = Mock()
    old.warmup = Mock()
    old._loaded = True
    cfg = tiny_config(device="sycl")
    missing = replace(cfg, asr=replace(cfg.asr, model_path=str(tmp_path / "missing.tzf")))
    with pytest.raises(FileNotFoundError):
        app.reload_model(missing)
    assert app.engine is old and app.config.asr.backend == "whisper_cpp"
    old.start.assert_called_once()
    old.warmup.assert_called_once()


def test_stream_revises_partial_without_repeating_committed_words():
    engine = TinyASREngine(Path("test.tzf"), 1)
    assert engine._events(b'[{"type":"partial","open":[],"tail":[{"text":"Test"}]}]') == "Test"
    assert engine._events(b'[{"type":"partial","open":[{"text":"Testing"}],"tail":[]}]') == "Testing"
    assert engine._events(b'[{"type":"commit","words":[{"text":"Testing"}]}]') == "Testing"
    assert engine._events(b'[{"type":"commit","words":[{"text":"!" ,"join":true}]}]') == "Testing!"
    engine.stop()
    assert engine.committed == engine.partial == ""


@pytest.mark.parametrize("live", [False, True])
def test_native_recording_paths_when_installed(live):
    wav = project_root() / "third_party/whisper.cpp/samples/jfk.wav"
    if not library_path().is_file() or TINYASR_MODEL not in dict(installed_models()) or not wav.is_file():
        pytest.skip("Requires local TinyASR library, English pack and sample WAV")
    audio = read_wav(wav)
    with patch("wispo.application.resolve_mic", return_value=MicTarget("default", None, "Test")), \
            patch("wispo.application.AudioCapture"):
        app = TranscriptionApp(tiny_config(device="sycl"))
    try:
        for sample in (audio, np.zeros(16000, dtype=np.float32)):
            app.start_recording()
            blocks = [sample[i:i + 480] for i in range(0, len(sample), 480)]
            app.capture.read.side_effect = blocks[:-1]
            app.capture.drain.side_effect = [[] for _ in blocks[:-1]] + [blocks[-1:]]
            events = [app.read_once(force_speech=True, transcribe=live) for _ in blocks[:-1]]
            text = app.stop_recording()
            assert app.engine.loaded
            if sample is audio:
                assert any(events) == live
                assert text.lower().count("americans") == 1
                assert text.lower().endswith("your country.")
            else:
                assert text == ""
    finally:
        app.engine.close()
    assert not app.engine.loaded


def test_hardware_controls_follow_selection_and_remember_gpu():
    from wispo.settings import SettingsApp

    settings = Mock()
    settings._hw_device_rows = {name: Mock() for name in ("sycl", "auto", "cpu")}
    settings._hw_device_radio_imgs = {name: Mock() for name in settings._hw_device_rows}
    settings._hardware_device = "sycl"
    settings._selected_model_name = TINYASR_MODEL
    SettingsApp._sync_backend_controls(settings)
    settings._hw_device_rows["cpu"].add_css_class.assert_called_with("mic-device-selected")
    settings._hw_device_rows["sycl"].set_sensitive.assert_called_with(False)
    settings._hw_gpu_box.set_sensitive.assert_called_with(False)
    SettingsApp._select_hw_device(settings, "cpu")
    assert settings._hardware_device == "sycl"

    settings._selected_model_name = "distil-small.en"
    SettingsApp._sync_backend_controls(settings)
    settings._hw_device_rows["sycl"].set_sensitive.assert_called_with(True)
    settings._hw_device_rows["sycl"].add_css_class.assert_called_with("mic-device-selected")
    settings._hw_gpu_box.set_sensitive.assert_called_with(True)


def test_language_settings_roundtrip_independent_of_whisper(tmp_path):
    path = tmp_path / "wispo.yaml"
    path.write_text("asr:\n  language: fr\n  device: sycl\n")
    save_user_settings(path, TINYASR_MODEL, [], tinyasr_language="hi",
                       streaming_settings={"tinyasr_live": False, "preview": True})
    cfg = load_config(path)
    assert cfg.asr.model_path == "models/tinyasr/hi-mr-ur.tzf"
    assert not cfg.streaming.tinyasr_live and cfg.streaming.preview
    save_user_settings(path, "distil-small.en", [])
    cfg = load_config(path)
    assert cfg.asr.language == "fr" and cfg.asr.device == "sycl"
    assert cfg.asr.tinyasr_language == "hi"
    save_user_settings(path, TINYASR_MODEL, [], tinyasr_language="auto", tinyasr_candidates=("en", "hi"))
    engine, device = create_engine(load_config(path))
    assert engine.model_path.name == "en-ru-uk.tzf"
    assert engine.language == "auto" and engine.candidates == ("en", "hi")
    assert device.backend == "cpu"


def test_shared_language_download_and_detection_candidates(tmp_path, monkeypatch):
    from wispo.asr.tinyasr import installed_languages

    pack = model_path(TINYASR_MODEL, tmp_path).with_name("hi-mr-ur.tzf")
    pack.parent.mkdir(parents=True)
    pack.with_name(TINYASR_VAD).write_bytes(b"vad")
    data = gzip.compress(b"pack")
    monkeypatch.setitem(models._TINYASR_FILES, pack.name, (len(data), hashlib.sha256(data).hexdigest()))
    with patch("urllib.request.urlopen", return_value=io.BytesIO(data)) as get:
        assert download_model(TINYASR_MODEL, tmp_path, language="hi") == pack
        assert download_model(TINYASR_MODEL, tmp_path, language="ur") == pack
    get.assert_called_once()
    assert models.language_installed("hi-Deva", tmp_path)
    assert not models.language_installed("auto", tmp_path)
    assert set(installed_languages(pack.parent)) == {"hi", "mr", "ur"}


def test_auto_detection_short_recordings_and_leading_silence():
    wav = project_root() / "third_party/whisper.cpp/samples/jfk.wav"
    if not (library_path().is_file() and models.language_installed("en")
            and models.language_installed("auto") and wav.is_file()):
        pytest.skip("Requires TinyASR, TinyLID, English and the sample WAV")
    engine = TinyASREngine(model_path(TINYASR_MODEL), 4, language="auto", candidates=("en", "es"))
    audio = read_wav(wav)
    silence = np.zeros(16000, dtype=np.float32)
    try:
        engine.transcribe_chunk(silence)
        assert engine.finish_stream() == ""
        engine.transcribe_chunk(audio[:40000])
        assert engine.finish_stream()
        assert engine.last_language == "en"
        for _ in range(10):
            assert not engine.transcribe_chunk(silence)
        for i in range(0, audio.size, 480):
            engine.transcribe_chunk(audio[i:i + 480])
        assert engine.finish_stream().lower().count("americans") == 1
        assert engine.last_language == "en"
    finally:
        engine.close()
