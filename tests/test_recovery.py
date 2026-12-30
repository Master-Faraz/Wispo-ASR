from unittest.mock import Mock

from wispo.cli import _inject_final
from wispo.config import DictionaryEntry
from wispo.processing.dictionary import DictionaryProcessor
from wispo.recovery import Recovery


def test_only_last_phrase_can_be_retried_once(caplog):
    keyboard = Mock()
    keyboard.insert.side_effect = RuntimeError("private")
    recovery = Recovery(Mock())
    recovery.offer("older")
    old = recovery._version
    recovery._arm(old)
    dictionary = DictionaryProcessor([DictionaryEntry("name", "private")])
    assert not _inject_final(keyboard, "name", dictionary, on_failure=recovery.offer)
    assert "private" not in caplog.text
    assert recovery.armed_version() is None
    recovery.clear(old)
    recovery._arm(old)
    assert not recovery.take_retry(old)
    current = recovery._version
    recovery._arm(current)
    assert recovery.armed_version() == current
    assert recovery.take_retry(current) == "private"
    assert not recovery.take_retry(current)
    assert not recovery._text


def test_delayed_or_dismissed_recovery_is_unavailable(monkeypatch):
    clock = Mock(return_value=10)
    monkeypatch.setattr("wispo.recovery.time.monotonic", clock)
    recovery = Recovery(Mock())
    recovery.offer("temporary")
    version = recovery._version
    recovery._arm(version)
    clock.return_value += 60
    assert recovery.armed_version() is None
    assert not recovery.take_retry(version)
    recovery.clear(version)
    assert not recovery._text
    recovery.offer("next")
    recovery.clear()
    recovery._arm(recovery._version)
    assert recovery.armed_version() is None
