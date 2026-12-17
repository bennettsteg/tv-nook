"""The Settings pages' logic with no GTK in it: the menu and what each key does.

The view (settings_view.py) draws `title`, `rows`, `selected` and `message` and forwards keys,
clicks and hovers here. A page only appears when its worker is given (Wi-Fi is hidden in a
container). The Wi-Fi password is the only typed input and is never kept.
"""

from collections.abc import Callable
from functools import partial
from typing import NamedTuple

from tvnook import runner
from tvnook.background import Background
from tvnook.container import in_container
from tvnook.power import Power
from tvnook.runner import ActionError
from tvnook.sound import Sound
from tvnook.update import Update
from tvnook.widevine import WIDEVINE_SETTINGS_URL
from tvnook.wifi import Wifi

MENU_HINT = "Arrow keys: move     Enter: open     Escape: back"
SOUND_HINT = "Up/Down: move     Left/Right: volume     Enter: choose     Escape: back"
WIFI_HINT = "Up/Down: move     Enter: connect     Escape: back"
PASSWORD_HINT = "Type the password     Enter: connect     Escape: cancel"
POWER_HINT = "Up/Down: move     Enter: choose     Escape: back"
CONFIRM_HINT = "Enter on Yes does it now     Escape: go back"
UPDATE_HINT = (
    "Enter on Yes downloads the latest release and installs it; the screen restarts if there "
    "is a new version     Escape: go back"
)

BACK_KEYS = ("Escape", "BackSpace")  # one level back: page -> menu -> Launcher
ENTER_KEYS = ("Return", "KP_Enter")


class Row(NamedTuple):
    label: str
    value: str = ""
    action: Callable[[], None] | None = None  # what Enter (or a click) does on the row
    adjust: Callable[[int], None] | None = None  # what Left (-1) and Right (+1) do on the row


def make_settings(browser, *, run=runner.run, background=None):
    """The SettingsModel for this machine: Wi-Fi only on bare metal, the rest everywhere."""
    wifi = None if in_container(run) else Wifi(run=run)
    return SettingsModel(
        Sound(run=run),
        wifi=wifi,
        power=Power(run=run),
        browser=browser,
        update=Update(run=run),
        background=background,
    )


class SettingsModel:
    def __init__(
        self, sound=None, *, wifi=None, power=None, browser=None, update=None, background=None
    ):
        # The Wi-Fi connect (up to a minute) runs here; the default runs it at once.
        self.background = background or Background()
        self.sound = sound or Sound()
        self.wifi = wifi
        self.power = power
        self.browser = browser
        self.update = update
        self.is_open = False  # whether Settings covers the grid
        self.title = "Settings"
        self.hint = MENU_HINT
        self.rows = []
        self.selected = 0
        self.message = ""
        self._current = self._render_menu  # draws the page being shown
        self._stack = []  # (render, selected) of the pages Back returns to, the menu first
        self._volume = None
        self.sound_generation = 0  # counts the Sound page's own reads, to drop older ones
        self._outputs = []
        self._networks = []
        self._network = None  # the network whose password is being asked for

    def open(self):
        """Show Settings, on its menu."""
        self.is_open = True
        self.message = ""
        self._stack = []
        self.selected = 0
        self._current = self._render_menu
        self._render_menu()

    @property
    def busy(self):
        """True while a Wi-Fi connect runs in the background: input is ignored until it ends."""
        return self.background.busy

    @property
    def typing(self):
        """True while a password is being asked for: the view's field gets the keys."""
        return self._current == self._render_password

    def press(self, key):
        """A key was pressed. `key` is the GTK key name ("Up", "Return", ...)."""
        if self.busy:
            return
        self.message = ""
        if key in BACK_KEYS:
            self._back()
        elif key == "Up":
            self.selected = max(0, self.selected - 1)
        elif key == "Down":
            self.selected = min(len(self.rows) - 1, self.selected + 1)
        elif key in ENTER_KEYS:
            self._activate(self.selected)
        elif key in ("Left", "Right") and (adjust := self.rows[self.selected].adjust):
            adjust(+1 if key == "Right" else -1)

    def click(self, index):
        """A row was clicked: select it and do what Enter does on it."""
        if self._valid(index) and not self.busy:
            self.message = ""
            self.selected = index
            self._activate(index)

    def hover(self, index):
        """The pointer moved over a row: select it (does nothing else)."""
        if self._valid(index) and not self.busy:
            self.selected = index

    def _valid(self, index):
        return 0 <= index < len(self.rows)

    def _activate(self, index):
        if self._valid(index) and self.rows[index].action is not None:
            self.rows[index].action()

    def _go(self, render, load=None):
        """Open a page: `load` (if any) reads what it shows, `render` draws it."""
        self._stack.append((self._current, self.selected))
        self.selected = 0
        self._current = render
        if load is not None:
            load()
        render()

    def _back(self):
        """One level back, to the page we came from as we left it; out of Settings from the menu."""
        if not self._stack:
            self.is_open = False
            return
        self._current, self.selected = self._stack.pop()
        self._current()

    def _show(self, title, hint, rows):
        self.title = title
        self.hint = hint
        self.rows = rows
        self.selected = min(self.selected, len(rows) - 1)

    def _attempt(self, call, *args):
        """Run a call; a failure becomes the message line (the first one stays). None on failure."""
        try:
            return call(*args)
        except ActionError as error:
            self.message = self.message or str(error)
            return None

    # -- the menu ---------------------------------------------------------------

    def _render_menu(self):
        rows = [Row("Sound", action=partial(self._go, self._render_sound, self._load_sound))]
        if self.wifi is not None:
            rows.append(Row("Wi-Fi", action=partial(self._go, self._render_wifi, self._load_wifi)))
        if self.power is not None:
            rows.append(Row("Power", action=partial(self._go, self._render_power)))
        if self.browser is not None:
            rows.append(Row("Browser setup", action=self._open_browser_setup))
        if self.update is not None:
            rows.append(Row("Update", action=partial(self._go, self._render_update_confirm)))
        rows.append(Row("Back", action=self._back))
        self._show("Settings", MENU_HINT, rows)

    # -- the Sound page -----------------------------------------------------------

    def _load_sound(self):
        """Read volume and outputs again: the system is the truth."""
        self.sound_generation += 1
        self._volume = self._attempt(self.sound.volume)
        self._outputs = self._attempt(self.sound.outputs) or []

    def _render_sound(self):
        volume = self._volume
        level = (
            "unknown" if volume is None or volume.level is None else f"{round(volume.level * 100)}%"
        )
        mute = "On" if volume is not None and volume.muted else "Off"
        rows = [
            Row("Volume", level, adjust=partial(self._change, self.sound.change_volume)),
            Row("Mute", mute, partial(self._change, self.sound.toggle_mute)),
        ]
        for output in self._outputs:
            action = partial(self._change, self.sound.set_default, output.id)
            rows.append(Row(output.description, "Default" if output.is_default else "", action))
        rows.append(Row("Back", action=self._back))
        self._show("Sound", SOUND_HINT, rows)

    # The volume can also change outside Settings: the remote's volume keys run `wpctl` from Sway.
    # While the Sound page shows, the window's timer calls `read_volume` on a worker thread and
    # `show_volume` on the main loop, so the page follows the system.

    @property
    def on_sound_page(self):
        """True while the Sound page is what Settings shows."""
        return self.is_open and self._current == self._render_sound

    def read_volume(self):
        """The system's Volume now, or None if it cannot be read. Safe on a worker thread."""
        try:
            return self.sound.volume()
        except ActionError:  # polled twice a second: no message line, just try again next time
            return None

    def show_volume(self, volume, generation):
        """Show a Volume read earlier, if the page still shows the Sound page and nothing newer
        was read since (`generation` is `sound_generation` when the read started).
        True when the page changed."""
        if (
            volume is None
            or not self.on_sound_page
            or generation != self.sound_generation
            or volume == self._volume
        ):
            return False
        self._volume = volume
        self._render_sound()
        return True

    def _change(self, change, *args):
        """Change the sound, then re-read it so the page shows what the system really has."""
        self._attempt(change, *args)
        self._load_sound()
        self._render_sound()

    # -- the Wi-Fi page -----------------------------------------------------------

    def _load_wifi(self, *, rescan=False):
        """List the networks (again, if `rescan`)."""
        networks = self._attempt(partial(self.wifi.networks, rescan=rescan))
        if networks == []:  # listed fine, but nothing in range (None means it failed)
            self.message = "No Wi-Fi networks found."
        self._networks = networks or []

    def _render_wifi(self):
        rows = [Row(n.ssid, _describe(n), partial(self._pick, n)) for n in self._networks]
        rows.append(Row("Refresh", action=self._refresh_wifi))
        rows.append(Row("Back", action=self._back))
        self._show("Wi-Fi", WIFI_HINT, rows)

    def _refresh_wifi(self):
        self._load_wifi(rescan=True)
        self._render_wifi()

    def _pick(self, network):
        """Enter on a network: ask for a password, or connect at once if it is open."""
        if network.in_use:  # already connected
            return
        if network.secured:
            self._network = network
            self._go(self._render_password)
        else:
            self._connect(network, None)

    def _render_password(self):
        self._show(
            f"Connect to {self._network.ssid}", PASSWORD_HINT, [Row("Cancel", action=self._back)]
        )

    def submit_password(self, password):
        """Enter in the password field: connect. The password goes straight to `nmcli`, never kept.

        On a failure the prompt stays open to try again.
        """
        if not self.typing or self.busy:
            return
        self.message = ""
        if not password:
            self.message = "Type the password first."
            return
        self._connect(self._network, password)

    def _connect(self, network, password):
        """Connect on the background worker (nmcli can take up to a minute)."""

        def work():
            try:
                self.wifi.connect(network.ssid, password)
            except ActionError as error:
                return str(error)
            return None

        self.message = f"Connecting to {network.ssid}..."
        self.background.start(work, lambda failure: self._connected(network, failure))

    def _connected(self, network, failure):
        if failure:
            self.message = failure
            return
        if self.typing:
            self._back()
        self.selected = 0
        self._load_wifi()  # read the networks again: it shows what the system really has
        self._render_wifi()
        self.message = f"Connected to {network.ssid}."

    # -- the Power page -----------------------------------------------------------

    def _render_power(self):
        reboot = partial(self._confirm, "Reboot", self.power.reboot, "Rebooting now.")
        poweroff = partial(self._confirm, "Power off", self.power.poweroff, "Powering off now.")
        rows = [
            Row("Reboot", action=reboot),
            Row("Power off", action=poweroff),
            Row("Back", action=self._back),
        ]
        self._show("Power", POWER_HINT, rows)

    def _confirm(self, what, do, done):
        """The "Are you sure?" step; the highlight starts on "No", so a stray Enter is safe."""
        self._go(partial(self._render_confirm, what, do, done))

    def _render_confirm(self, what, do, done):
        rows = [
            Row("No, go back", action=self._back),
            Row(f"Yes, {what.lower()}", action=partial(self._do_power, do, done)),
        ]
        self._show("Are you sure?", CONFIRM_HINT, rows)

    def _do_power(self, do, done):
        try:
            do()
            message = done
        except ActionError as error:
            message = str(error)
        self._back()
        self.message = message

    # -- Update -------------------------------------------------------------------

    def _render_update_confirm(self):
        """The same "Are you sure?" step as Power: the highlight starts on "No"."""
        rows = [
            Row("No, go back", action=self._back),
            Row("Yes, update", action=self._start_update),
        ]
        self._show("Are you sure?", UPDATE_HINT, rows)

    def _start_update(self):
        """Update on the background worker (a download and an install take minutes).

        A successful install restarts the whole session, so this Launcher usually ends before the
        result below is ever shown; "up to date" and failures are shown on the menu.
        """

        def work():
            try:
                return self.update.run(), None
            except ActionError as error:
                return None, str(error)

        self._back()  # to the menu, where the message shows
        self.message = "Updating TV Nook... this takes a minute or two. Do not turn it off."
        self.background.start(work, self._updated)

    def _updated(self, result):
        outcome, failure = result
        if failure:
            self.message = failure
        elif outcome.updated:
            self.message = f"Updated to {outcome.version}."
        else:
            self.message = f"TV Nook is up to date ({outcome.version})."

    # -- Browser setup ------------------------------------------------------------

    def _open_browser_setup(self):
        """Open the browser's Widevine settings page as the App (see widevine.py)."""
        try:
            self.browser.launch_setup(WIDEVINE_SETTINGS_URL)
        except ActionError as error:
            self.message = str(error)
        else:
            self.message = "Opening the browser settings..."


def _describe(network):
    """The value text of a network row, e.g. "Connected, secured, 82%"."""
    parts = ["Connected"] if network.in_use else []
    parts.append("secured" if network.secured else "open")
    parts.append(f"{network.signal}%")
    text = ", ".join(parts)
    return text[0].upper() + text[1:]
