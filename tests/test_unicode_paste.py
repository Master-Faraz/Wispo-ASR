from unittest.mock import Mock, call, patch

import pytest

from wispo.injection import clipboard
from wispo.injection.keymap import KEY_LEFTCTRL, KEY_V
from wispo.injection.portal import PortalError, PortalKeyboard


SAMPLE = "मेरा नाम फ़राज़ अली अहमद है। Is this the new model?"


@pytest.fixture
def keyboard(tmp_path):
    keyboard = PortalKeyboard(tmp_path / "token", key_gap_s=0)
    keyboard._session = "/session"
    keyboard._conn = Mock()
    keyboard._notify = Mock()
    return keyboard


@pytest.fixture
def selection(monkeypatch):
    with patch.object(clipboard.subprocess, "Popen") as process:
        owner = process.return_value.__enter__.return_value
        owner.poll.return_value = None
        monkeypatch.setattr(clipboard.time, "sleep", Mock())
        monkeypatch.setattr(clipboard, "_read", Mock(side_effect=[
            b"text/plain;charset=utf-8\ntext/plain\n", b"previous\n", SAMPLE.encode(),
        ]))
        monkeypatch.setattr(clipboard, "_restore", Mock())
        yield owner


def test_hindi_mixed_phrase_is_pasted_once_and_previous_text_restored(keyboard, selection):
    keyboard.insert(SAMPLE)
    selection.stdin.write.assert_called_once_with(SAMPLE.encode())
    assert keyboard._notify.call_args_list == [
        call(KEY_LEFTCTRL, 1), call(KEY_V, 1), call(KEY_V, 0), call(KEY_LEFTCTRL, 0),
    ]
    clipboard._restore.assert_called_once_with(("text/plain;charset=utf-8", b"previous\n"))


def test_english_does_not_access_clipboard(keyboard):
    with patch("wispo.injection.portal.paste_text") as paste:
        keyboard.insert("Hello!")
    paste.assert_not_called()
    assert keyboard._notify.called


def test_paste_keeps_a_newer_user_copy(selection):
    clipboard.paste_text(SAMPLE, lambda: setattr(selection.poll, "return_value", 0))
    clipboard._restore.assert_not_called()


def test_failed_paste_releases_keys_restores_clipboard_and_never_retries(keyboard, selection):
    keyboard.close = Mock()
    keyboard._notify.side_effect = [None, PortalError("denied"), None, None]
    with pytest.raises(PortalError):
        keyboard.insert(SAMPLE)
    assert keyboard._notify.call_args_list[-2:] == [call(KEY_V, 0), call(KEY_LEFTCTRL, 0)]
    keyboard.close.assert_called_once()
    clipboard._restore.assert_called_once()
    selection.stdin.write.assert_called_once()


def test_unavailable_or_unverified_clipboard_never_types_hex(keyboard, selection):
    clipboard._read.side_effect = [FileNotFoundError(), b"", b"wrong clipboard"]
    for _ in range(2):
        with pytest.raises(PortalError):
            keyboard.insert(SAMPLE)
    keyboard._notify.assert_not_called()
    clipboard._restore.assert_called_once_with(None)


def test_unknown_clipboard_format_is_left_alone(keyboard, selection):
    clipboard._read.side_effect = [b"application/custom"]
    with pytest.raises(PortalError):
        keyboard.insert(SAMPLE)
    selection.stdin.write.assert_not_called()
    keyboard._notify.assert_not_called()
    clipboard._restore.assert_not_called()


def test_key_pacing_accounts_for_portal_round_trips(keyboard, monkeypatch):
    clock = [0.0]

    def advance(duration):
        clock[0] += duration

    keyboard.key_gap_s = 0.002
    keyboard._notify.side_effect = lambda *_: advance(0.0006)
    monkeypatch.setattr("wispo.injection.portal.time.monotonic", lambda: clock[0])
    monkeypatch.setattr("wispo.injection.portal.time.sleep", advance)
    keyboard.insert("abc")
    # Three intervals plus the safety release of Shift.
    assert clock[0] == pytest.approx(3 * 0.002 + 0.0006)


def test_multiline_uses_one_paste_instead_of_return_keys(keyboard):
    with patch("wispo.injection.portal.paste_text") as paste:
        keyboard.insert("one\n\ntwo")
    paste.assert_called_once_with("one\n\ntwo", keyboard._paste_shortcut)
    keyboard._notify.assert_not_called()


def test_partial_ascii_is_never_replayed_automatically(keyboard):
    keyboard.open = Mock()
    keyboard.close = Mock()
    keyboard._notify.side_effect = [None, PortalError("failed"), None]
    with pytest.raises(PortalError):
        keyboard.insert("abc")
    keyboard.close.assert_called_once()
    keyboard.open.assert_not_called()
