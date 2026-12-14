"""The Launcher's logic, with no GTK in it: which Tile is selected, what Enter opens.

The GTK window (launcher.py) is a thin layer: it forwards key presses, clicks and
hovers to a LauncherModel and draws whatever the model says. Everything worth
testing lives here, so it runs on plain Windows.
"""

import hashlib
from typing import NamedTuple

from tvnook.browser import BrowserError

# Only keys that really do something on the grid are listed here.
HINT = "Arrow keys: move     Enter: open     Click: open"

CELL_WIDTH = 320  # pixels one Tile cell takes, used to decide how many columns fit
MIN_COLUMNS = 2
MAX_COLUMNS = 8

# Dark-ish, saturated colours that keep white letters readable on a TV.
PALETTE = [
    "#c0392b", "#d35400", "#b7791f", "#2e8b57", "#16837a", "#2980b9",
    "#5b4bb7", "#8e3a9d", "#b03a6b", "#4a6572", "#6d4c41", "#3f7d20",
]  # fmt: skip


class TileLook(NamedTuple):
    letter: str
    color: str


def tile_look(tile):
    """How a Tile without an icon is drawn: its first letter on a coloured square.

    The colour follows the Tile id, so renaming a Tile never changes its colour.
    """
    letter = next((ch.upper() for ch in tile["name"] if ch.isalnum()), "?")
    digest = hashlib.sha256(tile["id"].encode("utf-8")).digest()
    return TileLook(letter, PALETTE[digest[0] % len(PALETTE)])


def load_tiles(store):
    """The Tiles to show. On first run the Presets are copied into the user's own file.

    Raises TilesError (message for the viewer) if the Tiles file cannot be read;
    the file is left as it was.
    """
    store.first_run()
    return store.load()


def columns_for_width(width):
    """How many Tile columns fit a screen `width` pixels wide."""
    return max(MIN_COLUMNS, min(MAX_COLUMNS, width // CELL_WIDTH))


class LauncherModel:
    def __init__(self, tiles, browser, columns=4, settings=None):
        self.tiles = tiles
        self.browser = browser
        self.columns = columns
        self.selected = 0 if tiles else None
        self.message = ""
        # The Settings button in the top bar exists only when a SettingsModel is given.
        # `selected` keeps the Tile to come back to while the button is highlighted.
        self.settings = settings
        self.settings_focused = False

    def press(self, key):
        """A key was pressed. `key` is the GTK key name ("Left", "Return", ...)."""
        self.message = ""
        if self.settings_open:
            self.settings.press(key)
            return
        if self.settings_focused:
            self._press_on_settings_button(key)
            return
        if self.selected is None:
            if key == "Up" and self.settings is not None:  # no Tiles: the button is all there is
                self.settings_focused = True
            return
        if key == "Left":
            self.selected = max(0, self.selected - 1)
        elif key == "Right":
            self.selected = min(len(self.tiles) - 1, self.selected + 1)
        elif key == "Up":
            if self.selected >= self.columns:
                self.selected -= self.columns
            elif self.settings is not None:  # the first row: up to the Settings button
                self.settings_focused = True
        elif key == "Down":
            last = len(self.tiles) - 1
            if self.selected // self.columns < last // self.columns:  # a row exists below
                self.selected = min(last, self.selected + self.columns)
        elif key in ("Return", "KP_Enter"):
            self._open(self.selected)

    def click(self, index):
        """A Tile was clicked: select it and open it."""
        if self._valid(index) and not self.settings_open:
            self.selected = index
            self.settings_focused = False
            self._open(index)

    def hover(self, index):
        """The pointer moved over a Tile: select it (does not open it)."""
        if self._valid(index) and not self.settings_open:
            self.selected = index
            self.settings_focused = False

    @property
    def settings_open(self):
        return self.settings is not None and self.settings.is_open

    def click_settings(self):
        """The Settings button was clicked."""
        if self.settings is not None:
            self.settings_focused = True
            self.settings.open()

    def hover_settings(self):
        """The pointer moved over the Settings button: highlight it (does not open it)."""
        if self.settings is not None and not self.settings_open:
            self.settings_focused = True

    def _press_on_settings_button(self, key):
        if key == "Down" and self.selected is not None:
            self.settings_focused = False
        elif key in ("Return", "KP_Enter"):
            self.settings.open()

    def _valid(self, index):
        return 0 <= index < len(self.tiles)

    def _open(self, index):
        tile = self.tiles[index]
        try:
            self.browser.launch(tile["id"], tile["url"])
        except BrowserError as error:
            self.message = str(error)
