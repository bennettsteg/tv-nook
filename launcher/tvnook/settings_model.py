"""The Settings pages' logic, with no GTK in it: what shows and what each key does.

Settings is a small menu of pages: Sound, Wi-Fi, Power and a Browser setup button.
The GTK view (settings_view.py) draws `title`, `rows`, `selected` and `message` and
forwards key presses, clicks and hovers here. Everything worth testing lives in this
file, so it runs on plain Windows.

Wi-Fi, Power and Browser setup are only in the menu when the thing that does the work
is given (`wifi`, `power`, `browser`). `make_settings()` does not give Wi-Fi in a
container, which is how that page is hidden there.

Escape or BackSpace goes back one level: from a page to the menu, from the menu to
the Launcher. Every page also ends with a Back row, for the touchpad.

The one place that needs real typing is the Wi-Fi password: while `typing` is true the
view shows a password field, lets it have every key except Escape, and hands the text to
`submit_password()` on Enter. The model never keeps the password.
"""

from typing import NamedTuple

from tvnook import runner
from tvnook.background import Background
from tvnook.browser import BrowserError
from tvnook.container import in_container
from tvnook.power import Power, PowerError
from tvnook.sound import Sound, SoundError
from tvnook.widevine import WIDEVINE_SETTINGS_URL
from tvnook.wifi import Wifi, WifiError

MENU_HINT = "Arrow keys: move     Enter: open     Escape: back"
SOUND_HINT = "Up/Down: move     Left/Right: volume     Enter: choose     Escape: back"
WIFI_HINT = "Up/Down: move     Enter: connect     Escape: back"
PASSWORD_HINT = "Type the password     Enter: connect     Escape: cancel"
POWER_HINT = "Up/Down: move     Enter: choose     Escape: back"
CONFIRM_HINT = "Enter on Yes does it now     Escape: go back"

BACK_KEYS = ("Escape", "BackSpace")
ENTER_KEYS = ("Return", "KP_Enter")


class Row(NamedTuple):
    label: str
    value: str = ""


def make_settings(browser, *, run=runner.run, background=None):
    """The SettingsModel for this machine: Wi-Fi only on bare metal, the rest everywhere."""
    wifi = None if in_container(run) else Wifi(run=run)
    return SettingsModel(
        Sound(run=run), wifi=wifi, power=Power(run=run), browser=browser, background=background
    )


class SettingsModel:
    def __init__(self, sound=None, *, wifi=None, power=None, browser=None, background=None):
        # The Wi-Fi connect (up to a minute) runs here; the default runs it at once.
        self.background = background or Background()
        self.sound = sound or Sound()
        self.wifi = wifi
        self.power = power
        self.browser = browser
        self.is_open = False
        self.title = "Settings"
        self.hint = MENU_HINT
        self.rows = []
        self.selected = 0
        self.message = ""
        self._page = "menu"
        self._actions = []  # one per row: what Enter does on it
        self._on_back = self._close  # what Escape and the Back row do on this page
        self._menu_labels = []
        self._volume = None
        self._outputs = []
        self._networks = []
        self._network = None  # the network whose password is being asked for
        self._wifi_selected = 0
        self._power_selected = 0

    def open(self):
        """Show Settings, on its menu."""
        self.is_open = True
        self.message = ""
        self._show_menu()

    @property
    def busy(self):
        """True while a Wi-Fi connect runs in the background: input is ignored until it ends."""
        return self.background.busy

    @property
    def typing(self):
        """True while a password is being asked for: the view's field gets the keys."""
        return self._page == "password"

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
        elif key in ("Left", "Right") and self._page == "sound" and self.selected == 0:
            self._change(self.sound.change_volume, +1 if key == "Right" else -1)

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
        if self._valid(index) and self._actions[index] is not None:
            self._actions[index]()

    def _back(self):
        self._on_back()

    def _close(self):
        self.is_open = False

    def _begin(self, page, title, hint, back):
        """Start showing a page. `back` is what Escape and the Back row do on it."""
        self._page = page
        self.title = title
        self.hint = hint
        self._on_back = back

    def _back_to_menu(self, label):
        """What Back does on a page: return to the menu with that page's row highlighted."""
        return lambda: self._show_menu(self._menu_labels.index(label))

    # -- the menu ---------------------------------------------------------------

    def _show_menu(self, selected=0):
        self._begin("menu", "Settings", MENU_HINT, self._close)
        entries = [("Sound", self._open_sound)]
        if self.wifi is not None:
            entries.append(("Wi-Fi", self._open_wifi))
        if self.power is not None:
            entries.append(("Power", self._open_power))
        if self.browser is not None:
            entries.append(("Browser setup", self._open_browser_setup))
        entries.append(("Back", self._back))
        self._menu_labels = [label for label, _ in entries]
        self.rows = [Row(label) for label, _ in entries]
        self._actions = [action for _, action in entries]
        self.selected = selected

    # -- the Sound page -----------------------------------------------------------

    def _open_sound(self):
        self.selected = 0
        self._show_sound()

    def _show_sound(self):
        self._begin("sound", "Sound", SOUND_HINT, self._back_to_menu("Sound"))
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

    # -- the Wi-Fi page -----------------------------------------------------------

    def _open_wifi(self):
        self.selected = 0
        self._show_wifi()

    def _show_wifi(self, *, rescan=False):
        """List the networks (again, if `rescan`) and show them."""
        self._begin("wifi", "Wi-Fi", WIFI_HINT, self._back_to_menu("Wi-Fi"))
        self._networks = []
        try:
            self._networks = self.wifi.networks(rescan=rescan)
        except WifiError as error:
            self.message = str(error)
        else:
            if not self._networks:
                self.message = "No Wi-Fi networks found."
        self._build_wifi_rows()

    def _build_wifi_rows(self):
        self.rows = [Row(network.ssid, _describe(network)) for network in self._networks]
        self._actions = [lambda network=network: self._pick(network) for network in self._networks]
        self.rows += [Row("Refresh"), Row("Back")]
        self._actions += [lambda: self._show_wifi(rescan=True), self._back]
        self.selected = min(self.selected, len(self.rows) - 1)

    def _pick(self, network):
        """Enter on a network: ask for a password, or connect at once if it is open."""
        if network.in_use:
            return
        if network.secured:
            self._ask_password(network)
        else:
            self._connect(network, None)

    def _ask_password(self, network):
        self._wifi_selected = self.selected
        self._network = network
        self._begin("password", f"Connect to {network.ssid}", PASSWORD_HINT, self._cancel_password)
        self.rows = [Row("Cancel")]
        self._actions = [self._back]
        self.selected = 0

    def _cancel_password(self):
        self._network = None
        self._begin("wifi", "Wi-Fi", WIFI_HINT, self._back_to_menu("Wi-Fi"))
        self.selected = self._wifi_selected
        self._build_wifi_rows()

    def submit_password(self, password):
        """The viewer pressed Enter in the password field. Connects to the asked-for network.

        The password goes straight to `nmcli` and is not kept. On a failure the prompt stays
        open so it can be tried again. Does nothing unless a password is being asked for.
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
            except WifiError as error:
                return str(error)
            return None

        self.message = f"Connecting to {network.ssid}..."
        self.background.start(work, lambda failure: self._connected(network, failure))

    def _connected(self, network, failure):
        if failure:
            self.message = failure
            return
        self.selected = 0
        self._network = None
        self._show_wifi()  # read the networks again: it shows what the system really has
        self.message = f"Connected to {network.ssid}."

    # -- the Power page -----------------------------------------------------------

    def _open_power(self):
        self.selected = 0
        self._show_power()

    def _show_power(self):
        self._begin("power", "Power", POWER_HINT, self._back_to_menu("Power"))
        self.rows = [Row("Reboot"), Row("Power off"), Row("Back")]
        self._actions = [
            lambda: self._confirm("Reboot", self.power.reboot, "Rebooting now."),
            lambda: self._confirm("Power off", self.power.poweroff, "Powering off now."),
            self._back,
        ]
        self.selected = min(self.selected, len(self.rows) - 1)

    def _confirm(self, what, do, done):
        """The "Are you sure?" step. The highlight starts on "No", so a stray Enter is safe."""
        self._power_selected = self.selected
        self._begin("confirm", "Are you sure?", CONFIRM_HINT, self._leave_confirm)
        self.rows = [Row("No, go back"), Row(f"Yes, {what.lower()}")]
        self._actions = [self._back, lambda: self._do_power(do, done)]
        self.selected = 0

    def _leave_confirm(self):
        self.selected = self._power_selected
        self._show_power()

    def _do_power(self, do, done):
        try:
            do()
        except PowerError as error:
            failure = str(error)
            self._leave_confirm()
            self.message = failure
            return
        self._leave_confirm()
        self.message = done

    # -- Browser setup ------------------------------------------------------------

    def _open_browser_setup(self):
        """Open the browser's Widevine settings page as the App (see widevine.py)."""
        try:
            self.browser.launch_setup(WIDEVINE_SETTINGS_URL)
        except BrowserError as error:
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
