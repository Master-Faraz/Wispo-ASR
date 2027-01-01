"""Coordinate GTK, the session bus and the dictation listener.

GTK owns the windows. The listener owns the recognizer and portal session
and handles shortcut, configuration, sleep and shutdown signals in order.
"""

from __future__ import annotations

import logging
import os
import queue
import subprocess
import sys
import threading
import time
from dataclasses import replace
from logging.handlers import RotatingFileHandler

from jeepney import DBusAddress, new_method_call
from jeepney.bus_messages import message_bus
from jeepney.io.blocking import open_dbus_connection

from wispo.config import load_config, project_root
from wispo.desktop import SERVICE_NAME, SERVICE_PATH, install_desktop_entry
from wispo.injection.portal import PortalError, _checked
from wispo.paths import state_dir


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    _configure_log()
    if "--quit" in args:
        return 0 if _call("Quit") else 1
    background = "--background" in args
    if _already_running():
        if not background:
            _call("OpenSettings")
        return 0
    if not os.environ.get("WISPO_ASR_PACKAGED"):
        install_desktop_entry(sys.executable, str(project_root()))
    return _run(background=background)


def _run(*, background: bool = False) -> int:
    from wispo.desktop import APP_ID
    from wispo.settings import SettingsApp, _load_gtk
    from wispo.status import StatusIcon

    gtk = _load_gtk()
    from gi.repository import Gio, GLib

    GLib.set_prgname(APP_ID)
    stop_event = threading.Event()
    wakeup = threading.Event()
    sleep_event = threading.Event()
    reload_queue: queue.Queue = queue.Queue()
    ui: dict = {}

    system_bus = None
    sleep_sub_id = None
    try:
        system_bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)

        def _on_prepare_for_sleep(_conn, _sender, _path, _iface, _sig, params, _user_data):
            about_to_sleep = bool(params.unpack()[0])
            if about_to_sleep:
                logging.info("system is preparing to suspend; pausing listener")
                sleep_event.set()
                wakeup.set()
            else:
                logging.info("system resumed from suspend; re-arming listener")
                sleep_event.clear()

        sleep_sub_id = system_bus.signal_subscribe(
            "org.freedesktop.login1",
            "org.freedesktop.login1.Manager",
            "PrepareForSleep",
            "/org/freedesktop/login1",
            None,
            Gio.DBusSignalFlags.NONE,
            _on_prepare_for_sleep,
            None,
        )
    except Exception:
        logging.warning("could not subscribe to system logind PrepareForSleep signal")

    def request_quit() -> None:
        stop_event.set()
        wakeup.set()
        GLib.idle_add(application.quit)

    def open_settings() -> None:
        def present() -> bool:
            window = ui.get("window")
            if window is not None:
                window.set_visible(True)
                window.unminimize()
                window.present()
            return False

        GLib.idle_add(present)

    status = StatusIcon(on_settings=open_settings, on_quit=request_quit)
    try:
        status.start()
    except RuntimeError as exc:
        logging.error("%s", exc)
        if not background:
            _call("OpenSettings")
        return 0
    except Exception:
        logging.exception("status icon failed")
        status.stop()
        status = None

    from wispo.hud import FloatingPillHUD

    application = gtk.Application(application_id=APP_ID)
    def request_reload(config) -> None:
        reload_queue.put(config)
        wakeup.set()

    settings = SettingsApp(gtk, on_quit=request_quit, on_save_config=request_reload)
    settings.setup.wakeup = wakeup
    hud = FloatingPillHUD(gtk)

    def on_activate(app) -> None:
        window = ui.get("window")
        if window is not None:
            window.set_visible(True)
            window.unminimize()
            window.present()
            return

        window = settings.build(app)
        ui["window"] = window
        app.hold()
        if not background:
            window.present()

    application.connect("activate", on_activate)
    worker = threading.Thread(
        target=_listen,
        args=(stop_event, status, hud, settings, reload_queue, sleep_event, wakeup),
        kwargs={"background": background},
        name="wispo-listen",
    )
    worker.start()
    try:
        application.run([])
    finally:
        stop_event.set()
        wakeup.set()
        if system_bus is not None and sleep_sub_id is not None:
            try:
                system_bus.signal_unsubscribe(sleep_sub_id)
            except Exception:
                pass
        worker.join(timeout=5)
        if status is not None:
            status.stop()
        if hud is not None:
            hud.close()
    return 0


def _can_insert(
    ready: threading.Event | None,
    stop: threading.Event,
    suspended: threading.Event | None,
) -> bool:
    """Wait for the HUD to hide, aborting if the service is shutting down."""
    if ready is not None:
        while not ready.wait(timeout=0.1):
            if stop.is_set() or (suspended is not None and suspended.is_set()):
                return False
    # Final decoding and the GTK callback can both outlive the recording.
    return not stop.is_set() and not (suspended is not None and suspended.is_set())


def _listen(
    stop_event: threading.Event,
    status,
    hud=None,
    settings=None,
    reload_queue: queue.Queue | None = None,
    sleep_event: threading.Event | None = None,
    wakeup: threading.Event | None = None,
    *,
    background: bool = False,
) -> None:
    from gi.repository import GLib

    from wispo.application import Partial, TranscriptionApp
    from wispo.cli import _inject_final
    from wispo.hotkey.linux import HoldChord, OverviewKey
    from wispo.injection.portal import PortalKeyboard
    from wispo.models import language_installed
    from wispo.processing.dictionary import DictionaryProcessor

    setup = settings.setup if settings is not None else None
    recovery = settings.recovery if settings is not None else None
    retry = trial = None

    def finish() -> None:
        GLib.idle_add(_quit_gtk)

    def request_keyboard() -> None:
        try:
            keyboard.open()
        except (PortalError, OSError, EOFError):
            granted = False
            logging.warning("Keyboard permission unavailable. Retrying on insertion.")
        else:
            granted = True
        if setup is not None:
            setup.access = granted
            settings._idle(setup.refresh_access)

    def recover(text):
        setup.access = None
        recovery.offer(text)

    config = load_config()
    app = TranscriptionApp(config)
    keyboard = PortalKeyboard()
    dictionary = DictionaryProcessor(config.dictionary)
    overview = OverviewKey()
    hold = None
    recording = False
    try:
        hotkey_keys = {k.lower() for k in config.hotkey.keys}
        # Only suppress GNOME's overlay key if the user specifically chose the bare Super key alone.
        # Copilot key and combo chords do not trigger GNOME's overview, so touching system settings
        # is unnecessary and disables the user's Super key in Ubuntu.
        if hotkey_keys == {"super"}:
            try:
                overview.start()
            except (OSError, subprocess.CalledProcessError):
                logging.exception("could not move the overview key aside")
                overview = None
        else:
            overview = None
        if status is not None:
            status.set_state("processing")
        if settings is not None:
            settings.set_loading_progress(20, "Loading TinyASR", "CPU")
        try:
            app.load_model(warmup=True)
        except (OSError, RuntimeError) as exc:
            app.engine.close()
            logging.warning("TinyASR unavailable at startup (%s)", type(exc).__name__)
            if settings is not None:
                settings.set_loading_progress(0, "Download a language pack in General", "")
                settings._idle(settings._status_label.set_text, str(exc))
        else:
            if config.asr.automatic_paragraphs and not app.config.asr.automatic_paragraphs:
                if settings is not None:
                    settings._idle(settings.restore_settings, config, app.config)
                config = app.config
            if settings is not None:
                settings.set_model_loaded(app.engine.system_info())
            # On a hidden launch, let the first insertion request portal access.
            if not background and (setup is None or not setup.active):
                request_keyboard()

        hold = HoldChord(config.hotkey.keys)
        hold.wakeup = wakeup
        hold.start()
        if status is not None:
            status.set_state("idle")
        logging.info("ready")
        while not stop_event.is_set():
            try:
                if sleep_event is not None and sleep_event.is_set():
                    retry = trial = None
                    if setup is not None:
                        settings._idle(recovery.clear)
                        setup.access = None
                        settings._idle(setup.refresh_access)
                    if recording:
                        try:
                            app.stop_recording(discard=True)
                        except Exception as exc:
                            logging.warning("Could not discard recording (%s)", type(exc).__name__)
                        recording = False
                        if status is not None:
                            status.set_state("idle")
                        if hud is not None:
                            hud.finish()
                    keyboard.close()
                    was_loaded = app.engine.loaded
                    try:
                        app.capture.stop()
                    except Exception as exc:
                        logging.warning("Could not stop capture (%s)", type(exc).__name__)
                    try:
                        app.engine.close()
                    except Exception as exc:
                        logging.warning("Could not release recognizer (%s)", type(exc).__name__)
                    if hold is not None:
                        hold.reset()
                    while sleep_event.is_set() and not stop_event.is_set():
                        time.sleep(0.1)
                    if hold is not None:
                        hold.reset()
                    if stop_event.is_set():
                        break
                    if was_loaded:
                        logging.info("system resumed from suspend; reinitializing ASR engine")
                        try:
                            app.reload_model(config)
                            if settings is not None:
                                settings.set_model_loaded(app.engine.system_info())
                            logging.info("ASR engine reinitialized successfully")
                        except Exception:
                            logging.exception("failed to reinitialize ASR engine after resume")
                    logging.info("resumed from system suspend; listener ready")
                    continue

                # Each item is a complete snapshot. Apply only the newest one
                # so a recording keeps the language and rules it started with.
                if reload_queue is not None and not recording and not reload_queue.empty():
                    pending_cfg = None
                    while not reload_queue.empty():
                        try:
                            pending_cfg = reload_queue.get_nowait()
                        except queue.Empty:
                            break
                    if pending_cfg is not None:
                        new_config = pending_cfg

                        if new_config.dictionary != config.dictionary:
                            dictionary = DictionaryProcessor(new_config.dictionary)
                            logging.info("dictionary updated (%d entries)", len(new_config.dictionary))

                        if new_config.vad != config.vad:
                            app.update_vad(
                                rms_threshold=new_config.vad.rms_threshold,
                                noise_multiplier=new_config.vad.noise_multiplier,
                                hangover_ms=new_config.vad.hangover_ms,
                                highpass_hz=new_config.vad.highpass_hz,
                            )
                            logging.info("VAD parameters updated")

                        if new_config.audio.device != config.audio.device:
                            try:
                                app.update_audio_device(new_config.audio.device)
                                logging.info("audio input device updated to %s", new_config.audio.device)
                            except Exception:
                                logging.exception("failed to update audio input device")
                                new_config = replace(new_config, audio=config.audio)

                        new_chord = tuple(k.lower() for k in new_config.hotkey.keys)
                        old_chord = tuple(k.lower() for k in config.hotkey.keys)
                        if new_chord != old_chord:
                            try:
                                replacement = HoldChord(new_config.hotkey.keys)
                                replacement.wakeup = wakeup
                                # Keep the current binding alive if the new one cannot open a keyboard.
                                replacement.start()
                                hold.stop()
                                hold = replacement
                                new_hotkey_keys = set(new_chord)
                                old_hotkey_keys = set(old_chord)
                                needs_overview = new_hotkey_keys == {"super"}
                                had_overview = old_hotkey_keys == {"super"}
                                if needs_overview and not had_overview:
                                    if overview is None:
                                        overview = OverviewKey()
                                    try:
                                        overview.start()
                                    except Exception:
                                        overview = None
                                elif not needs_overview and had_overview:
                                    if overview is not None:
                                        try:
                                            overview.stop()
                                        except Exception as exc:
                                            logging.warning("Could not restore overview key (%s)", type(exc).__name__)
                                        overview = None
                                logging.info("hotkey updated")
                            except (RuntimeError, OSError):
                                logging.warning("shortcut unavailable, retaining previous shortcut")
                                new_config = replace(new_config, hotkey=config.hotkey)

                        if not app.engine.loaded and not language_installed(new_config.asr.tinyasr_language):
                            # Other preferences can be saved before the first pack is installed.
                            if settings is not None:
                                settings.set_loading_progress(0, "Download a language pack in General", "")
                        elif (not app.engine.loaded or new_config.asr != config.asr
                              or new_config.asr.use_tinypar != app.engine.automatic_paragraphs):
                            if status is not None:
                                status.set_state("processing")
                            try:
                                def _report_progress(pct: int, title: str, subtitle: str) -> None:
                                    if settings is not None:
                                        settings.set_loading_progress(pct, title, subtitle)

                                first_load = not app.engine.loaded
                                app.reload_model(new_config, on_progress=_report_progress)
                                if first_load and (setup is None or not setup.active):
                                    request_keyboard()
                                if settings is not None:
                                    settings.set_model_loaded(app.engine.system_info())
                                logging.info("language pack reloaded")
                            except Exception as exc:
                                logging.warning("language pack reload failed (%s)", type(exc).__name__)
                                new_config = replace(new_config, asr=config.asr)
                                if settings is not None:
                                    if app.engine.loaded:
                                        settings.set_model_loaded(app.engine.system_info())
                                    else:
                                        settings.set_loading_progress(0, "Load failed", "Select another model")
                            finally:
                                if status is not None:
                                    status.set_state("idle")
                        elif settings is not None and settings._engine_state != "ready":
                            # Rapid edits may have returned to the active ASR
                            # settings before the listener drained the queue.
                            settings.set_model_loaded(app.engine.system_info())

                        if settings is not None and pending_cfg != new_config:
                            settings._idle(settings.restore_settings, pending_cfg, new_config)
                        app.config = config = new_config
                if setup is not None and not recording and setup.access_requested.is_set():
                    setup.access_requested.clear()
                    request_keyboard()
                    continue

                if retry is not None:
                    # A retry is a separate user gesture. Wait for key-up so
                    # Ctrl/Super are no longer held when typing starts.
                    if hold.held.is_set():
                        stop_event.wait(0.03)
                        continue
                    text = recovery.take_retry(retry)
                    retry = None
                    try:
                        if text and not setup.active and _can_insert(None, stop_event, sleep_event):
                            _inject_final(keyboard, text, on_failure=recover)
                    finally:
                        text = ""
                    continue

                if app.engine.loaded and hold.held.is_set():
                    if not recording:
                        if recovery is not None:
                            retry = recovery.armed_version()
                            if retry is not None:
                                continue
                        trial = setup.trial if setup is not None else None
                        if setup is not None and setup.active and trial is None:
                            stop_event.wait(0.05)
                            continue
                        logging.info("hotkey down: recording started")
                        app.start_recording()
                        recording = True
                        if status is not None:
                            status.set_state("recording")
                        if hud is not None:
                            hud.start_listening()
                    live = config.streaming.tinyasr_live
                    event = app.read_once(force_speech=True, transcribe=live)
                    if hud is not None:
                        hud.set_audio_level(app.last_audio_level)
                        if live and config.streaming.preview and isinstance(event, Partial):
                            hud.set_preview(event.text)
                    event = None
                elif recording:
                    released = time.perf_counter()
                    logging.info("hotkey up: stopping recording and finalizing")
                    if status is not None:
                        status.set_state("processing")
                    # Let GTK restore focus while the listener decodes the tail.
                    ready = hud.finish(wait_hide=False) if hud is not None else None
                    text = app.stop_recording()
                    recording = False
                    decoded = time.perf_counter()
                    if status is not None:
                        status.set_state("idle")
                    try:
                        if not _can_insert(ready, stop_event, sleep_event):
                            continue
                        if trial is not None:
                            # Never inject a practice recording, even if the
                            # user left the guide while decoding was underway.
                            settings._idle(setup.preview, trial, dictionary.process(text))
                            trial = None
                            continue
                        if setup is not None and setup.active:
                            continue
                        inserting = time.perf_counter()
                        success = _inject_final(keyboard, text, dictionary, on_failure=recover if recovery else None)
                        if success and settings is not None:
                            setup.access = True
                            settings.last_timings = tuple(round((t - released) * 1000) for t in (
                                decoded, inserting, time.perf_counter()
                            ))
                    finally:
                        text = ""
                else:
                    # A pending signal stays set until this turn consumes it,
                    # including a press that races the check above.
                    if wakeup is not None:
                        wakeup.wait()
                        wakeup.clear()
                    elif app.engine.loaded:
                        hold.held.wait(timeout=0.25)
                    else:
                        stop_event.wait(0.25)
            except Exception as exc:
                logging.error("recording cycle failed (%s)", type(exc).__name__)
                if trial is not None:
                    settings._idle(setup.preview, trial, "Couldn’t transcribe. Check your microphone and try again.")
                    trial = None
                if recording:
                    try:
                        app.stop_recording(discard=True)
                    except Exception as exc:
                        logging.warning("Could not discard recording (%s)", type(exc).__name__)
                    recording = False
                if status is not None:
                    status.set_state("idle")
                if hud is not None:
                    hud.finish()
                time.sleep(0.2)
    except (PortalError, RuntimeError, OSError) as exc:
        logging.error("listener unavailable (%s)", type(exc).__name__)
        if settings is not None:
            setup.shortcut_error = True
            settings._idle(setup.refresh_access)
            settings._idle(settings._status_label.set_text, "Check keyboard access and restart Wispo ASR.")
            stop_event.wait()
    except KeyboardInterrupt:
        return
    finally:
        if recording:
            app.stop_recording(discard=True)
        if hud is not None:
            hud.finish(wait_hide=False)
        if hold is not None:
            hold.stop()
        app.capture.stop()
        app.engine.close()
        if overview is not None:
            overview.stop()
        keyboard.close()
        finish()


def _quit_gtk() -> None:
    from gi.repository import Gtk

    app = Gtk.Application.get_default()
    if app is not None:
        app.quit()


def _already_running() -> bool:
    conn = open_dbus_connection(bus="SESSION")
    try:
        reply = _checked(conn, message_bus.NameHasOwner(SERVICE_NAME), timeout=2)
    except PortalError:
        return False
    finally:
        conn.close()
    return bool(reply[0])


def _call(method: str) -> bool:
    conn = open_dbus_connection(bus="SESSION")
    try:
        address = DBusAddress(SERVICE_PATH, bus_name=SERVICE_NAME, interface=SERVICE_NAME)
        _checked(conn, new_method_call(address, method), timeout=2)
        return True
    except PortalError:
        logging.error("Wispo ASR is not running")
        return False
    finally:
        conn.close()


def _configure_log() -> None:
    folder = state_dir()
    handlers: list[logging.Handler] = [RotatingFileHandler(
        folder / "service.log", maxBytes=1024 * 1024, backupCount=3, encoding="utf-8"
    )]
    if sys.stderr.isatty():
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)


if __name__ == "__main__":
    raise SystemExit(main())
