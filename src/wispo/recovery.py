"""Short-lived, in-memory recovery for the latest failed desktop insertion."""

import threading
import time

from wispo.hotkey.linux import format_chord

LIFETIME = 60


class Recovery:
    """GTK owns the dialog. The listener claims an armed retry once on key-up."""

    def __init__(self, settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._text = ""
        self._deadline = 0.0
        self._armed = False
        self._version = 0
        self.window = None

    def offer(self, text):
        with self._lock:
            self._version += 1
            version = self._version
            self._text = text
            self._deadline = time.monotonic() + LIFETIME
            self._armed = False
        self.settings._idle(self._show, version)

    def _valid(self, version):
        return (version == self._version and bool(self._text)
                and time.monotonic() < self._deadline)

    def armed_version(self):
        with self._lock:
            if self._armed and self._valid(self._version):
                return self._version
            return None

    def take_retry(self, version):
        with self._lock:
            if not self._valid(version) or not self._armed:
                return ""
            text, self._text = self._text, ""
            self._armed = False
            return text

    def _arm(self, version):
        with self._lock:
            if self._valid(version):
                self._armed = True

    def clear(self, version=None):
        with self._lock:
            if version is not None and version != self._version:
                return
            self._text = ""
            self._armed = False
        if self.window:
            self.window.destroy()
            self.window = None

    def _show(self, version):
        from gi.repository import GLib

        with self._lock:
            if version != self._version:
                return False
            delay = max(1, int(1000 * (self._deadline - time.monotonic())))
            expired = not self._valid(version)
        if expired:
            self.clear(version)
            return False
        if self.window:
            self.window.destroy()
        gtk = self.settings.gtk
        window = gtk.Window(application=self.settings._gtk_app, title="Wispo ASR",
                            resizable=False, css_classes=["speed-window"])
        self.window = window
        box = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12, css_classes=["speed-content"])
        window.set_child(box)
        box.append(gtk.Label(label="Couldn’t insert your dictation", xalign=0, css_classes=["section-heading"]))
        shortcut = format_chord(self.settings._config.hotkey.keys)
        box.append(gtk.Label(
            label=f"Check for partial text first. Retry sends the whole phrase. After clicking Retry, "
                  f"focus your editor and tap {shortcut}.",
            wrap=True, max_width_chars=43, xalign=0, css_classes=["row-title"],
        ))
        notice = gtk.Label(label=f"Available for {LIFETIME} seconds. Copied text may stay in clipboard history.",
                           xalign=0, wrap=True, max_width_chars=46, css_classes=["row-sub"])
        box.append(notice)

        def copy(*_):
            with self._lock:
                if not self._valid(version) or self._armed:
                    return
                text = self._text
            try:
                clipboard = window.get_clipboard()
                clipboard.set(text)
                if not clipboard.is_local():
                    notice.set_text("Couldn’t copy. Try copying again or use Retry.")
                    return
            except Exception:
                notice.set_text("Couldn’t copy. Try copying again or use Retry.")
                return
            self.clear(version)

        def arm(*_):
            self._arm(version)
            window.destroy()
            self.window = None

        actions = gtk.Box(spacing=8)
        box.append(actions)
        dismiss = gtk.Button(label="Dismiss", css_classes=["btn-pill"])
        dismiss.connect("clicked", lambda *_: self.clear(version))
        actions.append(dismiss)
        actions.append(gtk.Box(hexpand=True))
        retry = gtk.Button(label="Retry", css_classes=["btn-pill"])
        retry.connect("clicked", arm)
        actions.append(retry)
        copy_btn = gtk.Button(label="Copy text", css_classes=["btn-accent"])
        copy_btn.connect("clicked", copy)
        actions.append(copy_btn)
        window.connect("close-request", lambda *_: self.clear(version))
        GLib.timeout_add(delay, self.clear, version)
        window.present()
        return False
