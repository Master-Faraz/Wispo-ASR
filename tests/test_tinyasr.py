import gzip
import hashlib
import io
import threading
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pytest

from wispo import models
from wispo.application import TranscriptionApp
from wispo.asr.factory import create_engine
from wispo.asr.packs import LANGUAGES, PACK_FILES, TINYASR_PAR
from wispo.asr.tinyasr import TinyASREngine, library_path
from wispo.audio.sources import MicTarget
from wispo.cli import benchmark_main, read_wav
from wispo.config import AsrConfig, Config, load_config, save_user_settings
from wispo.models import TINYASR_VAD, download_model
from wispo.paths import model_dir
from wispo.thread_benchmark import SAMPLE_WAV


@pytest.fixture
def empty_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))


def test_cpu_only_startup_without_models(empty_storage):
    engine = create_engine(Config())
    assert isinstance(engine, TinyASREngine)
    assert "CPU" in engine.system_info()
    with pytest.raises(FileNotFoundError, match="en-ru-uk"):
        engine.start()
    assert not engine.loaded


def test_download_verifies_decompresses_and_requires_both_files(monkeypatch, empty_storage):
    pack = create_engine(Config()).model_path
    vad = pack.with_name(TINYASR_VAD)
    files = {pack.name: gzip.compress(b"model"), vad.name: gzip.compress(b"silero")}
    monkeypatch.setattr(models, "PACK_FILES", {
        name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in files.items()
    })
    progress = Mock()
    with patch("urllib.request.urlopen", side_effect=[io.BytesIO(data) for data in files.values()]):
        assert download_model(progress=progress) == pack
    size = sum(map(len, files.values()))
    assert progress.call_args.args == (size, size)
    assert pack.read_bytes() == b"model"
    assert vad.read_bytes() == b"silero"
    assert models.language_installed("en")
    vad.unlink()
    assert not models.language_installed("en")
    with patch("urllib.request.urlopen", return_value=io.BytesIO(b"corrupt")):
        with pytest.raises(RuntimeError, match="Checksum"):
            download_model()
    assert list(pack.parent.iterdir()) == [pack]
    with patch("urllib.request.urlopen", return_value=io.BytesIO(files[vad.name])) as get:
        download_model()
    get.assert_called_once()
    assert vad.read_bytes() == b"silero"


def test_cancelled_download_never_publishes_partial_file(empty_storage):
    cancel = threading.Event()
    with patch("urllib.request.urlopen", return_value=io.BytesIO(b"data")):
        with pytest.raises(InterruptedError):
            download_model("en", lambda *_: cancel.set(), cancel)
    assert not list(create_engine(Config()).model_path.parent.iterdir())


def test_tinypar_is_a_separate_verified_download(empty_storage, monkeypatch):
    data = gzip.compress(b"paragraphs")
    monkeypatch.setitem(PACK_FILES, TINYASR_PAR, (len(data), hashlib.sha256(data).hexdigest()))
    with patch("urllib.request.urlopen", side_effect=[io.BytesIO(b"bad"), io.BytesIO(data)]) as get:
        with pytest.raises(RuntimeError, match="Checksum"):
            models.download_tinypar()
        assert not models.tinypar_installed()
        path = models.download_tinypar()
        assert models.download_tinypar() == path
    assert get.call_count == 2
    assert models.tinypar_installed() and path.read_bytes() == b"paragraphs"
    assert list(model_dir().iterdir()) == [path]


def test_existing_language_only_downloads_missing_tinypar(empty_storage, monkeypatch):
    model_dir().mkdir(parents=True)
    for name in ("en-ru-uk.tzf", TINYASR_VAD):
        (model_dir() / name).write_bytes(b"cached")
    data = gzip.compress(b"TPAR")
    monkeypatch.setitem(PACK_FILES, TINYASR_PAR, (len(data), hashlib.sha256(data).hexdigest()))
    assert models.language_download_size("en", include_tinypar=True) == len(data)
    progress = Mock()
    with patch("urllib.request.urlopen", return_value=io.BytesIO(data)) as get:
        download_model("en", include_tinypar=True, progress=progress)
        download_model("en", include_tinypar=True)
    get.assert_called_once()
    assert get.call_args.args[0].full_url.endswith("/tinypar.tpar.gz")
    progress.assert_called_with(len(data), len(data))
    assert models.language_download_size("en", include_tinypar=True) == 0


def test_paragraphs_follow_pack_changes_and_disable_in_place(empty_storage):
    model_dir().mkdir(parents=True)
    (model_dir() / TINYASR_PAR).write_bytes(b"TPAR")
    engine = create_engine(Config())
    lib = engine._lib = Mock()
    lib.tinyasr_load_file.side_effect = [1, 2]
    engine._load_pack(engine.model_path)
    engine._load_pack(model_dir() / "hi-mr-ur.tzf")
    lib.tinyasr_free.assert_called_once_with(1)
    engine.set_automatic_paragraphs(False)
    assert [c.args[:3] for c in lib.tinyasr_set_para.call_args_list] == [
        (1, b"TPAR", 4), (2, b"TPAR", 4), (2, None, 0)
    ]
    assert lib.tinyasr_load_file.call_count == 2
    engine.close()


@pytest.mark.parametrize("data", [None, b"", b"bad"])
def test_optional_pack_failure_keeps_dictation_available(empty_storage, data):
    model_dir().mkdir(parents=True)
    for name in ("en-ru-uk.tzf", TINYASR_VAD):
        (model_dir() / name).write_bytes(b"fixture")
    if data is not None:
        (model_dir() / TINYASR_PAR).write_bytes(data)
    with patch("wispo.application.resolve_mic"), patch("wispo.application.AudioCapture"):
        app = TranscriptionApp(Config(asr=AsrConfig(automatic_paragraphs=True)))
    app.engine.lib_path = app.engine.model_path
    with patch("wispo.asr.tinyasr._bind") as bind:
        lib = bind.return_value
        lib.tinyasr_load_file.side_effect = [1, 2]
        lib.tinyasr_set_para.return_value = 0
        app.load_model(warmup=False)
        assert app.engine.loaded and not app.engine.automatic_paragraphs
        if data:
            lib.tinyasr_free.assert_called_once_with(1)
            assert not app.config.asr.automatic_paragraphs
        else:
            lib.tinyasr_free.assert_not_called()
            assert app.config.asr.automatic_paragraphs
            (model_dir() / TINYASR_PAR).write_bytes(b"TPAR")
            lib.tinyasr_set_para.return_value = 1
            app.reload_model(app.config)
            assert app.engine.automatic_paragraphs
            assert lib.tinyasr_load_file.call_count == 1
        app.engine.close()


def test_failed_reload_keeps_previous_engine(empty_storage):
    with patch("wispo.application.resolve_mic", return_value=MicTarget("default", None, "Test")), \
            patch("wispo.application.AudioCapture"):
        app = TranscriptionApp(Config())
    old = app.engine
    old.close = Mock()
    with pytest.raises(FileNotFoundError):
        app.reload_model(Config(asr=AsrConfig(tinyasr_language="hi")))
    assert app.engine is old and app.config == Config()
    old.close.assert_not_called()


def test_stream_revises_partial_without_repeating_committed_words():
    engine = TinyASREngine(Path("test.tzf"), 1)
    assert engine._events(b'[{"type":"partial","open":[],"tail":[{"text":"Test"}]}]') == "Test"
    assert engine._events(b'[{"type":"partial","open":[{"text":"Testing"}],"tail":[]}]') == "Testing"
    assert engine._events(b'[{"type":"commit","words":[{"text":"Testing"}]}]') == "Testing"
    assert engine._events(b'[{"type":"commit","words":[{"text":"!" ,"join":true}]}]') == "Testing!"
    engine.stop()
    assert engine.committed == engine.partial == ""


def test_tinypar_replaces_commits_and_partial_at_release():
    engine = TinyASREngine(Path("test.tzf"), 1)
    engine._events(b'[{"type":"commit","words":[{"text":"First."}]},'
                   b'{"type":"partial","open":[],"tail":[{"text":"draft"}]}]')
    engine._session = 1
    engine._lib = Mock()
    engine._lib.tinyasr_session_finish.return_value = (
        b'[{"type":"replace","words":[{"text":"First."},{"text":"\\n\\n","join":true},'
        b'{"text":"Second.","join":true},{"text":"\\n","join":true},{"text":"Third.","join":true}]}]'
    )
    assert engine.finish_stream() == "First.\n\nSecond.\nThird."
    assert engine.committed == engine.partial == ""


def test_benchmark_requires_explicit_audio(capsys):
    with pytest.raises(SystemExit) as error:
        benchmark_main([])
    assert error.value.code == 2
    assert "--wav" in capsys.readouterr().err


@pytest.fixture
def english_audio():
    audio = read_wav(SAMPLE_WAV)
    if not library_path().is_file() or not models.language_installed("en"):
        pytest.skip("Requires libtinyasr.so, the base pack and Silero VAD")
    return audio


@pytest.mark.parametrize("live", [False, True])
def test_native_recording_paths_when_installed(live, english_audio):
    audio = english_audio
    with patch("wispo.application.resolve_mic", return_value=MicTarget("default", None, "Test")), \
            patch("wispo.application.AudioCapture"):
        app = TranscriptionApp(Config())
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
                assert text.lower().count("library") == 1
                assert text.lower().rstrip(".").endswith("market together")
            else:
                assert text == ""
    finally:
        app.engine.close()
    assert not app.engine.loaded


def test_long_full_recording_drains_tail_and_reuses_model(english_audio):
    silence = np.zeros(16000, dtype=np.float32)
    blocks = [english_audio, silence] * 6
    with patch("wispo.application.AudioCapture"), patch("wispo.application.resolve_mic"):
        app = TranscriptionApp(Config())
    try:
        app.start_recording()
        app.capture.read.side_effect = blocks[:-2]
        app.capture.drain.side_effect = [[] for _ in blocks[:-2]] + [blocks[-2:]]
        for _ in blocks[:-2]:
            assert app.read_once(force_speech=True, transcribe=False) is None
        assert app.stop_recording().lower().count("library") == 6
        assert app.engine.loaded
    finally:
        app.engine.close()


def test_shared_language_download_and_detection_candidates(empty_storage, monkeypatch):
    from wispo.asr.tinyasr import installed_languages

    pack = create_engine(Config()).model_path.with_name("hi-mr-ur.tzf")
    pack.parent.mkdir(parents=True)
    pack.with_name(TINYASR_VAD).write_bytes(b"vad")
    data = gzip.compress(b"pack")
    monkeypatch.setitem(models.PACK_FILES, pack.name, (len(data), hashlib.sha256(data).hexdigest()))
    with patch("urllib.request.urlopen", return_value=io.BytesIO(data)) as get:
        assert download_model(language="hi") == pack
        assert download_model(language="ur") == pack
    get.assert_called_once()
    assert models.language_installed("hi-Deva")
    assert not models.language_installed("auto")
    assert set(installed_languages(pack.parent)) == {"hi", "mr", "ur"}


def test_auto_detection_short_recordings_and_leading_silence(english_audio):
    if not models.language_installed("auto"):
        pytest.skip("Requires TinyLID")
    engine = TinyASREngine(create_engine(Config()).model_path, 4, language="auto", candidates=("en", "es"))
    audio = english_audio
    silence = np.zeros(16000, dtype=np.float32)
    try:
        engine.transcribe_chunk(silence)
        assert engine.finish_stream() == ""
        # The second sentence fits below the three-second detection threshold.
        engine.transcribe_chunk(audio[48000:88000])
        assert engine.finish_stream()
        assert engine.last_language == "en"
        for _ in range(10):
            assert not engine.transcribe_chunk(silence)
        for i in range(0, audio.size, 480):
            engine.transcribe_chunk(audio[i:i + 480])
        assert engine.finish_stream().lower().count("library") == 1
        assert engine.last_language == "en"
    finally:
        engine.close()


@pytest.mark.parametrize("code", LANGUAGES)
def test_each_language_selects_its_catalog_pack(code, empty_storage):
    _, filename = LANGUAGES[code]
    assert filename in PACK_FILES
    save_user_settings(Config(asr=AsrConfig(tinyasr_language=code)))
    engine = create_engine(load_config())
    assert engine.language == code
    assert engine.model_path == model_dir() / filename


def test_detection_can_start_without_an_english_pack(empty_storage):
    folder = model_dir()
    folder.mkdir(parents=True)
    for filename in ("fr-de.tzf", "hi-mr-ur.tzf", models.TINYASR_LID, TINYASR_VAD):
        (folder / filename).write_bytes(b"fixture")
    engine = create_engine(Config(asr=AsrConfig(tinyasr_language="auto", tinyasr_candidates=("hi",))))
    engine.lib_path = folder / "fr-de.tzf"
    with patch("wispo.asr.tinyasr._bind") as bind:
        bind.return_value.tinylid_set_vad.return_value = 0
        engine.start()
        assert engine.model_path == folder / "hi-mr-ur.tzf"
        assert engine._candidates() == ["hi"]
        engine.close()


def test_only_detector_installed_requests_recognition_pack(empty_storage):
    model_dir().mkdir(parents=True)
    (model_dir() / models.TINYASR_LID).write_bytes(b"detector")
    engine = create_engine(Config(asr=AsrConfig(tinyasr_language="auto")))
    with pytest.raises(FileNotFoundError, match="recognition pack"):
        engine.start()


def test_download_offline_reuse(empty_storage):
    model_dir().mkdir(parents=True)
    for name in ("zh.tzf", TINYASR_VAD):
        (model_dir() / name).write_bytes(b"cached")
    with patch("urllib.request.urlopen", side_effect=AssertionError("network access")):
        assert download_model("zh-Hant") == model_dir() / "zh.tzf"
        assert models.language_installed("zh-Hans")
        assert models.language_download_size("zh-Hant") == 0
