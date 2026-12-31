import pytest

from wispo.asr.packs import TINYASR_LID, TINYASR_PAR, TINYASR_VAD
from wispo.config import DictionaryEntry
from wispo.models import language_file
from wispo.pack_dialog import pack_names, required_files
from wispo.processing.dictionary_io import export_rules, merge_rules


def test_shared_packs_protected_by_language_and_candidates():
    assert language_file("en") == language_file("uk")
    assert required_files("en", ()) == {language_file("uk"), TINYASR_VAD}
    assert required_files("auto", ("es", "hi")) == {
        TINYASR_LID, TINYASR_VAD, language_file("es"), language_file("hi")
    }
    assert required_files("auto", ()) == set(pack_names()) - {TINYASR_PAR}
    assert required_files("auto", (), automatic_paragraphs=True) == set(pack_names())


def test_dictionary_round_trip_preserves_existing_rules(tmp_path):
    path = tmp_path / "export.json"
    rules = [DictionaryEntry("HELLO", "नमस्ते"), DictionaryEntry("pi", "π", False)]
    export_rules(path, rules)
    assert path.stat().st_mode & 0o777 == 0o600
    assert merge_rules(path, []) == rules
    current = [DictionaryEntry("hello", "Hi!")]
    assert merge_rules(path, current) == current + rules[1:]
    assert len(current) == 1


def test_import_rejects_invalid_data_without_partial_changes(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('[{"phrase":"sample","replacement":"x"},{"phrase":"missing"}]')
    current = [DictionaryEntry("hello", "Hi!")]
    with pytest.raises(ValueError):
        merge_rules(path, current)
    assert len(current) == 1
