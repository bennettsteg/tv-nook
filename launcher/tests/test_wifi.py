"""Tests for Wifi: the `nmcli` calls behind the Settings Wi-Fi page.

Seam: the Wifi class's public interface. A FakeRunner stands in for the subprocess
boundary: canned `nmcli --terse` output goes in; what comes out is the list of networks
and the exact argument lists issued to the runner (always a list, so no shell is used).
No NetworkManager is involved.
"""

import pytest

from tvnook.fake_runner import FakeRunner
from tvnook.wifi import Wifi, WifiError

LIST = ["nmcli", "--terse", "--fields", "IN-USE,SSID,SECURITY,SIGNAL", "device", "wifi", "list"]
RESCAN = ["nmcli", "device", "wifi", "rescan"]

# What `nmcli -t` prints: fields split by ":" and a literal ":" or "\" inside a value escaped.
CANNED = (
    " :Cafe\\: Free:--:40\n"
    "*:HomeNet:WPA2:82\n"
    " :Neighbour:WPA1 WPA2:55\n"
    " :HomeNet:WPA2:60\n"  # a second access point of the same network
    " ::WPA2:70\n"  # a hidden network: no name to show
)


def make(text=CANNED, *, returncode=0, stderr=""):
    fake = FakeRunner()
    fake.answer(LIST, stdout=text, stderr=stderr, returncode=returncode)
    return Wifi(run=fake.run), fake


def test_networks_are_listed_with_signal_security_and_the_connected_one_first():
    wifi, fake = make()

    networks = wifi.networks()

    assert [(n.ssid, n.signal, n.secured, n.in_use) for n in networks] == [
        ("HomeNet", 82, True, True),
        ("Neighbour", 55, True, False),
        ("Cafe: Free", 40, False, False),
    ]
    assert fake.calls == [LIST]


def test_a_failing_nmcli_is_a_wifi_error_with_its_first_line():
    wifi, _ = make("", returncode=8, stderr="Error: NetworkManager is not running.\nmore\n")

    with pytest.raises(WifiError, match="NetworkManager is not running"):
        wifi.networks()


def test_a_missing_nmcli_is_a_wifi_error():
    wifi, _ = make("", returncode=127, stderr="nmcli: command not found")

    with pytest.raises(WifiError, match="command not found"):
        wifi.networks()


def test_odd_lines_are_skipped_not_raised():
    wifi, _ = make("garbage\n*:Ok:WPA2:x\n\n :Fine:--:30\n")

    networks = wifi.networks()

    assert [(n.ssid, n.signal) for n in networks] == [("Ok", 0), ("Fine", 30)]


def test_a_rescan_asks_for_one_before_listing_and_survives_it_failing():
    wifi, fake = make()
    fake.answer(RESCAN, stderr="Error: Scanning not allowed right now.", returncode=1)

    networks = wifi.networks(rescan=True)

    assert fake.calls == [RESCAN, LIST]
    assert networks  # the list still came back


def connect_call(ssid, *password):
    tail = ["password", *password] if password else []
    return ["nmcli", "--wait", "45", "device", "wifi", "connect", ssid, *tail]


def test_connect_with_a_password_issues_one_exact_argument_list():
    wifi, fake = make()

    wifi.connect("HomeNet", "s3cret pass")

    assert fake.calls == [connect_call("HomeNet", "s3cret pass")]


def test_connect_to_an_open_network_sends_no_password():
    wifi, fake = make()

    wifi.connect("Cafe: Free")

    assert fake.calls == [connect_call("Cafe: Free")]


def test_shell_characters_in_a_name_or_password_stay_plain_arguments():
    wifi, fake = make()

    wifi.connect("a; reboot $(id) `x`", "p'w\" && poweroff")

    assert fake.calls == [connect_call("a; reboot $(id) `x`", "p'w\" && poweroff")]


def test_a_failed_connect_is_a_wifi_error_that_never_repeats_the_password():
    fake = FakeRunner()
    fake.answer(
        connect_call("HomeNet", "hunter2"),
        stderr="Error: Connection activation failed: bad key hunter2.\n",
        returncode=4,
    )

    with pytest.raises(WifiError) as error:
        Wifi(run=fake.run).connect("HomeNet", "hunter2")

    assert "Connection activation failed" in str(error.value)
    assert "hunter2" not in str(error.value)


@pytest.mark.parametrize("ssid", ["", "   "])
def test_connect_refuses_an_empty_network_name_without_running_anything(ssid):
    wifi, fake = make()

    with pytest.raises(WifiError):
        wifi.connect(ssid, "x")

    assert fake.calls == []
