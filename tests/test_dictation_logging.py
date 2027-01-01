import logging
import sys
import threading
from unittest.mock import Mock, patch

import pytest

from wispo.application import Partial
from wispo.cli import _inject_final
from wispo.config import Config, DictionaryEntry, StreamingConfig
from wispo.injection.portal import PortalError
from wispo.processing.dictionary import DictionaryProcessor
from wispo.service import _can_insert, _listen


@pytest.mark.parametrize("live, preview", [
    (False, True), (False, False), (True, False), (True, True),
])
def test_service_types_dictionary_result_without_logging_dictation(caplog, capsys, live, preview):
    config = Config(
        streaming=StreamingConfig(tinyasr_live=live, preview=preview),
        dictionary=(DictionaryEntry("private phrase", "private replacement"),),
    )
    hud = Mock()
    stop = threading.Event()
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
        keyboard.return_value.insert.side_effect = lambda _: stop.set()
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


def test_background_launch_starts_listener_without_keyboard_prompt():
    stop = threading.Event()
    with (
        patch.dict(sys.modules, {"gi.repository": Mock()}),
        patch("wispo.service.load_config", return_value=Config()),
        patch("wispo.application.TranscriptionApp") as app,
        patch("wispo.hotkey.linux.HoldChord") as hold,
        patch("wispo.injection.portal.PortalKeyboard") as keyboard,
    ):
        hold.return_value.held.is_set.side_effect = [True, False]
        app.return_value.stop_recording.return_value = "test"
        keyboard.return_value.insert.side_effect = lambda _: stop.set()
        _listen(stop, status=None, background=True)
    app.return_value.load_model.assert_called_once_with(warmup=True)
    hold.return_value.start.assert_called_once()
    keyboard.return_value.open.assert_not_called()
    keyboard.return_value.insert.assert_called_once_with("test")


def test_injection_error_does_not_echo_dictation(caplog):
    keyboard = Mock()
    keyboard.insert.side_effect = PortalError("private content")
    _inject_final(keyboard, "private content", DictionaryProcessor(()))
    assert "PortalError" in caplog.text
    assert "private content" not in caplog.text


def test_suspend_discards_recording_resets_hotkey_and_resumes(caplog):
    sleep = Mock()
    sleep.is_set.side_effect = [False, True, False, False, False, False]
    stop = threading.Event()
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
        keyboard.return_value.insert.side_effect = lambda _: stop.set()
        _listen(stop, status=None, sleep_event=sleep)
    assert hold.return_value.reset.call_count == 2
    assert app.start_recording.call_count == 2
    app.reload_model.assert_called_once_with(Config())
    keyboard.return_value.insert.assert_called_once_with("after resume")
    assert "discarded phrase" not in caplog.text


def test_unexpected_injection_exception_does_not_leak_text(caplog, capsys):
    stop = threading.Event()
    with (
        patch.dict(sys.modules, {"gi.repository": Mock()}),
        patch("wispo.service.load_config", return_value=Config()),
        patch("wispo.application.TranscriptionApp") as factory,
        patch("wispo.hotkey.linux.HoldChord") as hold,
        patch("wispo.injection.portal.PortalKeyboard") as keyboard,
    ):
        factory.return_value.stop_recording.return_value = "private text"
        hold.return_value.held.is_set.side_effect = [True, False]
        def fail_insert(_):
            stop.set()
            raise RuntimeError("private clipboard")

        keyboard.return_value.insert.side_effect = fail_insert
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
    stop = threading.Event()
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
        def reload_after_insert(*args, **kw):
            stop.set()
            keyboard.return_value.insert.assert_called_once_with("first")

        app.reload_model.side_effect = reload_after_insert
        _listen(stop, status=None, reload_queue=updates)
    assert app.reload_model.call_args.args == (pending,)
    assert app.config == pending


def test_shutdown_during_finalization_discards_result():
    stop = threading.Event()

    def finish():
        stop.set()
        return "do not type"

    with (
        patch.dict(sys.modules, {"gi.repository": Mock()}),
        patch("wispo.service.load_config", return_value=Config()),
        patch("wispo.application.TranscriptionApp") as factory,
        patch("wispo.hotkey.linux.HoldChord") as hold,
        patch("wispo.injection.portal.PortalKeyboard") as keyboard,
    ):
        app = factory.return_value
        app.engine.loaded = True
        app.stop_recording.side_effect = finish
        hold.return_value.held.is_set.side_effect = [True, False]
        _listen(stop, status=None)
    app.engine.close.assert_called_once()
    keyboard.return_value.insert.assert_not_called()


def test_wait_for_delayed_hud_and_cancel_when_suspended():
    ready = Mock()
    ready.wait.side_effect = [False] * 7 + [True]
    stop = threading.Event()
    suspended = threading.Event()
    assert _can_insert(ready, stop, suspended)
    assert ready.wait.call_count == 8
    suspended.set()
    ready.wait.side_effect = [False]
    assert not _can_insert(ready, stop, suspended)
    assert not _can_insert(None, stop, suspended)


@pytest.mark.parametrize("action", ["practice", "exit_during_decode", "retry"])
def test_practice_is_isolated_and_retry_does_not_record_or_reprocess(action):
    from wispo.setup_flow import SetupFlow

    settings = Mock()
    settings._config = Config(
        setup_complete=action == "retry",
        dictionary=(DictionaryEntry("sample", "replacement"),),
    )
    settings._idle.side_effect = lambda fn, *args: fn(*args)
    setup = settings.setup = SetupFlow(settings)
    setup.step = 2
    setup.result = Mock()
    setup.trial = object() if setup.active else None
    recovery = settings.recovery
    recovery.armed_version.return_value = 42 if action == "retry" else None
    recovery.take_retry.return_value = "sample"
    stop = Mock()
    stop.is_set.side_effect = [False, False, False, True]

    def finish():
        if action == "exit_during_decode":
            setup.clear_trial()
            setup.active = False
        return "sample"

    with (
        patch.dict(sys.modules, {"gi.repository": Mock()}),
        patch("wispo.service.load_config", return_value=settings._config),
        patch("wispo.application.TranscriptionApp") as factory,
        patch("wispo.hotkey.linux.HoldChord") as hold,
        patch("wispo.injection.portal.PortalKeyboard") as keyboard,
    ):
        factory.return_value.engine.loaded = True
        factory.return_value.stop_recording.side_effect = finish
        hold.return_value.held.is_set.side_effect = [True, False]
        _listen(stop, status=None, settings=settings)

    if action == "retry":
        factory.return_value.start_recording.assert_not_called()
        recovery.take_retry.assert_called_once_with(42)
        keyboard.return_value.insert.assert_called_once_with("sample")
    else:
        keyboard.return_value.open.assert_not_called()
        keyboard.return_value.insert.assert_not_called()
        setup.result.set_text.assert_called_once_with("replacement" if action == "practice" else "")


def test_settings_saved_before_first_pack_do_not_trigger_failed_reload():
    import queue

    pending = Config(streaming=StreamingConfig(smart_formatting=True))
    updates = queue.Queue()
    updates.put(pending)
    stop = Mock()
    stop.is_set.side_effect = [False, True]
    with (
        patch.dict(sys.modules, {"gi.repository": Mock()}),
        patch("wispo.service.load_config", return_value=Config()),
        patch("wispo.application.TranscriptionApp") as factory,
        patch("wispo.hotkey.linux.HoldChord"),
        patch("wispo.injection.portal.PortalKeyboard"),
        patch("wispo.models.language_installed", return_value=False),
    ):
        app = factory.return_value
        app.engine.loaded = False
        app.load_model.side_effect = FileNotFoundError()
        _listen(stop, status=None, reload_queue=updates)
    assert app.config == pending
    app.reload_model.assert_not_called()
