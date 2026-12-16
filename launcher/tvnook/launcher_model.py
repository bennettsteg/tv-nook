"""The Launcher's logic with no GTK in it: which Tile is selected and what Enter opens.

The window (launcher.py) forwards keys, clicks and hovers here and draws what the model says, so
everything testable runs on plain Windows. Arrows move the selection (no wrap-around), Enter or a
click opens the Tile, and every other key does nothing on the grid; Home is handled by Sway. An
optional SettingsModel adds the Settings button, and an optional TileEditor adds the "+ Add Tile"
cell, the Edit/Remove menu and the dialogs.
"""

import hashlib
from typing import NamedTuple

from tvnook.background import Background
from tvnook.browser import BrowserError
from tvnook.tile_editor import TileForm
from tvnook.tiles import TilesError

# Only keys that really do something on the grid are listed here.
HINT = "Arrow keys: move     Enter: open     Click: open"
EDIT_HINT = HINT + "     Menu or F2: edit or remove"

CELL_WIDTH = 320  # pixels one Tile cell takes, used to decide how many columns fit
SAVING = "Saving the Tile..."  # shown while the worker saves it and looks for its icon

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

    The colour follows the Tile id, so renaming a Tile keeps it.
    """
    letter = next((ch.upper() for ch in tile["name"] if ch.isalnum()), "?")  # "?" if no letter
    digest = hashlib.sha256(tile["id"].encode("utf-8")).digest()
    return TileLook(letter, PALETTE[digest[0] % len(PALETTE)])


def load_tiles(store):
    """The Tiles to show; the first run copies the Presets into the user's file.

    Raises TilesError if the Tiles file cannot be read (the file is left as it was).
    """
    store.first_run()
    return store.load()


def columns_for_width(width):
    """How many Tile columns fit a screen `width` pixels wide."""
    return max(MIN_COLUMNS, min(MAX_COLUMNS, width // CELL_WIDTH))


class LauncherModel:
    def __init__(self, tiles, browser, columns=4, editor=None, settings=None, background=None):
        self.tiles = tiles
        # Slow jobs (saving a Tile, a Wi-Fi connect) run on this one worker, shared with the
        # SettingsModel; the default runs them at once.
        self.background = background or (settings.background if settings else Background())
        self.browser = browser
        self.columns = columns
        self.editor = editor  # a TileEditor, or None when Tiles cannot be changed
        self.revision = 0  # goes up whenever the Tiles change, so the window knows to redraw
        self.selected = 0 if self.cell_count else None  # index of the highlighted cell
        self.message = ""
        # The Settings button in the top bar exists only when a SettingsModel is given.
        # `selected` keeps the Tile to come back to while the button is highlighted.
        self.settings = settings
        self.settings_focused = False

    # --- the cells: every Tile, then the "+ Add Tile" cell (only with an editor) ---

    @property
    def add_index(self):
        """Index of the "+ Add Tile" cell, or None when Tiles cannot be changed."""
        return len(self.tiles) if self.editor is not None else None

    @property
    def cell_count(self):
        return len(self.tiles) + (1 if self.editor is not None else 0)

    @property
    def hint(self):
        return EDIT_HINT if self.editor is not None else HINT

    @property
    def dialog(self):
        """The open Add/Edit/Remove dialog (see tile_editor.py), or None."""
        return self.editor.dialog if self.editor is not None else None

    @property
    def typing(self):
        """True while a form or the Wi-Fi password field is open (keys go to its text fields)."""
        asking = self.settings is not None and self.settings.typing
        return isinstance(self.dialog, TileForm) or asking

    @property
    def busy(self):
        """True while a slow job runs in the background: input is ignored until it ends."""
        return self.background.busy

    # --- input -------------------------------------------------------------------

    def press(self, key):
        """A key was pressed. `key` is the GTK key name ("Left", "Return", ...)."""
        if self.busy:
            return
        self.message = ""
        if self.settings_open:  # Settings has the keys
            self.settings.press(key)
        elif self.settings_focused:
            self._press_on_settings_button(key)
        elif self.dialog is not None:
            self._changed(self.editor.press(key))
        else:
            self._press_on_grid(key)

    def _press_on_grid(self, key):
        if self.selected is None:  # no Tiles: the Settings button is all there is
            if key == "Up":
                self._focus_settings()
        elif key == "Left":
            self.selected = max(0, self.selected - 1)
        elif key == "Right":
            self.selected = min(self.cell_count - 1, self.selected + 1)
        elif key == "Up":
            if self.selected >= self.columns:
                self.selected -= self.columns
            else:  # the first row: up to the Settings button
                self._focus_settings()
        elif key == "Down":
            last = self.cell_count - 1
            if self.selected // self.columns < last // self.columns:  # a row exists below
                self.selected = min(last, self.selected + self.columns)
        elif key in ("Return", "KP_Enter"):
            self._activate(self.selected)
        elif key in ("Menu", "F2"):  # the Edit/Remove menu
            self._open_menu(self.selected)

    def click(self, index):
        """A cell was clicked: select it and open it (a Tile's App, or the Add Tile dialog)."""
        if self._point_at(index):
            self._activate(index)

    def context(self, index):
        """A Tile was right-clicked: select it and show its Edit/Remove menu."""
        if self._point_at(index):
            self._open_menu(index)

    def hover(self, index):
        """The pointer moved over a cell: select it (does not open it)."""
        self._point_at(index)

    @property
    def settings_open(self):
        return self.settings is not None and self.settings.is_open

    def click_settings(self):
        """The Settings button was clicked."""
        if self.settings is not None and not self.busy:
            self.settings_focused = True
            self.settings.open()

    def hover_settings(self):
        """The pointer moved over the Settings button: highlight it (does not open it)."""
        if self.settings is not None and not self.settings_open and not self.busy:
            self.settings_focused = True

    def _press_on_settings_button(self, key):
        if key == "Down" and self.selected is not None:
            self.settings_focused = False
        elif key in ("Return", "KP_Enter"):
            self.settings.open()

    def submit_form(self, name, url, allow):
        """Save the open Add/Edit form; on an error it stays open with the error on it.

        The save runs on the background worker (it may wait for the icon); the outcome is applied
        when the worker is done.
        """
        if self.busy:
            return

        def finished(change):
            self.message = ""
            self._changed(change)

        self.message = SAVING
        self.background.start(lambda: self.editor.submit(name, url, allow), finished)

    # --- helpers -----------------------------------------------------------------

    def _valid(self, index):
        return 0 <= index < self.cell_count

    def _point_at(self, index):
        """Select cell `index` for a pointer event; False if the grid is not taking input now."""
        if self.busy or not self._grid_active() or not self._valid(index):
            return False
        self.selected = index
        self.settings_focused = False
        return True

    def _focus_settings(self):
        if self.settings is not None:
            self.settings_focused = True

    def _grid_active(self):
        """False while a dialog or Settings is open: the grid then ignores the pointer."""
        return self.dialog is None and not self.settings_open

    def _activate(self, index):
        if index == self.add_index:
            self.editor.open_add()
        else:
            self._open(index)

    def _open_menu(self, index):
        if self.editor is not None and index < len(self.tiles):
            self.editor.open_menu(self.tiles[index])

    def _changed(self, change):
        """The Tiles were changed by the editor: reload them and fix the selection."""
        if change is None:
            return
        old_index = self.selected or 0  # to keep the selection near where it was
        try:
            self.tiles = self.editor.store.load()
        except TilesError as error:
            self.message = str(error)
            return
        self.revision += 1  # tells the window to rebuild the grid
        if change.kind == "removed":
            self.selected = max(0, min(old_index, len(self.tiles) - 1))  # a Tile, not the Add cell
        else:
            ids = [t["id"] for t in self.tiles]
            self.selected = ids.index(change.tile_id) if change.tile_id in ids else old_index

    def _open(self, index):
        tile = self.tiles[index]
        try:
            self.browser.launch(tile["id"], tile["url"])
        except BrowserError as error:
            self.message = str(error)
