"""First-run guide sharing the actual language and microphone controls."""

import threading
from dataclasses import replace

from wispo.config import save_user_settings
from wispo.hotkey.linux import format_chord

_STEPS = (
    ("Welcome to Wispo ASR", "Choose a spoken language. Click Continue to download any missing files. Wispo processes your speech locally."),
    ("Check your microphone", "Choose an input and click Test Mic. Speak normally and check that the level moves."),
    ("Try your first dictation", "Check keyboard access for typing in other apps. Practice here stays inside Wispo."),
)


class SetupFlow:
    def __init__(self, settings):
        self.settings = settings
        self.active = not settings._config.setup_complete
        self.step = 0
        self.trial = None
        self.access_requested = threading.Event()
        self.wakeup = None
        self.access = None
        self.shortcut_error = False

    def build(self, root):
        s = self.settings
        gtk = s.gtk
        vertical = gtk.Orientation.VERTICAL
        self.panel = gtk.Box(orientation=vertical, vexpand=True, visible=False)
        root.append(self.panel)
        self.scroll = gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=gtk.PolicyType.NEVER)
        self.panel.append(self.scroll)
        body = gtk.Box(orientation=vertical, spacing=13, css_classes=["setup-body"])
        self.scroll.set_child(body)
        self.steps = [gtk.Box(hexpand=True, css_classes=["setup-progress"]) for _ in _STEPS]
        progress = gtk.Box(spacing=6)
        for bar in self.steps:
            progress.append(bar)
        body.append(progress)
        self.stage = gtk.Label(xalign=0, css_classes=["setup-stage"])
        self.title = gtk.Label(xalign=0, wrap=True, css_classes=["setup-title"])
        self.intro = gtk.Label(xalign=0, wrap=True, css_classes=["row-title"])
        for label in (self.stage, self.title, self.intro):
            body.append(label)
        self.language = gtk.Box(orientation=vertical, css_classes=["setup-card"])
        body.append(self.language)
        self.mic = gtk.Box(orientation=vertical)
        body.append(self.mic)
        self.privacy = gtk.Label(
            label="Wispo doesn’t save a recording or transcript history. Some text uses a temporary paste that clipboard managers may retain.",
            xalign=0, wrap=True, css_classes=["row-sub"],
        )
        body.append(self.privacy)
        self.practice = gtk.Box(orientation=vertical, spacing=12, css_classes=["setup-card"])
        body.append(self.practice)
        access = gtk.Box(spacing=10)
        self.access_label = gtk.Label(xalign=0, wrap=True, hexpand=True, css_classes=["row-title"])
        self.access_button = gtk.Button(label="Check access", css_classes=["btn-pill"])
        self.access_button.connect("clicked", self._check)
        access.append(self.access_label)
        access.append(self.access_button)
        self.practice.append(access)
        self.practice.append(s._hairline())
        self.instruction = gtk.Label(xalign=0, wrap=True, css_classes=["section-heading"])
        self.practice.append(self.instruction)
        self.result = gtk.Label(xalign=0, wrap=True, wrap_mode=2, css_classes=["row-title"])
        self.practice.append(self.result)
        self.hint = gtk.Label(label="After setup, choose Run in background to keep dictating. Closing the window quits Wispo.",
                              wrap=True, xalign=0, css_classes=["row-sub"])
        body.append(self.hint)
        self.notice = gtk.Label(wrap=True, xalign=0, css_classes=["row-sub"], margin_start=24, margin_end=24)
        self.panel.append(self.notice)
        actions = gtk.Box(spacing=8, css_classes=["setup-body"])
        self.panel.append(actions)
        self.skip = gtk.Button(label="Skip setup", css_classes=["btn-pill"])
        self.skip.connect("clicked", self.finish)
        actions.append(self.skip)
        actions.append(gtk.Box(hexpand=True))
        self.back = gtk.Button(label="Back", css_classes=["btn-pill"])
        self.back.connect("clicked", lambda *_: self.show(self.step - 1))
        actions.append(self.back)
        self.next = gtk.Button(css_classes=["btn-accent"])
        self.next.connect("clicked", self.advance)
        actions.append(self.next)
        s.window.connect("map", self._mapped)
        if self.active:
            self.start()

    def start(self, *_):
        s = self.settings
        if s._download_cancel_events:
            s._show_transient_status("Wait for the download to finish.")
            return
        if not self.active and not s._flush_autosave():
            return
        self.active = True
        s._refresh_tiny_pack()
        s.recovery.clear()
        s._stop_capture()
        s._stop_mic_test()
        # Move the same controls back to Settings on exit. This preserves
        # download state, selected devices and all existing signal handlers.
        for slot, page in ((s._language_slot, self.language), (s._audio_slot, self.mic)):
            child = slot.get_first_child()
            slot.remove(child)
            page.append(child)
        for widget in (s._tabs, s._main_stack, s._footer):
            widget.set_visible(False)
        self.panel.set_visible(True)
        self.show(0)

    def show(self, index):
        self.settings._stop_mic_test()
        self.clear_trial()
        self.step = index
        for n, bar in enumerate(self.steps):
            if n <= index:
                bar.add_css_class("complete")
            else:
                bar.remove_css_class("complete")
        self.stage.set_text(f"STEP {index + 1} OF {len(_STEPS)}")
        self.title.set_text(_STEPS[index][0])
        self.intro.set_text(_STEPS[index][1])
        self.language.set_visible(index == 0)
        self.privacy.set_visible(index == 0)
        self.mic.set_visible(index == 1)
        self.practice.set_visible(index == 2)
        self.hint.set_visible(index == 2)
        self.back.set_visible(index > 0)
        self.skip.set_visible(index < 2)
        self.next.set_label(("Continue", "Continue", "Finish")[index])
        self.notice.set_text("")
        if index == 2:
            self._mapped()
            self.refresh_access()
        self.scroll.get_vadjustment().set_value(0)

    def _mapped(self, *_):
        if self.active and self.step == 2:
            chord = format_chord(self.settings._config.hotkey.keys)
            self.instruction.set_text(f"Hold {chord}, speak and release")
            self.refresh_engine()

    def refresh_engine(self):
        if not self.active or self.step != 2:
            return
        s = self.settings
        if s._engine_state != "ready":
            self.trial = None
            self.result.set_text("Loading language pack…" if s._loading_percent else
                                 "Language pack unavailable. Go back and check your selection.")
        elif self.trial is None:
            self.trial = object()
            self.result.set_text("Your practice text will appear here.")

    def clear_trial(self):
        self.trial = None
        if hasattr(self, "result"):
            self.result.set_text("")

    def preview(self, trial, text):
        if trial is not None and trial is self.trial:
            self.result.set_text(text or "No speech detected. Try again or check the microphone.")

    def _check(self, *_):
        self.access_button.set_sensitive(False)
        self.access_label.set_text("Waiting for desktop permission…")
        self.access_requested.set()
        if self.wakeup is not None:
            self.wakeup.set()

    def refresh_access(self):
        if self.active and self.step == 2:
            if self.shortcut_error:
                self.access_label.set_text("Shortcut unavailable. Check input device permissions and restart Wispo.")
            elif self.access is True:
                self.access_label.set_text("Keyboard access granted")
            elif self.access is False:
                self.access_label.set_text("Keyboard access unavailable. Allow access to type in other apps.")
            else:
                self.access_label.set_text("Keyboard access")
            self.access_button.set_sensitive(not self.shortcut_error and self.access is not True)
            self.access_button.set_label("Granted" if self.access else "Check access")

    def set_downloading(self, busy):
        self.skip.set_sensitive(not busy)
        self.next.set_sensitive(not busy)
        self.next.set_label("Downloading…" if busy else "Continue")
        if busy:
            self.notice.set_text("")

    def _language_ready(self):
        s = self.settings
        if self.active and self.step == 0 and s._validated_language() is not None and s._flush_autosave():
            self.show(1)

    def advance(self, *_):
        s = self.settings
        if self.step == 0:
            if s._download_cancel_events:
                self.notice.set_text("Wait for the download to finish.")
                return
            code, candidates = s._language_selection()
            if code == "auto" and not candidates:
                self.notice.set_text("Select a language for auto-detection. Download a spoken language first if none are listed.")
            elif s._pack_download_size():
                s._download_tiny_pack(s._tiny_download, on_installed=self._language_ready)
            else:
                self._language_ready()
        elif self.step == 1:
            s._stop_mic_test()
            if s._flush_autosave():
                self.show(2)
        else:
            self.finish()

    def finish(self, *_):
        s = self.settings
        if not s._flush_autosave():
            return
        if not s._config.setup_complete:
            updated = replace(s._config, setup_complete=True)
            try:
                save_user_settings(updated)
            except OSError:
                self.notice.set_text("Could not save setup. Check your settings folder.")
                return
            s._config = updated
        self.leave()

    def leave(self):
        """Release the shortcut on window close without completing setup."""
        s = self.settings
        s._stop_mic_test()
        self.clear_trial()
        self.access_requested.clear()
        self.active = False
        s._refresh_tiny_pack()
        self.panel.set_visible(False)
        for slot, page in ((s._language_slot, self.language), (s._audio_slot, self.mic)):
            child = page.get_first_child()
            page.remove(child)
            slot.append(child)
        for widget in (s._tabs, s._main_stack, s._footer):
            widget.set_visible(True)
        s._switch_section("general")
        s._refresh_footer_status()
