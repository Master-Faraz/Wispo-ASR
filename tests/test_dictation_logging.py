import logging
import sys
from unittest.mock import Mock, patch

import pytest

from wispo.application import Partial
from wispo.cli import _inject_final
from wispo.config import Config, DictionaryEntry, StreamingConfig
from wispo.injection.portal import PortalError
from wispo.processing.dictionary import DictionaryProcessor
from wispo.service import _listen


@pytest.mark.parametrize("live, preview", [
    (False, True), (False, False), (True, False), (True, True),
])
def test_service_types_dictionary_result_without_logging_dictation(caplog, capsys, live, preview):
    config = Config(
        streaming=StreamingConfig(tinyasr_live=live, preview=preview),
        dictionary=(DictionaryEntry("private phrase", "private replacement"),),
    )
    hud = Mock()
    stop = Mock()
    stop.is_set.side_effect = [False, False, True]
    with (
        caplog.at_level(logging.DEBUG),
        patch.dict(sys.modules, {"gi.repository": Mock()}),
        patch("wispo.service.load_config", return_value=config),
        patch("wispo.application.TranscriptionApp") as app,
        patch("wispo.hotkey.linux.HoldChord") as hold,
        patch("wispo.injection.portal.PortalKeyboard") as keyboard,
    ):
        app.return_value.engine.model_path.is_file.return_value = False
        app.return_value.engine.loaded = True
        app.return_value.stop_recording.return_value = "private phrase"
        hold.return_value.held.is_set.side_effect = [True, False]
        app.return_value.read_once.return_value = Partial("private draft", "", "private draft", 1, 0.1)
        _listen(stop, status=None, hud=hud)

    app.return_value.read_once.assert_called_once_with(force_speech=True, transcribe=live)
    if live and preview:
        hud.set_preview.assert_called_once_with("private draft")
    else:
        hud.set_preview.assert_not_called()

    keyboard.return_value.insert.assert_called_once_with("private replacement")
    assert "text injected successfully" in caplog.text
    output = capsys.readouterr()
    assert "private" not in caplog.text + output.out + output.err


def test_injection_error_does_not_echo_dictation(caplog):
    keyboard = Mock()
    keyboard.insert.side_effect = PortalError("private content")
    _inject_final(keyboard, "private content", DictionaryProcessor(()))
    assert "PortalError" in caplog.text
    assert "private content" not in caplog.text


def test_suspend_discards_recording_resets_hotkey_and_resumes(caplog):
    sleep = Mock()
    sleep.is_set.side_effect = [False, True, False, False, False]
    stop = Mock()
    stop.is_set.side_effect = [False, False, False, False, False, True]
    with (
        patch.dict(sys.modules, {"gi.repository": Mock()}),
        patch("wispo.service.load_config", return_value=Config()),
        patch("wispo.application.TranscriptionApp") as factory,
        patch("wispo.hotkey.linux.HoldChord") as hold,
        patch("wispo.injection.portal.PortalKeyboard") as keyboard,
    ):
        app = factory.return_value
        app.engine.loaded = True
        app.stop_recording.side_effect = ["discarded phrase", "after resume"]
        hold.return_value.held.is_set.side_effect = [True, True, False]
        _listen(stop, status=None, sleep_event=sleep)
    assert hold.return_value.reset.call_count == 2
    assert app.start_recording.call_count == 2
    app.reload_model.assert_called_once_with(Config())
    keyboard.return_value.insert.assert_called_once_with("after resume")
    assert "discarded phrase" not in caplog.text


def test_unexpected_injection_exception_does_not_leak_text(caplog, capsys):
    stop = Mock()
    stop.is_set.side_effect = [False, False, True]
    with (
        patch.dict(sys.modules, {"gi.repository": Mock()}),
        patch("wispo.service.load_config", return_value=Config()),
        patch("wispo.application.TranscriptionApp") as factory,
        patch("wispo.hotkey.linux.HoldChord") as hold,
        patch("wispo.injection.portal.PortalKeyboard") as keyboard,
    ):
        factory.return_value.stop_recording.return_value = "private text"
        hold.return_value.held.is_set.side_effect = [True, False]
        keyboard.return_value.insert.side_effect = RuntimeError("private clipboard")
        _listen(stop, status=None)
    keyboard.return_value.insert.assert_called_once_with("private text")
    assert "RuntimeError" in caplog.text
    out = capsys.readouterr()
    assert "private" not in caplog.text + out.err + out.out


def test_save_during_recording_reloads_only_after_release():
    import queue
    from wispo.config import AsrConfig

    config = Config()
    pending = Config(asr=AsrConfig(tinyasr_language="es"))
    updates = queue.Queue()
    stop = Mock()
    stop.is_set.side_effect = [False, False, False, True]
    with (
        patch.dict(sys.modules, {"gi.repository": Mock()}),
        patch("wispo.service.load_config", return_value=config),
        patch("wispo.application.TranscriptionApp") as factory,
        patch("wispo.hotkey.linux.HoldChord") as hold,
        patch("wispo.injection.portal.PortalKeyboard") as keyboard,
    ):
        app = factory.return_value
        app.engine.loaded = True
        hold.return_value.held.is_set.side_effect = [True, False, False]
        app.read_once.side_effect = lambda **kwargs: updates.put(pending)
        app.stop_recording.return_value = "first"
        app.reload_model.side_effect = lambda *args, **kw: keyboard.return_value.insert.assert_called_once_with("first")
        _listen(stop, status=None, reload_queue=updates)
    assert app.reload_model.call_args.args == (pending,)
    assert app.config == pending
