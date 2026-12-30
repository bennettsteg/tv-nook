import hashlib
from typing import NamedTuple

from tvnook.background import Background
from tvnook.browser import BrowserError
from tvnook.tile_editor import TileForm
from tvnook.tiles import TilesError

HINT = "Arrow keys: move     Enter: open     Click: open"
EDIT_HINT = HINT + "     Menu or F2: edit or remove"

CELL_WIDTH = 320
SAVING = "Saving the Tile..."

MIN_COLUMNS = 2
MAX_COLUMNS = 8

PALETTE = [
    "#c0392b", "#d35400", "#b7791f", "#2e8b57", "#16837a", "#2980b9",
    "#5b4bb7", "#8e3a9d", "#b03a6b", "#4a6572", "#6d4c41", "#3f7d20",
]  # fmt: skip


class TileLook(NamedTuple):
    letter: str
    color: str


def tile_look(tile):
    letter = next((ch.upper() for ch in tile["name"] if ch.isalnum()), "?")
    digest = hashlib.sha256(tile["id"].encode("utf-8")).digest()
    return TileLook(letter, PALETTE[digest[0] % len(PALETTE)])


def load_tiles(store):
    store.first_run()
    return store.load()


def columns_for_width(width):
    return max(MIN_COLUMNS, min(MAX_COLUMNS, width // CELL_WIDTH))


class LauncherModel:
    def __init__(self, tiles, browser, columns=4, editor=None, settings=None, background=None):
        self.tiles = tiles
        self.background = background or (settings.background if settings else Background())
        self.browser = browser
        self.columns = columns
        self.editor = editor
        self.revision = 0
        self.selected = 0 if self.cell_count else None
        self.message = ""
        self.settings = settings
        self.settings_focused = False

    @property
    def add_index(self):
        return len(self.tiles) if self.editor is not None else None

    @property
    def cell_count(self):
        return len(self.tiles) + (1 if self.editor is not None else 0)

    @property
    def hint(self):
        return EDIT_HINT if self.editor is not None else HINT

    @property
    def dialog(self):
        return self.editor.dialog if self.editor is not None else None

    @property
    def typing(self):
        asking = self.settings is not None and self.settings.typing
        return isinstance(self.dialog, TileForm) or asking

    @property
    def busy(self):
        return self.background.busy

    def press(self, key):
        if self.busy:
            return
        self.message = ""
        if self.settings_open:
            self.settings.press(key)
        elif self.settings_focused:
            self._press_on_settings_button(key)
        elif self.dialog is not None:
            self._changed(self.editor.press(key))
        else:
            self._press_on_grid(key)

    def _press_on_grid(self, key):
        if self.selected is None:
            if key == "Up":
                self._focus_settings()
        elif key == "Left":
            self.selected = max(0, self.selected - 1)
        elif key == "Right":
            self.selected = min(self.cell_count - 1, self.selected + 1)
        elif key == "Up":
            if self.selected >= self.columns:
                self.selected -= self.columns
            else:
                self._focus_settings()
        elif key == "Down":
            last = self.cell_count - 1
            if self.selected // self.columns < last // self.columns:
                self.selected = min(last, self.selected + self.columns)
        elif key in ("Return", "KP_Enter"):
            self._activate(self.selected)
        elif key in ("Menu", "F2"):
            self._open_menu(self.selected)

    def click(self, index):
        if self._point_at(index):
            self._activate(index)

    def context(self, index):
        if self._point_at(index):
            self._open_menu(index)

    def hover(self, index):
        self._point_at(index)

    @property
    def settings_open(self):
        return self.settings is not None and self.settings.is_open

    def click_settings(self):
        if self.settings is not None and not self.busy:
            self.settings_focused = True
            self.settings.open()

    def hover_settings(self):
        if self.settings is not None and not self.settings_open and not self.busy:
            self.settings_focused = True

    def _press_on_settings_button(self, key):
        if key == "Down" and self.selected is not None:
            self.settings_focused = False
        elif key in ("Return", "KP_Enter"):
            self.settings.open()

    def submit_form(self, name, url, allow):
        if self.busy:
            return

        def finished(change):
            self.message = ""
            self._changed(change)

        self.message = SAVING
        self.background.start(lambda: self.editor.submit(name, url, allow), finished)

    def _valid(self, index):
        return 0 <= index < self.cell_count

    def _point_at(self, index):
        if self.busy or not self._grid_active() or not self._valid(index):
            return False
        self.selected = index
        self.settings_focused = False
        return True

    def _focus_settings(self):
        if self.settings is not None:
            self.settings_focused = True

    def _grid_active(self):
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
        if change is None:
            return
        old_index = self.selected or 0
        try:
            self.tiles = self.editor.store.load()
        except TilesError as error:
            self.message = str(error)
            return
        self.revision += 1
        if change.kind == "removed":
            self.selected = max(0, min(old_index, len(self.tiles) - 1))
        else:
            ids = [t["id"] for t in self.tiles]
            self.selected = ids.index(change.tile_id) if change.tile_id in ids else old_index

    def _open(self, index):
        tile = self.tiles[index]
        try:
            self.browser.launch(tile["id"], tile["url"])
        except BrowserError as error:
            self.message = str(error)
