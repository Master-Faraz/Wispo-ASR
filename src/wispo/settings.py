"""Settings window for Wispo ASR.

    uv run python -m wispo.settings

Light utility aesthetic with warm off-white surfaces, hairline dividers,
charcoal keycaps, and vermilion-orange active accents.
"""

from __future__ import annotations

import html
import math
import os
import subprocess
import sys
import threading
import webbrowser
from dataclasses import replace
from pathlib import Path

import numpy as np

from wispo.asr.packs import LANGUAGES, PACK_FILES, TINYASR_PAR
from wispo.asr.tinyasr import installed_languages
from wispo.asr.tinyasr import library_path as tinyasr_library_path
from wispo.audio.capture import AudioCapture
from wispo.audio.vad import EnergyVad
from wispo.metrics import process_rss_mb
from wispo.audio.sources import _node_name, parse_wpctl_sources, resolve_mic
from wispo.config import DictionaryEntry, HotkeyConfig, config_path, load_config, save_user_settings
from wispo.desktop import APP_ID, read_autostart, set_autostart
from wispo.hotkey.linux import capture_chord, format_chord
from wispo.models import (
    download_model, download_tinypar, language_download_size, language_installed, tinypar_installed,
)
from wispo.paths import model_dir
from wispo.processing.dictionary import DictionaryProcessor
from wispo.processing.formatting import format_spoken
from wispo.recovery import Recovery
from wispo.setup_flow import SetupFlow


def pango_esc(text: str) -> str:
    return html.escape(str(text))


def _format_bytes(bytes_count: int) -> str:
    if bytes_count >= 1024 * 1024 * 1024:
        return f"{bytes_count / (1024 ** 3):.2f} GB"
    if bytes_count >= 1024 * 1024:
        return f"{bytes_count / (1024 ** 2):.1f} MB"
    if bytes_count >= 1024:
        return f"{bytes_count / 1024:.0f} KB"
    return f"{bytes_count} B"


SVG_ICONS = {
    "theme_light": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#424249" stroke-width="1.9" stroke-linecap="round">'
        '<circle cx="12" cy="12" r="4.5"/>'
        '<path d="M12 1.5V4m0 16v2.5M1.5 12H4m16 0h2.5M4.6 4.6l1.8 1.8m11.2 11.2 1.8 1.8M4.6 19.4l1.8-1.8M17.6 6.4l1.8-1.8"/>'
        "</svg>"
    ),
    "theme_dark": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#424249" stroke-width="1.9" stroke-linejoin="round">'
        '<path d="M20.8 14.2A9 9 0 0 1 9.8 3.2a9.1 9.1 0 1 0 11 11Z"/>'
        "</svg>"
    ),
    "theme_system": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#424249" stroke-width="1.9" stroke-linecap="round">'
        '<rect x="2" y="3.5" width="20" height="13" rx="2.2"/>'
        '<path d="M12 16.5V21m-4 0h8"/>'
        "</svg>"
    ),
    "win_min": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14" fill="none">'
        '<line x1="2.5" y1="7.5" x2="11.5" y2="7.5" stroke="#2f2f34" stroke-width="1.1" stroke-linecap="round"/>'
        "</svg>"
    ),
    "win_max": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14" fill="none">'
        '<rect x="2.5" y="2.5" width="9" height="9" rx="1.4" stroke="#2f2f34" stroke-width="1.05"/>'
        "</svg>"
    ),
    "win_restore": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14" fill="none">'
        '<rect x="2.5" y="4.5" width="7" height="7" rx="1.1" stroke="#2f2f34" stroke-width="1.05"/>'
        '<path d="M5.5 4.5V3.5C5.5 2.95 5.95 2.5 6.5 2.5H10.5C11.05 2.5 11.5 2.95 11.5 3.5V7.5C11.5 8.05 11.05 8.5 10.5 8.5H9.5" stroke="#2f2f34" stroke-width="1.05" stroke-linecap="round"/>'
        "</svg>"
    ),
    "win_close": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14" fill="none">'
        '<path d="M3 3L11 11M11 3L3 11" stroke="#2f2f34" stroke-width="1.15" stroke-linecap="round"/>'
        "</svg>"
    ),
    "bg_hide": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 16 16" fill="none">'
        '<rect x="2" y="2.5" width="12" height="11" rx="2.2" stroke="#f15a24" stroke-width="1.35"/>'
        '<path d="M5.5 6L9.5 10M9.5 10H6.3M9.5 10V6.8" stroke="#f15a24" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    ),
    "rec_dot": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8" viewBox="0 0 8 8">'
        '<circle cx="4" cy="4" r="3.5" fill="#f15a24"/>'
        "</svg>"
    ),
    "stop_sq": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8" viewBox="0 0 8 8">'
        '<rect x="1" y="1" width="6" height="6" rx="1.2" fill="#ffffff"/>'
        "</svg>"
    ),
    "radio_off": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 20 20">'
        '<circle cx="10" cy="10" r="7.5" fill="#ffffff" stroke="#a6a6ac" stroke-width="1.6"/>'
        "</svg>"
    ),
    "radio_on": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 20 20">'
        '<circle cx="10" cy="10" r="8" fill="#f15a24"/>'
        '<circle cx="10" cy="10" r="3.2" fill="#ffffff"/>'
        "</svg>"
    ),
    "chevron_right": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#6e6e75" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="9 6 15 12 9 18"/>'
        "</svg>"
    ),
    "chevron_down": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#6e6e75" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
        '<polyline points="6 9 12 15 18 9"/>'
        "</svg>"
    ),
    "delete_x": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 14 14" fill="none">'
        '<path d="M3.8 3.8L10.2 10.2M10.2 3.8L3.8 10.2" stroke="#7d7d84" stroke-width="1.5" stroke-linecap="round"/>'
        "</svg>"
    ),
    "external_link": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#7d7d84" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M7 17L17 7"/><path d="M9 7h8v8"/>'
        "</svg>"
    ),
    "github": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#3c3c42" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.403 5.403 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4"/>'
        '<path d="M9 18c-4.51 2-5-2-7-2"/>'
        "</svg>"
    ),
    "bug": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#3c3c42" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="m8 2 1.88 1.88"/><path d="M14.12 3.88 16 2"/><path d="M9 7.13v-1a3.003 3.003 0 1 1 6 0v1"/>'
        '<path d="M12 20c-3.3 0-6-2.7-6-6v-3a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v3c0 3.3-2.7 6-6 6"/>'
        '<path d="M12 20v-9"/><path d="M6 13H2"/><path d="M22 13h-4"/>'
        "</svg>"
    ),
    "sparkles": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#3c3c42" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z"/>'
        "</svg>"
    ),
    "linkedin": (
        '<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#3c3c42" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z"/>'
        '<rect width="4" height="12" x="2" y="9"/><circle cx="4" cy="4" r="2"/>'
        "</svg>"
    ),
}

SHORTCUT_PRESETS = (
    ("copilot", ("copilot",), "Copilot Key"),
    ("rightctrl", ("rightctrl",), "Right Ctrl"),
    ("alt_space", ("alt", "space"), "Alt + Space"),
    ("super_h", ("super", "h"), "Super + H"),
    ("ctrl_super_space", ("ctrl", "super", "space"), "Ctrl + Super + Space"),
)

VAD_PRESETS = (
    ("Quiet", 0.008, 600, 60.0),
    ("Balanced", 0.015, 700, 80.0),
    ("Noisy", 0.035, 850, 120.0),
)

GITHUB_REPO_URL = "https://github.com/Master-Faraz/Wispo-ASR"
GITHUB_BUG_REPORT_URL = f"{GITHUB_REPO_URL}/issues/new"
LINKEDIN_PROFILE_URL = "https://www.linkedin.com/in/master-faraz"


def _load_settings_css() -> str:
    css_path = Path(__file__).resolve().parent / "assets" / "settings.css"
    if css_path.is_file():
        return css_path.read_text(encoding="utf-8")
    return ""


_SETTINGS_CSS = _load_settings_css()


def main(argv: list[str] | None = None) -> int:
    from wispo.service import main as service_main

    return service_main([])


def _load_gtk():
    try:
        import gi
    except ModuleNotFoundError:
        sys.path.append("/usr/lib/python3/dist-packages")
        import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk

    return Gtk


class SettingsApp:
    def __init__(self, gtk, on_quit=None, on_save_config=None) -> None:
        self.gtk = gtk
        self._on_quit = on_quit
        self._on_save_config = on_save_config
        self._config = load_config()
        if not config_path().is_file():
            self._config = replace(self._config, setup_complete=False)
        self.recovery = Recovery(self)
        self.setup = SetupFlow(self)
        self._theme_buttons = {}
        self._hotkey_keys = tuple(self._config.hotkey.keys)
        self._dictionary_entries_list = list(self._config.dictionary)
        self._saved_autostart = read_autostart()

        # Window & shell references
        self.window = None
        self._gtk_app = None
        self._speed_dialog = None
        self._max_btn_icon = None
        self._main_stack = None
        self._footer = None
        self._tab_buttons: dict[str, object] = {}

        # Footer / engine status references
        self._status_label = gtk.Label(xalign=0, ellipsize=3)  # Pango.EllipsizeMode.END
        self._status_dot = None
        self._loading_pbar = None
        self._autosave_id = None
        self._save_error = ""
        self._language_notice = ""
        self._restoring = False
        self._engine_state = "initializing"
        self._engine_title = "Loading Engine..."
        self._engine_sub = ""
        self._engine_info = ""
        self.last_timings = None
        self._loading_percent = 0
        self._transient_status_id: int | None = None

        # General: Trigger
        self._capture_stop = threading.Event()
        self._is_capturing_shortcut = False
        self._ptt_hotkey_box = None
        self._ptt_record_btn = None
        self._ptt_status_lbl = None
        self._ptt_preset_btns: dict[str, object] = {}

        # General: Behavior & Language
        self._tiny_live = None
        self._tiny_preview = None
        self._tiny_codes: list[str] = []
        self._tiny_dropdown = None
        self._tiny_download = None
        self._tiny_download_bar = None
        self._tiny_info = None
        self._tiny_choices = None
        self._tiny_checks: dict[str, object] = {}
        self._download_cancel_events: dict[str, threading.Event] = {}
        self._pack_needs_load = False

        # General: System & Performance
        self._autostart = None
        self._startup_background = None
        self._hardware_threads = int(self._config.asr.threads)
        self._perf_value_lbl = None
        self._perf_chevron = None
        self._perf_revealer = None
        self._hw_threads_scale = None
        self._hw_threads_val_lbl = None

        # Audio: Device & VAD
        self._selected_audio_device = self._config.audio.device
        self._vad_rms_threshold = float(self._config.vad.rms_threshold)
        self._vad_noise_mult = float(self._config.vad.noise_multiplier)
        self._vad_hangover_ms = int(self._config.vad.hangover_ms)
        self._vad_highpass_hz = float(self._config.vad.highpass_hz)

        self._is_testing_mic = False
        self._test_capture: AudioCapture | None = None
        self._test_timer_id: int | None = None
        self._filter_pauses = None
        self._meter_level = 0.0
        self._meter_target = 0.0

        self._devices_list_box = None
        self._mic_radio_indicators: dict[str, object] = {}
        self._test_mic_btn = None
        self._meter_area = None
        self._threshold_lbl = None
        self._test_speech_lbl = None
        self._preset_pills: dict[str, object] = {}
        self._vad_tune_chevron = None
        self._vad_tune_revealer = None
        self._rms_scale = None
        self._rms_val_lbl = None
        self._hangover_scale = None
        self._hangover_val_lbl = None
        self._highpass_scale = None
        self._highpass_val_lbl = None

        # Dictionary
        self._dict_search_query = ""
        self._dict_rules_vbox = None
        self._dict_count_lbl = None
        self._dict_new_phrase_entry = None
        self._dict_new_repl_entry = None
        self._dict_add_feedback = None
        self._dict_test_input = None
        self._dict_test_output = None

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------
    def _svg_paintable(self, name: str, pixel_size: int | None = None):
        from gi.repository import Gdk, GdkPixbuf, Gio, GLib

        svg_data = SVG_ICONS[name].encode("utf-8")
        if hasattr(self.gtk, "Svg"):
            return self.gtk.Svg.new_from_bytes(GLib.Bytes.new(svg_data))

        scale = 2
        display = Gdk.Display.get_default()
        if display is not None:
            monitors = display.get_monitors()
            if monitors and monitors.get_n_items() > 0:
                scale = max(scale, int(math.ceil(monitors.get_item(0).get_scale_factor())))
        size = (pixel_size or 16) * scale
        stream = Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(svg_data))
        pixbuf = GdkPixbuf.Pixbuf.new_from_stream_at_scale(stream, size, size, True, None)
        return Gdk.Texture.new_for_pixbuf(pixbuf)

    def _make_svg(self, name: str, pixel_size: int | None = None):
        img = self.gtk.Image.new_from_paintable(self._svg_paintable(name, pixel_size))
        if name.startswith(("win_", "theme_")) or name in {"github", "bug", "sparkles", "linkedin", "chevron_down", "chevron_right"}:
            img.add_css_class("ink-icon")
        if pixel_size is not None:
            img.set_pixel_size(pixel_size)
        img.set_halign(self.gtk.Align.CENTER)
        img.set_valign(self.gtk.Align.CENTER)
        return img

    def _make_brand_icon(self, pixel_size: int = 28):
        from wispo.desktop import find_logo_path

        logo_path = find_logo_path()
        if logo_path and logo_path.is_file():
            try:
                from gi.repository import Gdk, GdkPixbuf

                scale = 2
                display = Gdk.Display.get_default()
                if display is not None:
                    monitors = display.get_monitors()
                    if monitors and monitors.get_n_items() > 0:
                        scale = max(scale, int(math.ceil(monitors.get_item(0).get_scale_factor())))
                render_size = pixel_size * scale
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    str(logo_path), render_size, render_size, True
                )
                texture = Gdk.Texture.new_for_pixbuf(pixbuf)
                img = self.gtk.Image.new_from_paintable(texture)
                img.set_pixel_size(pixel_size)
                img.set_size_request(pixel_size, pixel_size)
                img.set_halign(self.gtk.Align.CENTER)
                img.set_valign(self.gtk.Align.CENTER)
                img.set_hexpand(False)
                img.set_vexpand(False)
                return img
            except Exception:
                pass
        return self._make_svg("sparkles", pixel_size=pixel_size)

    def _set_svg(self, img, name: str) -> None:
        img.set_from_paintable(self._svg_paintable(name))

    def _hairline(self):
        sep = self.gtk.Box()
        sep.add_css_class("hairline")
        sep.set_hexpand(True)
        return sep

    def _apply_css(self) -> None:
        from gi.repository import Gdk

        self._provider = self.gtk.CssProvider()
        self._desktop = self.gtk.Settings.get_default()
        prop = "gtk-interface-color-scheme" if self._desktop.find_property("gtk-interface-color-scheme") else "gtk-theme-name"
        self._desktop.connect("notify::" + prop, self._refresh_theme)
        self._refresh_theme()
        self.gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), self._provider, self.gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

    def _refresh_theme(self, *_args) -> None:
        theme = self._config.theme
        if theme == "system":
            if self._desktop.find_property("gtk-interface-color-scheme"):
                dark = self._desktop.props.gtk_interface_color_scheme == self.gtk.InterfaceColorScheme.DARK
            else:
                dark = "dark" in self._desktop.props.gtk_theme_name.lower()
        else:
            dark = theme == "dark"
        css = _SETTINGS_CSS
        if dark:
            css += (Path(__file__).parent / "assets/settings-dark.css").read_text(encoding="utf-8")
        self._provider.load_from_data(css.encode("utf-8"))

    def _choose_theme(self, button, theme) -> None:
        if not button.get_active() or theme == self._config.theme:
            return
        # Appearance also works before a language pack is installed.
        updated = replace(self._config, theme=theme)
        try:
            save_user_settings(updated)
        except OSError:
            self._theme_buttons[self._config.theme].set_active(True)
            self._show_transient_status("Could not save appearance.", "error")
            return
        self._config = updated
        self._refresh_theme()

    def _set_dot_state(self, state: str) -> None:
        if self._status_dot is None:
            return
        for cls in ("status-dot-ready", "status-dot-loading", "status-dot-dirty", "status-dot-error"):
            self._status_dot.remove_css_class(cls)
        self._status_dot.add_css_class(f"status-dot-{state}")

    def _show_transient_status(self, message: str, dot_state: str = "ready", timeout_ms: int = 3200) -> None:
        from gi.repository import GLib

        if self._transient_status_id is not None:
            try:
                GLib.source_remove(self._transient_status_id)
            except Exception:
                pass
            self._transient_status_id = None
        self._status_label.set_text(message)
        if self.setup.active:
            self.setup.notice.set_text(message)
        self._set_dot_state(dot_state)

        def _restore():
            self._transient_status_id = None
            if self.setup.active and self.setup.notice.get_text() == message:
                self.setup.notice.set_text(self._save_error or self._language_notice)
            self._refresh_footer_status()
            return False

        self._transient_status_id = GLib.timeout_add(timeout_ms, _restore)

    def _refresh_footer_status(self) -> None:
        if self._transient_status_id is not None:
            return

        if self._save_error:
            self._set_dot_state("error")
            self._status_label.set_text(self._save_error)
        elif self._language_notice:
            self._set_dot_state("dirty")
            self._status_label.set_text(self._language_notice)
        elif self._engine_state == "ready":
            self._set_dot_state("ready")
            self._status_label.set_text("Ready  ⓘ")
        else:
            self._set_dot_state("loading")
            pct = f" · {self._loading_percent}%" if self._loading_percent > 0 else ""
            self._status_label.set_text(f"{self._engine_title}{pct}")

    # -------------------------------------------------------------------------
    # Window Shell
    # -------------------------------------------------------------------------
    def build(self, app):
        from gi.repository import Pango

        gtk = self.gtk
        self._gtk_app = app
        self._apply_css()

        window = gtk.ApplicationWindow(application=app, title="Wispo ASR")
        window.set_icon_name(APP_ID)
        window.set_default_size(530, 660)
        window.set_size_request(460, 480)
        window.set_resizable(True)
        window.set_decorated(False)
        window.add_css_class("wispo-window")
        self.window = window
        app.connect("shutdown", lambda *_: self._flush_autosave())
        app.connect("shutdown", self._close_speed_dialog)

        self._status_label.set_ellipsize(Pango.EllipsizeMode.END)
        self._status_label.set_single_line_mode(True)
        self._status_label.add_css_class("meta-text")

        root = gtk.Box(orientation=gtk.Orientation.VERTICAL)
        root.set_hexpand(True)
        root.set_vexpand(True)

        # 1. Draggable header bar
        header_handle = gtk.WindowHandle()
        header_handle.set_child(self._build_header())
        root.append(header_handle)

        # 2. Horizontal tab bar
        self._tabs = self._build_tab_bar()
        root.append(self._tabs)

        # 3. Page stack
        self._main_stack = gtk.Stack()
        self._main_stack.set_transition_type(gtk.StackTransitionType.CROSSFADE)
        self._main_stack.set_transition_duration(120)
        self._main_stack.set_hexpand(True)
        self._main_stack.set_vexpand(True)

        self._main_stack.add_named(self._build_general_panel(), "general")
        self._main_stack.add_named(self._build_audio_panel(), "audio")
        self._main_stack.add_named(self._build_dictionary_panel(), "dictionary")
        self._main_stack.add_named(self._build_about_panel(), "about")
        root.append(self._main_stack)

        # 4. Ultra-thin loading strip + bottom status bar
        self._loading_pbar = gtk.ProgressBar()
        self._loading_pbar.add_css_class("footer-progress")
        self._loading_pbar.set_fraction(self._loading_percent / 100.0)
        self._loading_pbar.set_visible(self._engine_state != "ready" and self._loading_percent > 0)
        root.append(self._loading_pbar)

        self._footer = self._build_footer()
        root.append(self._footer)
        self.setup.build(root)
        app.connect("shutdown", lambda *_: self.recovery.clear())

        window.connect("close-request", self._on_window_close_request)
        window.connect("notify::maximized", self._on_maximized_notify)
        window.connect("notify::fullscreened", self._on_maximized_notify)
        window.set_child(root)

        self._refresh_footer_status()
        return window

    def _build_header(self):
        gtk = self.gtk
        header = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        header.add_css_class("app-header")

        brand = self._make_brand_icon(pixel_size=28)
        brand.set_valign(gtk.Align.CENTER)
        header.append(brand)

        title = gtk.Label(label="Wispo ASR", xalign=0, hexpand=True)
        title.add_css_class("title-wordmark")
        title.set_valign(gtk.Align.CENTER)
        header.append(title)

        themes = gtk.Box(valign=gtk.Align.CENTER, css_classes=["segmented-group", "theme-picker"])
        for name in ("light", "dark", "system"):
            button = gtk.ToggleButton(css_classes=["seg-btn"])
            button.set_child(self._make_svg(f"theme_{name}", pixel_size=16))
            label = "System theme" if name == "system" else f"{name.title()} mode"
            button.update_property([gtk.AccessibleProperty.LABEL], [label])
            if self._theme_buttons:
                button.set_group(self._theme_buttons["light"])
            button.set_active(self._config.theme == name)
            button.set_tooltip_text("System theme · Follow the desktop" if name == "system" else label)
            button.connect("toggled", self._choose_theme, name)
            self._theme_buttons[name] = button
            themes.append(button)
        header.append(themes)

        controls = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=2)
        controls.set_valign(gtk.Align.CENTER)

        min_btn = gtk.Button()
        min_btn.add_css_class("win-ctrl")
        min_btn.set_child(self._make_svg("win_min"))
        min_btn.set_tooltip_text("Minimize")
        min_btn.set_cursor_from_name("pointer")
        min_btn.connect("clicked", self._on_min_clicked)

        max_btn = gtk.Button()
        max_btn.add_css_class("win-ctrl")
        self._max_btn_icon = self._make_svg("win_max")
        max_btn.set_child(self._max_btn_icon)
        max_btn.set_tooltip_text("Maximize / Restore")
        max_btn.set_cursor_from_name("pointer")
        max_btn.connect("clicked", self._on_max_clicked)

        close_btn = gtk.Button()
        close_btn.add_css_class("win-ctrl")
        close_btn.add_css_class("win-ctrl-close")
        close_btn.set_child(self._make_svg("win_close"))
        close_btn.set_tooltip_text("Quit Wispo ASR and stop listening")
        close_btn.set_cursor_from_name("pointer")
        close_btn.connect("clicked", self._on_quit_clicked)

        controls.append(min_btn)
        controls.append(max_btn)
        controls.append(close_btn)
        header.append(controls)
        return header

    def _build_tab_bar(self):
        gtk = self.gtk
        bar = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=20)
        bar.add_css_class("tab-bar")

        tabs = (
            ("general", "General"),
            ("audio", "Audio"),
            ("dictionary", "Dictionary"),
            ("about", "About"),
        )
        self._tab_buttons.clear()
        for tag, label_text in tabs:
            btn = gtk.Button()
            btn.add_css_class("tab-item")
            if tag == "general":
                btn.add_css_class("tab-active")
            btn.set_cursor_from_name("pointer")

            col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=0)
            lbl = gtk.Label(label=label_text)
            lbl.add_css_class("tab-label")
            col.append(lbl)

            indicator = gtk.Box()
            indicator.add_css_class("tab-indicator")
            indicator.set_halign(gtk.Align.FILL)
            col.append(indicator)

            btn.set_child(col)
            btn.connect("clicked", lambda *_args, t=tag: self._switch_section(t))
            self._tab_buttons[tag] = btn
            bar.append(btn)

        return bar

    def _engine_details(self, popover) -> None:
        gtk = self.gtk
        content = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=8, css_classes=["details-body"])

        def line(text, style="row-sub"):
            content.append(gtk.Label(label=text, xalign=0, css_classes=[style], wrap=True, max_width_chars=46))

        line(self._engine_info if self._engine_state == "ready" else self._engine_title, "section-heading")
        line(f"Wispo memory · {process_rss_mb():.0f} MiB resident, including shared libraries")
        if self.last_timings:
            decode, start, end = self.last_timings
            line("Last dictation · after shortcut release", "row-title")
            line(f"Recognition finished in {decode} ms\nInsertion started at {start} ms and finished at {end} ms")
        line("Run in background keeps dictation ready. Closing the window stops Wispo.")
        line("Multiline text and some languages use a temporary paste. Clipboard history may retain this text.")
        popover.set_child(content)

    def _build_footer(self):
        gtk = self.gtk
        footer = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        footer.add_css_class("footer-bar")

        self._status_dot = gtk.Box()
        self._status_dot.add_css_class("status-dot")
        self._status_dot.add_css_class("status-dot-loading")
        self._status_dot.set_valign(gtk.Align.CENTER)
        details = gtk.MenuButton(css_classes=["engine-details"], hexpand=True)
        details.set_tooltip_text("Engine status, memory and last dictation")
        summary = gtk.Box(spacing=8)
        summary.append(self._status_dot)

        self._status_label.set_hexpand(True)
        self._status_label.set_valign(gtk.Align.CENTER)
        summary.append(self._status_label)
        details.set_child(summary)
        popover = gtk.Popover()
        popover.connect("show", self._engine_details)
        details.set_popover(popover)
        footer.append(details)

        bg_btn = gtk.Button()
        bg_btn.add_css_class("btn-background")
        bg_btn.set_valign(gtk.Align.CENTER)
        bg_btn.set_tooltip_text("Hide window and keep listening in the background")
        bg_btn.set_cursor_from_name("pointer")
        bg_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=6)
        bg_box.set_valign(gtk.Align.CENTER)
        bg_box.append(self._make_svg("bg_hide", pixel_size=14))
        bg_box.append(gtk.Label(label="Run in background"))
        bg_btn.set_child(bg_box)
        bg_btn.connect("clicked", self._on_run_in_background)
        footer.append(bg_btn)

        return footer

    # -------------------------------------------------------------------------
    # Window Actions
    # -------------------------------------------------------------------------
    def _on_maximized_notify(self, window, _pspec) -> None:
        is_max = window.is_maximized() or window.is_fullscreen()
        self._update_maximized_state(is_max)

    def _update_maximized_state(self, is_max: bool) -> None:
        if not self.window:
            return
        if is_max:
            self.window.add_css_class("window-maximized")
        else:
            self.window.remove_css_class("window-maximized")
        if self._max_btn_icon is not None:
            self._set_svg(self._max_btn_icon, "win_restore" if is_max else "win_max")

    def _on_min_clicked(self, *_args) -> None:
        if self.window:
            self.window.minimize()

    def _on_max_clicked(self, *_args) -> None:
        if not self.window:
            return
        if self.window.is_maximized() or self.window.is_fullscreen():
            self.window.unmaximize()
            self._update_maximized_state(False)
        else:
            self.window.maximize()
            self._update_maximized_state(True)

    def _on_run_in_background(self, *_args) -> None:
        self._flush_autosave()
        self._stop_mic_test()
        self._stop_capture()
        if self.setup.active:
            self.setup.leave()
        if self.window:
            self.window.set_visible(False)

    def _on_window_close_request(self, *_args) -> bool:
        self._on_quit_clicked()
        return True

    def _on_quit_clicked(self, *_args) -> None:
        self._flush_autosave()
        for ev in list(self._download_cancel_events.values()):
            ev.set()
        self._stop_mic_test()
        self._stop_capture()
        if self._on_quit:
            self._on_quit()
        if self.window:
            self.window.set_visible(False)
        if self._gtk_app:
            self._gtk_app.quit()

    def _switch_section(self, target_tag: str) -> None:
        if target_tag != "audio" and self._is_testing_mic:
            self._stop_mic_test()
        if target_tag != "general" and self._is_capturing_shortcut:
            self._stop_capture()

        for tag, btn in self._tab_buttons.items():
            if tag == target_tag:
                btn.add_css_class("tab-active")
            else:
                btn.remove_css_class("tab-active")

        if self._main_stack:
            self._main_stack.set_visible_child_name(target_tag)

    # -------------------------------------------------------------------------
    # Engine Status API (called by wispo.service)
    # -------------------------------------------------------------------------
    def set_loading_progress(self, percent: int, title: str = "Loading Engine...", subtitle: str = "") -> None:
        from gi.repository import GLib

        pct = max(0, min(100, int(percent)))
        self._engine_state = "initializing"
        self._engine_title = title
        self._engine_sub = subtitle
        self._loading_percent = pct

        def _update():
            if self._loading_pbar is not None:
                self._loading_pbar.set_fraction(pct / 100.0)
                self._loading_pbar.set_visible(pct > 0)
            self.setup.refresh_engine()
            self._refresh_footer_status()
            return False

        GLib.idle_add(_update)

    def set_model_loaded(self, info: str = "") -> None:
        from gi.repository import GLib

        self._engine_state = "ready"
        self._loading_percent = 100
        self._engine_info = info

        def _update():
            if self._loading_pbar is not None:
                self._loading_pbar.set_visible(False)
            self.setup.refresh_engine()
            self._refresh_footer_status()
            return False

        GLib.idle_add(_update)

    def set_engine_status(self, state: str, title: str, subtitle: str = "") -> None:
        if state == "ready":
            self.set_model_loaded(subtitle)
        elif state == "initializing":
            self.set_loading_progress(10, title, subtitle)

    # -------------------------------------------------------------------------
    # Tab 1: General (Trigger, Behavior, Language, System)
    # -------------------------------------------------------------------------
    def _build_general_panel(self):
        gtk = self.gtk
        scroller = gtk.ScrolledWindow()
        scroller.set_policy(gtk.PolicyType.NEVER, gtk.PolicyType.AUTOMATIC)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)

        body = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=14)
        body.add_css_class("page-body")
        body.set_hexpand(True)

        self._general_scroll = scroller
        body.append(self._build_trigger_section())
        body.append(self._hairline())
        body.append(self._build_behavior_section())
        body.append(self._hairline())
        self._language_slot = gtk.Box(orientation=gtk.Orientation.VERTICAL)
        self._language_slot.append(self._build_language_section())
        body.append(self._language_slot)
        body.append(self._hairline())
        body.append(self._build_system_section())

        scroller.set_child(body)
        return scroller

    def _build_trigger_section(self):
        gtk = self.gtk
        sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=10)

        heading = gtk.Label(label="Trigger", xalign=0)
        heading.add_css_class("section-heading")
        sec.append(heading)

        # Shortcut + keycaps + Reset + Record
        row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)

        lbl = gtk.Label(label="Shortcut", xalign=0)
        lbl.add_css_class("row-title")
        lbl.set_valign(gtk.Align.CENTER)
        row.append(lbl)

        self._ptt_hotkey_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=6)
        self._ptt_hotkey_box.set_valign(gtk.Align.CENTER)
        self._ptt_hotkey_box.set_hexpand(True)
        row.append(self._ptt_hotkey_box)

        reset_btn = gtk.Button(label="Reset")
        reset_btn.add_css_class("btn-pill")
        reset_btn.set_valign(gtk.Align.CENTER)
        reset_btn.set_cursor_from_name("pointer")
        reset_btn.connect("clicked", lambda *_args: self._set_shortcut(("ctrl", "super")))
        row.append(reset_btn)

        record_btn = gtk.Button()
        record_btn.add_css_class("btn-charcoal")
        record_btn.set_valign(gtk.Align.CENTER)
        record_btn.set_cursor_from_name("pointer")
        record_btn.set_child(self._record_btn_content(False))
        record_btn.connect("clicked", self._start_capture)
        self._ptt_record_btn = record_btn
        row.append(record_btn)

        sec.append(row)

        # Quick preset chips (wrapping gracefully at narrow widths)
        flow = gtk.FlowBox()
        flow.set_selection_mode(gtk.SelectionMode.NONE)
        flow.set_homogeneous(False)
        flow.set_column_spacing(6)
        flow.set_row_spacing(6)
        flow.set_min_children_per_line(2)
        flow.set_max_children_per_line(5)

        self._ptt_preset_btns.clear()
        for p_id, p_keys, p_label in SHORTCUT_PRESETS:
            chip = gtk.Button(label=p_label)
            chip.add_css_class("preset-chip")
            chip.set_cursor_from_name("pointer")
            chip.connect("clicked", lambda *_args, k=p_keys: self._set_shortcut(k))
            self._ptt_preset_btns[p_id] = (chip, p_keys)
            flow.append(chip)
        sec.append(flow)

        status_lbl = gtk.Label(xalign=0, wrap=True)
        status_lbl.add_css_class("row-sub")
        status_lbl.set_visible(False)
        self._ptt_status_lbl = status_lbl
        sec.append(status_lbl)

        self._render_hotkey_chips()
        return sec

    def _record_btn_content(self, recording: bool):
        box = self.gtk.Box(orientation=self.gtk.Orientation.HORIZONTAL, spacing=6)
        box.set_valign(self.gtk.Align.CENTER)
        box.append(self._make_svg("stop_sq" if recording else "rec_dot"))
        box.append(self.gtk.Label(label="Stop" if recording else "Record shortcut"))
        return box

    def _render_hotkey_chips(self) -> None:
        gtk = self.gtk
        if self._ptt_hotkey_box is not None:
            while (child := self._ptt_hotkey_box.get_first_child()) is not None:
                self._ptt_hotkey_box.remove(child)

            for i, key in enumerate(self._hotkey_keys):
                if i > 0:
                    plus = gtk.Label(label="+")
                    plus.add_css_class("keycap-plus")
                    plus.set_valign(gtk.Align.CENTER)
                    self._ptt_hotkey_box.append(plus)
                text = key.upper() if key.lower() in ("ctrl", "f23") else format_chord((key,))
                chip = gtk.Label(label=text)
                chip.add_css_class("keycap")
                chip.set_valign(gtk.Align.CENTER)
                self._ptt_hotkey_box.append(chip)

        current = tuple(k.lower() for k in self._hotkey_keys)
        for chip, preset_keys in self._ptt_preset_btns.values():
            if current == preset_keys:
                chip.add_css_class("preset-chip-active")
            else:
                chip.remove_css_class("preset-chip-active")

    def _set_shortcut(self, keys: tuple[str, ...]) -> None:
        self._hotkey_keys = keys
        self._render_hotkey_chips()
        self._ptt_status_lbl.set_visible(False)
        self._schedule_save()

    def _build_behavior_section(self):
        gtk = self.gtk
        sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)

        heading = gtk.Label(label="Behavior", xalign=0)
        heading.add_css_class("section-heading")
        sec.append(heading)

        streaming = self._config.streaming

        row1 = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=12)
        col1 = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t1 = gtk.Label(label="Transcribe while holding shortcut", xalign=0)
        t1.add_css_class("row-title")
        s1 = gtk.Label(label="Turn off to process on release and use less CPU.", xalign=0, wrap=True)
        s1.add_css_class("row-sub")
        col1.append(t1)
        col1.append(s1)
        row1.append(col1)

        self._tiny_live = gtk.Switch(active=streaming.tinyasr_live)
        self._tiny_live.add_css_class("wispo-switch")
        self._tiny_live.set_valign(gtk.Align.CENTER)
        row1.append(self._tiny_live)
        sec.append(row1)

        row2 = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=12)
        t2 = gtk.Label(label="Show draft text in floating HUD", xalign=0, hexpand=True)
        t2.add_css_class("row-title")
        t2.set_valign(gtk.Align.CENTER)
        row2.append(t2)

        self._tiny_preview = gtk.Switch(active=streaming.preview)
        self._tiny_preview.add_css_class("wispo-switch")
        self._tiny_preview.set_valign(gtk.Align.CENTER)
        self._tiny_preview.set_sensitive(streaming.tinyasr_live)
        row2.append(self._tiny_preview)
        sec.append(row2)

        format_row = gtk.Box(spacing=12)
        desc = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        desc.append(gtk.Label(label="Smart text formatting", xalign=0, css_classes=["row-title"]))
        desc.append(gtk.Label(label="Spoken punctuation and “new paragraph” in English, Hindi and Spanish.",
                              xalign=0, wrap=True, css_classes=["row-sub"]))
        format_row.append(desc)
        self._formatting = gtk.Switch(active=streaming.smart_formatting, valign=gtk.Align.CENTER,
                                      css_classes=["wispo-switch"])
        self._formatting.set_tooltip_text(
            "Try “new paragraph”, “question mark” or “faraz at gmail dot com” in Dictionary."
        )
        self._formatting.connect("notify::active", self._schedule_save)
        self._formatting.connect("notify::active", self._update_dict_playground)
        format_row.append(self._formatting)
        sec.append(format_row)

        paragraph_row = gtk.Box(spacing=12)
        details = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        details.append(gtk.Label(label="Automatic paragraphs", xalign=0, css_classes=["row-title"]))
        details.append(gtk.Label(label="TinyPar adds breaks to long dictations (over 300 characters).",
                                 xalign=0, wrap=True, css_classes=["row-sub"]))
        paragraph_row.append(details)
        self._paragraph_download = gtk.Button(valign=gtk.Align.CENTER, css_classes=["btn-pill"])
        self._paragraph_download.set_tooltip_text("Download TinyPar and enable automatic paragraphs")
        self._paragraph_download.connect("clicked", self._download_paragraphs)
        paragraph_row.append(self._paragraph_download)
        self._paragraphs = gtk.Switch(active=self._config.asr.automatic_paragraphs,
                                      valign=gtk.Align.CENTER, css_classes=["wispo-switch"])
        self._paragraphs.set_tooltip_text("Automatic paragraphs")
        self._paragraphs.connect("notify::active", self._schedule_save)
        paragraph_row.append(self._paragraphs)
        self._refresh_paragraphs()
        sec.append(paragraph_row)

        def _on_live_toggled(toggle, _pspec):
            self._tiny_preview.set_sensitive(toggle.get_active())
            self._schedule_save()

        self._tiny_live.connect("notify::active", _on_live_toggled)
        self._tiny_preview.connect("notify::active", self._schedule_save)
        return sec

    def _refresh_paragraphs(self):
        installed = tinypar_installed()
        self._paragraphs.set_visible(installed)
        self._paragraph_download.set_visible(not installed)
        self._paragraph_download.set_label(f"Enable · {_format_bytes(PACK_FILES[TINYASR_PAR][0])}")

    def _download_paragraphs(self, button):
        if self._cancel_download("tinypar", button):
            return
        self._tiny_download.set_sensitive(False)

        def complete(installed):
            self._tiny_download.set_sensitive(True)
            self._refresh_paragraphs()
            if installed:
                self._paragraphs.set_active(True)
                self._pack_needs_load = True
                self._schedule_save()
            self._refresh_tiny_pack()

        self._run_download("tinypar", button, download_tinypar, complete, "TinyPar installed.")

    def _build_language_section(self):
        gtk = self.gtk
        sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=8)

        heading = gtk.Box(spacing=8)
        heading.append(gtk.Label(label="Language", xalign=0, hexpand=True, css_classes=["section-heading"]))
        manage = gtk.Button(label="Manage packs", css_classes=["btn-pill"])
        manage.connect("clicked", self._manage_packs)
        heading.append(manage)
        sec.append(heading)

        row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        lbl = gtk.Label(label="Spoken language", xalign=0, hexpand=True)
        lbl.add_css_class("row-title")
        lbl.set_valign(gtk.Align.CENTER)
        row.append(lbl)

        self._tiny_download = gtk.Button(label="Download")
        self._tiny_download.add_css_class("btn-accent")
        self._tiny_download.set_valign(gtk.Align.CENTER)
        self._tiny_download.set_cursor_from_name("pointer")
        self._tiny_download.connect("clicked", self._download_tiny_pack)
        row.append(self._tiny_download)

        self._tiny_codes = ["auto"] + sorted(LANGUAGES, key=lambda c: LANGUAGES[c][0])
        labels = ["Auto-detect"] + [LANGUAGES[c][0] for c in self._tiny_codes[1:]]
        self._tiny_dropdown = gtk.DropDown.new_from_strings(labels)
        self._tiny_dropdown.add_css_class("wispo-dropdown")
        self._tiny_dropdown.set_expression(
            gtk.PropertyExpression.new(gtk.StringObject, None, "string")
        )
        self._tiny_dropdown.set_search_match_mode(gtk.StringFilterMatchMode.SUBSTRING)
        self._tiny_dropdown.set_enable_search(True)
        self._tiny_dropdown.set_valign(gtk.Align.CENTER)
        selected = self._config.asr.tinyasr_language
        self._tiny_dropdown.set_selected(self._tiny_codes.index(selected if selected in self._tiny_codes else "en"))
        row.append(self._tiny_dropdown)
        sec.append(row)

        self._tiny_info = gtk.Label(xalign=0, wrap=True, css_classes=["row-sub"])
        sec.append(self._tiny_info)

        self._tiny_download_bar = gtk.ProgressBar()
        self._tiny_download_bar.add_css_class("wispo-progress")
        self._tiny_download_bar.set_visible(False)
        sec.append(self._tiny_download_bar)

        self._tiny_choices = gtk.Grid(column_spacing=20, row_spacing=6)
        self._tiny_choices.set_margin_top(2)
        sec.append(self._tiny_choices)
        self._tiny_checks = {}

        self._tiny_dropdown.connect("notify::selected", self._on_language_changed)
        self._refresh_tiny_pack()
        return sec

    def _manage_packs(self, *_args) -> None:
        from wispo.pack_dialog import show_packs

        if self._download_cancel_events or (self._engine_state != "ready" and self._loading_percent > 0):
            self._show_transient_status("Wait for the language pack to finish loading.")
            return
        show_packs(self)

    def _on_language_changed(self, *_args) -> None:
        self._refresh_tiny_pack()
        self._update_dict_playground()
        if self.setup.active and not language_installed(self._tiny_code()):
            return
        self._schedule_save()

    def _tiny_code(self) -> str:
        return self._tiny_codes[self._tiny_dropdown.get_selected()]

    def _pack_download_size(self):
        return language_download_size(self._tiny_code(), include_tinypar=self._paragraphs.get_active())

    def _refresh_tiny_pack(self, *_args) -> None:
        code = self._tiny_code()
        installed = language_installed(code)
        self._tiny_download.set_visible(not installed and not self.setup.active)
        missing = self._pack_download_size()
        size = _format_bytes(missing)
        self._tiny_download.set_label(f"Download {size}")
        auto = code == "auto"
        self._tiny_choices.set_visible(auto)
        if auto:
            enabled = self._config.asr.tinyasr_candidates
            folder = model_dir()
            for candidate in installed_languages(folder):
                if candidate in self._tiny_checks:
                    continue
                index = 0
                while self._tiny_choices.get_child_at(index % 2, index // 2) is not None:
                    index += 1
                check = self.gtk.CheckButton(label=LANGUAGES[candidate][0])
                check.add_css_class("wispo-check")
                check.set_active(not enabled or candidate in enabled)
                check.connect("toggled", self._schedule_save)
                self._tiny_choices.attach(check, index % 2, index // 2, 1, 1)
                self._tiny_checks[candidate] = check
            info = "Select the languages TinyLID may choose from. Keep the list short for best accuracy."
            if not self._tiny_checks:
                info = "Download a spoken language first, then return here to set up auto-detection."
        else:
            _, pack = LANGUAGES[code]
            shared = [label for label, filename in LANGUAGES.values() if filename == pack]
            prefix = "Installed" if installed else "Language pack"
            info = f"{prefix} · {', '.join(shared)}"
        if self.setup.active and missing:
            info += f"\n{size} download"
            if self._paragraphs.get_active() and not tinypar_installed():
                info += " including automatic paragraphs"
        self._tiny_info.set_text(info)

    def _download_tiny_pack(self, button, *, on_installed=None) -> None:
        if self._cancel_download("tinyasr-pack", button):
            self._tiny_info.set_text("Cancelling download…")
            return
        if self._download_cancel_events:
            return
        code = self._tiny_code()
        include_tinypar = self._paragraphs.get_active()
        needs_tinypar = include_tinypar and not tinypar_installed()
        if self.setup.active and self.setup.step == 0:
            self.setup.set_downloading(True)
        button.set_visible(True)
        self._paragraph_download.set_sensitive(False)
        self._tiny_dropdown.set_sensitive(False)
        self._tiny_choices.set_sensitive(False)
        self._tiny_download_bar.set_fraction(0.0)
        self._tiny_download_bar.set_visible(True)
        self._tiny_info.set_text("Starting download…")

        def complete(installed):
            if self.setup.active and self.setup.step == 0:
                self.setup.set_downloading(False)
            self._paragraph_download.set_sensitive(True)
            self._tiny_dropdown.set_sensitive(True)
            self._tiny_choices.set_sensitive(True)
            self._tiny_download_bar.set_visible(False)
            self._refresh_paragraphs()
            self._refresh_tiny_pack()
            if installed or (needs_tinypar and language_installed(code)):
                # A completed speech pack remains usable if TinyPar needs a retry.
                self._pack_needs_load = needs_tinypar or self._engine_state != "ready"
                self._schedule_save()
            if installed and on_installed:
                on_installed()

        def progress(written: int, total: int):
            frac = written / total if total else 0.0
            self._idle(self._update_download_progress, frac)

        def download(cancel_event):
            download_model(language=code, progress=progress, cancel_event=cancel_event,
                           include_tinypar=include_tinypar)

        self._run_download("tinyasr-pack", button, download, complete, "Language pack installed.")

    def _cancel_download(self, key, button):
        if key not in self._download_cancel_events:
            return False
        self._download_cancel_events[key].set()
        button.set_sensitive(False)
        return True

    def _run_download(self, key, button, download, complete, success_message):
        cancel = threading.Event()
        self._download_cancel_events[key] = cancel
        button.set_label("Cancel")

        def done(message, dot_state="ready", installed=False):
            self._download_cancel_events.pop(key, None)
            button.set_sensitive(True)
            if cancel.is_set():
                message, dot_state, installed = "Download cancelled.", "ready", False
            self._show_transient_status(message, dot_state=dot_state)
            complete(installed)
            return False

        def work():
            try:
                download(cancel_event=cancel)
            except InterruptedError:
                self._idle(done, "Download cancelled.", "ready")
            except Exception as exc:
                self._idle(done, f"Download failed: {exc}", "error")
            else:
                self._idle(done, success_message, "ready", True)

        threading.Thread(target=work, name=f"wispo-{key}", daemon=True).start()

    def _update_download_progress(self, fraction: float) -> bool:
        pct = int(fraction * 100)
        self._tiny_download_bar.set_fraction(max(0.0, min(1.0, fraction)))
        self._tiny_info.set_text(f"Downloading pack… {pct}%")
        return False

    def _build_system_section(self):
        gtk = self.gtk
        sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=8)

        heading = gtk.Label(label="System", xalign=0)
        heading.add_css_class("section-heading")
        sec.append(heading)

        enabled, background = self._saved_autostart
        startup_row = gtk.Box(spacing=16)
        self._autostart = gtk.CheckButton(label="Launch Wispo ASR on startup", active=enabled,
                                          css_classes=["wispo-check"])
        startup_row.append(self._autostart)
        self._startup_background = gtk.CheckButton(
            label="Start in background", active=background, visible=enabled,
            hexpand=True, halign=gtk.Align.END, css_classes=["wispo-check"],
        )
        self._startup_background.set_tooltip_text(
            "Keep Settings hidden on startup. Open Wispo ASR from the app menu to show it."
        )
        startup_row.append(self._startup_background)
        sec.append(startup_row)

        def startup_toggled(button):
            self._startup_background.set_visible(button.get_active())
            self._schedule_save()

        self._autostart.connect("toggled", startup_toggled)
        self._startup_background.connect("toggled", self._schedule_save)

        sec.append(self._hairline())

        # Collapsible Performance disclosure row
        num_cores = os.cpu_count() or 1
        self._hardware_threads = min(self._hardware_threads, num_cores)

        disc_btn = gtk.Button()
        disc_btn.add_css_class("disclosure-row")
        disc_btn.set_cursor_from_name("pointer")

        disc_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        perf_lbl = gtk.Label(label="Performance", xalign=0, hexpand=True)
        perf_lbl.add_css_class("row-title")
        disc_row.append(perf_lbl)

        self._perf_value_lbl = gtk.Label(label=self._thread_summary_text())
        self._perf_value_lbl.add_css_class("meta-muted")
        disc_row.append(self._perf_value_lbl)

        self._perf_chevron = self._make_svg("chevron_right")
        disc_row.append(self._perf_chevron)

        disc_btn.set_child(disc_row)
        disc_btn.connect("clicked", self._toggle_perf_panel)
        sec.append(disc_btn)

        revealer = gtk.Revealer()
        revealer.set_transition_type(gtk.RevealerTransitionType.SLIDE_DOWN)
        revealer.set_transition_duration(160)
        revealer.set_reveal_child(False)
        self._perf_revealer = revealer
        revealer.connect("notify::child-revealed", self._scroll_performance)

        perf_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=8)
        perf_box.set_margin_top(2)
        perf_box.set_margin_bottom(4)

        top_line = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = gtk.Label(label="Inference CPU threads", xalign=0, hexpand=True)
        lbl.add_css_class("row-title")
        self._hw_threads_val_lbl = gtk.Label(label=str(self._hardware_threads))
        self._hw_threads_val_lbl.add_css_class("meta-text")
        top_line.append(lbl)
        top_line.append(self._hw_threads_val_lbl)
        perf_box.append(top_line)

        scale = gtk.Scale.new_with_range(gtk.Orientation.HORIZONTAL, 1, max(2, num_cores), 1)
        scale.set_sensitive(num_cores > 1)
        scale.add_css_class("wispo-scale")
        scale.set_value(float(self._hardware_threads))
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.connect("value-changed", self._on_hw_threads_changed)
        self._hw_threads_scale = scale
        perf_box.append(scale)

        foot_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        cores_lbl = gtk.Label(
            label=f"{num_cores} logical cores available. Lower if other apps slow down.",
            xalign=0, wrap=True, hexpand=True,
        )
        cores_lbl.add_css_class("row-sub")
        foot_row.append(cores_lbl)

        test_btn = gtk.Button(label="Test Speed")
        test_btn.add_css_class("btn-pill")
        test_btn.set_valign(gtk.Align.CENTER)
        test_btn.set_cursor_from_name("pointer")
        test_btn.connect("clicked", self._test_speed)
        foot_row.append(test_btn)
        perf_box.append(foot_row)

        revealer.set_child(perf_box)
        sec.append(revealer)
        return sec

    def _thread_summary_text(self) -> str:
        unit = "thread" if self._hardware_threads == 1 else "threads"
        return f"{self._hardware_threads} CPU {unit}"

    def _scroll_performance(self, revealer, *_args) -> None:
        if revealer.get_child_revealed():
            adjustment = self._general_scroll.get_vadjustment()
            self._idle(adjustment.set_value, adjustment.get_upper())

    def _toggle_perf_panel(self, *_args) -> None:
        if self._perf_revealer is None:
            return
        expanded = not self._perf_revealer.get_reveal_child()
        self._perf_revealer.set_reveal_child(expanded)
        if self._perf_chevron is not None:
            self._set_svg(self._perf_chevron, "chevron_down" if expanded else "chevron_right")

    def _on_hw_threads_changed(self, scale) -> None:
        val = int(scale.get_value())
        self._hardware_threads = val
        if self._hw_threads_val_lbl:
            self._hw_threads_val_lbl.set_text(str(val))
        if self._perf_value_lbl:
            self._perf_value_lbl.set_text(self._thread_summary_text())
        self._schedule_save()

    def _test_speed(self, *_args) -> None:
        from wispo.speed_dialog import SpeedDialog

        if self._speed_dialog is None:
            selection = self._validated_language()
            if selection is None:
                return
            language, candidates = selection
            self._speed_dialog = SpeedDialog(
                self.window, language, candidates, self._tiny_live.get_active(),
                self._hardware_threads, self._hw_threads_scale.set_value,
                automatic_paragraphs=self._paragraphs.get_active(),
            )
            self._speed_dialog.window.connect("unrealize", self._close_speed_dialog)
        self._speed_dialog.window.present()

    def _close_speed_dialog(self, *_args) -> None:
        if self._speed_dialog:
            self._speed_dialog.stop()
            self._speed_dialog = None

    # -------------------------------------------------------------------------
    # Tab 2: Audio (Input Device, Level & Detection)
    # -------------------------------------------------------------------------
    def _build_audio_panel(self):
        gtk = self.gtk
        scroller = gtk.ScrolledWindow()
        scroller.set_policy(gtk.PolicyType.NEVER, gtk.PolicyType.AUTOMATIC)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)

        body = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=18)
        body.add_css_class("page-body")
        body.set_hexpand(True)

        self._audio_slot = gtk.Box(orientation=gtk.Orientation.VERTICAL)
        controls = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=16)
        controls.append(self._build_input_device_section())
        controls.append(self._hairline())
        controls.append(self._build_level_section())
        self._audio_slot.append(controls)
        body.append(self._audio_slot)

        scroller.set_child(body)
        return scroller

    def _build_input_device_section(self):
        gtk = self.gtk
        sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=8)

        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        heading = gtk.Label(label="Input Device", xalign=0, hexpand=True)
        heading.add_css_class("section-heading")
        heading.set_valign(gtk.Align.CENTER)
        hdr.append(heading)

        rescan_btn = gtk.Button(label="Rescan")
        rescan_btn.add_css_class("btn-pill")
        rescan_btn.set_valign(gtk.Align.CENTER)
        rescan_btn.set_cursor_from_name("pointer")
        rescan_btn.connect("clicked", lambda *_args: self._render_device_rows())
        hdr.append(rescan_btn)
        sec.append(hdr)

        self._devices_list_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=0)
        self._render_device_rows()
        sec.append(self._devices_list_box)
        return sec

    def _scan_audio_devices(self) -> list[dict]:
        devices = [
            {
                "id": "auto",
                "name": "Auto-Detect Microphone",
                "tooltip": "Automatically selects primary built-in digital mic or active session input",
                "tag": "Recommended",
            },
            {
                "id": "default",
                "name": "PipeWire Session Default",
                "tooltip": "Follows desktop ALSA / PipeWire session default routing",
                "tag": "",
            },
        ]
        try:
            completed = subprocess.run(
                ["wpctl", "status"],
                check=False,
                capture_output=True,
                text=True,
                timeout=2.0,
            )
            sources = parse_wpctl_sources(completed.stdout)
            for sid, desc in sources:
                node = _node_name(sid)
                if node:
                    is_digital = "digital" in desc.lower()
                    tag = "Internal Mic" if is_digital else "Stereo Mic"
                    devices.append({
                        "id": node,
                        "name": desc,
                        "tooltip": f"PipeWire node: {node}",
                        "tag": tag,
                    })
        except Exception:
            pass
        return devices

    def _render_device_rows(self) -> None:
        gtk = self.gtk
        if self._devices_list_box is None:
            return
        while (child := self._devices_list_box.get_first_child()) is not None:
            self._devices_list_box.remove(child)

        self._mic_radio_indicators.clear()
        devices = self._scan_audio_devices()
        for idx, dev in enumerate(devices):
            if idx > 0:
                sep = gtk.Box()
                sep.add_css_class("device-row-sep")
                self._devices_list_box.append(sep)

            dev_id = dev["id"]
            is_selected = self._selected_audio_device == dev_id

            row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
            row.add_css_class("device-row")
            row.set_tooltip_text(dev["tooltip"])

            radio_img = self._make_svg("radio_on" if is_selected else "radio_off")
            radio_img.set_valign(gtk.Align.CENTER)
            row.append(radio_img)
            self._mic_radio_indicators[dev_id] = radio_img

            name_lbl = gtk.Label(label=dev["name"], xalign=0, hexpand=True, ellipsize=3)
            name_lbl.add_css_class("row-title-strong" if is_selected else "row-title")
            name_lbl.set_valign(gtk.Align.CENTER)
            row.append(name_lbl)

            if dev["tag"]:
                tag_lbl = gtk.Label(label=dev["tag"], xalign=1)
                tag_lbl.add_css_class("meta-muted")
                tag_lbl.set_valign(gtk.Align.CENTER)
                row.append(tag_lbl)

            click = gtk.GestureClick()
            click.connect("released", lambda _g, _n, _x, _y, d=dev_id: self._select_audio_device(d))
            row.add_controller(click)
            row.set_cursor_from_name("pointer")
            self._devices_list_box.append(row)

    def _select_audio_device(self, dev_id: str) -> None:
        self._selected_audio_device = dev_id
        self._render_device_rows()

        if self._is_testing_mic:
            self._stop_mic_test()
            self._start_mic_test()

        self._schedule_save()

    def _build_level_section(self):
        gtk = self.gtk
        sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)

        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        heading = gtk.Label(label="Level & Detection", xalign=0, hexpand=True)
        heading.add_css_class("section-heading")
        heading.set_valign(gtk.Align.CENTER)
        hdr.append(heading)

        test_btn = gtk.Button(label="Test Mic")
        test_btn.add_css_class("btn-pill")
        test_btn.set_valign(gtk.Align.CENTER)
        test_btn.set_cursor_from_name("pointer")
        test_btn.connect("clicked", self._toggle_mic_test)
        self._test_mic_btn = test_btn
        hdr.append(test_btn)
        sec.append(hdr)

        # Custom Cairo-rendered segmented LED meter + aligned dB labels
        meter = gtk.DrawingArea()
        meter.set_content_height(50)
        meter.set_hexpand(True)
        meter.set_draw_func(self._draw_vu_meter)
        self._meter_area = meter
        sec.append(meter)

        row = gtk.Box(spacing=10)
        description = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        description.append(gtk.Label(label="Filter quiet pauses during dictation", xalign=0, css_classes=["row-title"]))
        description.append(gtk.Label(
            label="Use the detector below. Turn off if soft words are missed.",
            xalign=0, wrap=True, css_classes=["row-sub"],
        ))
        row.append(description)
        self._filter_pauses = gtk.Switch(active=self._config.vad.filter_pauses, valign=gtk.Align.CENTER)
        self._filter_pauses.add_css_class("wispo-switch")
        self._filter_pauses.connect("notify::active", self._schedule_save)
        row.append(self._filter_pauses)
        sec.append(row)

        # Controls row: segmented preset pills + threshold readout + live state
        ctrl_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)

        seg_group = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=2)
        seg_group.add_css_class("segmented-group")
        seg_group.set_valign(gtk.Align.CENTER)

        self._preset_pills.clear()
        for pname, prms, phang, phigh in VAD_PRESETS:
            btn = gtk.Button(label=pname)
            btn.add_css_class("seg-btn")
            if abs(self._vad_rms_threshold - prms) < 0.003:
                btn.add_css_class("seg-btn-active")
            btn.set_cursor_from_name("pointer")
            btn.connect(
                "clicked",
                lambda *_args, n=pname, r=prms, h=phang, f=phigh: self._apply_vad_preset(r, h, f, n),
            )
            self._preset_pills[pname] = btn
            seg_group.append(btn)
        ctrl_row.append(seg_group)

        thresh_lbl = gtk.Label(label=f"Threshold {self._vad_rms_threshold:.4f}", xalign=0, hexpand=True)
        thresh_lbl.add_css_class("meta-muted")
        thresh_lbl.set_valign(gtk.Align.CENTER)
        self._threshold_lbl = thresh_lbl
        ctrl_row.append(thresh_lbl)

        speech_lbl = gtk.Label(label="● Idle", xalign=1)
        speech_lbl.add_css_class("meta-muted")
        speech_lbl.set_valign(gtk.Align.CENTER)
        self._test_speech_lbl = speech_lbl
        ctrl_row.append(speech_lbl)
        sec.append(ctrl_row)

        # Collapsible fine-tuning sliders (keeps Audio tab clean while preserving all knobs)
        disc_btn = gtk.Button()
        disc_btn.add_css_class("disclosure-row")
        disc_btn.set_cursor_from_name("pointer")
        disc_btn.set_margin_top(2)

        disc_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        tune_lbl = gtk.Label(label="Fine-tune detection", xalign=0, hexpand=True)
        tune_lbl.add_css_class("meta-text")
        disc_row.append(tune_lbl)
        self._vad_tune_chevron = self._make_svg("chevron_right")
        disc_row.append(self._vad_tune_chevron)
        disc_btn.set_child(disc_row)
        disc_btn.connect("clicked", self._toggle_vad_tune)
        sec.append(disc_btn)

        revealer = gtk.Revealer()
        revealer.set_transition_type(gtk.RevealerTransitionType.SLIDE_DOWN)
        revealer.set_transition_duration(160)
        revealer.set_reveal_child(False)
        self._vad_tune_revealer = revealer

        sliders = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)
        sliders.set_margin_top(4)

        self._rms_scale, self._rms_val_lbl = self._make_slider_row(
            sliders,
            "Speech RMS threshold",
            f"{self._vad_rms_threshold:.4f}",
            0.002, 0.080, 0.001, self._vad_rms_threshold,
            self._on_rms_scale_changed,
            "Quieter sounds below this floor are ignored.",
        )
        self._hangover_scale, self._hangover_val_lbl = self._make_slider_row(
            sliders,
            "Trailing silence (hangover)",
            f"{self._vad_hangover_ms} ms",
            200, 1500, 50, self._vad_hangover_ms,
            self._on_hangover_scale_changed,
            "Keeps recording briefly after speech drops.",
        )
        self._highpass_scale, self._highpass_val_lbl = self._make_slider_row(
            sliders,
            "High-pass filter cutoff",
            f"{int(self._vad_highpass_hz)} Hz",
            20, 250, 10, self._vad_highpass_hz,
            self._on_highpass_scale_changed,
            "Reduces fan rumble and desk vibrations.",
        )

        revealer.set_child(sliders)
        sec.append(revealer)
        return sec

    def _make_slider_row(self, parent, title: str, value_text: str, lo, hi, step, current, on_change, hint: str):
        gtk = self.gtk
        box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2)
        top = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        lbl = gtk.Label(label=title, xalign=0, hexpand=True)
        lbl.add_css_class("row-title")
        val_lbl = gtk.Label(label=value_text, xalign=1)
        val_lbl.add_css_class("meta-text")
        top.append(lbl)
        top.append(val_lbl)
        box.append(top)

        scale = gtk.Scale.new_with_range(gtk.Orientation.HORIZONTAL, lo, hi, step)
        scale.add_css_class("wispo-scale")
        scale.set_value(current)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.connect("value-changed", on_change)
        box.append(scale)

        sub = gtk.Label(label=hint, xalign=0)
        sub.add_css_class("row-sub")
        box.append(sub)
        parent.append(box)
        return scale, val_lbl

    def _toggle_vad_tune(self, *_args) -> None:
        if self._vad_tune_revealer is None:
            return
        expanded = not self._vad_tune_revealer.get_reveal_child()
        self._vad_tune_revealer.set_reveal_child(expanded)
        if self._vad_tune_chevron is not None:
            self._set_svg(self._vad_tune_chevron, "chevron_down" if expanded else "chevron_right")

    def _draw_vu_meter(self, _area, cr, width: int, height: int) -> None:
        """Draw segmented LED bar meter with piecewise dB scale and aligned labels."""
        import cairo

        # Piecewise linear dB scale matching standard audio meters (-60..-20 green, -20..-10 amber, -10..-3 red)
        stops = ((-60.0, 0.0), (-45.0, 1 / 6), (-30.0, 2 / 6), (-20.0, 3 / 6), (-10.0, 4 / 6), (-3.0, 5 / 6), (0.0, 1.0))

        def db_to_frac(db_value: float) -> float:
            if db_value <= stops[0][0]:
                return 0.0
            if db_value >= stops[-1][0]:
                return 1.0
            for (d0, p0), (d1, p1) in zip(stops, stops[1:]):
                if d0 <= db_value <= d1:
                    return p0 + (db_value - d0) / (d1 - d0) * (p1 - p0)
            return 1.0

        num_bars = 40
        gap = 3.0
        pad_x = 1.0
        usable_w = max(40.0, width - 2 * pad_x)
        bar_w = max(2.0, (usable_w - (num_bars - 1) * gap) / num_bars)
        bar_y = 6.0
        bar_h = 20.0
        radius = min(bar_w / 2.0, 2.2)

        def round_rect(x: float, y: float, w: float, h: float, r: float) -> None:
            cr.new_sub_path()
            cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
            cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
            cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
            cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
            cr.close_path()

        live_frac = 0.0
        if self._is_testing_mic:
            db = 20.0 * math.log10(max(self._meter_level, 1e-4))
            live_frac = db_to_frac(db)

        for i in range(num_bars):
            frac = (i + 0.5) / num_bars
            x = pad_x + i * (bar_w + gap)
            is_lit = self._is_testing_mic and (frac <= live_frac)

            if is_lit:
                if frac < 0.50:
                    cr.set_source_rgb(0.24, 0.72, 0.41)  # green (-60..-20 dB)
                elif frac < 0.75:
                    cr.set_source_rgb(0.95, 0.66, 0.18)  # amber (-20..-7 dB)
                else:
                    cr.set_source_rgb(0.94, 0.35, 0.19)  # coral-red (-7..0 dB)
            else:
                cr.set_source_rgb(0.86, 0.86, 0.84)      # calm neutral gray

            round_rect(x, bar_y, bar_w, bar_h, radius)
            cr.fill()

        # Threshold marker line mapped to exact dB position of _vad_rms_threshold
        thresh_db = 20.0 * math.log10(max(self._vad_rms_threshold, 1e-4))
        thresh_frac = db_to_frac(thresh_db)
        tx = pad_x + thresh_frac * usable_w
        cr.set_source_rgb(0.14, 0.14, 0.16)
        cr.set_line_width(2.0)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.move_to(tx, bar_y - 3.0)
        cr.line_to(tx, bar_y + bar_h + 3.0)
        cr.stroke()

        # Evenly spaced dB scale labels matching the piecewise curve
        cr.select_font_face("Ubuntu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        cr.set_font_size(10.5)
        cr.set_source_rgb(0.49, 0.49, 0.52)
        marks = ((-60, "−60"), (-45, "−45"), (-30, "−30"), (-20, "−20"), (-10, "−10"), (-3, "−3"), (0, "0 dB"))
        label_y = bar_y + bar_h + 18.0
        for db_val, text in marks:
            frac = db_to_frac(float(db_val))
            ext = cr.text_extents(text)
            if db_val == -60:
                lx = pad_x
            elif db_val == 0:
                lx = width - pad_x - ext.width
            else:
                lx = pad_x + frac * usable_w - ext.width / 2.0
            cr.move_to(lx, label_y)
            cr.show_text(text)

    def _sync_vad_preset_highlight(self) -> None:
        for pname, prms, _phang, _phigh in VAD_PRESETS:
            btn = self._preset_pills.get(pname)
            if btn is None:
                continue
            if abs(self._vad_rms_threshold - prms) < 0.002:
                btn.add_css_class("seg-btn-active")
            else:
                btn.remove_css_class("seg-btn-active")

    def _on_rms_scale_changed(self, scale) -> None:
        val = scale.get_value()
        self._vad_rms_threshold = val
        if self._rms_val_lbl:
            self._rms_val_lbl.set_text(f"{val:.4f}")
        if self._threshold_lbl:
            self._threshold_lbl.set_text(f"Threshold {val:.4f}")
        self._sync_vad_preset_highlight()
        if self._meter_area:
            self._meter_area.queue_draw()
        self._schedule_save()

    def _on_hangover_scale_changed(self, scale) -> None:
        val = int(scale.get_value())
        self._vad_hangover_ms = val
        if self._hangover_val_lbl:
            self._hangover_val_lbl.set_text(f"{val} ms")
        self._schedule_save()

    def _on_highpass_scale_changed(self, scale) -> None:
        val = scale.get_value()
        self._vad_highpass_hz = val
        if self._highpass_val_lbl:
            self._highpass_val_lbl.set_text(f"{int(val)} Hz")
        self._schedule_save()

    def _apply_vad_preset(self, rms: float, hangover: int, highpass: float, _name: str) -> None:
        self._vad_rms_threshold = rms
        self._vad_hangover_ms = hangover
        self._vad_highpass_hz = highpass
        if self._rms_scale:
            self._rms_scale.set_value(rms)
        if self._hangover_scale:
            self._hangover_scale.set_value(hangover)
        if self._highpass_scale:
            self._highpass_scale.set_value(highpass)
        if self._threshold_lbl:
            self._threshold_lbl.set_text(f"Threshold {rms:.4f}")
        self._sync_vad_preset_highlight()
        if self._meter_area:
            self._meter_area.queue_draw()
        self._schedule_save()

    def _toggle_mic_test(self, *_args) -> None:
        if self._is_testing_mic:
            self._stop_mic_test()
        else:
            self._start_mic_test()

    def _start_mic_test(self) -> None:
        from gi.repository import GLib

        if self._is_testing_mic:
            return
        try:
            target = resolve_mic(self._selected_audio_device)
            self._test_capture = AudioCapture(
                device=target.alsa_device,
                sample_rate=16000,
                frame_ms=30,
                pipewire_target=target.pipewire_target,
                description=target.description,
            )
            self._test_detector = EnergyVad(
                self._config.audio.sample_rate, self._config.audio.frame_ms, self._vad_rms_threshold,
                self._vad_noise_mult, self._vad_hangover_ms, self._vad_highpass_hz,
            )
            self._test_capture.start()
            self._is_testing_mic = True
            self._meter_level = 0.0
            self._meter_target = 0.0
            if self._test_mic_btn:
                self._test_mic_btn.remove_css_class("btn-pill")
                self._test_mic_btn.add_css_class("btn-recording")
                self._test_mic_btn.set_label("Stop Test")
            if self._test_speech_lbl:
                self._test_speech_lbl.set_text("● Listening")
            if self._meter_area:
                self._meter_area.queue_draw()
            self._test_timer_id = GLib.timeout_add(40, self._on_mic_test_tick)
        except Exception as exc:
            self._is_testing_mic = False
            self._test_capture = None
            self._show_transient_status(f"Mic test failed: {exc}", dot_state="error")

    def _stop_mic_test(self) -> None:
        from gi.repository import GLib

        if self._test_timer_id is not None:
            GLib.source_remove(self._test_timer_id)
            self._test_timer_id = None
        if self._test_capture is not None:
            try:
                self._test_capture.stop()
            except Exception:
                pass
            self._test_capture = None
        self._is_testing_mic = False
        self._meter_level = 0.0
        self._meter_target = 0.0
        if self._test_mic_btn:
            self._test_mic_btn.remove_css_class("btn-recording")
            self._test_mic_btn.add_css_class("btn-pill")
            self._test_mic_btn.set_label("Test Mic")
        if self._test_speech_lbl:
            self._test_speech_lbl.remove_css_class("text-ready")
            self._test_speech_lbl.add_css_class("meta-muted")
            self._test_speech_lbl.set_text("● Idle")
        if self._meter_area:
            self._meter_area.queue_draw()

    def _on_mic_test_tick(self) -> bool:
        if not self._is_testing_mic or self._test_capture is None:
            return False
        frames = self._test_capture.drain()
        if frames:
            peak_rms = max(float(np.sqrt(np.mean(f ** 2))) for f in frames)
            self._meter_target = peak_rms
        else:
            self._meter_target *= 0.88

        if self._meter_target > self._meter_level:
            self._meter_level = self._meter_level * 0.3 + self._meter_target * 0.7
        else:
            self._meter_level = self._meter_level * 0.82 + self._meter_target * 0.18

        db = 20.0 * math.log10(max(self._meter_level, 1e-4))
        self._test_detector.update_settings(
            self._vad_rms_threshold, self._vad_noise_mult, self._vad_hangover_ms, self._vad_highpass_hz,
        )
        for frame in frames:
            self._test_detector.process(frame)
        is_speech = self._test_detector.speech

        if self._meter_area:
            self._meter_area.queue_draw()

        if self._test_speech_lbl:
            if is_speech:
                self._test_speech_lbl.remove_css_class("meta-muted")
                self._test_speech_lbl.add_css_class("text-ready")
                self._test_speech_lbl.set_text(f"● Speech · {db:+.0f} dB")
            else:
                self._test_speech_lbl.remove_css_class("text-ready")
                self._test_speech_lbl.add_css_class("meta-muted")
                self._test_speech_lbl.set_text(f"● Noise · {db:+.0f} dB")
        return True

    # -------------------------------------------------------------------------
    # Tab 3: Dictionary
    # -------------------------------------------------------------------------
    def _build_dictionary_panel(self):
        gtk = self.gtk
        scroller = gtk.ScrolledWindow()
        scroller.set_policy(gtk.PolicyType.NEVER, gtk.PolicyType.AUTOMATIC)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)

        body = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=16)
        body.add_css_class("page-body")
        body.set_hexpand(True)

        body.append(self._build_dict_add_section())
        body.append(self._hairline())
        body.append(self._build_dict_rules_section())
        body.append(self._hairline())
        body.append(self._build_dict_playground_section())

        self._refresh_dict_rules()
        scroller.set_child(body)
        return scroller

    def _build_dict_add_section(self):
        gtk = self.gtk
        sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=8)

        heading = gtk.Label(label="Add Rule", xalign=0)
        heading.add_css_class("section-heading")
        sec.append(heading)

        form = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        self._dict_new_phrase_entry = gtk.Entry()
        self._dict_new_phrase_entry.set_placeholder_text("Spoken phrase")
        self._dict_new_phrase_entry.add_css_class("wispo-entry")
        self._dict_new_phrase_entry.set_hexpand(True)
        self._dict_new_phrase_entry.connect("activate", self._on_add_dict_rule)
        form.append(self._dict_new_phrase_entry)

        arrow = gtk.Label(label="→")
        arrow.add_css_class("meta-muted")
        form.append(arrow)

        self._dict_new_repl_entry = gtk.Entry()
        self._dict_new_repl_entry.set_placeholder_text("Replacement")
        self._dict_new_repl_entry.add_css_class("wispo-entry")
        self._dict_new_repl_entry.set_hexpand(True)
        self._dict_new_repl_entry.connect("activate", self._on_add_dict_rule)
        form.append(self._dict_new_repl_entry)

        add_btn = gtk.Button(label="Add")
        add_btn.add_css_class("btn-charcoal")
        add_btn.set_valign(gtk.Align.CENTER)
        add_btn.set_cursor_from_name("pointer")
        add_btn.connect("clicked", self._on_add_dict_rule)
        form.append(add_btn)
        sec.append(form)

        self._dict_add_feedback = gtk.Label(
            label="Case-insensitive matching, applied automatically before typing.",
            xalign=0, wrap=True,
        )
        self._dict_add_feedback.add_css_class("row-sub")
        sec.append(self._dict_add_feedback)
        return sec

    def _on_add_dict_rule(self, *_args) -> None:
        phrase = self._dict_new_phrase_entry.get_text().strip() if self._dict_new_phrase_entry else ""
        repl = self._dict_new_repl_entry.get_text().strip() if self._dict_new_repl_entry else ""
        if not phrase:
            if self._dict_add_feedback:
                self._dict_add_feedback.set_text("Enter a spoken phrase to match.")
            return
        if not repl:
            repl = phrase

        existing_idx = next(
            (i for i, e in enumerate(self._dictionary_entries_list) if e.phrase.lower() == phrase.lower()),
            None,
        )
        if existing_idx is not None:
            self._dictionary_entries_list[existing_idx] = DictionaryEntry(phrase=phrase, replacement=repl, enabled=True)
            msg = f"Updated “{phrase}” → “{repl}”"
        else:
            self._dictionary_entries_list.append(DictionaryEntry(phrase=phrase, replacement=repl, enabled=True))
            msg = f"Added “{phrase}” → “{repl}”"

        if self._dict_new_phrase_entry:
            self._dict_new_phrase_entry.set_text("")
            self._dict_new_phrase_entry.grab_focus()
        if self._dict_new_repl_entry:
            self._dict_new_repl_entry.set_text("")
        if self._dict_add_feedback:
            self._dict_add_feedback.set_text(msg)

        self._refresh_dict_rules()
        self._update_dict_playground()
        self._schedule_save()

    def _build_dict_rules_section(self):
        gtk = self.gtk
        sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=8)

        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        title_col = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8, hexpand=True)
        heading = gtk.Label(label="Rules", xalign=0)
        heading.add_css_class("section-heading")
        heading.set_valign(gtk.Align.CENTER)
        title_col.append(heading)

        self._dict_count_lbl = gtk.Label(xalign=0)
        self._dict_count_lbl.add_css_class("meta-muted")
        self._dict_count_lbl.set_valign(gtk.Align.CENTER)
        title_col.append(self._dict_count_lbl)
        hdr.append(title_col)
        for label in ("Import", "Export"):
            action = gtk.Button(label=label, css_classes=["btn-pill"])
            action.connect("clicked", self._dictionary_file, label == "Export")
            hdr.append(action)

        search = gtk.Entry()
        search.set_placeholder_text("Search…")
        search.add_css_class("wispo-entry")
        search.add_css_class("wispo-entry-compact")
        search.set_width_chars(14)
        search.connect("changed", self._on_dict_search_changed)
        hdr.append(search)
        sec.append(hdr)

        self._dict_rules_vbox = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=0)
        sec.append(self._dict_rules_vbox)
        return sec

    def _dictionary_file(self, _, exporting: bool) -> None:
        gtk = self.gtk
        label = "Export" if exporting else "Import"
        dialog = gtk.FileChooserDialog(
            title=f"{label} dictionary · JSON", transient_for=self.window, modal=True,
            destroy_with_parent=True,
            action=gtk.FileChooserAction.SAVE if exporting else gtk.FileChooserAction.OPEN,
        )
        dialog.add_css_class("speed-window")
        dialog.add_buttons("Cancel", gtk.ResponseType.CANCEL, label, gtk.ResponseType.ACCEPT)
        dialog.set_default_response(gtk.ResponseType.ACCEPT)
        file_filter = gtk.FileFilter()
        file_filter.add_suffix("json")
        dialog.add_filter(file_filter)
        if exporting:
            dialog.set_current_name("wispo-dictionary.json")
        dialog.connect("response", self._dictionary_response, exporting)
        dialog.present()

    def _dictionary_response(self, dialog, response, exporting) -> None:
        from wispo.processing.dictionary_io import export_rules, merge_rules

        selected = dialog.get_file() if response == self.gtk.ResponseType.ACCEPT else None
        dialog.destroy()
        if not selected:
            return
        path = selected.get_path()
        if not path or Path(path).suffix.lower() != ".json":
            self._show_transient_status("Choose a local .json file.", "error")
            return
        try:
            entries = self._dictionary_entries_list
            if exporting:
                export_rules(Path(path), entries)
                self._show_transient_status("Dictionary exported.")
            else:
                merged = merge_rules(Path(path), entries)
                self._dictionary_entries_list = merged
                self._refresh_dict_rules()
                self._update_dict_playground()
                self._schedule_save()
                self._show_transient_status(f"Added {len(merged) - len(entries)} rules. Existing phrases kept.")
        except (TypeError, ValueError, RecursionError):
            self._show_transient_status("Invalid dictionary. Choose a Wispo JSON export.", "error")
        except OSError:
            self._show_transient_status("Could not access the dictionary file.", "error")

    def _on_dict_search_changed(self, entry) -> None:
        self._dict_search_query = entry.get_text().strip().lower()
        self._refresh_dict_rules()

    def _refresh_dict_rules(self) -> None:
        gtk = self.gtk
        if self._dict_rules_vbox is None:
            return
        while (child := self._dict_rules_vbox.get_first_child()) is not None:
            self._dict_rules_vbox.remove(child)

        total = len(self._dictionary_entries_list)
        active = sum(1 for e in self._dictionary_entries_list if e.enabled)
        if self._dict_count_lbl:
            self._dict_count_lbl.set_text(f"{active} of {total} enabled" if total else "None yet")

        q = self._dict_search_query
        filtered = [
            (idx, e)
            for idx, e in enumerate(self._dictionary_entries_list)
            if not q or q in e.phrase.lower() or q in e.replacement.lower()
        ]
        if not filtered:
            empty = gtk.Label(
                label="No matching rules." if q else "Add a rule above.",
                xalign=0,
            )
            empty.add_css_class("row-sub")
            empty.set_margin_top(4)
            empty.set_margin_bottom(4)
            self._dict_rules_vbox.append(empty)
            return

        for pos, (orig_idx, entry) in enumerate(filtered):
            if pos > 0:
                sep = gtk.Box()
                sep.add_css_class("device-row-sep")
                self._dict_rules_vbox.append(sep)

            row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
            row.add_css_class("dict-row")

            cb = gtk.CheckButton(active=entry.enabled)
            cb.add_css_class("wispo-check")
            cb.set_valign(gtk.Align.CENTER)
            cb.connect("toggled", lambda c, idx=orig_idx: self._toggle_dict_entry(idx, c.get_active()))
            row.append(cb)

            sp = gtk.Label(label=entry.phrase, xalign=0, ellipsize=3)
            sp.add_css_class("dict-spoken" if entry.enabled else "dict-muted")
            row.append(sp)

            arrow = gtk.Label(label="→")
            arrow.add_css_class("meta-muted")
            row.append(arrow)

            rp = gtk.Label(label=entry.replacement, xalign=0, hexpand=True, ellipsize=3)
            rp.add_css_class("dict-repl" if entry.enabled else "dict-muted")
            row.append(rp)

            del_btn = gtk.Button()
            del_btn.add_css_class("btn-icon-del")
            del_btn.set_child(self._make_svg("delete_x"))
            del_btn.set_tooltip_text(f"Delete rule “{entry.phrase}”")
            del_btn.set_cursor_from_name("pointer")
            del_btn.connect("clicked", lambda *_args, idx=orig_idx: self._delete_dict_entry(idx))
            row.append(del_btn)

            self._dict_rules_vbox.append(row)

    def _toggle_dict_entry(self, idx: int, is_active: bool) -> None:
        if 0 <= idx < len(self._dictionary_entries_list):
            e = self._dictionary_entries_list[idx]
            self._dictionary_entries_list[idx] = DictionaryEntry(phrase=e.phrase, replacement=e.replacement, enabled=is_active)
            self._refresh_dict_rules()
            self._update_dict_playground()
            self._schedule_save()

    def _delete_dict_entry(self, idx: int) -> None:
        if 0 <= idx < len(self._dictionary_entries_list):
            self._dictionary_entries_list.pop(idx)
            self._refresh_dict_rules()
            self._update_dict_playground()
            self._schedule_save()

    def _build_dict_playground_section(self):
        gtk = self.gtk
        sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=8)

        heading = gtk.Label(label="Preview", xalign=0)
        heading.add_css_class("section-heading")
        sec.append(heading)

        self._dict_test_input = gtk.Entry()
        self._dict_test_input.set_placeholder_text("Try a sentence (e.g. “i use pie torch and cube netties”)…")
        self._dict_test_input.add_css_class("wispo-entry")
        self._dict_test_input.connect("changed", self._update_dict_playground)
        sec.append(self._dict_test_input)

        out_box = gtk.Box(orientation=gtk.Orientation.VERTICAL)
        out_box.add_css_class("dict-preview-box")
        self._dict_test_output = gtk.Label(
            label="Output preview appears here.",
            xalign=0, wrap=True,
        )
        self._dict_test_output.add_css_class("row-sub")
        out_box.append(self._dict_test_output)
        sec.append(out_box)
        return sec

    def _update_dict_playground(self, *_args) -> None:
        if not self._dict_test_input or not self._dict_test_output:
            return
        raw = self._dict_test_input.get_text()
        if not raw:
            self._dict_test_output.remove_css_class("dict-repl")
            self._dict_test_output.add_css_class("row-sub")
            self._dict_test_output.set_text("Output preview appears here.")
            return
        if self._formatting.get_active():
            raw = format_spoken(raw, self._tiny_code())
        result = DictionaryProcessor(self._dictionary_entries_list).process(raw)
        self._dict_test_output.remove_css_class("row-sub")
        self._dict_test_output.add_css_class("dict-repl")
        self._dict_test_output.set_text(result)

    # -------------------------------------------------------------------------
    # Tab 4: About
    # -------------------------------------------------------------------------
    def _build_about_panel(self):
        import wispo

        gtk = self.gtk
        scroller = gtk.ScrolledWindow()
        scroller.set_policy(gtk.PolicyType.NEVER, gtk.PolicyType.AUTOMATIC)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)

        body = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=18)
        body.add_css_class("page-body")
        body.set_hexpand(True)

        # App identity row
        identity = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=14)
        icon = self._make_brand_icon(pixel_size=44)
        icon.set_valign(gtk.Align.CENTER)
        identity.append(icon)

        text_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=3, hexpand=True)
        text_col.set_valign(gtk.Align.CENTER)
        name_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        name_lbl = gtk.Label(label="Wispo ASR", xalign=0)
        name_lbl.add_css_class("title-wordmark")
        name_row.append(name_lbl)

        ver_pill = gtk.Label(label=wispo.RELEASE_NAME)
        ver_pill.set_tooltip_text(f"Version {wispo.__version__}")
        ver_pill.add_css_class("version-pill")
        ver_pill.set_valign(gtk.Align.CENTER)
        name_row.append(ver_pill)
        text_col.append(name_row)

        tagline = gtk.Label(label="Fast, private, local voice dictation for Linux.", xalign=0, wrap=True)
        tagline.add_css_class("row-sub")
        text_col.append(tagline)
        identity.append(text_col)

        gh_btn = gtk.Button()
        gh_btn.add_css_class("btn-pill")
        gh_btn.set_valign(gtk.Align.CENTER)
        gh_btn.set_cursor_from_name("pointer")
        gh_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=6)
        gh_box.append(self._make_svg("github"))
        gh_box.append(gtk.Label(label="GitHub"))
        gh_btn.set_child(gh_box)
        gh_btn.connect("clicked", lambda *_args: self._open_url(GITHUB_REPO_URL))
        identity.append(gh_btn)
        body.append(identity)
        setup = gtk.Button(label="Run setup again", halign=gtk.Align.START, css_classes=["btn-pill"])
        setup.connect("clicked", self.setup.start)
        body.append(setup)

        body.append(self._hairline())

        # Community & Support link list
        links_sec = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=4)
        heading = gtk.Label(label="Community & Support", xalign=0)
        heading.add_css_class("section-heading")
        heading.set_margin_bottom(4)
        links_sec.append(heading)

        links = (
            ("bug", "Report a Bug", "Open an issue on GitHub", GITHUB_BUG_REPORT_URL),
            ("sparkles", "Request a Feature", "Suggest improvements", GITHUB_BUG_REPORT_URL),
            ("linkedin", "Contact Developer", "Faraz Ali on LinkedIn", LINKEDIN_PROFILE_URL),
        )
        for idx, (icon_name, title, subtitle, url) in enumerate(links):
            if idx > 0:
                sep = gtk.Box()
                sep.add_css_class("device-row-sep")
                links_sec.append(sep)
            btn = gtk.Button()
            btn.add_css_class("link-row")
            btn.set_cursor_from_name("pointer")
            row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
            row.append(self._make_svg(icon_name))
            col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=1, hexpand=True)
            t = gtk.Label(label=title, xalign=0)
            t.add_css_class("row-title")
            s = gtk.Label(label=subtitle, xalign=0)
            s.add_css_class("row-sub")
            col.append(t)
            col.append(s)
            row.append(col)
            row.append(self._make_svg("external_link"))
            btn.set_child(row)
            btn.connect("clicked", lambda *_args, u=url: self._open_url(u))
            links_sec.append(btn)
        body.append(links_sec)

        body.append(self._hairline())

        note = gtk.Label(
            label="Runs locally on your CPU with TinyASR INT4. Audio never leaves your device.",
            xalign=0, wrap=True,
        )
        note.add_css_class("row-sub")
        body.append(note)

        scroller.set_child(body)
        return scroller

    def _open_url(self, url: str) -> None:
        try:
            webbrowser.open(url)
        except Exception:
            try:
                subprocess.Popen(["xdg-open", url])
            except Exception:
                pass

    # -------------------------------------------------------------------------
    # Shortcut Capture
    # -------------------------------------------------------------------------
    def _stop_capture(self, *_args) -> bool:
        self._capture_stop.set()
        self._is_capturing_shortcut = False
        if self._ptt_record_btn:
            self._ptt_record_btn.remove_css_class("btn-recording")
            self._ptt_record_btn.add_css_class("btn-charcoal")
            self._ptt_record_btn.set_child(self._record_btn_content(False))
        return False

    def _start_capture(self, *_args) -> None:
        if self._is_capturing_shortcut:
            self._stop_capture()
            if self._ptt_status_lbl:
                self._ptt_status_lbl.set_visible(False)
            return
        self._capture_stop.set()
        self._capture_stop = threading.Event()
        stop = self._capture_stop
        self._is_capturing_shortcut = True

        if self._ptt_record_btn:
            self._ptt_record_btn.remove_css_class("btn-charcoal")
            self._ptt_record_btn.add_css_class("btn-recording")
            self._ptt_record_btn.set_child(self._record_btn_content(True))
        if self._ptt_status_lbl:
            self._ptt_status_lbl.set_text("Press and release your shortcut keys now…")
            self._ptt_status_lbl.set_visible(True)

        def work() -> None:
            try:
                keys = capture_chord(stop, timeout=10.0)
            except Exception as exc:
                self._idle(self._shortcut_failed, str(exc))
                return
            self._idle(self._shortcut_done, keys)

        threading.Thread(target=work, name="wispo-capture", daemon=True).start()

    def _shortcut_done(self, keys: tuple[str, ...]) -> bool:
        self._stop_capture()
        if not keys:
            if self._ptt_status_lbl:
                self._ptt_status_lbl.set_text("No shortcut pressed. Capture timed out.")
                self._ptt_status_lbl.set_visible(True)
            return False

        self._set_shortcut(keys)
        return False

    def _shortcut_failed(self, message: str) -> bool:
        self._stop_capture()
        if self._ptt_status_lbl:
            self._ptt_status_lbl.set_text(f"Capture error: {message}")
            self._ptt_status_lbl.set_visible(True)
        return False

    # -------------------------------------------------------------------------
    # Settings Persistence
    # -------------------------------------------------------------------------
    def _schedule_save(self, *_args) -> None:
        """Group rapid edits, especially slider motion, into one write and reload."""
        if self._restoring or self._footer is None:
            return
        from gi.repository import GLib

        if self._autosave_id is not None:
            GLib.source_remove(self._autosave_id)
        self._autosave_id = GLib.timeout_add(300, self._autosave)

    def _autosave(self) -> bool:
        self._autosave_id = None
        self._save_settings()
        return False  # GLib timers repeat if the callback returns True.

    def _flush_autosave(self) -> bool:
        if self._autosave_id is None and not self._save_error:
            return True
        if self._autosave_id is not None:
            from gi.repository import GLib

            GLib.source_remove(self._autosave_id)
            self._autosave_id = None
        return self._save_settings()

    def restore_settings(self, requested, restored) -> None:
        # The header and setup can independently save while the engine loads.
        ui = dict(theme=self._config.theme, setup_complete=self._config.setup_complete)
        if self._config != replace(requested, **ui):
            return
        restored = replace(restored, **ui)
        self._config = restored
        # Only revert failed controls. A newer edit may still be waiting for
        # the autosave timer when the listener reports a failed reload.
        self._restoring = True
        try:
            if requested.hotkey != restored.hotkey and self._hotkey_keys == requested.hotkey.keys:
                self._hotkey_keys = restored.hotkey.keys
                self._render_hotkey_chips()
            if requested.audio != restored.audio and self._selected_audio_device == requested.audio.device:
                self._selected_audio_device = restored.audio.device
                self._render_device_rows()
            if requested.asr != restored.asr:
                asr = restored.asr
                if self._paragraphs.get_active() == requested.asr.automatic_paragraphs:
                    self._paragraphs.set_active(asr.automatic_paragraphs)
                    self._refresh_paragraphs()
                if self._hardware_threads == requested.asr.threads:
                    self._hw_threads_scale.set_value(asr.threads)
                code, candidates = self._language_selection()
                saved = requested.asr.tinyasr_candidates or tuple(self._tiny_checks)
                if code == requested.asr.tinyasr_language and (code != "auto" or set(candidates) == set(saved)):
                    self._tiny_dropdown.set_selected(self._tiny_codes.index(asr.tinyasr_language))
                    for code, check in self._tiny_checks.items():
                        check.set_active(not asr.tinyasr_candidates or code in asr.tinyasr_candidates)
        finally:
            self._restoring = False
        try:
            save_user_settings(restored)
        except OSError:
            self._show_transient_status("Restored in memory. Could not save.", dot_state="error", timeout_ms=5000)
            return
        message = "Could not apply. Restored previous settings."
        if requested.asr.automatic_paragraphs and not restored.asr.automatic_paragraphs:
            message = "Automatic paragraphs unavailable. Check TinyPar in Manage packs."
        self._show_transient_status(message, dot_state="error", timeout_ms=5000)

    def _language_selection(self) -> tuple[str, tuple[str, ...]]:
        return self._tiny_code(), tuple(k for k, check in self._tiny_checks.items() if check.get_active())

    def _language_error(self, code, candidates) -> str:
        if not tinyasr_library_path().is_file():
            return "Build TinyASR first with scripts/build_tinyasr.sh"
        if not language_installed(code):
            return "Download the selected language pack to use it."
        if code == "auto" and not candidates:
            return "Select at least one language for auto-detect."
        return ""

    def _validated_language(self) -> tuple[str, tuple[str, ...]] | None:
        selection = self._language_selection()
        error = self._language_error(*selection)
        if error:
            self._show_transient_status(error, dot_state="error", timeout_ms=4000)
            return None
        return selection

    def _save_settings(self) -> bool:
        current = self._config
        asr = replace(current.asr, threads=self._hardware_threads,
                      automatic_paragraphs=self._paragraphs.get_active())
        code, candidates = self._language_selection()
        saved = asr.tinyasr_candidates or tuple(self._tiny_checks)
        changed = code != asr.tinyasr_language or (code == "auto" and set(candidates) != set(saved))
        self._language_notice = ""
        if changed or self._pack_needs_load:
            # An incomplete language selection must not block unrelated edits.
            self._language_notice = self._language_error(code, candidates)
            if not self._language_notice:
                asr = replace(
                    asr,
                    tinyasr_language=code,
                    tinyasr_candidates=candidates if code == "auto" else asr.tinyasr_candidates,
                )

        new_config = replace(
            current,
            asr=asr,
            streaming=replace(
                current.streaming,
                tinyasr_live=self._tiny_live.get_active(),
                preview=self._tiny_preview.get_active(),
                smart_formatting=self._formatting.get_active(),
            ),
            audio=replace(current.audio, device=self._selected_audio_device),
            vad=replace(
                current.vad,
                filter_pauses=self._filter_pauses.get_active(),
                rms_threshold=round(self._vad_rms_threshold, 4),
                noise_multiplier=round(self._vad_noise_mult, 2),
                hangover_ms=self._vad_hangover_ms,
                highpass_hz=self._vad_highpass_hz,
            ),
            hotkey=HotkeyConfig(tuple(self._hotkey_keys)),
            dictionary=tuple(self._dictionary_entries_list),
        )
        config_changed = new_config != current
        autostart = self._autostart.get_active()
        background = autostart and self._startup_background.get_active()
        startup_changed = (autostart, background) != self._saved_autostart
        self._save_error = ""
        if startup_changed:
            try:
                set_autostart(autostart, background=background)
                self._saved_autostart = (autostart, background)
            except OSError:
                self._save_error = "Could not save startup settings."
        try:
            if config_changed:
                save_user_settings(new_config)
        except OSError as exc:
            self._save_error = f"Could not save settings ({type(exc).__name__})."
        else:
            self._config = new_config
            load_pack = self._pack_needs_load and not self._language_notice
            self._pack_needs_load = False
            if self._on_save_config is not None and (config_changed or load_pack):
                if current.asr != asr or load_pack:
                    self.set_loading_progress(10, "Applying settings", "")
                self._on_save_config(new_config)

        if self._save_error:
            self._show_transient_status(self._save_error, "error")
            return False
        if self._language_notice:
            self._show_transient_status(self._language_notice, "dirty")
        elif not self.setup.active and (config_changed or startup_changed):
            self._show_transient_status("Saved", timeout_ms=1100)
        else:
            self._refresh_footer_status()
        return True

    def _idle(self, callback, *args) -> None:
        from gi.repository import GLib

        GLib.idle_add(callback, *args)


if __name__ == "__main__":
    raise SystemExit(main())
