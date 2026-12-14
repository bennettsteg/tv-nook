"""The Add/Edit/Remove dialogs of the Launcher, drawn with GTK 4.

Thin, like launcher.py: it draws what tile_editor.py says (title, options, error) and
forwards clicks and the form's field texts to the LauncherModel. The rules (what a valid
URL is, what a failed Policy step does) all live in the tested modules.

The dialogs are widgets laid over the Launcher window, not extra windows: a second
toplevel would look like a second App to Sway's one-App rule.
Checked by hand: docs/checklist-phase-4-tiles.md.
"""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402  (must come after require_version)

from tvnook.tile_editor import TileForm  # noqa: E402

CSS = """
.dialog { background: #1f2933; border: 4px solid #ffffff; border-radius: 24px; padding: 28px; }
.dialog-title { font-size: 36px; font-weight: bold; margin-bottom: 12px; }
.dialog-error { font-size: 24px; color: #ffb4a8; margin-top: 10px; }
.dialog-label { font-size: 24px; color: #9aa5b1; margin-top: 10px; }
.dialog entry { font-size: 28px; min-height: 48px; min-width: 700px; }
.dialog button { font-size: 28px; padding: 10px 28px; margin-top: 16px; }
.option { font-size: 32px; padding: 12px 24px; border-radius: 14px; }
.option.selected { background: #ffffff; color: #10151b; }
"""


class DialogView:
    """The widget for one open dialog. `widget` goes into the overlay."""

    def __init__(self, model, on_change):
        self.dialog = model.dialog
        self._model = model
        self._on_change = on_change  # called after anything that may have changed the model
        self.error = Gtk.Label(wrap=True, xalign=0)
        self.error.add_css_class("dialog-error")
        self.widget = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
        )
        self.widget.add_css_class("dialog")
        title = Gtk.Label(label=self.dialog.title, xalign=0)
        title.add_css_class("dialog-title")
        self.widget.append(title)
        self._options = []
        self._entries = []
        if isinstance(self.dialog, TileForm):
            self._build_form()
        else:
            self._build_choices()
        self.widget.append(self.error)
        self.refresh()

    def _build_choices(self):
        for index, text in enumerate(self.dialog.options):
            option = Gtk.Label(label=text, xalign=0)
            option.add_css_class("option")
            click = Gtk.GestureClick()
            click.set_button(1)
            click.connect("released", self._on_option_clicked, index)
            option.add_controller(click)
            self.widget.append(option)
            self._options.append(option)

    def _build_form(self):
        form = self.dialog
        values = (form.name, form.url, form.allow)
        for index, (label, value) in enumerate(zip(form.labels, values, strict=True)):
            caption = Gtk.Label(label=label, xalign=0)
            caption.add_css_class("dialog-label")
            entry = Gtk.Entry(text=value)
            entry.connect("activate", self._on_entry_activate, index)
            self.widget.append(caption)
            self.widget.append(entry)
            self._entries.append(entry)
        buttons = Gtk.Box(spacing=16, halign=Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _b: self._press("Escape"))
        save = Gtk.Button(label="Save")
        save.connect("clicked", lambda _b: self._save())
        buttons.append(cancel)
        buttons.append(save)
        self.widget.append(buttons)

    def focus(self):
        """Put the cursor in the first text field (forms only)."""
        if self._entries:
            self._entries[0].grab_focus()

    def refresh(self):
        """Show the dialog's selected option and error."""
        for index, option in enumerate(self._options):
            if index == self.dialog.selected:
                option.add_css_class("selected")
            else:
                option.remove_css_class("selected")
        self.error.set_label(self.dialog.error)
        self.error.set_visible(bool(self.dialog.error))

    def _press(self, key):
        self._model.press(key)
        self._on_change()

    def _save(self):
        name, url, allow = (entry.get_text() for entry in self._entries)
        self._model.submit_form(name, url, allow)
        self._on_change()

    def _on_entry_activate(self, _entry, index):
        """Enter moves to the next field, and saves from the last one."""
        if index + 1 < len(self._entries):
            self._entries[index + 1].grab_focus()
        else:
            self._save()

    def _on_option_clicked(self, _gesture, _n_press, _x, _y, index):
        self.dialog.selected = index
        self._press("Return")
