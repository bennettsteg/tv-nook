import re
from contextlib import contextmanager
from typing import NamedTuple

from tvnook.tiles import TilesError

EDIT, REMOVE = "Edit", "Remove"
KEEP_LOGINS, DELETE_LOGINS, CANCEL = "Remove, keep logins", "Remove and delete logins", "Cancel"


class Change(NamedTuple):
    kind: str
    tile_id: str


class TileForm:
    labels = ("Name", "URL", "Extra allowed domains")

    def __init__(self, tile=None):
        self.tile_id = tile["id"] if tile else None
        self.title = "Edit Tile" if tile else "Add Tile"
        self.name = tile["name"] if tile else ""
        self.url = tile["url"] if tile else ""
        self.allow = ", ".join(tile["allow"]) if tile else ""
        self.error = ""


class ChoiceDialog:
    def __init__(self, title, options, on_choose):
        self.title = title
        self.options = options
        self.selected = 0
        self.error = ""
        self._on_choose = on_choose

    def move(self, step):
        self.selected = max(0, min(len(self.options) - 1, self.selected + step))

    def choose(self):
        return self._on_choose(self.options[self.selected])


class TileEditor:
    def __init__(self, store):
        self.store = store
        self.dialog = None

    def open_add(self):
        self.dialog = TileForm()

    def open_menu(self, tile):
        self.dialog = ChoiceDialog(
            tile["name"], [EDIT, REMOVE], lambda option: self._menu(tile, option)
        )

    def _menu(self, tile, option):
        if option == EDIT:
            self.dialog = TileForm(tile)
        else:
            self.dialog = ChoiceDialog(
                f'Remove "{tile["name"]}"?',
                [KEEP_LOGINS, DELETE_LOGINS, CANCEL],
                lambda choice: self._remove(tile, choice),
            )
        return None

    def press(self, key):
        if self.dialog is None:
            return None
        if key == "Escape":
            self.dialog = None
        elif isinstance(self.dialog, ChoiceDialog):
            if key in ("Up", "Left"):
                self.dialog.move(-1)
            elif key in ("Down", "Right"):
                self.dialog.move(1)
            elif key in ("Return", "KP_Enter"):
                return self.dialog.choose()
        return None

    def submit(self, name, url, allow):
        form = self.dialog
        if not isinstance(form, TileForm):
            return None
        form.name, form.url, form.allow = name, url, allow
        domains = [d for d in re.split(r"[\s,;]+", allow) if d]
        with self._reporting(form, "saved"):
            if form.tile_id is None:
                tile = self.store.add(name, url, domains)
                change = Change("added", tile["id"])
            else:
                self.store.edit(form.tile_id, name=name, url=url, allow=domains)
                change = Change("edited", form.tile_id)
            form.error = ""
            self.dialog = None
            return change
        return None

    def _remove(self, tile, choice):
        if choice == CANCEL:
            self.dialog = None
            return None
        confirm = self.dialog
        with self._reporting(confirm, "removed"):
            self.store.remove(tile["id"], delete_profile=(choice == DELETE_LOGINS))
            self.dialog = None
            return Change("removed", tile["id"])
        return None

    @staticmethod
    @contextmanager
    def _reporting(dialog, done):
        try:
            yield
        except TilesError as error:
            dialog.error = str(error)
        except OSError as error:
            dialog.error = f"The Tile could not be {done} ({error.strerror or error})."
