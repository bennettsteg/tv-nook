"""The Launcher's Tile management, with no GTK in it: Add Tile, Edit, Remove.

A TileEditor owns at most one open dialog at a time:

* TileForm: the Add Tile / Edit Tile dialog (name, URL, Extra allowed domains).
* ChoiceDialog: a short list of options, used for the Edit/Remove menu and for the
  "also delete the logins?" question when removing.

The GTK window draws `editor.dialog` and forwards key names (`press`) and the form's
field texts (`submit`). Saving goes through the TilesStore transactions, so a Tile is only
saved if its Policy applied; when saving fails the dialog stays open with `error` set and
the previous Tiles are unchanged. Methods that change the Tiles return a Change.
"""

import re
from typing import NamedTuple

from tvnook.tiles import TilesError

EDIT, REMOVE = "Edit", "Remove"
KEEP_LOGINS, DELETE_LOGINS, CANCEL = "Remove, keep logins", "Remove and delete logins", "Cancel"


class Change(NamedTuple):
    """What a successful save did. kind is "added", "edited" or "removed"."""

    kind: str
    tile_id: str


class TileForm:
    """The Add Tile / Edit Tile dialog. `tile_id` is None when adding."""

    labels = ("Name", "URL", "Extra allowed domains")

    def __init__(self, tile=None):
        self.tile_id = tile["id"] if tile else None
        self.title = "Edit Tile" if tile else "Add Tile"
        self.name = tile["name"] if tile else ""
        self.url = tile["url"] if tile else ""
        self.allow = ", ".join(tile["allow"]) if tile else ""
        self.error = ""


class ChoiceDialog:
    """A title and a list of options with one selected."""

    def __init__(self, title, options, on_choose):
        self.title = title
        self.options = options
        self.selected = 0  # the first option is always the safe one
        self.error = ""
        self._on_choose = on_choose

    def move(self, step):
        self.selected = max(0, min(len(self.options) - 1, self.selected + step))

    def choose(self):
        """Act on the selected option; returns a Change if that saved one."""
        return self._on_choose(self.options[self.selected])


class TileEditor:
    def __init__(self, store):
        self.store = store
        self.dialog = None

    # --- opening dialogs ---------------------------------------------------

    def open_add(self):
        self.dialog = TileForm()

    def open_menu(self, tile):
        """The Edit/Remove menu for `tile`."""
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

    # --- using them --------------------------------------------------------

    def press(self, key):
        """A key name from GTK ("Escape", "Down", ...). Returns a Change if it saved one."""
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
        """Save the form from the texts typed into its three fields.

        Returns a Change and closes the dialog, or returns None and sets `error` on it.
        """
        form = self.dialog
        if not isinstance(form, TileForm):
            return None
        form.name, form.url, form.allow = name, url, allow
        domains = [d for d in re.split(r"[\s,;]+", allow) if d]
        try:
            if form.tile_id is None:
                tile = self.store.add(name, url, domains)
                change = Change("added", tile["id"])
            else:
                self.store.edit(form.tile_id, name=name, url=url, allow=domains)
                change = Change("edited", form.tile_id)
        except TilesError as error:
            form.error = str(error)
            return None
        except OSError as error:
            form.error = f"The Tile could not be saved ({error.strerror or error})."
            return None
        form.error = ""
        self.dialog = None
        return change

    def _remove(self, tile, choice):
        if choice == CANCEL:
            self.dialog = None
            return None
        confirm = self.dialog
        try:
            self.store.remove(tile["id"], delete_profile=(choice == DELETE_LOGINS))
        except TilesError as error:
            confirm.error = str(error)
            return None
        except OSError as error:
            confirm.error = f"The Tile could not be removed ({error.strerror or error})."
            return None
        self.dialog = None
        return Change("removed", tile["id"])
