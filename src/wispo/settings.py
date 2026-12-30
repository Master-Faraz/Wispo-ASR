"""Settings window. Apple-inspired Liquid Glass modern aesthetic matching macOS Sonoma design.

    uv run python -m wispo.settings

The transcription command keeps the model it loaded at startup. Restart it
after saving to use a new model or dictionary.
"""

from __future__ import annotations

import html
import math
import os
import subprocess
import sys
import threading
from dataclasses import replace
from pathlib import Path

import numpy as np

from wispo.asr.packs import LANGUAGES
from wispo.asr.tinyasr import installed_languages
from wispo.asr.tinyasr import library_path as tinyasr_library_path
from wispo.audio.capture import AudioCapture
from wispo.audio.sources import _node_name, parse_wpctl_sources, resolve_mic
from wispo.config import DictionaryEntry, HotkeyConfig, load_config, save_user_settings
from wispo.desktop import APP_ID, autostart_path, set_autostart
from wispo.hotkey.linux import capture_chord, format_chord
from wispo.models import download_model, language_download_size, language_installed
from wispo.paths import model_dir
from wispo.processing.dictionary import DictionaryProcessor


# Helper to escape any text for Pango markup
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


# SVG Icon Assets for Crisp Retina Rendering
SVG_ICONS = {
    "cube": """<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21 16-9 5-9-5V8l9-5 9 5v8Z"/><path d="M3.27 6.96 12 12.01l8.73-5.05"/><path d="M12 22.08V12"/></svg>""",
    "cube_badge": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m21 16-9 5-9-5V8l9-5 9 5v8Z"/><path d="M3.27 6.96 12 12.01l8.73-5.05"/><path d="M12 22.08V12"/></svg>""",
    "microphone": """<svg xmlns="http://www.w3.org/2000/svg" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.8)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" x2="12" y1="19" y2="22"/></svg>""",
    "keyboard": """<svg xmlns="http://www.w3.org/2000/svg" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.8)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect width="20" height="14" x="2" y="5" rx="2.5"/><line x1="6" x2="6.01" y1="9" y2="9" stroke-width="2.5"/><line x1="10" x2="10.01" y1="9" y2="9" stroke-width="2.5"/><line x1="14" x2="14.01" y1="9" y2="9" stroke-width="2.5"/><line x1="18" x2="18.01" y1="9" y2="9" stroke-width="2.5"/><line x1="7" x2="17" y1="14" y2="14"/></svg>""",
    "book": """<svg xmlns="http://www.w3.org/2000/svg" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.8)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1-2.5-2.5Z"/><path d="M6 6h10"/><path d="M6 10h10"/></svg>""",
    "cog": """<svg xmlns="http://www.w3.org/2000/svg" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.8)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>""",
    "info": """<svg xmlns="http://www.w3.org/2000/svg" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.8)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="16" y2="12"/><line x1="12" x2="12.01" y1="8" y2="8" stroke-width="2.5"/></svg>""",
    "drive": """<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.7)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect width="20" height="8" x="2" y="14" rx="2"/><path d="M6 18h.01"/><path d="M10 18h.01"/><rect width="20" height="8" x="2" y="4" rx="2"/><path d="M6 8h.01"/><path d="M10 8h.01"/></svg>""",
    "download": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.9)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/></svg>""",
    "cancel": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#f87171" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>""",
    "radio_off": """<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" fill="rgba(255, 255, 255, 0.04)" stroke="rgba(255, 255, 255, 0.22)" stroke-width="1.5"/></svg>""",
    "radio_on": """<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9.5" fill="#8b75ff" stroke="rgba(255, 255, 255, 0.2)" stroke-width="1"/><circle cx="12" cy="12" r="3.6" fill="#ffffff"/></svg>""",
    "checkbox_checked": """<svg xmlns="http://www.w3.org/2000/svg" width="17" height="17" viewBox="0 0 24 24"><rect width="20" height="20" x="2" y="2" rx="5" fill="#8b75ff" stroke="rgba(255, 255, 255, 0.2)" stroke-width="1"/><polyline points="6.5 12 10.5 16 17.5 8.5" fill="none" stroke="#ffffff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>""",
    "pencil": """<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/><path d="m15 5 4 4"/></svg>""",
    "reticle": """<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 2v4"/><path d="M12 18v4"/><path d="M2 12h4"/><path d="M18 12h4"/></svg>""",
    "footer_info": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.65)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="16" y2="12"/><line x1="12" x2="12.01" y1="8" y2="8" stroke-width="2.5"/></svg>""",
    "traffic_close": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M4.5 4.5L9.5 9.5M9.5 4.5L4.5 9.5" stroke="#4c0000" stroke-width="1.3" stroke-linecap="round"/></svg>""",
    "traffic_max": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14" fill="none"><path d="M4.5 9.5L9.5 4.5M4.5 4.5H9.5V9.5" stroke="#004d00" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round"/></svg>""",
    "traffic_min": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 14 14" fill="none"><line x1="3.8" y1="7" x2="10.2" y2="7" stroke="#664400" stroke-width="1.3" stroke-linecap="round"/></svg>""",
    "wave": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 10v4"/><path d="M6 6v12"/><path d="M10 3v18"/><path d="M14 8v8"/><path d="M18 5v14"/><path d="M22 10v4"/></svg>""",
    "sliders": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="4" x2="4" y1="21" y2="14"/><line x1="4" x2="4" y1="10" y2="3"/><line x1="12" x2="12" y1="21" y2="12"/><line x1="12" x2="12" y1="8" y2="3"/><line x1="20" x2="20" y1="21" y2="16"/><line x1="20" x2="20" y1="12" y2="3"/><line x1="1" x2="7" y1="14" y2="14"/><line x1="9" x2="15" y1="8" y2="8"/><line x1="17" x2="23" y1="16" y2="16"/></svg>""",
    "refresh": """<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.8)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 21h5v-5"/></svg>""",
    "chip": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M9 1v3"/><path d="M15 1v3"/><path d="M9 20v3"/><path d="M15 20v3"/><path d="M20 9h3"/><path d="M20 14h3"/><path d="M1 9h3"/><path d="M1 14h3"/></svg>""",
    "shield_check": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>""",
    "zap": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>""",
    "trash": """<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" x2="10" y1="11" y2="17"/><line x1="14" x2="14" y1="11" y2="17"/></svg>""",
    "sparkles": """<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z"/></svg>""",
    "flask": """<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 2v7.31L4.69 18.5A2 2 0 0 0 6.4 21.5h11.2a2 2 0 0 0 1.71-3L14 9.31V2"/><path d="M8.5 2h7"/><path d="M6.5 16h11"/></svg>""",
    "github": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.9)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.403 5.403 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4"/><path d="M9 18c-4.51 2-5-2-7-2"/></svg>""",
    "copy": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>""",
    "external_link": """<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.7)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" x2="21" y1="14" y2="3"/></svg>""",
    "check_circle": """<svg xmlns="http://www.w3.org/2000/svg" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#34d399" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/></svg>""",
    "terminal": """<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="4 17 10 11 4 5"/><line x1="12" x2="20" y1="19" y2="19"/></svg>""",
    "heart": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="#f43f5e" stroke="#f43f5e" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/></svg>""",
    "bug": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m8 2 1.88 1.88"/><path d="M14.12 3.88 16 2"/><path d="M9 7.13v-1a3.003 3.003 0 1 1 6 0v1"/><path d="M12 20c-3.3 0-6-2.7-6-6v-3a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v3c0 3.3-2.7 6-6 6"/><path d="M12 20v-9"/><path d="M6.53 9C4.6 8.8 3 7.1 3 5"/><path d="M6 13H2"/><path d="M3 21c0-2.1 1.7-3.9 3.8-4"/><path d="M20.97 5c0 2.1-1.6 3.8-3.5 4"/><path d="M22 13h-4"/><path d="M17.2 17c2.1.1 3.8 1.9 3.8 4"/></svg>""",
    "mail": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/></svg>""",
    "linkedin": """<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z"/><rect width="4" height="12" x="2" y="9"/><circle cx="4" cy="4" r="2"/></svg>""",
    "chevron_down": """<svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.85)" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>""",
}

GITHUB_REPO_URL = "https://github.com/Master-Faraz/Wispo-ASR"
GITHUB_BUG_REPORT_URL = f"{GITHUB_REPO_URL}/issues/new"
LINKEDIN_PROFILE_URL = "https://www.linkedin.com/in/master-faraz"


def _load_settings_css() -> str:
    css_path = Path(__file__).resolve().parent / "assets" / "settings.css"
    if css_path.is_file():
        return css_path.read_text(encoding="utf-8")
    return ""


_MACOS_LIQUID_GLASS_CSS = _load_settings_css()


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
        self._hotkey_keys = tuple(self._config.hotkey.keys)
        self._dictionary_entries_list = list(self._config.dictionary)

        # UI Widget references
        self.window = None
        self._speed_dialog = None
        self._gtk_app = None
        self._status_label = gtk.Label(xalign=0, wrap=True, max_width_chars=70)
        self._download_cancel_events: dict[str, threading.Event] = {}

        self._capture_stop = threading.Event()

        # Push-to-talk Studio state
        self._is_capturing_shortcut = False
        self._ptt_hotkey_box = None
        self._ptt_record_btn = None
        self._ptt_status_lbl = None
        self._ptt_preset_rows: dict[str, object] = {}
        self._ptt_preset_radio_imgs: dict[str, object] = {}

        # Audio & Mic state
        self._selected_audio_device = self._config.audio.device
        self._vad_rms_threshold = float(self._config.vad.rms_threshold)
        self._vad_noise_mult = float(self._config.vad.noise_multiplier)
        self._vad_hangover_ms = int(self._config.vad.hangover_ms)
        self._vad_highpass_hz = float(self._config.vad.highpass_hz)

        self._is_testing_mic = False
        self._test_capture: AudioCapture | None = None
        self._test_timer_id: int | None = None
        self._meter_level = 0.0
        self._meter_target = 0.0

        # Audio widgets
        self._test_mic_btn = None
        self._test_vu_meter = None
        self._test_db_label = None
        self._test_speech_badge = None
        self._rms_scale = None
        self._rms_val_lbl = None
        self._hangover_scale = None
        self._hangover_val_lbl = None
        self._highpass_scale = None
        self._highpass_val_lbl = None
        self._preset_pills: dict[str, object] = {}
        self._mic_device_rows: dict[str, object] = {}
        self._mic_radio_indicators: dict[str, object] = {}
        self._devices_list_box = None

        # Dictionary Studio state
        self._dict_search_query = ""
        self._dict_rules_vbox = None
        self._dict_badge_lbl = None
        self._dict_count_lbl = None
        self._dict_new_phrase_entry = None
        self._dict_new_repl_entry = None
        self._dict_add_feedback = None
        self._dict_test_input = None
        self._dict_test_output = None

        # Hardware & Compute state
        self._hardware_threads = int(self._config.asr.threads)
        # Hardware widgets
        self._hw_threads_scale = None
        self._hw_threads_val_lbl = None
        # Navigation state
        self._main_stack = None
        self._sidebar_nav_rows: dict[str, object] = {}

        # Engine status card state
        self._engine_state = "initializing"
        self._engine_title = "Loading Engine..."
        self._engine_sub = "Initializing transcription"
        self._engine_ready_sub = "TinyASR • CPU"
        self._engine_stack = None
        self._status_dot = None
        self._loading_pbar = None
        self._loading_pct_label = None
        self._loading_title_label = None
        self._loading_sub_label = None
        self._ready_title_label = None
        self._ready_sub_label = None

    def _make_svg(self, name: str):
        from gi.repository import Gdk, GLib

        svg_data = SVG_ICONS[name].encode("utf-8")
        bytes_data = GLib.Bytes.new(svg_data)
        texture = Gdk.Texture.new_from_bytes(bytes_data)
        img = self.gtk.Image.new_from_paintable(texture)
        img.set_halign(self.gtk.Align.CENTER)
        img.set_valign(self.gtk.Align.CENTER)
        return img

    def _make_badge(self, name: str, css_class: str = "audio-badge", size: int = 28):
        gtk = self.gtk
        badge = gtk.Box(valign=gtk.Align.CENTER, halign=gtk.Align.CENTER)
        badge.add_css_class(css_class)
        badge.set_size_request(size, size)
        badge.set_hexpand(False)
        badge.set_vexpand(False)

        ic = self._make_svg(name)
        ic.set_halign(gtk.Align.CENTER)
        ic.set_valign(gtk.Align.CENTER)
        ic.set_hexpand(True)
        ic.set_vexpand(True)
        badge.append(ic)
        return badge

    def _make_brand_icon(self, badge=None, pixel_size: int = 32):
        from wispo.desktop import find_logo_path

        logo_path = find_logo_path()
        if logo_path and logo_path.is_file():
            try:
                from gi.repository import Gdk, GdkPixbuf, GLib

                # Render at 2x scale for crisp retina display
                render_scale = pixel_size * 2
                pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(logo_path), render_scale, render_scale, True)
                success, buffer = pixbuf.save_to_bufferv("png", [], [])
                if success:
                    bytes_data = GLib.Bytes.new(buffer)
                    texture = Gdk.Texture.new_from_bytes(bytes_data)
                    img = self.gtk.Image.new_from_paintable(texture)
                    img.set_pixel_size(pixel_size)
                    img.set_hexpand(False)
                    img.set_vexpand(False)
                    return img
            except Exception:
                pass
        if badge is not None:
            badge.add_css_class("is-fallback")
        return self._make_svg("cube")

    def _apply_css(self) -> None:
        from gi.repository import Gdk

        display = Gdk.Display.get_default()
        if display is not None:
            provider = self.gtk.CssProvider()
            provider.load_from_data(_MACOS_LIQUID_GLASS_CSS.encode("utf-8"))
            self.gtk.StyleContext.add_provider_for_display(
                display,
                provider,
                self.gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    def build(self, app):
        gtk = self.gtk
        self._gtk_app = app
        self._apply_css()

        window = gtk.ApplicationWindow(application=app, title="Wispo ASR")
        window.set_icon_name(APP_ID)
        window.set_default_size(1040, 720)
        window.set_size_request(850, 560)  # Responsive minimum size
        window.set_resizable(True)
        window.set_decorated(False)  # Frameless for native macOS style
        window.add_css_class("macos-window")
        self.window = window
        app.connect("shutdown", self._close_speed_dialog)

        # Top-level layout: Horizontal layout so sidebar spans full vertical height
        root_hbox = gtk.Box(orientation=gtk.Orientation.HORIZONTAL)
        root_hbox.set_hexpand(True)
        root_hbox.set_vexpand(True)

        # 1. Left Sidebar (Full height, fixed width)
        sidebar = self._build_sidebar()
        sidebar.set_size_request(215, -1)
        sidebar.set_hexpand(False)
        sidebar.set_vexpand(True)
        root_hbox.append(sidebar)

        # 2. Right Container (VBox: Header + Main Body + Footer)
        right_vbox = gtk.Box(orientation=gtk.Orientation.VERTICAL)
        right_vbox.set_hexpand(True)
        right_vbox.set_vexpand(True)

        # Main Stack for switching between sections
        self._main_stack = gtk.Stack()
        self._main_stack.set_transition_type(gtk.StackTransitionType.CROSSFADE)
        self._main_stack.set_transition_duration(150)
        self._main_stack.set_hexpand(True)
        self._main_stack.set_vexpand(True)

        self._main_stack.add_named(self._build_dictation_panel(), "dictation")

        # 2. Audio Section (Full width)
        audio_panel = self._build_audio_panel()
        self._main_stack.add_named(audio_panel, "audio")

        # 3. Push-to-talk Section (Full width studio)
        ptt_panel = self._build_push_to_talk_panel()
        self._main_stack.add_named(ptt_panel, "push_to_talk")

        # 4. Dictionary Section (Full width studio)
        dict_panel = self._build_dictionary_panel()
        self._main_stack.add_named(dict_panel, "dictionary")

        # 6. About Section (Full width studio)
        about_panel = self._build_about_panel()
        self._main_stack.add_named(about_panel, "about")

        # Wrap stack in a window handle so the user can drag window anywhere
        handle = gtk.WindowHandle()
        handle.set_hexpand(True)
        handle.set_vexpand(True)
        handle.set_child(self._main_stack)
        right_vbox.append(handle)

        # Bottom Footer Bar (anchored flush to the bottom)
        footer = self._build_footer()
        footer.set_hexpand(True)
        footer.set_valign(gtk.Align.END)
        right_vbox.append(footer)

        root_hbox.append(right_vbox)

        window.connect("close-request", self._on_window_close_request)
        window.connect("notify::maximized", self._on_maximized_notify)
        window.connect("notify::fullscreened", self._on_maximized_notify)
        window.set_child(root_hbox)

        return window

    # -------------------------------------------------------------------------
    # Window Actions: Traffic Lights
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

    def _on_red_clicked(self, *_args) -> None:
        """Hide the application window to the background; keep Wispo ASR running in the dock."""
        self._on_window_close_request()

    def _on_yellow_clicked(self, *_args) -> None:
        """Minimize the application window."""
        if not self.window:
            return
        self.window.minimize()

    def _on_green_clicked(self, *_args) -> None:
        """Maximize or restore the application window."""
        if not self.window:
            return
        if self.window.is_maximized() or self.window.is_fullscreen():
            self.window.unmaximize()
            self._update_maximized_state(False)
        else:
            self.window.maximize()
            self._update_maximized_state(True)

    def _on_window_close_request(self, *_args) -> bool:
        """Hide window to background instead of quitting."""
        self._stop_mic_test()
        self._stop_capture()
        if self.window:
            self.window.set_visible(False)
        return True

    def _on_quit_clicked(self, *_args) -> None:
        """Completely quit the application and background service."""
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

    # -------------------------------------------------------------------------
    # Column 1: Left Sidebar (Full Height)
    # -------------------------------------------------------------------------
    def _build_sidebar(self):
        gtk = self.gtk
        vbox = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=10)
        vbox.add_css_class("sidebar-panel")

        # Top Traffic Light Window Controls
        traffic_box = gtk.Box(spacing=8, orientation=gtk.Orientation.HORIZONTAL)
        traffic_box.add_css_class("traffic-box")
        traffic_box.set_margin_top(4)
        traffic_box.set_margin_bottom(12)

        # Red = Quit Application (Cross icon on hover)
        r = gtk.Button()
        r.add_css_class("traffic-light")
        r.add_css_class("traffic-red")
        r.set_size_request(14, 14)
        r.set_valign(gtk.Align.CENTER)
        r.set_child(self._make_svg("traffic_close"))
        r.set_cursor_from_name("pointer")
        r.set_tooltip_text("Hide to background (Wispo ASR remains active in dock)")
        r.connect("clicked", self._on_red_clicked)

        # Yellow = Minimize (Minus icon on hover)
        y = gtk.Button()
        y.add_css_class("traffic-light")
        y.add_css_class("traffic-yellow")
        y.set_size_request(14, 14)
        y.set_valign(gtk.Align.CENTER)
        y.set_child(self._make_svg("traffic_min"))
        y.set_cursor_from_name("pointer")
        y.set_tooltip_text("Minimize window")
        y.connect("clicked", self._on_yellow_clicked)

        # Green = Maximize / Full Screen (Windows/macOS square icon on hover)
        g = gtk.Button()
        g.add_css_class("traffic-light")
        g.add_css_class("traffic-green")
        g.set_size_request(14, 14)
        g.set_valign(gtk.Align.CENTER)
        g.set_child(self._make_svg("traffic_max"))
        g.set_cursor_from_name("pointer")
        g.set_tooltip_text("Maximize / Restore window")
        g.connect("clicked", self._on_green_clicked)

        traffic_box.append(r)
        traffic_box.append(y)
        traffic_box.append(g)
        vbox.append(traffic_box)

        # App Brand Header
        brand_box = gtk.Box(spacing=10, orientation=gtk.Orientation.HORIZONTAL)
        brand_box.set_margin_bottom(14)
        brand_box.set_hexpand(False)

        badge = gtk.Box(valign=gtk.Align.CENTER, halign=gtk.Align.START)
        badge.set_hexpand(False)
        badge.set_vexpand(False)
        badge.set_size_request(32, 32)
        badge.add_css_class("app-brand-badge")
        brand_icon = self._make_brand_icon(badge)
        badge.append(brand_icon)
        brand_box.append(badge)

        brand_text = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=1)
        brand_text.set_hexpand(False)
        title = gtk.Label(label="Wispo ASR", xalign=0)
        title.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Wispo ASR</span>")
        sub = gtk.Label(label="Transcribe. Anywhere.", xalign=0)
        sub.set_markup("<span font_size='8.5pt' alpha='55%'>Transcribe. Anywhere.</span>")
        brand_text.append(title)
        brand_text.append(sub)
        brand_box.append(brand_text)
        vbox.append(brand_box)

        # Nav Items with crisp SVGs
        nav_items = [
            ("Dictation", "Language packs & CPU", "cube", True, "dictation"),
            ("Audio", "Microphone & detection", "microphone", False, "audio"),
            ("Push-to-talk", "Keyboard shortcut", "keyboard", False, "push_to_talk"),
            ("Dictionary", "Custom word corrections", "book", False, "dictionary"),
            ("About", "Version & support", "info", False, "about"),
        ]

        self._sidebar_nav_rows.clear()
        for item_name, subtitle, icon_key, is_active, tab_tag in nav_items:
            row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
            row.add_css_class("nav-item")
            if is_active:
                row.add_css_class("nav-item-active")

            # Dedicated fixed icon slot for perfect vertical axis and center alignment
            icon_box = gtk.Box(valign=gtk.Align.CENTER, halign=gtk.Align.CENTER)
            icon_box.set_size_request(24, 24)
            icon_box.set_hexpand(False)
            icon_box.set_vexpand(False)

            ic = self._make_svg(icon_key)
            ic.set_halign(gtk.Align.CENTER)
            ic.set_valign(gtk.Align.CENTER)
            ic.set_hexpand(True)
            ic.set_vexpand(True)
            icon_box.append(ic)
            row.append(icon_box)

            text_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=1)
            t = gtk.Label(label=item_name, xalign=0)
            t.set_markup(f"<span font_weight='600' font_size='9pt' color='#ffffff'>{pango_esc(item_name)}</span>")
            s = gtk.Label(label=subtitle, xalign=0)
            s.set_markup(f"<span font_size='8pt' alpha='55%'>{pango_esc(subtitle)}</span>")
            text_col.append(t)
            text_col.append(s)
            row.append(text_col)

            click = gtk.GestureClick()
            click.connect("released", lambda _g, _n, _x, _y, t=tab_tag: self._switch_section(t))
            row.add_controller(click)
            row.set_cursor_from_name("pointer")
            self._sidebar_nav_rows[tab_tag] = row

            vbox.append(row)

        vbox.append(gtk.Box(vexpand=True))

        # Bottom Engine Status Card
        vbox.append(self._build_engine_status_card())

        return vbox

    def _build_engine_status_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL)
        card.add_css_class("engine-status-card")
        card.set_hexpand(True)
        card.set_valign(gtk.Align.END)

        self._engine_stack = gtk.Stack()
        self._engine_stack.set_transition_type(gtk.StackTransitionType.CROSSFADE)
        self._engine_stack.set_transition_duration(200)

        # 1. Startup Loading View (Progress Bar + Percentage numbers)
        loading_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=5)

        top_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=6)
        self._loading_title_label = gtk.Label(xalign=0)
        self._loading_title_label.set_hexpand(True)
        self._loading_title_label.set_markup(
            f"<span font_weight='600' font_size='8.5pt' color='#ffffff'>{pango_esc(self._engine_title)}</span>"
        )
        top_row.append(self._loading_title_label)

        self._loading_pct_label = gtk.Label(xalign=1)
        self._loading_pct_label.set_markup(
            "<span font_weight='700' font_size='8.5pt' color='#8b75ff'>0%</span>"
        )
        top_row.append(self._loading_pct_label)
        loading_box.append(top_row)

        self._loading_pbar = gtk.ProgressBar()
        self._loading_pbar.add_css_class("sidebar-loading-bar")
        self._loading_pbar.set_fraction(0.0)
        loading_box.append(self._loading_pbar)

        self._loading_sub_label = gtk.Label(xalign=0)
        self._loading_sub_label.set_markup(
            f"<span font_size='7.5pt' alpha='55%'>{pango_esc(self._engine_sub)}</span>"
        )
        loading_box.append(self._loading_sub_label)

        # 2. Ready View (Clean static dot + Engine Ready, exact match to screenshot)
        ready_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=11)
        ready_box.set_valign(gtk.Align.CENTER)

        dot_box = gtk.Box(valign=gtk.Align.CENTER, halign=gtk.Align.CENTER)
        dot_box.set_size_request(16, 16)
        dot_box.set_hexpand(False)
        dot_box.set_vexpand(False)

        self._status_dot = gtk.Box()
        self._status_dot.add_css_class("status-dot")
        self._status_dot.add_css_class("status-dot-ready")
        self._status_dot.set_valign(gtk.Align.CENTER)
        self._status_dot.set_halign(gtk.Align.CENTER)
        dot_box.append(self._status_dot)
        ready_box.append(dot_box)

        text_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2)
        text_col.set_hexpand(True)
        text_col.set_valign(gtk.Align.CENTER)

        self._ready_title_label = gtk.Label(xalign=0)
        self._ready_title_label.set_markup(
            "<span font_weight='600' font_size='9.5pt' color='#ffffff'>Engine Ready</span>"
        )
        text_col.append(self._ready_title_label)

        self._ready_sub_label = gtk.Label(xalign=0)
        ready_sub_text = self._engine_ready_sub or "TinyASR • CPU"
        self._ready_sub_label.set_markup(
            f"<span font_size='8pt' color='#9ca3af'>{pango_esc(ready_sub_text)}</span>"
        )
        text_col.append(self._ready_sub_label)

        ready_box.append(text_col)

        self._engine_stack.add_named(loading_box, "loading")
        self._engine_stack.add_named(ready_box, "ready")

        initial_view = "ready" if self._engine_state == "ready" else "loading"
        self._engine_stack.set_visible_child_name(initial_view)

        card.append(self._engine_stack)
        return card

    def set_loading_progress(self, percent: int, title: str = "Loading Engine...", subtitle: str = "") -> None:
        """Update the startup loading progress bar and percentage numbers in a thread-safe manner."""
        from gi.repository import GLib

        pct = max(0, min(100, int(percent)))
        self._engine_state = "initializing"
        self._engine_title = title
        self._engine_sub = subtitle

        def _update():
            if not hasattr(self, "_engine_stack") or self._engine_stack is None:
                return False

            if self._engine_stack.get_visible_child_name() != "loading":
                self._engine_stack.set_visible_child_name("loading")

            if hasattr(self, "_loading_pbar") and self._loading_pbar is not None:
                self._loading_pbar.set_fraction(pct / 100.0)

            if hasattr(self, "_loading_pct_label") and self._loading_pct_label is not None:
                self._loading_pct_label.set_markup(
                    f"<span font_weight='700' font_size='8.5pt' color='#8b75ff'>{pct}%</span>"
                )

            if hasattr(self, "_loading_title_label") and self._loading_title_label is not None:
                self._loading_title_label.set_markup(
                    f"<span font_weight='600' font_size='8.5pt' color='#ffffff'>{pango_esc(title)}</span>"
                )

            if hasattr(self, "_loading_sub_label") and self._loading_sub_label is not None:
                self._loading_sub_label.set_markup(
                    f"<span font_size='7.5pt' alpha='55%'>{pango_esc(subtitle)}</span>"
                )
            return False

        GLib.idle_add(_update)

    def set_model_loaded(self, info: str = "") -> None:
        """Switch to the static 'Engine Ready' card once warmup is complete. Decouples UI."""
        from gi.repository import GLib

        self._engine_state = "ready"
        if info:
            self._engine_ready_sub = info

        def _update():
            if not hasattr(self, "_engine_stack") or self._engine_stack is None:
                return False

            if hasattr(self, "_ready_sub_label") and self._ready_sub_label is not None and info:
                self._ready_sub_label.set_markup(
                    f"<span font_size='8pt' color='#9ca3af'>{pango_esc(info)}</span>"
                )

            if self._engine_stack.get_visible_child_name() != "ready":
                self._engine_stack.set_visible_child_name("ready")
            if hasattr(self, "_status_label") and self._status_label is not None:
                current_text = self._status_label.get_text() or ""
                if "Reloading model" in current_text:
                    self._status_label.set_markup(
                        "<span font_size='8.5pt' font_weight='700' color='#34d399'>● Model loaded and ready!</span>"
                    )
            return False

        GLib.idle_add(_update)

    def set_engine_status(self, state: str, title: str, subtitle: str = "") -> None:
        """Backward compatibility helper for engine status. Dictation states are ignored."""
        if state == "ready":
            self.set_model_loaded(subtitle)
        elif state == "initializing":
            self.set_loading_progress(10, title, subtitle)

    # -------------------------------------------------------------------------
    # Navigation & Section Switching
    # -------------------------------------------------------------------------
    def _switch_section(self, target_tag: str) -> None:
        if target_tag != "audio" and self._is_testing_mic:
            self._stop_mic_test()
        if target_tag != "push_to_talk" and self._is_capturing_shortcut:
            self._stop_capture()

        for tag, row in self._sidebar_nav_rows.items():
            if tag == target_tag:
                row.add_css_class("nav-item-active")
            else:
                row.remove_css_class("nav-item-active")

        if self._main_stack:
            self._main_stack.set_visible_child_name(target_tag)

    def _build_audio_panel(self):
        gtk = self.gtk

        scroller = gtk.ScrolledWindow()
        scroller.set_policy(gtk.PolicyType.NEVER, gtk.PolicyType.EXTERNAL)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)

        vbox = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=14)
        vbox.add_css_class("audio-panel")
        vbox.set_hexpand(True)

        # 1. Header Title Row
        top_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        head_text = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title = gtk.Label(label="Audio", xalign=0)
        title.set_markup("<span font_weight='800' font_size='18pt' color='#ffffff'>Audio</span>")
        sub = gtk.Label(label="Configure microphones, live level monitoring, and voice activity detection.", xalign=0)
        sub.set_markup("<span font_size='9pt' alpha='55%'>Configure microphones, live level monitoring, and voice activity detection.</span>")
        head_text.append(title)
        head_text.append(sub)
        top_row.append(head_text)

        vbox.append(top_row)

        # 2. Card: Live VU Meter
        vbox.append(self._build_mic_meter_card())

        # 3. Card: Input Devices
        vbox.append(self._build_mic_devices_card())

        # 4. Card: VAD Sensitivity & Sliders
        vbox.append(self._build_vad_sensitivity_card())

        scroller.set_child(vbox)
        return scroller

    def _build_mic_meter_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)
        card.add_css_class("audio-card")

        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        badge = self._make_badge("microphone", "audio-badge", 28)
        hdr.append(badge)

        t_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(label="Live Microphone Input", xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Live Microphone Input</span>")
        s = gtk.Label(label="Monitor real-time audio volume and test voice activity detection triggers.", xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>Monitor real-time audio volume and test voice activity detection triggers.</span>")
        t_col.append(t)
        t_col.append(s)
        hdr.append(t_col)

        test_btn = gtk.Button(label="▶ Test Microphone")
        test_btn.add_css_class("btn-test-mic")
        test_btn.set_valign(gtk.Align.CENTER)
        test_btn.set_cursor_from_name("pointer")
        test_btn.connect("clicked", self._toggle_mic_test)
        self._test_mic_btn = test_btn
        hdr.append(test_btn)
        card.append(hdr)

        # VU Meter Progress Bar
        meter_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=6)
        vu = gtk.ProgressBar()
        vu.add_css_class("vu-meter-bar")
        vu.set_fraction(0.0)
        self._test_vu_meter = vu
        meter_col.append(vu)

        # dB Scale markings
        scale_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL)
        db_marks = ["-60 dB", "-45 dB", "-30 dB", "-20 dB", "-10 dB", "-3 dB", "0 dB"]
        for idx, mark in enumerate(db_marks):
            lbl = gtk.Label(label=mark)
            lbl.set_markup(f"<span font_size='7.5pt' alpha='40%'>{mark}</span>")
            if idx == 0:
                lbl.set_halign(gtk.Align.START)
                lbl.set_hexpand(True)
            elif idx == len(db_marks) - 1:
                lbl.set_halign(gtk.Align.END)
            else:
                lbl.set_halign(gtk.Align.CENTER)
                lbl.set_hexpand(True)
            scale_box.append(lbl)
        meter_col.append(scale_box)
        card.append(meter_col)

        # Status & Speech Detection readout
        status_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=12)
        status_row.set_margin_top(4)

        db_lbl = gtk.Label(xalign=0, hexpand=True)
        db_lbl.set_markup("<span font_size='9pt' alpha='50%'>Idle • Click Test Microphone to begin monitoring</span>")
        self._test_db_label = db_lbl
        status_row.append(db_lbl)

        thresh_note = gtk.Label(xalign=1)
        thresh_note.set_markup(f"<span font_size='8pt' alpha='50%'>VAD Threshold: {self._vad_rms_threshold:.4f}</span>")
        status_row.append(thresh_note)

        speech_badge = gtk.Label()
        speech_badge.add_css_class("badge-speech-idle")
        speech_badge.set_markup("<span font_size='8.5pt' alpha='60%'>● Idle</span>")
        self._test_speech_badge = speech_badge
        status_row.append(speech_badge)

        card.append(status_row)
        return card

    def _build_mic_devices_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)
        card.add_css_class("audio-card")

        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        badge = self._make_badge("wave", "audio-badge", 28)
        hdr.append(badge)

        t_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(label="Input Device", xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Input Device</span>")
        s = gtk.Label(label="Select the audio capture source used by Wispo ASR.", xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>Select the audio capture source used by Wispo ASR.</span>")
        t_col.append(t)
        t_col.append(s)
        hdr.append(t_col)

        rescan_btn = gtk.Button()
        rescan_btn.add_css_class("btn-learn")
        rescan_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=6)
        rescan_box.append(self._make_svg("refresh"))
        rescan_lbl = gtk.Label(label="Rescan")
        rescan_box.append(rescan_lbl)
        rescan_btn.set_child(rescan_box)
        rescan_btn.set_cursor_from_name("pointer")
        rescan_btn.connect("clicked", lambda *_: self._render_device_rows())
        hdr.append(rescan_btn)
        card.append(hdr)

        self._devices_list_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=4)
        self._render_device_rows()
        card.append(self._devices_list_box)

        return card

    def _scan_audio_devices(self) -> list[dict]:
        devices = [
            {
                "id": "auto",
                "name": "Auto-Detect Microphone",
                "sub": "Automatically selects primary built-in digital mic or active session input",
                "tag": "Recommended",
            },
            {
                "id": "default",
                "name": "PipeWire Session Default",
                "sub": "Follows desktop ALSA / PipeWire session default routing",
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
                        "sub": f"PipeWire node: {node}",
                        "tag": tag,
                    })
        except Exception:
            pass
        return devices

    def _render_device_rows(self) -> None:
        gtk = self.gtk
        if not self._devices_list_box:
            return

        child = self._devices_list_box.get_first_child()
        while child:
            next_child = child.get_next_sibling()
            self._devices_list_box.remove(child)
            child = next_child

        self._mic_device_rows.clear()
        self._mic_radio_indicators.clear()

        devices = self._scan_audio_devices()
        for dev in devices:
            dev_id = dev["id"]
            is_selected = (self._selected_audio_device == dev_id)

            row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=12)
            row.add_css_class("mic-device-row")
            if is_selected:
                row.add_css_class("mic-device-selected")

            radio_img = self._make_svg("radio_on" if is_selected else "radio_off")
            radio_img.set_valign(gtk.Align.CENTER)
            row.append(radio_img)
            self._mic_radio_indicators[dev_id] = radio_img

            info_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
            name_lbl = gtk.Label(xalign=0)
            name_lbl.set_markup(f"<span font_weight='600' font_size='9.5pt' color='#ffffff'>{pango_esc(dev['name'])}</span>")
            sub_lbl = gtk.Label(xalign=0)
            sub_lbl.set_markup(f"<span font_size='8pt' alpha='50%'>{pango_esc(dev['sub'])}</span>")
            info_col.append(name_lbl)
            info_col.append(sub_lbl)
            row.append(info_col)

            if dev["tag"]:
                tag_lbl = gtk.Label()
                tag_lbl.add_css_class("pill-recommended" if dev["tag"] == "Recommended" else "pill-size")
                tag_lbl.set_markup(f"<span font_weight='700' font_size='8pt'>{pango_esc(dev['tag'])}</span>")
                tag_lbl.set_valign(gtk.Align.CENTER)
                row.append(tag_lbl)

            click = gtk.GestureClick()
            click.connect("released", lambda _g, _n, _x, _y, d=dev_id: self._select_audio_device(d))
            row.add_controller(click)
            row.set_cursor_from_name("pointer")

            self._mic_device_rows[dev_id] = row
            self._devices_list_box.append(row)

    def _select_audio_device(self, dev_id: str) -> None:
        from gi.repository import Gdk, GLib

        self._selected_audio_device = dev_id
        for d_id, row in self._mic_device_rows.items():
            is_sel = (d_id == dev_id)
            if is_sel:
                row.add_css_class("mic-device-selected")
            else:
                row.remove_css_class("mic-device-selected")
            if d_id in self._mic_radio_indicators:
                svg_data = SVG_ICONS["radio_on" if is_sel else "radio_off"].encode("utf-8")
                bytes_data = GLib.Bytes.new(svg_data)
                tex = Gdk.Texture.new_from_bytes(bytes_data)
                self._mic_radio_indicators[d_id].set_from_paintable(tex)

        if self._is_testing_mic:
            self._stop_mic_test()
            self._start_mic_test()

        target = resolve_mic(dev_id)
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#a5b4fc'>Selected audio input: {pango_esc(target.description)}. Click Save to apply.</span>")

    def _build_vad_sensitivity_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=14)
        card.add_css_class("audio-card")

        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        badge = self._make_badge("sliders", "audio-badge", 28)
        hdr.append(badge)

        t_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(label="Voice Activity Detection (VAD)", xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Voice Activity Detection (VAD)</span>")
        s = gtk.Label(label="Tune speech energy thresholds and trailing silence parameters.", xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>Tune speech energy thresholds and trailing silence parameters.</span>")
        t_col.append(t)
        t_col.append(s)
        hdr.append(t_col)

        presets_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=6)
        presets_box.set_valign(gtk.Align.CENTER)
        preset_configs = [
            ("Quiet", 0.008, 600, 60.0),
            ("Balanced", 0.015, 700, 80.0),
            ("Noisy", 0.035, 850, 120.0),
        ]
        for pname, prms, phang, phigh in preset_configs:
            btn = gtk.Button(label=pname)
            btn.add_css_class("preset-pill")
            if abs(self._vad_rms_threshold - prms) < 0.003:
                btn.add_css_class("preset-pill-active")
            btn.set_cursor_from_name("pointer")
            btn.connect("clicked", lambda *_, n=pname, r=prms, h=phang, f=phigh: self._apply_vad_preset(r, h, f, n))
            self._preset_pills[pname] = btn
            presets_box.append(btn)
        hdr.append(presets_box)
        card.append(hdr)

        # 1. Slider: RMS Energy Threshold
        rms_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=4)
        rms_top = gtk.Box(orientation=gtk.Orientation.HORIZONTAL)
        rms_lbl = gtk.Label(xalign=0, hexpand=True)
        rms_lbl.set_markup("<span font_weight='600' font_size='9pt' color='#ffffff'>Speech RMS Threshold</span>")
        self._rms_val_lbl = gtk.Label(xalign=1)
        self._rms_val_lbl.set_markup(f"<span font_weight='700' font_size='9.5pt' color='#a5b4fc'>{self._vad_rms_threshold:.4f}</span>")
        rms_top.append(rms_lbl)
        rms_top.append(self._rms_val_lbl)
        rms_box.append(rms_top)

        rms_scale = gtk.Scale.new_with_range(gtk.Orientation.HORIZONTAL, 0.002, 0.080, 0.001)
        rms_scale.add_css_class("glass-scale")
        rms_scale.set_value(self._vad_rms_threshold)
        rms_scale.set_draw_value(False)
        rms_scale.set_hexpand(True)
        rms_scale.connect("value-changed", self._on_rms_scale_changed)
        self._rms_scale = rms_scale
        rms_box.append(rms_scale)

        rms_sub = gtk.Label(xalign=0)
        rms_sub.set_markup("<span font_size='8pt' alpha='45%'>Absolute energy floor. Speech quieter than this is ignored. Lower is more sensitive.</span>")
        rms_box.append(rms_sub)
        card.append(rms_box)

        # 2. Slider: Hangover Duration (ms)
        hang_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=4)
        hang_top = gtk.Box(orientation=gtk.Orientation.HORIZONTAL)
        hang_lbl = gtk.Label(xalign=0, hexpand=True)
        hang_lbl.set_markup("<span font_weight='600' font_size='9pt' color='#ffffff'>Trailing Silence (Hangover)</span>")
        self._hangover_val_lbl = gtk.Label(xalign=1)
        self._hangover_val_lbl.set_markup(f"<span font_weight='700' font_size='9.5pt' color='#a5b4fc'>{self._vad_hangover_ms} ms</span>")
        hang_top.append(hang_lbl)
        hang_top.append(self._hangover_val_lbl)
        hang_box.append(hang_top)

        hang_scale = gtk.Scale.new_with_range(gtk.Orientation.HORIZONTAL, 200, 1500, 50)
        hang_scale.add_css_class("glass-scale")
        hang_scale.set_value(self._vad_hangover_ms)
        hang_scale.set_draw_value(False)
        hang_scale.set_hexpand(True)
        hang_scale.connect("value-changed", self._on_hangover_scale_changed)
        self._hangover_scale = hang_scale
        hang_box.append(hang_scale)

        hang_sub = gtk.Label(xalign=0)
        hang_sub.set_markup("<span font_size='8pt' alpha='45%'>How long to keep recording after voice drops to capture complete sentence endings.</span>")
        hang_box.append(hang_sub)
        card.append(hang_box)

        # 3. Slider: High-Pass Filter (Hz)
        high_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=4)
        high_top = gtk.Box(orientation=gtk.Orientation.HORIZONTAL)
        high_lbl = gtk.Label(xalign=0, hexpand=True)
        high_lbl.set_markup("<span font_weight='600' font_size='9pt' color='#ffffff'>High-Pass Filter Cutoff</span>")
        self._highpass_val_lbl = gtk.Label(xalign=1)
        self._highpass_val_lbl.set_markup(f"<span font_weight='700' font_size='9.5pt' color='#a5b4fc'>{int(self._vad_highpass_hz)} Hz</span>")
        high_top.append(high_lbl)
        high_top.append(self._highpass_val_lbl)
        high_box.append(high_top)

        high_scale = gtk.Scale.new_with_range(gtk.Orientation.HORIZONTAL, 20, 250, 10)
        high_scale.add_css_class("glass-scale")
        high_scale.set_value(self._vad_highpass_hz)
        high_scale.set_draw_value(False)
        high_scale.set_hexpand(True)
        high_scale.connect("value-changed", self._on_highpass_scale_changed)
        self._highpass_scale = high_scale
        high_box.append(high_scale)

        high_sub = gtk.Label(xalign=0)
        high_sub.set_markup("<span font_size='8pt' alpha='45%'>Attenuates table thumps, fan vibrations, and low-frequency HVAC rumble before VAD processing.</span>")
        high_box.append(high_sub)
        card.append(high_box)

        return card


    def _on_rms_scale_changed(self, scale) -> None:
        val = scale.get_value()
        self._vad_rms_threshold = val
        if self._rms_val_lbl:
            self._rms_val_lbl.set_markup(f"<span font_weight='700' font_size='9.5pt' color='#a5b4fc'>{val:.4f}</span>")
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#a5b4fc'>VAD RMS Threshold set to {val:.4f}. Click Save to apply.</span>")

    def _on_hangover_scale_changed(self, scale) -> None:
        val = int(scale.get_value())
        self._vad_hangover_ms = val
        if self._hangover_val_lbl:
            self._hangover_val_lbl.set_markup(f"<span font_weight='700' font_size='9.5pt' color='#a5b4fc'>{val} ms</span>")
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#a5b4fc'>VAD Hangover set to {val} ms. Click Save to apply.</span>")

    def _on_highpass_scale_changed(self, scale) -> None:
        val = scale.get_value()
        self._vad_highpass_hz = val
        if self._highpass_val_lbl:
            self._highpass_val_lbl.set_markup(f"<span font_weight='700' font_size='9.5pt' color='#a5b4fc'>{int(val)} Hz</span>")
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#a5b4fc'>High-Pass Filter set to {int(val)} Hz. Click Save to apply.</span>")

    def _apply_vad_preset(self, rms: float, hangover: int, highpass: float, name: str) -> None:
        self._vad_rms_threshold = rms
        self._vad_hangover_ms = hangover
        self._vad_highpass_hz = highpass
        if self._rms_scale:
            self._rms_scale.set_value(rms)
        if self._hangover_scale:
            self._hangover_scale.set_value(hangover)
        if self._highpass_scale:
            self._highpass_scale.set_value(highpass)
        for pname, btn in self._preset_pills.items():
            if pname == name:
                btn.add_css_class("preset-pill-active")
            else:
                btn.remove_css_class("preset-pill-active")
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#34d399'>Applied {name} preset. Click Save to apply.</span>")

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
            self._test_capture.start()
            self._is_testing_mic = True
            self._meter_level = 0.0
            self._meter_target = 0.0
            if self._test_mic_btn:
                self._test_mic_btn.remove_css_class("btn-test-mic")
                self._test_mic_btn.add_css_class("btn-test-mic-active")
                self._test_mic_btn.set_label("⏹ Stop Test")
            self._status_label.set_markup(f"<span font_size='8.5pt' color='#a5b4fc'>Testing microphone: {pango_esc(target.description)}</span>")
            self._test_timer_id = GLib.timeout_add(40, self._on_mic_test_tick)
        except Exception as exc:
            self._is_testing_mic = False
            self._test_capture = None
            self._status_label.set_markup(f"<span font_size='8.5pt' color='#f87171'>Microphone test failed: {pango_esc(str(exc))}</span>")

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
            self._test_mic_btn.remove_css_class("btn-test-mic-active")
            self._test_mic_btn.add_css_class("btn-test-mic")
            self._test_mic_btn.set_label("▶ Test Microphone")
        if self._test_vu_meter:
            self._test_vu_meter.set_fraction(0.0)
        if self._test_db_label:
            self._test_db_label.set_markup("<span font_size='9pt' alpha='50%'>Idle • Click Test to monitor</span>")
        if self._test_speech_badge:
            self._test_speech_badge.remove_css_class("badge-speech-detected")
            self._test_speech_badge.add_css_class("badge-speech-idle")
            self._test_speech_badge.set_markup("<span font_size='9pt' alpha='60%'>● Idle</span>")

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

        db = 20 * math.log10(max(self._meter_level, 1e-4))
        fraction = max(0.0, min(1.0, (db + 60.0) / 60.0))

        if self._test_vu_meter:
            self._test_vu_meter.set_fraction(fraction)

        is_speech = self._meter_level >= self._vad_rms_threshold
        if self._test_db_label:
            self._test_db_label.set_markup(
                f"<span font_weight='700' font_size='10pt' color='#ffffff'>{db:+.1f} dB</span> "
                f"<span font_size='8.5pt' alpha='55%'>RMS: {self._meter_level:.4f}</span>"
            )

        if self._test_speech_badge:
            if is_speech:
                self._test_speech_badge.remove_css_class("badge-speech-idle")
                self._test_speech_badge.add_css_class("badge-speech-detected")
                self._test_speech_badge.set_markup("<span font_weight='700' font_size='9pt' color='#34d399'>● Speech Detected</span>")
            else:
                self._test_speech_badge.remove_css_class("badge-speech-detected")
                self._test_speech_badge.add_css_class("badge-speech-idle")
                self._test_speech_badge.set_markup("<span font_size='9pt' alpha='60%'>● Background Noise</span>")

        return True

    # -------------------------------------------------------------------------
    # Push-to-Talk Studio: Key Mapping, Hardware Presets & Activation Behavior
    # -------------------------------------------------------------------------
    def _build_push_to_talk_panel(self):
        gtk = self.gtk

        scroller = gtk.ScrolledWindow()
        scroller.set_policy(gtk.PolicyType.NEVER, gtk.PolicyType.EXTERNAL)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)

        vbox = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=14)
        vbox.add_css_class("audio-panel")
        vbox.set_hexpand(True)

        # 1. Header Title Row
        top_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        head_text = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title = gtk.Label(label="Push-to-talk", xalign=0)
        title.set_markup("<span font_weight='800' font_size='18pt' color='#ffffff'>Push-to-talk</span>")
        sub = gtk.Label(label="Configure global keyboard shortcuts and dictation trigger activation.", xalign=0)
        sub.set_markup("<span font_size='9pt' alpha='55%'>Configure global keyboard shortcuts and dictation trigger activation.</span>")
        head_text.append(title)
        head_text.append(sub)
        top_row.append(head_text)

        vbox.append(top_row)

        # 2. Card 1: Shortcut Studio (Keycaps + Live Recorder)
        vbox.append(self._build_ptt_studio_card())

        # 3. Card 2: Recommended Hardware Presets
        vbox.append(self._build_ptt_presets_card())

        scroller.set_child(vbox)
        return scroller

    def _build_ptt_studio_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=14)
        card.add_css_class("audio-card")

        # Header
        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        badge = self._make_badge("keyboard", "audio-badge", 28)
        hdr.append(badge)

        t_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(label="Shortcut Studio", xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Shortcut Studio</span>")
        s = gtk.Label(label="Hold this key combination anywhere in your operating system to speak.", xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>Hold this key combination anywhere in your operating system to speak.</span>")
        t_col.append(t)
        t_col.append(s)
        hdr.append(t_col)

        # Action Buttons on right of header
        btn_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        btn_box.set_valign(gtk.Align.CENTER)

        reset_btn = gtk.Button(label="↺ Reset")
        reset_btn.add_css_class("btn-learn")
        reset_btn.set_cursor_from_name("pointer")
        reset_btn.connect("clicked", lambda *_: self._reset_ptt_default())
        btn_box.append(reset_btn)

        record_btn = gtk.Button(label="🔴 Record Shortcut")
        record_btn.add_css_class("btn-record-chord")
        record_btn.set_cursor_from_name("pointer")
        record_btn.connect("clicked", self._start_capture)
        self._ptt_record_btn = record_btn
        btn_box.append(record_btn)

        hdr.append(btn_box)
        card.append(hdr)

        # Center Keycap Display Row
        display_frame = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=12)
        display_frame.set_margin_top(4)
        display_frame.set_margin_bottom(4)

        self._ptt_hotkey_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        self._ptt_hotkey_box.set_hexpand(True)
        display_frame.append(self._ptt_hotkey_box)
        card.append(display_frame)

        # Subtitle Status Note
        status_lbl = gtk.Label(xalign=0)
        status_lbl.set_markup("<span font_size='8.5pt' alpha='50%'>Hold down the shortcut while speaking in any application. Click Record to rebind.</span>")
        self._ptt_status_lbl = status_lbl
        card.append(status_lbl)

        # Render current keycaps
        self._render_hotkey_chips()
        return card

    def _reset_ptt_default(self) -> None:
        self._hotkey_keys = ("ctrl", "super")
        self._render_hotkey_chips()
        self._status_label.set_markup("<span font_size='8.5pt' color='#34d399'>● Reset shortcut to Ctrl + Super. Click Save to apply.</span>")

    def _build_ptt_presets_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)
        card.add_css_class("audio-card")

        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        badge = self._make_badge("zap", "audio-badge", 28)
        hdr.append(badge)

        t_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(label="Recommended Hardware Presets", xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Recommended Hardware Presets</span>")
        s = gtk.Label(label="Quickly bind popular single-key and multi-key chord combinations.", xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>Quickly bind popular single-key and multi-key chord combinations.</span>")
        t_col.append(t)
        t_col.append(s)
        hdr.append(t_col)
        card.append(hdr)

        preset_items = [
            (
                "copilot",
                ("copilot",),
                "Copilot Key (Single Key)",
                "Dedicated hardware AI key on modern laptop keyboards. Effortless thumb hold.",
                "Hardware AI Key",
            ),
            (
                "rightctrl",
                ("rightctrl",),
                "Right Ctrl (Single Key)",
                "Single modifier key located at the bottom-right corner. Zero chord gymnastics.",
                "Single Key",
            ),
            (
                "ctrl_super_space",
                ("ctrl", "super", "space"),
                "Ctrl + Super + Space",
                "Familiar macOS Spotlight and Raycast global search shortcut.",
                "Raycast Style",
            ),
            (
                "alt_space",
                ("alt", "space"),
                "Alt + Space",
                "Fast, ergonomic two-finger thumb chord with high comfort.",
                "Thumb Chord",
            ),
            (
                "super_h",
                ("super", "h"),
                "Super + H",
                "Standard Windows and GNOME system dictation key combination.",
                "Windows Style",
            ),
        ]

        self._ptt_preset_rows.clear()
        self._ptt_preset_radio_imgs.clear()

        current_keys = tuple(k.lower() for k in self._hotkey_keys)

        for p_id, p_keys, p_name, p_sub, p_tag in preset_items:
            is_match = (current_keys == p_keys)

            row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=12)
            row.add_css_class("preset-card-row")
            if is_match:
                row.add_css_class("preset-card-selected")
            row._keys_tuple = p_keys

            radio_img = self._make_svg("radio_on" if is_match else "radio_off")
            radio_img.set_valign(gtk.Align.CENTER)
            row.append(radio_img)
            self._ptt_preset_radio_imgs[p_id] = radio_img

            info_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
            name_lbl = gtk.Label(xalign=0)
            name_lbl.set_markup(f"<span font_weight='600' font_size='9.5pt' color='#ffffff'>{pango_esc(p_name)}</span>")
            sub_lbl = gtk.Label(xalign=0)
            sub_lbl.set_markup(f"<span font_size='8pt' alpha='50%'>{pango_esc(p_sub)}</span>")
            info_col.append(name_lbl)
            info_col.append(sub_lbl)
            row.append(info_col)

            tag_lbl = gtk.Label()
            tag_lbl.add_css_class("pill-recommended" if p_tag in ("Hardware AI Key", "Single Key") else "pill-size")
            tag_lbl.set_markup(f"<span font_weight='700' font_size='8pt'>{pango_esc(p_tag)}</span>")
            tag_lbl.set_valign(gtk.Align.CENTER)
            row.append(tag_lbl)

            click = gtk.GestureClick()
            click.connect("released", lambda _g, _n, _x, _y, k=p_keys, n=p_name: self._select_ptt_preset(k, n))
            row.add_controller(click)
            row.set_cursor_from_name("pointer")

            self._ptt_preset_rows[p_id] = row
            card.append(row)

        return card

    def _select_ptt_preset(self, keys: tuple[str, ...], name: str) -> None:
        self._hotkey_keys = keys
        self._render_hotkey_chips()
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#a5b4fc'>Selected preset: {pango_esc(name)}. Click Save to apply.</span>")

    def _sync_preset_highlights(self) -> None:
        from gi.repository import Gdk, GLib

        current_tuple = tuple(k.lower() for k in self._hotkey_keys)
        for p_id, row in self._ptt_preset_rows.items():
            preset_tuple = row._keys_tuple
            is_match = (current_tuple == preset_tuple)
            if is_match:
                row.add_css_class("preset-card-selected")
            else:
                row.remove_css_class("preset-card-selected")
            if p_id in self._ptt_preset_radio_imgs:
                svg_data = SVG_ICONS["radio_on" if is_match else "radio_off"].encode("utf-8")
                bytes_data = GLib.Bytes.new(svg_data)
                tex = Gdk.Texture.new_from_bytes(bytes_data)
                self._ptt_preset_radio_imgs[p_id].set_from_paintable(tex)


    # -------------------------------------------------------------------------
    # Dedicated Section: Full Dictionary View & Vocabulary Rules
    # -------------------------------------------------------------------------
    def _build_dictionary_panel(self):
        gtk = self.gtk
        scroller = gtk.ScrolledWindow()
        scroller.set_policy(gtk.PolicyType.NEVER, gtk.PolicyType.EXTERNAL)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)

        vbox = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=16)
        vbox.add_css_class("dict-panel")
        vbox.set_hexpand(True)

        # Header Title Row
        top_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=12)
        head_text = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title = gtk.Label(label="Dictionary", xalign=0)
        title.set_markup("<span font_weight='800' font_size='18pt' color='#ffffff'>Dictionary</span>")
        sub = gtk.Label(label="Custom vocabulary replacements, phonetic word corrections, and domain jargon.", xalign=0)
        sub.set_markup("<span font_size='9pt' alpha='55%'>Custom vocabulary replacements, phonetic word corrections, and domain jargon.</span>")
        head_text.append(title)
        head_text.append(sub)
        top_row.append(head_text)

        # Header status badge
        self._dict_badge_lbl = gtk.Label(xalign=0.5)
        self._dict_badge_lbl.add_css_class("dict-badge")
        self._dict_badge_lbl.set_valign(gtk.Align.START)
        top_row.append(self._dict_badge_lbl)
        vbox.append(top_row)

        # 1. Quick Add Rule Composer Card
        vbox.append(self._build_dict_add_card())

        # 2. Active Vocabulary Rules Table Card
        vbox.append(self._build_dict_rules_card())

        # 3. Interactive Live Playground Card
        vbox.append(self._build_dict_playground_card())

        # 4. Recommended Starter Packs Card
        vbox.append(self._build_dict_packs_card())

        # Initial render of rules and badge
        self._refresh_dict_rules()

        scroller.set_child(vbox)
        return scroller

    def _build_dict_add_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)
        card.add_css_class("dict-card")

        # Head row
        head = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(self._make_svg("pencil"))
        t_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Add Vocabulary Replacement</span>")
        s = gtk.Label(xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>Phonetically misheard spoken phrases are automatically swapped before injection.</span>")
        t_box.append(t)
        t_box.append(s)
        head.append(t_box)
        card.append(head)

        # Input Row
        form_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        form_row.set_hexpand(True)

        self._dict_new_phrase_entry = gtk.Entry()
        self._dict_new_phrase_entry.set_placeholder_text("Spoken phrase (e.g. pie torch)")
        self._dict_new_phrase_entry.add_css_class("glass-entry")
        self._dict_new_phrase_entry.set_hexpand(True)
        self._dict_new_phrase_entry.connect("activate", self._on_add_dict_rule)
        form_row.append(self._dict_new_phrase_entry)

        arrow_lbl = gtk.Label(label="➔")
        arrow_lbl.set_markup("<span font_size='11pt' alpha='45%'>➔</span>")
        form_row.append(arrow_lbl)

        self._dict_new_repl_entry = gtk.Entry()
        self._dict_new_repl_entry.set_placeholder_text("Formatted replacement (e.g. PyTorch)")
        self._dict_new_repl_entry.add_css_class("glass-entry")
        self._dict_new_repl_entry.set_hexpand(True)
        self._dict_new_repl_entry.connect("activate", self._on_add_dict_rule)
        form_row.append(self._dict_new_repl_entry)

        add_btn = gtk.Button(label="+ Add Rule")
        add_btn.add_css_class("btn-save-purple")
        add_btn.connect("clicked", self._on_add_dict_rule)
        form_row.append(add_btn)
        card.append(form_row)

        self._dict_add_feedback = gtk.Label(xalign=0)
        self._dict_add_feedback.set_markup("<span font_size='8pt' alpha='50%'>Tip: Matching is case-insensitive and respects surrounding punctuation.</span>")
        card.append(self._dict_add_feedback)

        return card

    def _on_add_dict_rule(self, *_args):
        phrase = self._dict_new_phrase_entry.get_text().strip() if self._dict_new_phrase_entry else ""
        repl = self._dict_new_repl_entry.get_text().strip() if self._dict_new_repl_entry else ""
        if not phrase:
            if self._dict_add_feedback:
                self._dict_add_feedback.set_markup("<span font_size='8pt' color='#f87171'>Please enter a spoken phrase to match.</span>")
            return

        if not repl:
            repl = phrase

        # Check if already present
        existing_idx = next((i for i, e in enumerate(self._dictionary_entries_list) if e.phrase.lower() == phrase.lower()), None)
        if existing_idx is not None:
            self._dictionary_entries_list[existing_idx] = DictionaryEntry(phrase=phrase, replacement=repl, enabled=True)
            msg = f"Updated rule: '{phrase}' ➔ '{repl}'"
        else:
            self._dictionary_entries_list.append(DictionaryEntry(phrase=phrase, replacement=repl, enabled=True))
            msg = f"Added rule: '{phrase}' ➔ '{repl}'"

        if self._dict_new_phrase_entry:
            self._dict_new_phrase_entry.set_text("")
            self._dict_new_phrase_entry.grab_focus()
        if self._dict_new_repl_entry:
            self._dict_new_repl_entry.set_text("")

        if self._dict_add_feedback:
            self._dict_add_feedback.set_markup(f"<span font_size='8pt' color='#34d399'>● {pango_esc(msg)}</span>")

        self._refresh_dict_rules()
        self._update_dict_playground()
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#34d399'>● {pango_esc(msg)}. Click Save to apply.</span>")

    def _build_dict_rules_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)
        card.add_css_class("dict-card")

        # Top row with title and search bar
        head = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        head.append(self._make_svg("book"))

        t_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Active Vocabulary Rules</span>")
        self._dict_count_lbl = gtk.Label(xalign=0)
        t_box.append(t)
        t_box.append(self._dict_count_lbl)
        head.append(t_box)

        # Search / filter field
        search_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=6)
        search_box.set_valign(gtk.Align.CENTER)
        search_in = gtk.Entry()
        search_in.set_placeholder_text("Search rules...")
        search_in.add_css_class("glass-entry")
        search_in.connect("changed", self._on_dict_search_changed)
        search_box.append(search_in)
        head.append(search_box)
        card.append(head)

        # Dynamic rules container
        self._dict_rules_vbox = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=6)
        card.append(self._dict_rules_vbox)

        return card

    def _on_dict_search_changed(self, entry):
        self._dict_search_query = entry.get_text().strip().lower()
        self._refresh_dict_rules()

    def _refresh_dict_rules(self):
        gtk = self.gtk
        if not self._dict_rules_vbox:
            return

        # Clear existing children
        while True:
            c = self._dict_rules_vbox.get_first_child()
            if c is None:
                break
            self._dict_rules_vbox.remove(c)

        total_rules = len(self._dictionary_entries_list)
        active_count = sum(1 for e in self._dictionary_entries_list if e.enabled)

        # Update badge
        if self._dict_badge_lbl:
            self._dict_badge_lbl.set_markup(f"<span font_size='8.5pt' font_weight='700'>● {active_count} Active Rules</span>")

        # Filter entries
        q = self._dict_search_query
        filtered = [
            (idx, e)
            for idx, e in enumerate(self._dictionary_entries_list)
            if not q or (q in e.phrase.lower() or q in e.replacement.lower())
        ]

        if self._dict_count_lbl:
            if q:
                self._dict_count_lbl.set_markup(f"<span font_size='8.5pt' alpha='55%'>Showing {len(filtered)} of {total_rules} rules matching \"{pango_esc(q)}\"</span>")
            else:
                self._dict_count_lbl.set_markup(f"<span font_size='8.5pt' alpha='55%'>{total_rules} configured rules ({active_count} enabled for speech)</span>")

        if not filtered:
            empty_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=6)
            empty_box.set_margin_top(14)
            empty_box.set_margin_bottom(14)
            empty_box.set_halign(gtk.Align.CENTER)
            lbl1 = gtk.Label(xalign=0.5)
            lbl1.set_markup("<span font_weight='600' font_size='10pt' alpha='65%'>No vocabulary rules found</span>")
            lbl2 = gtk.Label(xalign=0.5)
            lbl2.set_markup("<span font_size='8.5pt' alpha='40%'>Add a custom term above or import a starter pack below.</span>")
            empty_box.append(lbl1)
            empty_box.append(lbl2)
            self._dict_rules_vbox.append(empty_box)
            return

        for orig_idx, entry in filtered:
            row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
            row.add_css_class("dict-rule-row")
            row.set_hexpand(True)

            cb = gtk.CheckButton(active=entry.enabled)
            cb.set_valign(gtk.Align.CENTER)
            cb.connect("toggled", lambda _cb, idx=orig_idx: self._toggle_dict_entry(idx, _cb.get_active()))
            row.append(cb)

            sp_lbl = gtk.Label(xalign=0)
            sp_alpha = "90%" if entry.enabled else "40%"
            sp_lbl.set_markup(f"<span font_weight='600' font_size='9pt' color='#ffffff' alpha='{sp_alpha}'>{pango_esc(entry.phrase)}</span>")
            sp_box = gtk.Box()
            sp_box.add_css_class("dict-chip-spoken")
            sp_box.append(sp_lbl)
            row.append(sp_box)

            arrow = gtk.Label(label="➔")
            arr_alpha = "50%" if entry.enabled else "25%"
            arrow.set_markup(f"<span font_size='9pt' alpha='{arr_alpha}'>➔</span>")
            row.append(arrow)

            rp_lbl = gtk.Label(xalign=0)
            rp_color = "#a5b4fc" if entry.enabled else "#94a3b8"
            rp_alpha = "100%" if entry.enabled else "40%"
            rp_lbl.set_markup(f"<span font_weight='700' font_size='9pt' color='{rp_color}' alpha='{rp_alpha}'>{pango_esc(entry.replacement)}</span>")
            rp_box = gtk.Box()
            rp_box.add_css_class("dict-chip-repl")
            rp_box.append(rp_lbl)
            row.append(rp_box)

            # Spacer
            row.append(gtk.Box(hexpand=True))

            # Status tag
            tag_lbl = gtk.Label(xalign=1)
            if entry.enabled:
                tag_lbl.set_markup("<span font_size='7.5pt' color='#34d399' alpha='85%'>ENABLED</span>")
            else:
                tag_lbl.set_markup("<span font_size='7.5pt' alpha='40%'>MUTED</span>")
            row.append(tag_lbl)

            # Delete button
            del_b = gtk.Button(label="✕")
            del_b.add_css_class("dict-btn-del")
            del_b.set_valign(gtk.Align.CENTER)
            del_b.connect("clicked", lambda _b, idx=orig_idx: self._delete_dict_entry(idx))
            row.append(del_b)

            self._dict_rules_vbox.append(row)

    def _toggle_dict_entry(self, idx: int, is_active: bool):
        if 0 <= idx < len(self._dictionary_entries_list):
            e = self._dictionary_entries_list[idx]
            self._dictionary_entries_list[idx] = DictionaryEntry(phrase=e.phrase, replacement=e.replacement, enabled=is_active)
            self._refresh_dict_rules()
            self._update_dict_playground()

    def _delete_dict_entry(self, idx: int):
        if 0 <= idx < len(self._dictionary_entries_list):
            deleted = self._dictionary_entries_list.pop(idx)
            self._refresh_dict_rules()
            self._update_dict_playground()
            self._status_label.set_markup(f"<span font_size='8.5pt' color='#f87171'>● Deleted rule '{pango_esc(deleted.phrase)}'. Click Save to apply.</span>")

    def _build_dict_playground_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("dict-card")

        head = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(self._make_svg("flask"))
        t_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Interactive Vocabulary Playground</span>")
        s = gtk.Label(xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>Test your dictionary substitutions live on sample dictation sentences.</span>")
        t_box.append(t)
        t_box.append(s)
        head.append(t_box)
        card.append(head)

        self._dict_test_input = gtk.Entry()
        self._dict_test_input.set_placeholder_text("Type sample speech here (e.g. 'i love pie torch and cube netties daily')...")
        self._dict_test_input.add_css_class("glass-entry")
        self._dict_test_input.connect("changed", self._update_dict_playground)
        card.append(self._dict_test_input)

        out_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=4)
        out_box.add_css_class("dict-test-box")
        out_box.set_hexpand(True)

        l_tag = gtk.Label(xalign=0)
        l_tag.set_markup("<span font_size='7.5pt' alpha='50%'>TRANSCRIPTION OUTPUT PREVIEW</span>")
        out_box.append(l_tag)

        self._dict_test_output = gtk.Label(xalign=0, wrap=True)
        self._dict_test_output.set_markup("<span font_size='9pt' alpha='40%' font_style='italic'>Transformed text will preview here automatically...</span>")
        out_box.append(self._dict_test_output)
        card.append(out_box)

        return card

    def _update_dict_playground(self, *_args):
        if not self._dict_test_input or not self._dict_test_output:
            return
        raw = self._dict_test_input.get_text()
        if not raw:
            self._dict_test_output.set_markup("<span font_size='9pt' alpha='40%' font_style='italic'>Transformed text will preview here automatically...</span>")
            return

        processor = DictionaryProcessor(self._dictionary_entries_list)
        result = processor.process(raw)
        self._dict_test_output.set_markup(f"<span font_size='9.5pt' font_weight='600' color='#a5b4fc'>{pango_esc(result)}</span>")

    def _build_dict_packs_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("dict-card")

        head = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(self._make_svg("sparkles"))
        t_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Curated Vocabulary Packs</span>")
        s = gtk.Label(xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>One-click presets for popular software engineering, ML frameworks, and cloud terminology.</span>")
        t_box.append(t)
        t_box.append(s)
        head.append(t_box)
        card.append(head)

        packs = [
            (
                "AI & Machine Learning",
                "PyTorch, TensorFlow, Hugging Face, Wispo, scikit-learn",
                [
                    ("pie torch", "PyTorch"),
                    ("tensor flow", "TensorFlow"),
                    ("hugging face", "Hugging Face"),
                    ("wispo", "Wispo"),
                    ("scikit learn", "scikit-learn"),
                ],
            ),
            (
                "Cloud & DevOps",
                "Kubernetes, Docker Compose, PostgreSQL, GraphQL, gRPC",
                [
                    ("cube netties", "Kubernetes"),
                    ("docker compose", "Docker Compose"),
                    ("post gres", "PostgreSQL"),
                    ("graph ql", "GraphQL"),
                    ("g r p c", "gRPC"),
                ],
            ),
            (
                "Modern Web & Dev",
                "TypeScript, JavaScript, Next.js, Tailwind CSS, GitHub",
                [
                    ("type script", "TypeScript"),
                    ("java script", "JavaScript"),
                    ("next j s", "Next.js"),
                    ("tailwind css", "Tailwind CSS"),
                    ("git hub", "GitHub"),
                ],
            ),
        ]

        packs_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        packs_row.set_hexpand(True)

        for pack_name, pack_desc, pack_entries in packs:
            p_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=6)
            p_box.add_css_class("dict-preset-chip")
            p_box.set_hexpand(True)

            p_title = gtk.Label(xalign=0)
            p_title.set_markup(f"<span font_weight='700' font_size='9pt' color='#ffffff'>{pango_esc(pack_name)}</span>")
            p_desc = gtk.Label(xalign=0, wrap=True)
            p_desc.set_markup(f"<span font_size='7.5pt' alpha='50%'>{pango_esc(pack_desc)}</span>")
            p_box.append(p_title)
            p_box.append(p_desc)

            btn = gtk.Button(label="+ Import Pack")
            btn.add_css_class("btn-edit-pill")
            btn.set_halign(gtk.Align.START)
            btn.connect("clicked", lambda _b, n=pack_name, entries=pack_entries: self._import_dict_pack(n, entries))
            p_box.append(btn)
            packs_row.append(p_box)

        card.append(packs_row)
        return card

    def _import_dict_pack(self, pack_name: str, entries: list[tuple[str, str]]):
        added = 0
        for phrase, repl in entries:
            if not any(e.phrase.lower() == phrase.lower() for e in self._dictionary_entries_list):
                self._dictionary_entries_list.append(DictionaryEntry(phrase=phrase, replacement=repl, enabled=True))
                added += 1

        self._refresh_dict_rules()
        self._update_dict_playground()
        msg = f"Imported {added} new terms from '{pack_name}' pack" if added > 0 else f"All terms from '{pack_name}' are already present"
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#34d399'>● {pango_esc(msg)}. Click Save to apply.</span>")

    # -------------------------------------------------------------------------
    # Dictation and CPU threads
    # -------------------------------------------------------------------------
    def _build_dictation_panel(self):
        gtk = self.gtk
        scroller = gtk.ScrolledWindow()
        scroller.set_policy(gtk.PolicyType.NEVER, gtk.PolicyType.AUTOMATIC)
        panel = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=14)
        panel.add_css_class("audio-panel")
        title = gtk.Label(xalign=0)
        title.set_markup("<span font_weight='800' font_size='18pt'>Dictation</span>")
        panel.append(title)
        panel.append(gtk.Label(
            label="Choose a language and download its pack once. Recognition runs locally on your CPU.",
            xalign=0, wrap=True,
        ))
        panel.append(self._build_tiny_card())
        panel.append(self._build_hw_threads_card())
        self._autostart = gtk.CheckButton(label="Start Wispo ASR when I sign in")
        self._autostart.set_active(autostart_path().is_file())
        panel.append(self._autostart)
        scroller.set_child(panel)
        return scroller

    def _build_hw_threads_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)
        card.add_css_class("audio-card")

        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        badge = self._make_badge("chip", "audio-badge", 28)
        hdr.append(badge)

        t_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(label="Processor & CPU Threads", xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Processor &amp; CPU Threads</span>")
        s = gtk.Label(label="Choose how many CPU threads the transcription engine can use.", xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>Choose how many CPU threads the transcription engine can use.</span>")
        t_col.append(t)
        t_col.append(s)
        hdr.append(t_col)
        test = gtk.Button(label="Test Speed")
        test.add_css_class("btn-learn")
        test.set_cursor_from_name("pointer")
        test.connect("clicked", self._test_speed)
        hdr.append(test)
        card.append(hdr)

        num_cores = os.cpu_count() or 1
        self._hardware_threads = min(self._hardware_threads, num_cores)

        thread_box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=4)
        top_line = gtk.Box(orientation=gtk.Orientation.HORIZONTAL)
        lbl = gtk.Label(xalign=0, hexpand=True)
        lbl.set_markup("<span font_weight='600' font_size='9pt' color='#ffffff'>Inference CPU Threads</span>")
        self._hw_threads_val_lbl = gtk.Label(xalign=1)
        self._hw_threads_val_lbl.set_markup(f"<span font_weight='700' font_size='9.5pt' color='#a5b4fc'>{self._hardware_threads} Threads</span>")
        top_line.append(lbl)
        top_line.append(self._hw_threads_val_lbl)
        thread_box.append(top_line)

        scale = gtk.Scale.new_with_range(gtk.Orientation.HORIZONTAL, 1, max(2, num_cores), 1)
        scale.set_sensitive(num_cores > 1)
        scale.add_css_class("glass-scale")
        scale.set_value(float(self._hardware_threads))
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.connect("value-changed", self._on_hw_threads_changed)
        self._hw_threads_scale = scale
        thread_box.append(scale)

        help_lbl = gtk.Label(xalign=0, wrap=True)
        help_lbl.set_markup(
            f"<span font_size='8pt' alpha='50%'>Your system has {num_cores} logical cores. Reduce threads if other applications slow down.</span>"
        )
        thread_box.append(help_lbl)
        card.append(thread_box)

        return card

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
            )
            self._speed_dialog.window.connect("unrealize", self._close_speed_dialog)
        self._speed_dialog.window.present()

    def _close_speed_dialog(self, *_args) -> None:
        if self._speed_dialog:
            self._speed_dialog.stop()
            self._speed_dialog = None

    def _on_hw_threads_changed(self, scale) -> None:
        val = int(scale.get_value())
        self._hardware_threads = val
        if self._hw_threads_val_lbl:
            self._hw_threads_val_lbl.set_markup(f"<span font_weight='700' font_size='9.5pt' color='#a5b4fc'>{val} Threads</span>")
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#34d399'>● CPU threads changed to {val}. Click Save to apply.</span>")

    def _build_tiny_card(self):
        gtk = self.gtk
        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("audio-card")
        title = gtk.Label(xalign=0)
        title.set_markup("<b>TinyASR dictation</b>")
        card.append(title)

        def switch_row(label, active):
            row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=12)
            row.append(gtk.Label(label=label, xalign=0, hexpand=True))
            switch = gtk.Switch(active=active)
            row.append(switch)
            card.append(row)
            return switch

        streaming = self._config.streaming
        self._tiny_live = switch_row("Transcribe while holding the shortcut", streaming.tinyasr_live)
        self._tiny_preview = switch_row("Show draft text in the floating HUD", streaming.preview)
        self._tiny_preview.set_sensitive(streaming.tinyasr_live)
        self._tiny_live.connect("notify::active", lambda toggle, _: self._tiny_preview.set_sensitive(toggle.get_active()))
        card.append(gtk.Label(
            label="Turn live transcription off to process the full recording on release and use less CPU.",
            xalign=0, wrap=True,
        ))

        row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        row.append(gtk.Label(label="Spoken language", xalign=0, hexpand=True))
        self._tiny_codes = ["auto"] + sorted(LANGUAGES, key=lambda c: LANGUAGES[c][0])
        labels = ["Auto-detect"] + [LANGUAGES[c][0] for c in self._tiny_codes[1:]]
        self._tiny_dropdown = gtk.DropDown.new_from_strings(labels)
        self._tiny_dropdown.add_css_class("glass-dropdown")
        self._tiny_dropdown.set_enable_search(True)
        selected = self._config.asr.tinyasr_language
        self._tiny_dropdown.set_selected(self._tiny_codes.index(selected if selected in self._tiny_codes else "en"))
        row.append(self._tiny_dropdown)
        self._tiny_download = gtk.Button(label="Download")
        self._tiny_download.connect("clicked", self._download_tiny_pack)
        row.append(self._tiny_download)
        card.append(row)
        self._tiny_info = gtk.Label(xalign=0, wrap=True, max_width_chars=70)
        card.append(self._tiny_info)
        self._tiny_choices = gtk.Grid(column_spacing=18, row_spacing=4)
        card.append(self._tiny_choices)
        self._tiny_checks = {}
        self._tiny_dropdown.connect("notify::selected", self._refresh_tiny_pack)
        self._refresh_tiny_pack()
        return card

    def _tiny_code(self) -> str:
        return self._tiny_codes[self._tiny_dropdown.get_selected()]

    def _refresh_tiny_pack(self, *_args) -> None:
        code = self._tiny_code()
        installed = language_installed(code)
        self._tiny_download.set_visible(not installed)
        size = _format_bytes(language_download_size(code))
        self._tiny_download.set_label(f"Download {size}")
        auto = code == "auto"
        self._tiny_choices.set_visible(auto)
        if auto:
            enabled = self._config.asr.tinyasr_candidates
            folder = model_dir()
            for candidate in installed_languages(folder):
                if candidate in self._tiny_checks:
                    continue
                index = len(self._tiny_checks)
                check = self.gtk.CheckButton(label=LANGUAGES[candidate][0])
                check.set_active(not enabled or candidate in enabled)
                self._tiny_choices.attach(check, index % 2, index // 2, 1, 1)
                self._tiny_checks[candidate] = check
            prefix = "" if installed else "Download TinyLID first. "
            self._tiny_info.set_text(
                prefix + "Download each language pack, then select the languages you use. "
                "TinyLID picks one language per recording. Similar languages such as Hindi "
                "and Urdu can be confused. For best results, keep the list short."
            )
        else:
            _, pack = LANGUAGES[code]
            shared = [label for label, filename in LANGUAGES.values() if filename == pack]
            state = "Installed" if installed else "Download required"
            self._tiny_info.set_text(f"{state} · {', '.join(shared)}")

    def _download_tiny_pack(self, button) -> None:
        key = "tinyasr-pack"
        if key in self._download_cancel_events:
            self._download_cancel_events[key].set()
            button.set_sensitive(False)
            return
        code = self._tiny_code()
        cancel = threading.Event()
        self._download_cancel_events[key] = cancel
        self._tiny_dropdown.set_sensitive(False)
        button.set_label("Cancel")
        self._tiny_info.set_text("Starting download…")

        def done(message):
            self._download_cancel_events.pop(key, None)
            button.set_sensitive(True)
            self._tiny_dropdown.set_sensitive(True)
            self._refresh_tiny_pack()
            self._status_label.set_text(message)
            return False

        def progress(written, total):
            self._idle(self._tiny_info.set_text, f"Downloading… {written * 100 // total}%")

        def work():
            try:
                download_model(language=code, progress=progress, cancel_event=cancel)
            except InterruptedError:
                self._idle(done, "Download cancelled.")
            except Exception as exc:
                self._idle(done, f"Could not download the pack. {exc}")
            else:
                self._idle(done, "Download complete. Click Save to apply.")

        threading.Thread(target=work, name="wispo-language-pack", daemon=True).start()

    def _build_about_panel(self):
        gtk = self.gtk

        scroller = gtk.ScrolledWindow()
        scroller.set_policy(gtk.PolicyType.NEVER, gtk.PolicyType.AUTOMATIC)
        scroller.set_hexpand(True)
        scroller.set_vexpand(True)

        vbox = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=14)
        vbox.add_css_class("about-panel")
        vbox.set_hexpand(True)

        # 1. Header Title Row
        top_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        head_text = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        title = gtk.Label(label="About Wispo ASR", xalign=0)
        title.set_markup("<span font_weight='800' font_size='18pt' color='#ffffff'>About Wispo ASR</span>")
        sub = gtk.Label(label="Version and project support.", xalign=0)
        sub.set_markup("<span font_size='9pt' alpha='55%'>Version and project support.</span>")
        head_text.append(title)
        head_text.append(sub)
        top_row.append(head_text)
        vbox.append(top_row)

        # 2. Section 1: App Identity (Compact)
        vbox.append(self._build_about_identity_card())

        # 3. Section 2: Dedicated Community & Support
        vbox.append(self._build_about_community_card())

        scroller.set_child(vbox)
        return scroller

    def _build_about_identity_card(self):
        gtk = self.gtk
        import wispo

        card = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=16)
        card.add_css_class("about-hero-card")

        # Wispo app icon directly without purple frame
        app_icon = self._make_brand_icon(pixel_size=42)
        app_icon.set_valign(gtk.Align.CENTER)
        card.append(app_icon)

        # Middle Column: Brand Title + Version Pill, and Tagline
        text_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=4, hexpand=True, valign=gtk.Align.CENTER)

        name_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)
        name_lbl = gtk.Label(label="Wispo ASR", xalign=0)
        name_lbl.set_markup("<span font_weight='800' font_size='15pt' color='#ffffff'>Wispo ASR</span>")
        name_row.append(name_lbl)

        ver_pill = gtk.Label(label=f"v{wispo.__version__} Alpha")
        ver_pill.add_css_class("about-version-pill")
        ver_pill.set_valign(gtk.Align.CENTER)
        name_row.append(ver_pill)
        text_col.append(name_row)

        tagline = gtk.Label(xalign=0)
        tagline.set_markup("<span font_size='9pt' alpha='65%'>Fast, free, private, local voice dictation for Linux.</span>")
        text_col.append(tagline)
        card.append(text_col)

        # Right: GitHub Repository Button
        gh_btn = gtk.Button()
        gh_btn.add_css_class("btn-learn")
        gh_btn.set_cursor_from_name("pointer")
        gh_btn.set_valign(gtk.Align.CENTER)
        gh_box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=6, valign=gtk.Align.CENTER)
        gh_box.append(self._make_svg("github"))
        gh_box.append(gtk.Label(label="GitHub Repository"))
        gh_btn.set_child(gh_box)
        gh_btn.connect("clicked", lambda *_: self._open_url(GITHUB_REPO_URL))
        card.append(gh_btn)

        return card

    def _build_about_community_card(self):
        gtk = self.gtk

        card = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)
        card.add_css_class("audio-card")

        # Header Row
        hdr = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=10)
        badge = self._make_badge("sparkles", "audio-badge", 28)
        hdr.append(badge)

        t_col = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        t = gtk.Label(label="Community & Support", xalign=0)
        t.set_markup("<span font_weight='700' font_size='11pt' color='#ffffff'>Community &amp; Support</span>")
        s = gtk.Label(label="Report issues, suggest features or contact the developer.", xalign=0)
        s.set_markup("<span font_size='8.5pt' alpha='55%'>Report issues, suggest features or contact the developer.</span>")
        t_col.append(t)
        t_col.append(s)
        hdr.append(t_col)
        card.append(hdr)

        # Action Buttons row: uses standard btn-learn matching the rest of the application
        btn_row = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=8)

        def _make_community_btn(label: str, icon_name: str, url: str):
            btn = gtk.Button()
            btn.add_css_class("btn-learn")
            btn.set_cursor_from_name("pointer")
            btn.set_hexpand(True)

            box = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=6, halign=gtk.Align.CENTER, valign=gtk.Align.CENTER)
            box.append(self._make_svg(icon_name))
            box.append(gtk.Label(label=label))
            btn.set_child(box)
            btn.connect("clicked", lambda *_: self._open_url(url))
            return btn

        btn_row.append(_make_community_btn("Report a Bug", "bug", GITHUB_BUG_REPORT_URL))
        btn_row.append(_make_community_btn("Request a Feature", "sparkles", GITHUB_BUG_REPORT_URL))
        btn_row.append(_make_community_btn("Contact Developer", "linkedin", LINKEDIN_PROFILE_URL))

        card.append(btn_row)
        return card

    def _open_url(self, url: str) -> None:
        import webbrowser
        try:
            webbrowser.open(url)
        except Exception:
            try:
                import subprocess
                subprocess.Popen(["xdg-open", url])
            except Exception:
                pass

    def _render_hotkey_chips(self) -> None:
        gtk = self.gtk

        if self._ptt_hotkey_box is not None:
            while True:
                c = self._ptt_hotkey_box.get_first_child()
                if c is None:
                    break
                self._ptt_hotkey_box.remove(c)

            modifier_names = {"ctrl", "super", "alt", "shift"}
            for i, key in enumerate(self._hotkey_keys):
                if i > 0:
                    plus = gtk.Label()
                    plus.set_markup("<span font_weight='700' font_size='11pt' alpha='40%'>+</span>")
                    plus.set_valign(gtk.Align.CENTER)
                    self._ptt_hotkey_box.append(plus)
                chip = gtk.Label(label=key.upper() if key.lower() in ("ctrl", "f23") else key.capitalize())
                if key.lower() in modifier_names:
                    chip.add_css_class("kbd-chip-modifier")
                else:
                    chip.add_css_class("kbd-chip-large")
                chip.set_valign(gtk.Align.CENTER)
                self._ptt_hotkey_box.append(chip)

        # 3. Synchronize preset selections
        self._sync_preset_highlights()

    def _build_footer(self):
        gtk = self.gtk
        footer = gtk.Box(orientation=gtk.Orientation.HORIZONTAL, spacing=12)
        footer.add_css_class("footer-bar")

        info_img = self._make_svg("footer_info")
        info_img.set_valign(gtk.Align.CENTER)
        footer.append(info_img)

        self._status_label.set_hexpand(True)
        self._status_label.set_markup(
            "<span font_size='8.5pt' alpha='65%'>Closing this window leaves Wispo ASR running in the dock. To quit completely, click <b>Quit</b>.</span>"
        )
        footer.append(self._status_label)

        # Right Actions: Quit & Save
        quit_btn = gtk.Button(label="Quit")
        quit_btn.add_css_class("btn-quit")
        quit_btn.set_tooltip_text("Quit Wispo ASR completely and stop background listening")
        quit_btn.connect("clicked", self._on_quit_clicked)
        footer.append(quit_btn)

        save_btn = gtk.Button(label="Save")
        save_btn.add_css_class("btn-save-purple")
        save_btn.connect("clicked", self._save)
        footer.append(save_btn)

        return footer

    # -------------------------------------------------------------------------
    # Shortcut capture
    # -------------------------------------------------------------------------
    def _update_radio_icon(self, img_widget, is_checked: bool) -> None:
        from gi.repository import Gdk, GLib

        svg_data = SVG_ICONS["radio_on" if is_checked else "radio_off"].encode("utf-8")
        texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(svg_data))
        img_widget.set_from_paintable(texture)

    def _stop_capture(self, *_args) -> bool:
        self._capture_stop.set()
        self._is_capturing_shortcut = False
        if self._ptt_record_btn:
            self._ptt_record_btn.remove_css_class("btn-record-active")
            self._ptt_record_btn.add_css_class("btn-record-chord")
            self._ptt_record_btn.set_label("🔴 Record Shortcut")
        if self._ptt_status_lbl:
            self._ptt_status_lbl.set_markup("<span font_size='8.5pt' alpha='50%'>Hold down the shortcut while speaking in any application. Click Record to rebind.</span>")
        return False

    def _start_capture(self, *_args) -> None:
        if self._is_capturing_shortcut:
            self._stop_capture()
            return
        self._capture_stop.set()
        self._capture_stop = threading.Event()
        stop = self._capture_stop
        self._is_capturing_shortcut = True

        if self._ptt_record_btn:
            self._ptt_record_btn.remove_css_class("btn-record-chord")
            self._ptt_record_btn.add_css_class("btn-record-active")
            self._ptt_record_btn.set_label("⏹ Cancel (Listening...)")
        if self._ptt_status_lbl:
            self._ptt_status_lbl.set_markup("<span font_size='9pt' font_weight='700' color='#f87171'>● Listening: Press and release your shortcut keys on the keyboard...</span>")
        self._status_label.set_markup("<span font_size='8.5pt' color='#a855f7' font_weight='bold'>● Listening: Press the shortcut keys on your keyboard...</span>")

        def work() -> None:
            try:
                keys = capture_chord(stop, timeout=10.0)
            except Exception as exc:
                self._idle(self._shortcut_failed, str(exc))
                return
            self._idle(self._shortcut_done, keys)

        threading.Thread(target=work, name="wispo-capture", daemon=True).start()

    def _shortcut_done(self, keys: tuple[str, ...]) -> bool:
        self._is_capturing_shortcut = False
        if self._ptt_record_btn:
            self._ptt_record_btn.remove_css_class("btn-record-active")
            self._ptt_record_btn.add_css_class("btn-record-chord")
            self._ptt_record_btn.set_label("🔴 Record Shortcut")

        if not keys:
            if self._ptt_status_lbl:
                self._ptt_status_lbl.set_markup("<span font_size='8.5pt' alpha='65%'>Capture timed out. No shortcut pressed.</span>")
            self._status_label.set_markup("<span font_size='8.5pt' alpha='65%'>No shortcut captured.</span>")
            return False

        self._hotkey_keys = keys
        self._render_hotkey_chips()
        chord_str = format_chord(keys)
        if self._ptt_status_lbl:
            self._ptt_status_lbl.set_markup(f"<span font_size='9pt' font_weight='700' color='#34d399'>● Assigned to {pango_esc(chord_str)}. Click Save to apply.</span>")
        self._status_label.set_markup(f"<span font_size='8.5pt' font_weight='700' color='#34d399'>● Shortcut updated to {pango_esc(chord_str)}. Click Save to apply.</span>")
        return False

    def _shortcut_failed(self, message: str) -> bool:
        self._is_capturing_shortcut = False
        if self._ptt_record_btn:
            self._ptt_record_btn.remove_css_class("btn-record-active")
            self._ptt_record_btn.add_css_class("btn-record-chord")
            self._ptt_record_btn.set_label("🔴 Record Shortcut")
        if self._ptt_status_lbl:
            self._ptt_status_lbl.set_markup(f"<span font_size='8.5pt' color='#f87171'>Capture error: {pango_esc(message)}</span>")
        self._status_label.set_markup(f"<span font_size='8.5pt' color='#f87171'>Shortcut capture failed: {pango_esc(message)}</span>")
        return False

    # -------------------------------------------------------------------------
    # Settings persistence
    # -------------------------------------------------------------------------
    def restore_settings(self, requested, restored) -> None:
        # Serialize rollback with Save on the GTK thread. A newer save takes priority.
        if self._config != requested:
            return
        self._config = restored
        self._hotkey_keys = restored.hotkey.keys
        self._render_hotkey_chips()
        asr = restored.asr
        self._hw_threads_scale.set_value(asr.threads)
        self._tiny_dropdown.set_selected(self._tiny_codes.index(asr.tinyasr_language))
        for code, check in self._tiny_checks.items():
            check.set_active(not asr.tinyasr_candidates or code in asr.tinyasr_candidates)
        try:
            save_user_settings(restored)
        except OSError:
            self._status_label.set_text("Restored previous settings in memory. Could not save them.")
            return
        self._status_label.set_text("Could not apply settings. Restored the previous pack or shortcut.")

    def _validated_language(self) -> tuple[str, tuple[str, ...]] | None:
        code = self._tiny_code()
        candidates = tuple(k for k, check in self._tiny_checks.items() if check.get_active())
        if not tinyasr_library_path().is_file():
            self._status_label.set_text("Build TinyASR first with bash scripts/build_tinyasr.sh")
            return
        if not language_installed(code):
            self._status_label.set_text("Download the selected pack in Dictation first.")
            return
        if code == "auto" and not candidates:
            self._status_label.set_text("Download a language pack and select a detection candidate.")
            return
        return code, candidates

    def _save(self, *_args) -> None:
        selection = self._validated_language()
        if selection is None:
            return
        code, candidates = selection
        current = self._config
        new_config = replace(
            current,
            asr=replace(current.asr, threads=self._hardware_threads, tinyasr_language=code,
                        tinyasr_candidates=candidates if code == "auto" else current.asr.tinyasr_candidates),
            streaming=replace(current.streaming, tinyasr_live=self._tiny_live.get_active(),
                              preview=self._tiny_preview.get_active()),
            audio=replace(current.audio, device=self._selected_audio_device),
            vad=replace(current.vad, rms_threshold=round(self._vad_rms_threshold, 4),
                        noise_multiplier=round(self._vad_noise_mult, 2),
                        hangover_ms=self._vad_hangover_ms, highpass_hz=self._vad_highpass_hz),
            hotkey=HotkeyConfig(tuple(self._hotkey_keys)),
            dictionary=tuple(self._dictionary_entries_list),
        )
        try:
            save_user_settings(new_config)
            set_autostart(self._autostart.get_active())
        except OSError as exc:
            self._status_label.set_text(f"Could not save settings ({type(exc).__name__}).")
            return
        old_asr = self._config.asr
        self._config = new_config

        if self._on_save_config is None:
            self._status_label.set_text("Settings saved. Restart any running dictation command to apply them.")
            return
        self._on_save_config(new_config)
        if old_asr != new_config.asr or self._engine_state != "ready":
            self.set_loading_progress(10, "Reloading Model...", f"Switching to {code}")
            self._status_label.set_markup(
                "<span font_size='8.5pt' font_weight='700' color='#a5b4fc'>● Settings saved. Reloading model...</span>"
            )
        else:
            self._status_label.set_markup(
                "<span font_size='8.5pt' font_weight='700' color='#34d399'>● Settings saved and applied!</span>"
            )

    def _idle(self, callback, *args) -> None:
        from gi.repository import GLib

        GLib.idle_add(callback, *args)


if __name__ == "__main__":
    raise SystemExit(main())
