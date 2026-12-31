import pytest

from wispo.config import Config, config_path, load_config, project_root
from wispo.paths import model_dir


def test_clean_start_ignores_legacy_settings(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WISPO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    (tmp_path / "wispo.yaml").write_text("asr: {threads: 8}")
    assert load_config() == Config() == load_config(project_root() / "wispo.example.yaml")
    assert config_path() == tmp_path / "config/wispo-asr/wispo.yaml"
    assert not config_path().exists()
    assert model_dir() == tmp_path / "data/wispo-asr/models/tinyasr"


@pytest.mark.parametrize("invalid", [
    "asr: {tinyasr_language: unknown}", "asr: {tinyasr_candidates: [bad]}",
    "asr: {automatic_paragraphs: 'false'}",
    "asr: {threads: 0}", "audio: {sample_rate: 8000}", "asr: {typo: true}",
])
def test_invalid_configuration(tmp_path, invalid):
    path = tmp_path / "config.yaml"
    path.write_text(invalid)
    with pytest.raises(ValueError):
        load_config(path)
