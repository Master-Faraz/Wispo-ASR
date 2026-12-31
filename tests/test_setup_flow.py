from unittest.mock import Mock, patch

import pytest

from wispo.config import config_path, load_config
from wispo.settings import SettingsApp


def test_first_run_survives_theme_change_and_only_completes_on_finish(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    settings = SettingsApp(Mock())
    assert settings.setup.active
    assert settings._config.theme == "light"
    assert settings._config.asr.tinyasr_language == "en"
    assert settings._config.asr.automatic_paragraphs
    assert settings._config.streaming.tinyasr_live
    assert settings._config.streaming.preview
    settings._refresh_theme = Mock()
    settings._hardware_threads = 1
    settings._choose_theme(Mock(get_active=lambda: True), "dark")
    assert load_config().theme == "dark"
    assert load_config().asr.threads == 4
    resumed = SettingsApp(Mock())
    assert resumed.setup.active
    resumed.setup.leave = Mock()
    resumed.setup.finish()
    resumed.setup.leave.assert_called_once()
    assert not SettingsApp(Mock()).setup.active
    assert load_config().theme == "dark"


def test_preexisting_settings_skip_setup_and_keep_language(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = config_path()
    path.parent.mkdir()
    path.write_text("asr: {tinyasr_language: hi}")
    settings = SettingsApp(Mock())
    assert not settings.setup.active
    assert settings._config.asr.tinyasr_language == "hi"


def test_saved_opt_out_survives_setup(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = config_path()
    path.parent.mkdir()
    path.write_text("asr: {automatic_paragraphs: false}\nstreaming: {tinyasr_live: false, preview: false}")
    config = SettingsApp(Mock())._config
    assert not config.asr.automatic_paragraphs
    assert not config.streaming.tinyasr_live
    assert not config.streaming.preview


@pytest.fixture
def welcome(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    s = SettingsApp(Mock())
    s.setup.show = Mock()
    s.setup.next = Mock()
    s.setup.skip = Mock()
    s.setup.notice = Mock()
    s._tiny_code = Mock(return_value="en")
    s._tiny_dropdown = Mock()
    s._tiny_download = Mock()
    s._tiny_download_bar = Mock()
    s._tiny_choices = Mock()
    s._tiny_info = Mock()
    s._paragraphs = Mock()
    s._paragraphs.get_active.return_value = True
    s._paragraph_download = Mock()
    s._validated_language = Mock(return_value=("en", ()))
    s._flush_autosave = Mock(return_value=True)
    s._schedule_save = Mock()
    s._show_transient_status = Mock()
    s._idle = lambda fn, *args: fn(*args)
    return s


def test_continue_downloads_once_then_saves_and_advances(welcome):
    s = welcome
    with patch("wispo.settings.threading.Thread") as thread, patch("wispo.settings.download_model") as download:
        s.setup.advance()
        s.setup.advance()
        thread.assert_called_once()
        s.setup.show.assert_not_called()
        s.setup.next.set_sensitive.assert_called_with(False)
        thread.call_args.kwargs["target"]()
    download.assert_called_once()
    assert download.call_args.kwargs["include_tinypar"]
    assert download.call_args.kwargs["language"] == "en"
    s._flush_autosave.assert_called_once()
    s.setup.show.assert_called_once_with(1)
    s.setup.next.set_sensitive.assert_called_with(True)
    assert not s._download_cancel_events


@pytest.mark.parametrize("cancel", [False, True])
def test_failed_or_cancelled_download_allows_retry(welcome, cancel):
    s = welcome
    with patch("wispo.settings.threading.Thread") as thread, patch("wispo.settings.download_model") as download:
        s.setup.advance()
        if cancel:
            s._download_tiny_pack(s._tiny_download)
            assert s._download_cancel_events["tinyasr-pack"].is_set()
        else:
            download.side_effect = OSError("offline")
        thread.call_args.kwargs["target"]()
        s.setup.show.assert_not_called()
        assert not s._download_cancel_events
        s.setup.next.set_sensitive.assert_called_with(True)
        s.setup.advance()
        assert thread.call_count == 2


def test_continue_offline_validates_selection_and_save(welcome):
    s = welcome
    s._pack_download_size = Mock(return_value=0)
    s._download_tiny_pack = Mock()
    s._tiny_code.return_value = "auto"
    s.setup.advance()
    s.setup.show.assert_not_called()
    s._tiny_code.return_value = "en"
    s._flush_autosave.return_value = False
    s.setup.advance()
    s.setup.show.assert_not_called()
    s._flush_autosave.return_value = True
    s.setup.advance()
    s.setup.show.assert_called_once_with(1)
    s._download_tiny_pack.assert_not_called()


def test_practice_requires_loaded_engine_and_rejects_old_results(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    settings = SettingsApp(Mock())
    flow = settings.setup
    flow.result = Mock()
    flow.step = 2
    flow.refresh_engine()
    assert flow.trial is None
    settings._engine_state = "ready"
    flow.refresh_engine()
    first = flow.trial
    assert first is not None
    flow.clear_trial()
    flow.refresh_engine()
    flow.result.reset_mock()
    flow.preview(first, "late result")
    flow.result.set_text.assert_not_called()
    flow.preview(flow.trial, "current")
    flow.result.set_text.assert_called_once_with("current")
