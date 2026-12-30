"""Local UTF-8 dictionary exchange. Import merges new phrases into the draft."""

import json
import tempfile
from dataclasses import asdict
from pathlib import Path

from wispo.config import DictionaryEntry


def merge_rules(path: Path, current: list[DictionaryEntry]) -> list[DictionaryEntry]:
    items = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(items, list):
        raise TypeError("Expected a list of rules")
    result = list(current)
    known = {entry.phrase.casefold() for entry in current}
    for item in items:
        if not isinstance(item, dict) or item.keys() - {"phrase", "replacement", "enabled"}:
            raise ValueError("Invalid rule")
        phrase = item.get("phrase")
        replacement = item.get("replacement")
        enabled = item.get("enabled", True)
        if not isinstance(phrase, str) or not phrase.strip() or not isinstance(replacement, str) or type(enabled) is not bool:
            raise ValueError("Invalid phrase, replacement or status")
        key = phrase.strip().casefold()
        if key not in known:
            result.append(DictionaryEntry(phrase.strip(), replacement, enabled))
            known.add(key)
    return result


def export_rules(path: Path, entries: list[DictionaryEntry]) -> None:
    data = json.dumps([asdict(entry) for entry in entries], ensure_ascii=False, indent=2)
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / "dictionary.json"
        tmp.write_text(data + "\n", encoding="utf-8")
        tmp.chmod(0o600)
        tmp.replace(path)
