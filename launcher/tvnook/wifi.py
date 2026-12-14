"""Wifi: lists Wi-Fi networks and connects to one, through `nmcli` (NetworkManager).

Bare metal only: the Settings page is hidden in a container (see container.py), where
there is no Wi-Fi hardware to drive. Every command goes through the injected `run`
function (runner.run in production, a FakeRunner in tests), always as a list of
arguments, never through a shell, so a network name or password can never be read as a
command.

KNOWN LIMITATION (the password and `ps`)
----------------------------------------
`nmcli device wifi connect <ssid> password <password>` takes the password as a command
line argument, so for the second or two the command runs, any user on the machine can
read it with `ps`. `nmcli --ask` would read it from the terminal instead, but the
Launcher has no terminal. On a TV box where only the `tv` user and the owner log in this
is accepted; NetworkManager then stores the password itself, in a root-only file, and
TV Nook never writes it anywhere or shows it again. Do not use a Wi-Fi password that you
reuse for anything important on a shared machine.
"""

from typing import NamedTuple

from tvnook import runner

FIELDS = "IN-USE,SSID,SECURITY,SIGNAL"
LIST = ["nmcli", "--terse", "--fields", FIELDS, "device", "wifi", "list"]
RESCAN = ["nmcli", "device", "wifi", "rescan"]
# How long nmcli itself waits for the connection, and how long we wait for nmcli.
CONNECT_WAIT_SECONDS = 45
CONNECT_TIMEOUT = CONNECT_WAIT_SECONDS + 15


class WifiError(RuntimeError):
    """Wi-Fi could not be read or changed. The message is for the viewer."""


class Network(NamedTuple):
    ssid: str  # the network name the viewer sees
    signal: int  # 0 to 100
    secured: bool  # False for an open network, which needs no password
    in_use: bool  # the network the machine is connected to right now


class Wifi:
    def __init__(self, *, run=runner.run):
        self._run = run

    def networks(self, *, rescan=False):
        """The visible networks: the connected one first, then the strongest first.

        One entry per network name (the strongest access point wins); hidden networks
        (no name) are left out. With `rescan=True` a new scan is requested first; that
        can be refused by NetworkManager ("too soon after the last scan"), which is
        ignored: the list of the last scan is still shown.
        Raises WifiError if `nmcli` cannot be run or fails.
        """
        if rescan:
            self._run(RESCAN, timeout=15)
        result = self._run(LIST, timeout=15)
        if result.returncode != 0:
            raise WifiError(_problem("Cannot list the Wi-Fi networks", result))
        best = {}
        for line in result.stdout.splitlines():
            network = _parse_line(line)
            if network is None:
                continue
            known = best.get(network.ssid)
            best[network.ssid] = network if known is None else _merge(known, network)
        return sorted(best.values(), key=lambda n: (not n.in_use, -n.signal, n.ssid))

    def connect(self, ssid, password=None):
        """Connect to the network `ssid`, with `password` unless it is an open network.

        Raises WifiError if it fails; the message never contains the password.
        """
        if not ssid.strip():
            raise WifiError("There is no network name to connect to")
        command = ["nmcli", "--wait", str(CONNECT_WAIT_SECONDS), "device", "wifi", "connect", ssid]
        if password:
            command += ["password", password]
        result = self._run(command, timeout=CONNECT_TIMEOUT)
        if result.returncode != 0:
            message = _problem("Cannot connect", result)
            raise WifiError(message.replace(password, "***") if password else message)


def _problem(what, result):
    detail = (result.stderr or "").strip().splitlines()
    return f"{what}: {detail[0]}" if detail else what


def _split_terse(line):
    """Split one `nmcli --terse` line on its unescaped colons and undo the escaping."""
    fields, current, chars = [], [], iter(line)
    for char in chars:
        if char == "\\":
            current.append(next(chars, ""))
        elif char == ":":
            fields.append("".join(current))
            current = []
        else:
            current.append(char)
    fields.append("".join(current))
    return fields


def _parse_line(line):
    """One Network from one terse line (IN-USE, SSID, SECURITY, SIGNAL), or None."""
    fields = _split_terse(line)
    if len(fields) != 4 or not fields[1]:
        return None
    in_use, ssid, security, signal = fields
    return Network(
        ssid=ssid,
        signal=int(signal) if signal.isdigit() else 0,
        secured=security.strip() not in ("", "--"),
        in_use=in_use.strip() == "*",
    )


def _merge(first, second):
    """Two access points of one network: the stronger signal, in use if either is."""
    strongest = first if first.signal >= second.signal else second
    return strongest._replace(in_use=first.in_use or second.in_use)
