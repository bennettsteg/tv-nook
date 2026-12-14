"""The Launcher window (GTK 4): a fullscreen grid of Tiles.

This file is deliberately thin. It draws what launcher_model.LauncherModel says
(which Tile is selected, what the message line shows) and forwards key presses,
clicks and pointer movement to it. All decisions live in the model, which has
automated tests; this file is checked by hand (docs/checklist-phase-3-launcher.md)
because it needs GTK 4 and a display, which the development machine does not have.

Run it inside the Sway session as the `tv` user:  python3 -m tvnook.launcher
Needs the system packages python3-gi and gir1.2-gtk-4.0 (not installable with pip).
"""

import argparse
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402  (must come after require_version)

from tvnook import runner  # noqa: E402
from tvnook.browser import Browser, default_data_dir  # noqa: E402
from tvnook.config import DEFAULT_PATH, load_config  # noqa: E402
from tvnook.launcher_model import (  # noqa: E402
    HINT,
    PALETTE,
    LauncherModel,
    columns_for_width,
    load_tiles,
    tile_look,
)
from tvnook.paths import TILES_FILE  # noqa: E402
from tvnook.settings_model import SettingsModel  # noqa: E402
from tvnook.settings_view import CSS as SETTINGS_CSS  # noqa: E402
from tvnook.settings_view import SettingsView, TopBar  # noqa: E402
from tvnook.sound import Sound  # noqa: E402
from tvnook.sway import LAUNCHER_APP_ID  # noqa: E402
from tvnook.tiles import TilesError, TilesStore  # noqa: E402

CSS = (
    """
window { background: #10151b; color: #f2f2f2; }
.cell { border: 6px solid transparent; border-radius: 20px; padding: 14px; margin: 8px; }
.cell.selected { border-color: #ffffff; background: #1f2933; }
.square { min-width: 200px; min-height: 200px; border-radius: 28px; }
.letter { font-size: 110px; font-weight: bold; color: #ffffff; }
.name { font-size: 30px; margin-top: 10px; }
.message { font-size: 26px; color: #ffb4a8; padding: 8px; }
.hint { font-size: 22px; color: #9aa5b1; padding: 14px; }
.empty { font-size: 34px; color: #9aa5b1; }
"""
    + "\n".join(f".c-{color[1:]} {{ background: {color}; }}" for color in PALETTE)
    + SETTINGS_CSS
)


def _make_cell(tile):
    """One grid cell: a coloured square with the first letter, the name underneath."""
    look = tile_look(tile)
    letter = Gtk.Label(label=look.letter)
    letter.add_css_class("letter")
    square = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    square.add_css_class("square")
    square.add_css_class("c-" + look.color[1:])
    square.append(letter)
    letter.set_hexpand(True)
    name = Gtk.Label(label=tile["name"], max_width_chars=16, ellipsize=Pango.EllipsizeMode.END)
    name.add_css_class("name")
    cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, focusable=True)
    cell.add_css_class("cell")
    cell.append(square)
    cell.append(name)
    return cell


class LauncherWindow(Gtk.ApplicationWindow):
    def __init__(self, app, model, error=""):
        super().__init__(application=app)
        self.model = model
        self.set_decorated(False)

        self.cells = []
        grid = Gtk.Grid(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        for index, tile in enumerate(model.tiles):
            cell = _make_cell(tile)
            click = Gtk.GestureClick()
            click.connect("released", self._on_click, index)
            cell.add_controller(click)
            motion = Gtk.EventControllerMotion()
            motion.connect("motion", self._on_motion, index)  # "motion", not "enter": see README
            cell.add_controller(motion)
            grid.attach(cell, index % model.columns, index // model.columns, 1, 1)
            self.cells.append(cell)

        if model.tiles:
            body = Gtk.ScrolledWindow(vexpand=True)
            body.set_child(grid)
        else:
            text = error or "No Tiles yet."
            body = Gtk.Label(label=text, vexpand=True, wrap=True)
            body.add_css_class("empty")

        self.message = Gtk.Label(label="")
        self.message.add_css_class("message")
        hint = Gtk.Label(label=HINT)
        hint.add_css_class("hint")
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.top_bar = TopBar(model, self.refresh)  # the Settings button (see settings_view.py)
        page.append(self.top_bar)
        page.append(body)
        page.append(self.message)
        page.append(hint)
        # The grid page and the Settings pages share the window; the model says which shows.
        self.settings_view = SettingsView(model.settings or SettingsModel(), self.refresh)
        self.stack = Gtk.Stack()
        self.stack.add_named(page, "grid")
        self.stack.add_named(self.settings_view, "settings")
        self.set_child(self.stack)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)  # before any focused widget
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

        self.refresh()
        self.fullscreen()

    def refresh(self):
        """Show the model's selection and message."""
        for index, cell in enumerate(self.cells):
            if index == self.model.selected and not self.model.settings_focused:
                cell.add_css_class("selected")
                cell.grab_focus()  # also scrolls the grid so the selected Tile is visible
            else:
                cell.remove_css_class("selected")
        self.message.set_label(self.model.message)
        self.top_bar.refresh()
        if self.model.settings_open:
            self.settings_view.refresh()
        self.stack.set_visible_child_name("settings" if self.model.settings_open else "grid")

    def _on_key(self, _controller, keyval, _keycode, _state):
        self.model.press(Gdk.keyval_name(keyval) or "")
        self.refresh()
        return True  # every key is ours: GTK must not also move its own focus

    def _on_click(self, _gesture, _n_press, _x, _y, index):
        self.model.click(index)
        self.refresh()

    def _on_motion(self, _controller, _x, _y, index):
        if index != self.model.selected:
            self.model.hover(index)
            self.refresh()


def _screen_width():
    """Width in pixels of the first monitor (1920 if it cannot be read)."""
    monitors = Gdk.Display.get_default().get_monitors()
    if monitors.get_n_items():
        return monitors.get_item(0).get_geometry().width
    return 1920


def _load_css():
    provider = Gtk.CssProvider()
    if hasattr(provider, "load_from_string"):  # GTK 4.12+
        provider.load_from_string(CSS)
    else:
        provider.load_from_data(CSS.encode("utf-8"))
    Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="TV Nook Launcher")
    parser.add_argument("--config", default=str(DEFAULT_PATH), help="config file to read")
    parser.add_argument("--tiles", help=f"Tiles file (default: {TILES_FILE})")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    store = TilesStore(args.tiles or TILES_FILE)
    error = ""
    try:
        tiles = load_tiles(store)
    except TilesError as problem:
        tiles, error = [], str(problem)  # show the problem on screen instead of crashing
    browser = Browser(config, default_data_dir(config))

    def on_activate(app):
        _load_css()
        model = LauncherModel(
            tiles,
            browser,
            columns=columns_for_width(_screen_width()),
            settings=SettingsModel(Sound(run=runner.run)),
        )
        LauncherWindow(app, model, error).present()

    # Sway sees the Launcher by its app_id, which must be LAUNCHER_APP_ID. GTK refuses an
    # application id without a dot, so set the program name (what GTK uses for the Wayland
    # app_id) and leave the application id empty. NON_UNIQUE: no D-Bus registration is needed.
    GLib.set_prgname(LAUNCHER_APP_ID)
    app = Gtk.Application(application_id=None, flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", on_activate)
    return app.run(None)


if __name__ == "__main__":
    sys.exit(main())
