from unittest.mock import Mock

from wispo.config import config_path, load_config
from wispo.settings import SettingsApp


def test_first_run_survives_theme_change_and_only_completes_on_finish(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    settings = SettingsApp(Mock())
    assert settings.setup.active
    assert settings._config.theme == "light"
    assert settings._config.asr.tinyasr_language == "en"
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
