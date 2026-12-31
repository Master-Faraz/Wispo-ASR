from dataclasses import replace
from unittest.mock import Mock, patch

import numpy as np
import pytest

from wispo.application import TranscriptionApp
from wispo.config import Config, StreamingConfig, VadConfig


@pytest.fixture
def recording():
    with patch("wispo.application.resolve_mic"), patch("wispo.application.AudioCapture"):
        app = TranscriptionApp(Config())
        app.engine = Mock()
        app.engine.transcribe_chunk.return_value = ""
        app.capture.drain.return_value = []
        app._audio_warmed = True
        yield app


def test_capture_stops_before_decoding_and_pending_frames_are_included(recording):
    app = recording
    app.config = Config(streaming=StreamingConfig(tinyasr_live=False))
    frame = np.full(4800, 0.25, dtype=np.float32)
    app.start_recording()
    app.capture.read.return_value = frame
    app.capture.drain.side_effect = [[], [frame]]
    app.read_once(force_speech=True, transcribe=False)

    def decode(samples):
        app.capture.stop.assert_called_once()
        assert samples.dtype == np.int16
        assert len(samples) == 9600
        assert np.all(samples == 8192)
        assert np.shares_memory(samples, app._utterance)
        return "one phrase"

    app.engine.finalize.side_effect = decode
    assert app.stop_recording() == "one phrase"
    assert not app._pcm and not app._recording
    app.engine.close.assert_not_called()


def test_filter_preserves_words_across_pauses_and_keeps_one_session(recording):
    app = recording
    app.config = Config(vad=VadConfig(filter_pauses=True, highpass_hz=0, hangover_ms=30))
    app.update_vad(.01, 1., 30, 0.)
    voice = np.full(480, .4, dtype=np.float32)
    noise = np.full(480, .002, dtype=np.float32)
    app.start_recording()
    app.capture.read.side_effect = [noise] * 12 + [voice] + [noise] * 21 + [voice]
    for _ in range(35):
        app.read_once(force_speech=True)
    app.engine.finish_stream.assert_not_called()
    app.engine.finish_stream.return_value = "both words"
    assert app.stop_recording() == "both words"
    app.engine.finish_stream.assert_called_once()
    sent = np.concatenate([call.args[0] for call in app.engine.transcribe_chunk.call_args_list])
    assert len(sent) == 33 * 480  # 10 frames of pre-roll, 2 words, 21 frames of pause
    assert np.count_nonzero(sent == voice[0]) == 960
    assert np.count_nonzero(sent == 0) == 10 * 480


@pytest.mark.parametrize("live", [True, False])
def test_filter_quiet_audio_and_cleanup_on_failure(recording, live):
    app = recording
    app.config = Config(vad=VadConfig(filter_pauses=True))
    app.start_recording()
    app.capture.read.return_value = np.zeros(480, dtype=np.float32)
    app.read_once(force_speech=True, transcribe=live)
    assert app.stop_recording() == ""
    app.engine.finish_stream.assert_not_called()
    app.engine.finalize.assert_not_called()
    app.start_recording()
    app.capture.drain.side_effect = RuntimeError("device unavailable")
    with pytest.raises(RuntimeError):
        app.stop_recording()
    assert not app._pcm and not app._recording
    assert len(app.preroll) == 0


def test_thread_change_reuses_engine(recording):
    app = recording
    app.engine.language = "en"
    new_config = replace(app.config, asr=replace(app.config.asr, threads=2))
    with patch("wispo.application.create_engine") as create:
        app.reload_model(new_config)
    create.assert_not_called()
    app.engine.set_threads.assert_called_once_with(2)
    app.engine.close.assert_not_called()
    assert app.config == new_config


def test_paragraph_toggle_reuses_loaded_engine(recording, monkeypatch):
    monkeypatch.setattr("wispo.config.tinypar_installed", lambda: True)
    app = recording
    app.engine.language = "en"
    app.engine.automatic_paragraphs = False
    app.config = replace(app.config, asr=replace(app.config.asr, automatic_paragraphs=False))
    config = replace(app.config, asr=replace(app.config.asr, automatic_paragraphs=True))
    app.reload_model(config)
    app.engine.set_automatic_paragraphs.assert_called_once_with(True)
    app.engine.close.assert_not_called()
    assert app.config == config


def test_discard_aborts_without_final_inference(recording):
    app = recording
    app.start_recording()
    app.capture.read.return_value = np.ones(480, dtype=np.float32)
    app.read_once(force_speech=True)
    assert app.stop_recording(discard=True) == ""
    app.engine.finish_stream.assert_not_called()
    app.engine.finalize.assert_not_called()
    app.engine.stop.assert_called_once()
    assert not app._recording


def test_log_rotation_is_bounded(tmp_path, monkeypatch):
    from wispo import service

    monkeypatch.setattr(service, "state_dir", lambda: tmp_path)
    with patch("wispo.service.logging.basicConfig") as configure:
        service._configure_log()
    handler = configure.call_args.kwargs["handlers"][0]
    try:
        assert handler.maxBytes == 1024 * 1024
        assert handler.backupCount == 3
    finally:
        handler.close()


@pytest.mark.parametrize("live", [True, False])
@pytest.mark.parametrize("enabled", [True, False])
def test_only_final_text_uses_detected_language_for_formatting(recording, live, enabled):
    app = recording
    app.config = Config(streaming=StreamingConfig(tinyasr_live=live, smart_formatting=enabled))
    app.engine.last_language = "es"
    raw = "hola coma mundo\n\nUna nueva línea"
    app.engine.finish_stream.return_value = app.engine.finalize.return_value = raw
    app.engine.transcribe_chunk.return_value = raw
    app.capture.read.return_value = np.full(6400, 0.25, dtype=np.float32)
    app.start_recording()
    event = app.read_once(force_speech=True, transcribe=live)
    if live:
        assert event.text == raw
    assert app.stop_recording() == ("Hola, mundo\n\nUna nueva línea" if enabled else raw)
