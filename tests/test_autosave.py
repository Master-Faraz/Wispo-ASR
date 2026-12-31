import sys
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from wispo.config import Config, DictionaryEntry, load_config, save_user_settings
from wispo.settings import SettingsApp


def toggle(active):
    button = Mock()
    button.get_active.return_value = active
    return button


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_user_settings(Config())
    s = SettingsApp(Mock(), on_save_config=Mock())
    s._footer = Mock()
    s._tiny_live = toggle(True)
    s._tiny_preview = toggle(True)
    s._formatting = toggle(False)
    s._paragraphs = toggle(True)
    s._filter_pauses = toggle(False)
    s._autostart = toggle(False)
    s._startup_background = toggle(False)
    s._tiny_code = Mock(return_value="en")
    s._show_transient_status = Mock()
    s.set_loading_progress = Mock()
    s._engine_state = "ready"
    monkeypatch.setattr("wispo.settings.tinyasr_library_path", lambda: tmp_path / "libtinyasr.so")
    (tmp_path / "libtinyasr.so").touch()
    monkeypatch.setattr("wispo.settings.language_installed", lambda code: code != "hi")
    return s


def test_slider_edits_schedule_one_nonrepeating_save(settings, monkeypatch):
    timers = Mock()
    timers.timeout_add.side_effect = [1, 2, 3]
    monkeypatch.setitem(sys.modules, "gi.repository", SimpleNamespace(GLib=timers))
    scale = Mock()
    for value in (3, 1, 2):
        scale.get_value.return_value = value
        settings._on_hw_threads_changed(scale)
    assert load_config().asr.threads == 4
    assert [call.args[0] for call in timers.source_remove.call_args_list] == [1, 2]
    assert timers.timeout_add.call_args.args[1]() is False
    assert settings._autosave_id is None
    assert load_config().asr.threads == 2
    settings._on_save_config.assert_called_once_with(load_config())


def test_close_flushes_changes_and_cancels_timer(settings, monkeypatch):
    timers = Mock()
    monkeypatch.setitem(sys.modules, "gi.repository", SimpleNamespace(GLib=timers))
    settings._tiny_preview = toggle(False)
    settings._schedule_save()
    settings._on_window_close_request()
    timers.source_remove.assert_called_once_with(timers.timeout_add.return_value)
    assert not load_config().streaming.preview
    assert settings._flush_autosave()
    settings._on_save_config.assert_called_once_with(load_config())


@pytest.mark.parametrize("code", ["hi", "auto"])
def test_invalid_language_keeps_working_pack_and_saves_other_edits(settings, code):
    settings._tiny_code.return_value = code
    settings._tiny_checks = {"en": toggle(False)}
    settings._dictionary_entries_list.append(DictionaryEntry("one", "two"))
    settings._formatting = toggle(True)
    assert settings._save_settings()
    saved = load_config()
    assert saved.asr.tinyasr_language == "en" and settings._language_notice
    assert saved.streaming.smart_formatting and saved.dictionary[0].replacement == "two"
    settings._on_save_config.assert_called_once_with(saved)
    settings.set_loading_progress.assert_not_called()
    settings._tiny_code.return_value = "es"
    assert settings._save_settings()
    assert load_config().asr.tinyasr_language == "es" and not settings._language_notice


def test_automatic_paragraphs_save_independently(settings):
    assert load_config().asr.automatic_paragraphs
    settings._paragraphs = toggle(False)
    assert settings._save_settings()
    saved = load_config()
    assert not saved.asr.automatic_paragraphs and not saved.streaming.smart_formatting
    settings._on_save_config.assert_called_once_with(saved)


def test_default_pack_download_loads_once_without_rewriting_settings(settings):
    settings._pack_needs_load = True
    with patch("wispo.settings.save_user_settings") as write, patch("wispo.settings.set_autostart") as startup:
        assert settings._save_settings()
        assert settings._save_settings()
        write.assert_not_called()
        startup.assert_not_called()
    settings._on_save_config.assert_called_once_with(load_config())


def test_failed_save_is_visible_and_retried_before_exit(settings):
    settings._selected_audio_device = "default"
    with patch("wispo.settings.save_user_settings", side_effect=PermissionError):
        assert not settings._save_settings()
    assert settings._save_error
    assert load_config().audio.device == settings._config.audio.device == "auto"
    settings._on_save_config.assert_not_called()
    assert settings._flush_autosave()
    assert not settings._save_error and load_config().audio.device == "default"


def test_rollback_does_not_overwrite_a_newer_shortcut_edit(settings):
    original = settings._config
    settings._hotkey_keys = ("rightctrl",)
    assert settings._save_settings()
    requested = load_config()
    settings._config = replace(requested, theme="dark")
    settings._hotkey_keys = ("alt", "space")
    settings.restore_settings(requested, original)
    assert settings._hotkey_keys == ("alt", "space")
    assert load_config() == replace(original, theme="dark")
    assert settings._save_settings()
    assert load_config().hotkey.keys == ("alt", "space")


def test_startup_changes_only_update_the_desktop_entry(settings):
    settings._autostart = toggle(True)
    with patch("wispo.settings.save_user_settings") as write, patch("wispo.settings.set_autostart") as startup:
        assert settings._save_settings()
        assert settings._save_settings()
        startup.assert_called_once_with(True, background=False)
        settings._startup_background = toggle(True)
        assert settings._save_settings()
        startup.assert_called_with(True, background=True)
        settings._autostart = toggle(False)
        assert settings._save_settings()
        startup.assert_called_with(False, background=False)
        assert startup.call_count == 3
        write.assert_not_called()
    settings._on_save_config.assert_not_called()


def test_background_startup_failure_can_be_retried(settings):
    settings._autostart = toggle(True)
    settings._startup_background = toggle(True)
    with patch("wispo.settings.set_autostart", side_effect=PermissionError):
        assert not settings._save_settings()
    assert settings._saved_autostart == (False, False)
    assert settings._flush_autosave()
    assert settings._saved_autostart == (True, True)
    assert SettingsApp(Mock())._saved_autostart == (True, True)
