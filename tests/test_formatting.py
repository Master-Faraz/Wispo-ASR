from dataclasses import replace

import pytest

from wispo.config import Config, StreamingConfig, load_config, save_user_settings
from wispo.processing.formatting import format_spoken


@pytest.mark.parametrize("language, speech, expected", [
    ("en", "hello new paragraph how are you", "Hello.\n\nHow are you?"),
    ("en", "Faraz at Gmail dot com.", "faraz@gmail.com"),
    ("en", "Faraz at gmail.com.", "faraz@gmail.com"),
    ("en", "Faraz at gmail.com", "faraz@gmail.com"),
    ("en", "Email Faraz at Gmail.com.", "Email faraz@gmail.com."),
    ("en", "Faraz.Ali at example dot co.uk", "faraz.ali@example.co.uk"),
    ("en", "Meet Faraz at noon.", "Meet Faraz at noon."),
    ("en", "Email joe dot smith at example dot co dot uk", "Email joe.smith@example.co.uk"),
    ("en", "open bracket hello close bracket", "(hello)"),
    ("en", "ready question mark", "Ready?"),
    ("en", "really? New line yes!", "really? New line yes!"),
    ("en", "ready question mark\n\nhello comma world\nNext", "Ready?\n\nHello, world\nNext"),
    ("en", "hello, comma world full stop", "Hello, world."),
    ("en", "new line", "new line"),
    ("hi", "नई लाइन और नई पंक्ति", "नई लाइन और नई पंक्ति"),
    ("en", "a period of time", "a period of time"),
    ("en", "a new linegraph", "a new linegraph"),
    ("hi", "नमस्ते नया पैराग्राफ आप कैसे हैं प्रश्न चिह्न", "नमस्ते।\n\nआप कैसे हैं?"),
    ("es", "hola coma mundo nueva línea adiós", "Hola, mundo nueva línea adiós"),
    ("auto", "new line", "new line"),
    ("fr", "new line", "new line"),
])
def test_spoken_formatting(language, speech, expected):
    assert format_spoken(speech, language) == expected


def test_preferences_preserve_legacy_language_and_round_trip(tmp_path, monkeypatch):
    path = tmp_path / "settings.yaml"
    monkeypatch.setattr("wispo.config.config_path", lambda: path)
    defaults = load_config()
    assert defaults.theme == "light" and defaults.asr.tinyasr_language == "en"
    assert not defaults.streaming.smart_formatting
    path.write_text("asr:\n  tinyasr_language: es\n")
    existing = load_config()
    assert existing.setup_complete and existing.asr.tinyasr_language == "es"
    for theme in ("dark", "system", "light"):
        updated = replace(existing, theme=theme, setup_complete=False,
                          streaming=StreamingConfig(smart_formatting=True))
        save_user_settings(updated)
        assert load_config() == updated


def test_invalid_preferences_are_rejected():
    with pytest.raises(ValueError):
        Config(theme="unknown")
    with pytest.raises(ValueError):
        Config(setup_complete="false")
    with pytest.raises(ValueError):
        StreamingConfig(smart_formatting="false")
