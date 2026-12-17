"""The Launcher window (GTK 4): a fullscreen grid of Tiles.

Deliberately thin: it draws what LauncherModel says and forwards keys, clicks and hovers to it. Run
it with `python3 -m tvnook.launcher`; it needs the system packages python3-gi and gir1.2-gtk-4.0
and is checked by hand because it needs GTK and a display. Its Sway app id must be
`sway.LAUNCHER_APP_ID`, or Home and the one-App rule would close it; GTK rejects that name as an
application id, so the window sets it as the program name instead.
"""

import argparse
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402  (must come after require_version)

from tvnook import runner  # noqa: E402
from tvnook.apply import sudo_policy_step  # noqa: E402
from tvnook.background import Background  # noqa: E402
from tvnook.browser import Browser, default_data_dir  # noqa: E402
from tvnook.config import DEFAULT_PATH, load_config  # noqa: E402
from tvnook.gtk_util import mark, on_click  # noqa: E402
from tvnook.icons import IconStore  # noqa: E402
from tvnook.launcher_dialogs import CSS as DIALOG_CSS  # noqa: E402
from tvnook.launcher_dialogs import DialogView  # noqa: E402
from tvnook.launcher_model import (  # noqa: E402
    PALETTE,
    LauncherModel,
    columns_for_width,
    load_tiles,
    tile_look,
)
from tvnook.paths import ICONS_DIR, TILES_FILE  # noqa: E402
from tvnook.settings_model import make_settings  # noqa: E402
from tvnook.settings_view import CSS as SETTINGS_CSS  # noqa: E402
from tvnook.settings_view import SettingsView, TopBar  # noqa: E402
from tvnook.sway import LAUNCHER_APP_ID  # noqa: E402
from tvnook.tile_editor import TileEditor  # noqa: E402
from tvnook.tiles import TilesError, TilesStore  # noqa: E402

VOLUME_POLL_MS = 500  # how often the open Sound page checks the system volume

CSS = (
    """
/* Opaque on purpose. Sway draws a fullscreen window over plain black and a non-fullscreen one over
   the wallpaper, and it takes the Launcher out of fullscreen once an App has opened. A see-through
   background therefore looked dark after boot and bluer after Home. #0a0d10 is the old 60% tint
   over black, the look after boot. */
window { background: #0a0d10; color: #f2f2f2; }
.cell { border: 6px solid transparent; border-radius: 20px; padding: 14px; margin: 8px; }
.cell.selected { border-color: #ffffff; background: #1f2933; }
.square { min-width: 200px; min-height: 200px; border-radius: 28px; }
.letter { font-size: 110px; font-weight: bold; color: #ffffff; }
.name { font-size: 30px; margin-top: 10px; }
.message { font-size: 26px; color: #ffb4a8; padding: 8px; }
.hint { font-size: 22px; color: #9aa5b1; padding: 14px; }
.empty { font-size: 34px; color: #9aa5b1; }
.c-add { background: #2a3440; }
"""
    + DIALOG_CSS
    + SETTINGS_CSS
    + "\n".join(f".c-{color[1:]} {{ background: {color}; }}" for color in PALETTE)
)


def _icon_picture(icon_path):
    """The Tile's stored icon as a 200x200 picture, or None if the file can't be drawn."""
    try:
        picture = Gtk.Picture.new_for_paintable(Gdk.Texture.new_from_filename(str(icon_path)))
    except GLib.Error:  # a damaged file: fall back to the letter square
        return None
    picture.set_size_request(200, 200)
    picture.set_content_fit(Gtk.ContentFit.CONTAIN)
    return picture


def _letter_label(text):
    letter = Gtk.Label(label=text, hexpand=True)
    letter.add_css_class("letter")
    return letter


def _build_cell(content, color_class, name):
    """A grid cell: `content` on a square (coloured by `color_class`, if any), `name` below."""
    square = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    square.add_css_class("square")
    if color_class:
        square.add_css_class(color_class)
    square.append(content)
    cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, focusable=True)
    cell.add_css_class("cell")
    cell.append(square)
    cell.append(name)
    return cell


def _name_label(text, **properties):
    name = Gtk.Label(label=text, **properties)
    name.add_css_class("name")
    return name


def _make_cell(tile, icon_path=None):
    """One grid cell: the Tile's icon (or a coloured letter square), the name underneath."""
    name = _name_label(tile["name"], max_width_chars=16, ellipsize=Pango.EllipsizeMode.END)
    picture = _icon_picture(icon_path) if icon_path else None
    if picture:
        return _build_cell(picture, None, name)
    look = tile_look(tile)
    return _build_cell(_letter_label(look.letter), "c-" + look.color[1:], name)


def _make_add_cell():
    """The "+ Add Tile" cell at the end of the grid."""
    return _build_cell(_letter_label("+"), "c-add", _name_label("Add Tile"))


class LauncherWindow(Gtk.ApplicationWindow):
    def __init__(self, app, model, error="", icons=None):
        super().__init__(application=app)
        self.model = model
        self.icons = icons  # where each Tile's icon file is found (None: letter squares only)
        self.set_decorated(False)

        self.cells = []
        # Its own worker (not the model's), so a long icon search never makes the grid ignore keys.
        self._icon_worker = Background(GLib.idle_add)
        # The open Sound page follows the system volume (the remote's volume keys change it from
        # Sway). Its own worker, so a slow `wpctl` never makes the window ignore keys either.
        self._volume_worker = Background(GLib.idle_add)
        GLib.timeout_add(VOLUME_POLL_MS, self._poll_volume)
        self.grid = Gtk.Grid(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self._fill_grid()

        if model.cell_count:
            body = Gtk.ScrolledWindow(vexpand=True)
            body.set_child(self.grid)
        else:
            text = error or "No Tiles yet."
            body = Gtk.Label(label=text, vexpand=True, wrap=True)
            body.add_css_class("empty")

        self.message = Gtk.Label(label="")
        self.message.add_css_class("message")
        hint = Gtk.Label(label=model.hint)
        hint.add_css_class("hint")
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.top_bar = TopBar(model, self.refresh)  # the Settings button (see settings_view.py)
        page.append(self.top_bar)
        page.append(body)
        page.append(self.message)
        page.append(hint)
        # The grid and the Settings pages share the window; the model says which shows.
        self.stack = Gtk.Stack()
        self.stack.add_named(page, "grid")
        self.settings_view = None
        if model.settings is not None:
            self.settings_view = SettingsView(model.settings, self.refresh)
            self.stack.add_named(self.settings_view, "settings")
        self.overlay = Gtk.Overlay()  # the Add/Edit/Remove dialogs are laid over the grid
        self.overlay.set_child(self.stack)
        self.set_child(self.overlay)
        self.dialog_view = None
        self._shown_revision = model.revision

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)  # before any focused widget
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

        # A slow save or Wi-Fi connect runs on a worker thread; redraw when it ends.
        model.background.on_idle = self.refresh
        self.refresh()
        self.fullscreen()

    def _poll_volume(self):
        """Timer: while the Sound page shows, read the system volume off the main loop."""
        settings = self.model.settings
        if settings is not None and settings.on_sound_page and not self._volume_worker.busy:
            generation = settings.sound_generation
            self._volume_worker.start(
                settings.read_volume, lambda volume: self._show_volume(volume, generation)
            )
        return GLib.SOURCE_CONTINUE  # keep the timer running

    def _show_volume(self, volume, generation):
        if self.model.settings.show_volume(volume, generation):
            self.refresh()

    def load_missing_icons(self):
        """Fetch the icons the Tiles lack in the background and redraw the grid if any came."""
        if self.icons is None:
            return
        tiles = [dict(tile) for tile in self.model.tiles]  # a copy, for the worker thread

        def redraw(found):
            if found:
                self._fill_grid()
                self.refresh()

        self._icon_worker.start(lambda: self.icons.fill_missing(tiles), redraw)

    def _make_tile_cell(self, tile):
        return _make_cell(tile, self.icons.path_for(tile) if self.icons else None)

    def _fill_grid(self):
        """(Re)build the cells: one per Tile, then the "+ Add Tile" cell."""
        child = self.grid.get_first_child()
        while child is not None:
            following = child.get_next_sibling()
            self.grid.remove(child)
            child = following
        self.cells = []
        columns = self.model.columns
        for index in range(self.model.cell_count):
            is_add = index == self.model.add_index
            cell = _make_add_cell() if is_add else self._make_tile_cell(self.model.tiles[index])
            on_click(cell, self._on_click, index, button=1)  # right-click is the menu below
            on_click(cell, self._on_right_click, index, button=3, signal="pressed")
            motion = Gtk.EventControllerMotion()
            motion.connect(
                "motion", self._on_motion, index
            )  # "motion", not "enter": a scrolling Tile must not steal the selection
            cell.add_controller(motion)
            self.grid.attach(cell, index % columns, index // columns, 1, 1)
            self.cells.append(cell)

    def _sync_dialog(self):
        """Show the model's open dialog (if any) over the grid."""
        if self.dialog_view is not None and self.dialog_view.dialog is not self.model.dialog:
            self.overlay.remove_overlay(self.dialog_view.widget)
            self.dialog_view = None
        if self.dialog_view is None and self.model.dialog is not None:
            self.dialog_view = DialogView(self.model, self.refresh)
            self.overlay.add_overlay(self.dialog_view.widget)
            self.dialog_view.focus()
        if self.dialog_view is not None:
            self.dialog_view.refresh()

    def refresh(self):
        """Show the model's selection, message and open dialog."""
        if self._shown_revision != self.model.revision:  # Tiles were added, edited or removed
            self._shown_revision = self.model.revision
            self._fill_grid()
        self._sync_dialog()
        for index, cell in enumerate(self.cells):
            selected = index == self.model.selected and not self.model.settings_focused
            mark(cell, selected)
            if selected and self.model.dialog is None:  # else a dialog keeps the focus
                cell.grab_focus()  # also scrolls the grid so the selected Tile is visible
        self.message.set_label(self.model.message)
        self.top_bar.refresh()
        if self.model.settings_open:
            self.settings_view.refresh()
        self.stack.set_visible_child_name("settings" if self.model.settings_open else "grid")

    def _on_key(self, _controller, keyval, _keycode, _state):
        name = Gdk.keyval_name(keyval) or ""
        if self.model.typing and name != "Escape":
            return False  # the open form's text fields and buttons get every other key
        self.model.press(name)
        self.refresh()
        return True  # every key is ours: GTK must not also move its own focus

    def _on_click(self, _gesture, _n_press, _x, _y, index):
        self.model.click(index)
        self.refresh()

    def _on_right_click(self, _gesture, _n_press, _x, _y, index):
        self.model.context(index)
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
    parser.add_argument("--icons-dir", help=f"stored Tile icons (default: {ICONS_DIR})")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    icons = IconStore(args.icons_dir or ICONS_DIR)
    # Saving a Tile also rebuilds the Policy: the root helper through `sudo -n` (apply.py).
    store = TilesStore(
        args.tiles or TILES_FILE,
        apply_policy=sudo_policy_step(runner.run),
        browser_data_dir=default_data_dir(config),
        icons=icons,  # a saved Tile gets its icon from its own website (icons.py)
    )
    error = ""
    editor = TileEditor(store)
    try:
        tiles = load_tiles(store)
    except TilesError as problem:
        # Show the problem on screen instead of crashing, and offer no editing: the
        # unreadable Tiles file is left exactly as it is.
        tiles, error, editor = [], str(problem), None
    browser = Browser(config, default_data_dir(config))

    def on_activate(app):
        _load_css()
        # Slow jobs run on a worker thread; their results come back on the GTK main loop.
        background = Background(GLib.idle_add)
        model = LauncherModel(
            tiles,
            browser,
            columns=columns_for_width(_screen_width()),
            editor=editor,
            settings=make_settings(browser, background=background),
            background=background,
        )
        window = LauncherWindow(app, model, error, icons)
        window.present()
        # Tiles with no icon yet (the Presets on first run, or a site that was down) fetch it now.
        if error == "":
            window.load_missing_icons()

    # Sway matches the Launcher by app_id. GTK refuses an application id without a dot, so set
    # the program name (GTK's Wayland app_id) and leave the application id empty.
    GLib.set_prgname(LAUNCHER_APP_ID)
    app = Gtk.Application(application_id=None, flags=Gio.ApplicationFlags.NON_UNIQUE)
    app.connect("activate", on_activate)
    return app.run(None)


if __name__ == "__main__":
    sys.exit(main())
