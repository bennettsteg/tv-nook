"""Lists Wi-Fi networks and connects to one through `nmcli` (NetworkManager).

Not used in a container, where the Settings page is hidden (see container.py). Known limitation:
`nmcli ... password <password>` takes the password as an argument, so any user on the machine can
read it with `ps` for the second or two the command runs (the Launcher has no terminal for
`--ask`). NetworkManager then stores it itself; TV Nook never saves or shows it again.
"""

from typing import NamedTuple

from tvnook import runner
from tvnook.runner import ActionError, describe_failure, run_checked

FIELDS = "IN-USE,SSID,SECURITY,SIGNAL"  # the columns of nmcli's terse output
LIST = ["nmcli", "--terse", "--fields", FIELDS, "device", "wifi", "list"]
RESCAN = ["nmcli", "device", "wifi", "rescan"]
CONNECT_WAIT_SECONDS = 45  # how long nmcli itself waits for the connection
CONNECT_TIMEOUT = CONNECT_WAIT_SECONDS + 15  # how long we wait for nmcli


class WifiError(ActionError):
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

        One entry per name (the strongest access point wins); hidden networks are left out.
        Raises WifiError if `nmcli` fails.
        """
        if rescan:
            self._run(RESCAN, timeout=15)  # may be refused as "too soon"; the old list still shows
        result = run_checked(
            self._run, LIST, WifiError, "Cannot list the Wi-Fi networks", timeout=15
        )
        best = {}
        for line in result.stdout.splitlines():
            network = _parse_line(line)
            if network is None:
                continue
            known = best.get(network.ssid)  # several access points can share one name
            best[network.ssid] = network if known is None else _merge(known, network)
        # Connected first, then strongest signal, then by name.
        return sorted(best.values(), key=lambda n: (not n.in_use, -n.signal, n.ssid))

    def connect(self, ssid, password=None):
        """Connect to `ssid`, with `password` unless open. Errors never contain the password."""
        if not ssid.strip():
            raise WifiError("There is no network name to connect to")
        command = ["nmcli", "--wait", str(CONNECT_WAIT_SECONDS), "device", "wifi", "connect", ssid]
        if password:  # see the limitation in the module summary
            command += ["password", password]
        result = self._run(command, timeout=CONNECT_TIMEOUT)
        if result.returncode != 0:
            message = describe_failure("Cannot connect", result)
            raise WifiError(message.replace(password, "***") if password else message)  # hide it


def _split_terse(line):
    """Split one `nmcli --terse` line on its unescaped colons and undo the escaping."""
    fields, current, chars = [], [], iter(line)
    for char in chars:
        if char == "\\":  # a backslash escapes the next character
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
    if len(fields) != 4 or not fields[1]:  # malformed, or a hidden network with no name
        return None
    in_use, ssid, security, signal = fields
    return Network(
        ssid=ssid,
        signal=int(signal) if signal.isdigit() else 0,
        secured=security.strip() not in ("", "--"),  # "--" or empty means an open network
        in_use=in_use.strip() == "*",  # "*" marks the connected network
    )


def _merge(first, second):
    """Two access points of one network: the stronger signal, in use if either is."""
    strongest = first if first.signal >= second.signal else second
    return strongest._replace(in_use=first.in_use or second.in_use)
