from wispo.config import config_path, load_config, project_root
from wispo.models import model_spec


def test_repo_config_matches_selected_model():
    config = load_config(project_root() / "wispo.yaml")
    spec = model_spec(config.asr.model)
    assert config.asr.backend == spec.backend
    assert config.asr.model_path == str(spec.path_for_language(config.asr.tinyasr_language))
    assert config.audio.sample_rate == 16000
    assert config.audio.channels == 1
    assert config.streaming.chunk_ms == 1000
    assert config.asr.device == "auto"


def test_packaged_data_directory_uses_a_writable_settings_copy(monkeypatch, tmp_path):
    data_dir = tmp_path / "wispo-data"
    monkeypatch.setenv("WISPO_DATA_DIR", str(data_dir))

    target = config_path(create=True)

    assert target == data_dir / "wispo.yaml"
    assert target.is_file()
    assert load_config() == load_config(project_root() / "wispo.yaml")
