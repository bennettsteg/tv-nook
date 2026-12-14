"""The Settings pages' logic, with no GTK in it: what shows and what each key does.

Settings is a small menu of pages (only Sound so far; Wi-Fi and Power come later).
The GTK view (settings_view.py) draws `title`, `rows`, `selected` and `message` and
forwards key presses, clicks and hovers here. Everything worth testing lives in this
file, so it runs on plain Windows.

Escape or BackSpace goes back one level: from a page to the menu, from the menu to
the Launcher. Every page also ends with a Back row, for the touchpad.
"""

from typing import NamedTuple

from tvnook.sound import Sound, SoundError

MENU_HINT = "Arrow keys: move     Enter: open     Escape: back"
SOUND_HINT = "Up/Down: move     Left/Right: volume     Enter: choose     Escape: back"

BACK_KEYS = ("Escape", "BackSpace")
ENTER_KEYS = ("Return", "KP_Enter")


class Row(NamedTuple):
    label: str
    value: str = ""


class SettingsModel:
    def __init__(self, sound=None):
        self.sound = sound or Sound()
        self.is_open = False
        self.title = "Settings"
        self.hint = MENU_HINT
        self.rows = []
        self.selected = 0
        self.message = ""
        self._page = "menu"
        self._actions = []  # one per row: what Enter does on it
        self._volume = None
        self._outputs = []

    def open(self):
        """Show Settings, on its menu."""
        self.is_open = True
        self.message = ""
        self._show_menu()

    def press(self, key):
        """A key was pressed. `key` is the GTK key name ("Up", "Return", ...)."""
        self.message = ""
        if key in BACK_KEYS:
            self._back()
        elif key == "Up":
            self.selected = max(0, self.selected - 1)
        elif key == "Down":
            self.selected = min(len(self.rows) - 1, self.selected + 1)
        elif key in ENTER_KEYS:
            self._activate(self.selected)
        elif key in ("Left", "Right") and self._page == "sound" and self.selected == 0:
            self._change(self.sound.change_volume, +1 if key == "Right" else -1)

    def click(self, index):
        """A row was clicked: select it and do what Enter does on it."""
        if self._valid(index):
            self.message = ""
            self.selected = index
            self._activate(index)

    def hover(self, index):
        """The pointer moved over a row: select it (does nothing else)."""
        if self._valid(index):
            self.selected = index

    def _valid(self, index):
        return 0 <= index < len(self.rows)

    def _activate(self, index):
        if self._valid(index) and self._actions[index] is not None:
            self._actions[index]()

    def _back(self):
        if self._page == "menu":
            self.is_open = False
        else:
            self._show_menu()

    # -- the menu ---------------------------------------------------------------

    def _show_menu(self):
        self._page = "menu"
        self.title = "Settings"
        self.hint = MENU_HINT
        self.rows = [Row("Sound"), Row("Back")]
        self._actions = [self._show_sound, self._back]
        self.selected = 0

    # -- the Sound page -----------------------------------------------------------

    def _show_sound(self):
        self._page = "sound"
        self.title = "Sound"
        self.hint = SOUND_HINT
        self.selected = 0
        self._read_sound()

    def _read_sound(self):
        """Read volume and outputs again (the system is the truth) and rebuild the rows."""
        self._volume, self._outputs = None, []
        self._guarded(self._load_volume)
        self._guarded(self._load_outputs)
        self._build_sound_rows()

    def _load_volume(self):
        self._volume = self.sound.volume()

    def _load_outputs(self):
        self._outputs = self.sound.outputs()

    def _build_sound_rows(self):
        volume = self._volume
        level = (
            "unknown" if volume is None or volume.level is None else f"{round(volume.level * 100)}%"
        )
        mute = "On" if volume is not None and volume.muted else "Off"
        self.rows = [Row("Volume", level), Row("Mute", mute)]
        self._actions = [None, self._toggle_mute]
        for output in self._outputs:
            self.rows.append(Row(output.description, "Default" if output.is_default else ""))
            self._actions.append(lambda output=output: self._choose(output))
        self.rows.append(Row("Back"))
        self._actions.append(self._back)
        self.selected = min(self.selected, len(self.rows) - 1)

    def _toggle_mute(self):
        self._change(self.sound.toggle_mute)

    def _choose(self, output):
        self._change(self.sound.set_default, output.id)

    def _change(self, change, *args):
        """Change the sound, then read the page again either way, so it always shows what
        the system really has."""
        self._guarded(change, *args)
        self._read_sound()

    def _guarded(self, call, *args):
        """Run a Sound call. A failure becomes the message line instead of an exception."""
        try:
            call(*args)
        except SoundError as error:
            self.message = self.message or str(error)
