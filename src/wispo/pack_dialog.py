"""Manage shared TinyASR downloads without disturbing the running engine."""

from wispo.asr.packs import LANGUAGES, TINYASR_LID, TINYASR_PAR, TINYASR_VAD
from wispo.models import language_file
from wispo.paths import model_dir


def pack_names() -> dict[str, str]:
    names = {}
    for label, filename in LANGUAGES.values():
        names.setdefault(filename, []).append(label)
    return {
        **{path: ", ".join(labels) for path, labels in names.items()},
        TINYASR_LID: "Auto-detect languages",
        TINYASR_PAR: "Automatic paragraphs · TinyPar",
        TINYASR_VAD: "Voice detection · shared by all packs",
    }


def required_files(language, candidates, automatic_paragraphs=False):
    files = {language_file(language), TINYASR_VAD}
    if automatic_paragraphs:
        files.add(TINYASR_PAR)
    if language == "auto":
        files.update(language_file(code) for code in (candidates or LANGUAGES))
    return files


def show_packs(settings):
    gtk = settings.gtk
    folder = model_dir()
    names = pack_names()
    window = gtk.Window(title="Manage packs", transient_for=settings.window, modal=True,
                        destroy_with_parent=True, default_width=440, default_height=422)
    window.add_css_class("speed-window")
    root = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12, css_classes=["speed-content"])
    window.set_child(root)
    heading = gtk.Label(xalign=0, css_classes=["section-heading"])
    root.append(heading)
    scroller = gtk.ScrolledWindow(
        vexpand=True,
        hscrollbar_policy=gtk.PolicyType.NEVER,
        vscrollbar_policy=gtk.PolicyType.EXTERNAL,
    )
    root.append(scroller)
    info = gtk.Label(xalign=0, wrap=True, css_classes=["row-sub"])
    root.append(info)
    actions = gtk.Box(spacing=8, halign=gtk.Align.END)
    root.append(actions)

    def protected():
        saved = settings._config.asr
        selected = [c for c, check in settings._tiny_checks.items() if check.get_active()]
        return required_files(
            saved.tinyasr_language, saved.tinyasr_candidates, saved.automatic_paragraphs
        ) | required_files(settings._tiny_code(), selected, settings._paragraphs.get_active())

    def refresh(message="Switch languages or disable a feature before removing its pack."):
        while child := actions.get_first_child():
            actions.remove(child)
        done = gtk.Button(label="Done", css_classes=["btn-pill"])
        done.connect("clicked", lambda *_: window.close())
        actions.append(done)
        info.set_text(message)
        scroller.set_sensitive(True)
        rows = gtk.Box(orientation=gtk.Orientation.VERTICAL, spacing=12)
        scroller.set_child(rows)
        locked = protected()
        total = 0
        for filename, label in names.items():
            path = folder / filename
            if not path.is_file() or path.is_symlink():
                continue
            size = path.stat().st_size
            total += size
            row = gtk.Box(spacing=12)
            details = gtk.Box(orientation=gtk.Orientation.VERTICAL, hexpand=True, spacing=3)
            details.append(gtk.Label(label=label, xalign=0, wrap=True, css_classes=["row-title"]))
            details.append(gtk.Label(label=f"{size / 2**20:.1f} MiB", xalign=0, css_classes=["row-sub"]))
            row.append(details)
            if filename in locked:
                row.append(gtk.Label(label="In use", css_classes=["meta-text"]))
            else:
                remove = gtk.Button(label="Remove", valign=gtk.Align.CENTER, css_classes=["btn-pill"])
                remove.connect("clicked", confirm, filename)
                row.append(remove)
            rows.append(row)
        heading.set_text(f"Installed · {total / 2**20:.1f} MiB")

    def confirm(_, filename):
        scroller.set_sensitive(False)
        actions.remove(actions.get_first_child())
        info.set_text(f"Remove {names[filename]}? You can download this pack again.")
        cancel = gtk.Button(label="Cancel", css_classes=["btn-pill"])
        cancel.connect("clicked", lambda *_: refresh())
        actions.append(cancel)
        remove = gtk.Button(label="Remove pack", css_classes=["btn-quiet"])
        remove.connect("clicked", delete, filename)
        actions.append(remove)
        cancel.grab_focus()

    def delete(_, filename):
        if filename in protected() or filename not in names:
            refresh("The pack is in use.")
            return
        try:
            (folder / filename).unlink()
        except OSError:
            refresh("Could not remove this pack. Check file permissions.")
            return
        for code, check in list(settings._tiny_checks.items()):
            if language_file(code) == filename:
                settings._tiny_choices.remove(check)
                del settings._tiny_checks[code]
        settings._refresh_tiny_pack()
        settings._refresh_paragraphs()
        settings._refresh_footer_status()
        refresh("Pack removed.")

    refresh()
    window.present()
