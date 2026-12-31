"""GTK comparison of TinyASR CPU thread settings."""

import json
import os
import sys
from pathlib import Path

from gi.repository import Gio, GLib, Gtk, Pango

from wispo.asr.packs import LANGUAGES
from wispo.thread_benchmark import (
    REPEATS,
    SAMPLE_WAV,
    Result,
    median_result,
    thread_counts,
    trial_order,
    winners,
)


def _threads(n):
    return f"{n} thread" if n == 1 else f"{n} threads"


class SpeedDialog:
    def __init__(self, parent, language, candidates, live, current, apply_threads, *, automatic_paragraphs=False):
        self.window = Gtk.Window(
            title="Test Speed", transient_for=parent, modal=True,
            destroy_with_parent=True, resizable=False,
        )
        self.window.add_css_class("speed-window")
        self.apply_threads = apply_threads
        self.live = live
        self.counts = thread_counts(os.cpu_count() or 1, current)
        self.request = {"language": language, "candidates": candidates,
                        "automatic_paragraphs": automatic_paragraphs}
        self.process = None
        self.picker = None
        self.results = {}
        self.wav = SAMPLE_WAV

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        box.add_css_class("speed-content")
        self.window.set_child(box)
        source = Gtk.Box(spacing=12)
        name = "Auto-detect" if language == "auto" else LANGUAGES[language][0]
        source.append(Gtk.Label(label=f"TinyASR · {name}", css_classes=["heading"]))
        self.sample = Gtk.Label(label="English sample · 6 s", xalign=0, hexpand=True,
                                ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=26)
        source.append(self.sample)
        choose = Gtk.Button(label="Choose WAV…", css_classes=["btn-pill"])
        choose.connect("clicked", self._choose_wav)
        source.append(choose)
        box.append(source)
        box.append(Gtk.Label(
            label="For best results, use speech in your language and pause other CPU-heavy tasks.",
            xalign=0, css_classes=["speed-note"],
        ))

        grid = Gtk.Grid(column_spacing=28, row_spacing=12, css_classes=["speed-table"])
        box.append(grid)
        for col, title in enumerate(("CPU threads", "Full\ntranscription", "Streaming\nfinalization",
                                     "Total streaming\nCPU time")):
            grid.attach(Gtk.Label(label=title, xalign=1 if col else 0,
                                  justify=Gtk.Justification.RIGHT, css_classes=["heading"]),
                        col, 0, 1, 1)
        self.choices = {}
        self.cells = {}
        for row, count in enumerate(self.counts, 1):
            choice = Gtk.CheckButton(label=str(count))
            if self.choices:
                choice.set_group(self.choices[self.counts[0]])
            choice.connect("toggled", self._select, count)
            grid.attach(choice, 0, row, 1, 1)
            self.choices[count] = choice
            self.cells[count] = [Gtk.Label(xalign=1, hexpand=True) for _ in range(3)]
            for col, label in enumerate(self.cells[count], 1):
                grid.attach(label, col, row, 1, 1)

        status_row = Gtk.Box(spacing=8)
        self.spinner = Gtk.Spinner()
        status_row.append(self.spinner)
        self.status = Gtk.Label(xalign=0, wrap=True, max_width_chars=64)
        status_row.append(self.status)
        box.append(status_row)
        self.progress = Gtk.ProgressBar(css_classes=["wispo-progress"])
        box.append(self.progress)
        box.append(Gtk.Label(
            label="Lower is better. Finalization measures recognition only. Click Ready for actual insertion times.\n"
                  "CPU time adds up work across all threads. Your choice saves automatically.",
            xalign=0, css_classes=["speed-note"],
        ))
        actions = Gtk.Box(spacing=10)
        self.retry = Gtk.Button(label="Run again", css_classes=["btn-pill"])
        self.retry.connect("clicked", self._start)
        actions.append(self.retry)
        actions.append(Gtk.Box(hexpand=True))
        self.cancel = Gtk.Button(css_classes=["btn-pill"])
        self.cancel.connect("clicked", lambda *_: self.window.close())
        actions.append(self.cancel)
        self.use = Gtk.Button(css_classes=["btn-charcoal"])
        self.use.connect("clicked", self._apply)
        actions.append(self.use)
        box.append(actions)
        self._start()

    def _choose_wav(self, *_):
        # Keep this chooser in-process so closing Settings cannot race a
        # pending desktop portal request.
        self.picker = Gtk.FileChooserDialog(
            title="Choose speech · 16 kHz, 16-bit PCM WAV · 1–15 seconds",
            transient_for=self.window, modal=True, destroy_with_parent=True,
            action=Gtk.FileChooserAction.OPEN,
        )
        self.picker.add_css_class("speed-window")
        self.picker.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Test", Gtk.ResponseType.ACCEPT)
        self.picker.set_default_response(Gtk.ResponseType.ACCEPT)
        wav = Gtk.FileFilter()
        wav.add_suffix("wav")
        self.picker.add_filter(wav)
        self.picker.connect("response", self._picked)
        self.picker.present()

    def _picked(self, dialog, response):
        file = dialog.get_file() if response == Gtk.ResponseType.ACCEPT else None
        dialog.destroy()
        self.picker = None
        if file is None:
            return
        path = file.get_path()
        if path:
            self.wav = Path(path)
            self.sample.set_text(self.wav.name)
            self._start()
        else:
            self.status.set_text("Choose a local WAV file.")

    def stop(self):
        if self.process:
            self.process.force_exit()
            self.process = None

    def _start(self, *_):
        self.stop()
        self.spinner.set_visible(True)
        self.spinner.start()
        self.results.clear()
        self.samples = {count: [] for count in self.counts}
        self.order = trial_order(self.counts)
        self.index = 0
        for count, choice in self.choices.items():
            choice.set_active(False)
            choice.set_sensitive(False)
            for cell in self.cells[count]:
                cell.set_text("—")
                cell.remove_css_class("speed-best")
        self.use.set_sensitive(False)
        self.use.set_label("Use selection")
        self.retry.set_sensitive(False)
        self.cancel.set_label("Cancel")
        self._next()

    def _next(self):
        self.progress.set_fraction(self.index / len(self.order))
        if self.index == len(self.order):
            fastest, efficient = winners(list(self.results.values()), self.live)
            self.cells[fastest.threads][1 if self.live else 0].add_css_class("speed-best")
            self.cells[efficient.threads][2].add_css_class("speed-best")
            metric = "streaming finish" if self.live else "full transcription"
            self._done(f"Fastest {metric} · {_threads(fastest.threads)}      "
                       f"Lowest CPU time · {_threads(efficient.threads)}")
            if not self.use.get_sensitive():
                self.choices[fastest.threads].set_active(True)
            return

        count = self.order[self.index]
        run = 1 + self.index // len(self.counts)
        self.status.set_text(f"Round {run} of {REPEATS}   ·   Testing {_threads(count)}…   ·   Running medians")
        flags = Gio.SubprocessFlags
        try:
            self.process = Gio.Subprocess.new(
                [sys.executable, "-m", "wispo.thread_benchmark"],
                flags.STDIN_PIPE | flags.STDOUT_PIPE | flags.STDERR_SILENCE,
            )
            data = dict(self.request, threads=count, wav=str(self.wav))
            self.process.communicate_utf8_async(json.dumps(data), None, self._finished)
        except GLib.Error:
            self._done("Could not start the speed test. Try again.")

    def _finished(self, process, task):
        if process is not self.process:
            return
        self.process = None
        try:
            _, output, _ = process.communicate_utf8_finish(task)
            if not process.get_successful():
                raise ValueError
            data = json.loads(output)
            if "error" in data:
                self._done(data["error"])
                return
            result = Result(**data)
            if result.threads != self.order[self.index]:
                raise ValueError
        except (GLib.Error, TypeError, ValueError):
            self._done("Speed test failed. Check the selected language pack and try again.")
            return
        self.index += 1
        samples = self.samples[result.threads]
        samples.append(result)
        result = median_result(samples)
        self.results[result.threads] = result
        if self.index == len(self.counts):
            for choice in self.choices.values():
                choice.set_sensitive(True)
        full, finish, cpu = self.cells[result.threads]
        full.set_text(f"{result.full_ms} ms")
        finish.set_text(f"{result.finish_ms} ms")
        cpu.set_text(f"{result.cpu_seconds:.2f} s")
        self._next()

    def _done(self, message):
        self.spinner.stop()
        self.spinner.set_visible(False)
        self.status.set_text(message)
        self.retry.set_sensitive(True)
        self.cancel.set_label("Close")

    def _select(self, choice, count):
        if choice.get_active():
            self.selected = count
            self.use.set_label(f"Use {_threads(count)}")
            self.use.set_sensitive(True)

    def _apply(self, *_):
        self.apply_threads(self.selected)
        self.window.close()
