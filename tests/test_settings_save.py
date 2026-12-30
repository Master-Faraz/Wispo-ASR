from wispo.config import (
    AsrConfig,
    AudioConfig,
    Config,
    DictionaryEntry,
    HotkeyConfig,
    StreamingConfig,
    config_path,
    load_config,
    save_user_settings,
)


def test_save_private_settings_and_dictionary(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    original = tmp_path / "wispo/wispo.yaml"
    original.parent.mkdir()
    original.write_text("old settings")
    config = Config(
        audio=AudioConfig(device="pipewire"),
        asr=AsrConfig(threads=2, tinyasr_language="auto", tinyasr_candidates=("hi", "es")),
        hotkey=HotkeyConfig(("alt", "space")),
        streaming=StreamingConfig(tinyasr_live=False, preview=True),
        dictionary=(DictionaryEntry("sample", "नमस्ते"),),
    )
    save_user_settings(config)
    assert load_config() == config
    assert "नमस्ते" in config_path().read_text()
    assert config_path().stat().st_mode & 0o777 == 0o600
    assert original.read_text() == "old settings"
    save_user_settings(Config())
    assert load_config() == Config()
    assert "नमस्ते" not in config_path().read_text()
