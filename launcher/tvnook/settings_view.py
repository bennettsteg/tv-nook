"""The GTK 4 widgets for Settings: the top bar's Settings button and the Settings pages.

Deliberately thin, like launcher.py: they draw what the models say (LauncherModel for
the button, SettingsModel for the pages) and forward clicks and pointer movement to
them. Keys are forwarded by the Launcher window, which owns the key controller. All
decisions live in the models, which have automated tests; these widgets are checked
by hand (docs/checklist-phase-5-settings-sound.md) because they need GTK 4 and a display.

Needs the system packages python3-gi and gir1.2-gtk-4.0 (not installable with pip).
"""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402  (must come after require_version)

CSS = """
.topbar { padding: 14px 24px 0 24px; }
.settings-button { border: 6px solid transparent; border-radius: 20px; padding: 10px 28px; }
.settings-button.selected { border-color: #ffffff; background: #1f2933; }
.settings-button label { font-size: 28px; }
.page-title { font-size: 48px; font-weight: bold; padding: 30px 0 20px 0; }
.row { border: 6px solid transparent; border-radius: 16px; padding: 14px 28px; margin: 4px 0; }
.row.selected { border-color: #ffffff; background: #1f2933; }
.row-label { font-size: 32px; }
.row-value { font-size: 32px; color: #9aa5b1; }
.password { font-size: 32px; min-height: 56px; min-width: 700px; margin: 10px 0 20px 0; }
"""


class TopBar(Gtk.Box):
    """The strip above the grid that holds the Settings button."""

    def __init__(self, model, changed):
        super().__init__(halign=Gtk.Align.FILL)
        self.model = model
        self.add_css_class("topbar")
        self.button = Gtk.Box(halign=Gtk.Align.END, hexpand=True)
        self.button.add_css_class("settings-button")
        self.button.append(Gtk.Label(label="Settings"))
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: (model.click_settings(), changed()))
        self.button.add_controller(click)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", lambda *_: self._hover(changed))
        self.button.add_controller(motion)
        self.append(self.button)
        self.set_visible(model.settings is not None)

    def _hover(self, changed):
        if not self.model.settings_focused:
            self.model.hover_settings()
            changed()

    def refresh(self):
        if self.model.settings_focused:
            self.button.add_css_class("selected")
        else:
            self.button.remove_css_class("selected")


class SettingsView(Gtk.Box):
    """The Settings menu or page that the SettingsModel is showing."""

    def __init__(self, settings, changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.CENTER)
        self.settings = settings
        self.changed = changed
        self.widgets = []  # (row box, label, value) per row
        self.title = Gtk.Label(label="")
        self.title.add_css_class("page-title")
        self.rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, vexpand=True)
        # The Wi-Fi password field, shown only while the model is asking for a password.
        self.password = Gtk.PasswordEntry(show_peek_icon=True)
        self.password.add_css_class("password")
        self.password.connect("activate", self._on_password)
        self.password.set_visible(False)
        self.message = Gtk.Label(label="")
        self.message.add_css_class("message")
        self.hint = Gtk.Label(label="")
        self.hint.add_css_class("hint")
        for widget in (self.title, self.password, self.rows_box, self.message, self.hint):
            self.append(widget)

    def refresh(self):
        """Redraw the title, rows, selection and message from the model."""
        model = self.settings
        self.title.set_label(model.title)
        self.message.set_label(model.message)
        self.hint.set_label(model.hint)
        if model.typing and not self.password.get_visible():
            self.password.set_visible(True)
            self.password.grab_focus()
        elif not model.typing and self.password.get_visible():
            self.password.set_text("")  # the password is never kept around
            self.password.set_visible(False)
        # Rows are updated in place while their number stays the same, so a click or
        # hover is never handled by a widget that has just been thrown away.
        if len(self.widgets) != len(model.rows):
            for box, _label, _value in self.widgets:
                self.rows_box.remove(box)
            self.widgets = [self._make_row(index) for index in range(len(model.rows))]
            for box, _label, _value in self.widgets:
                self.rows_box.append(box)
        for index, (box, label, value) in enumerate(self.widgets):
            label.set_label(model.rows[index].label)
            value.set_label(model.rows[index].value)
            if index == model.selected:
                box.add_css_class("selected")
            else:
                box.remove_css_class("selected")

    def _make_row(self, index):
        label = Gtk.Label(label="", xalign=0, hexpand=True)
        label.add_css_class("row-label")
        value = Gtk.Label(label="", xalign=1)
        value.add_css_class("row-value")
        box = Gtk.Box(spacing=40)
        box.add_css_class("row")
        box.append(label)
        box.append(value)
        click = Gtk.GestureClick()
        click.connect("released", self._on_click, index)
        box.add_controller(click)
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion, index)
        box.add_controller(motion)
        return box, label, value

    def _on_password(self, entry):
        self.settings.submit_password(entry.get_text())
        self.changed()

    def _on_click(self, _gesture, _n_press, _x, _y, index):
        self.settings.click(index)
        self.changed()

    def _on_motion(self, _controller, _x, _y, index):
        if index != self.settings.selected:
            self.settings.hover(index)
            self.changed()
