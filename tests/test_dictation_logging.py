import logging
import sys
from unittest.mock import Mock, patch

from wispo.cli import _inject_final
from wispo.config import Config, DictionaryEntry
from wispo.injection.portal import PortalError
from wispo.processing.dictionary import DictionaryProcessor
from wispo.service import _listen


def test_service_types_dictionary_result_without_logging_dictation(caplog, capsys):
    config = Config(dictionary=(DictionaryEntry("private phrase", "private replacement"),))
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
        _listen(stop, status=None)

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
