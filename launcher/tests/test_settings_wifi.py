from tvnook.fake_runner import FakeRunner
from tvnook.settings_model import SettingsModel
from tvnook.wifi import Wifi

LIST = ["nmcli", "--terse", "--fields", "IN-USE,SSID,SECURITY,SIGNAL", "device", "wifi", "list"]
RESCAN = ["nmcli", "device", "wifi", "rescan"]
NETWORKS = "*:HomeNet:WPA2:82\n :Neighbour:WPA2:55\n :Cafe:--:40\n"


def connect(ssid, *password):
    tail = ["password", *password] if password else []
    return ["nmcli", "--wait", "45", "device", "wifi", "connect", ssid, *tail]


def make(networks=NETWORKS, *, listing_fails=False):
    fake = FakeRunner()
    if listing_fails:
        fake.answer(LIST, stderr="Error: NetworkManager is not running.\n", returncode=8)
    else:
        fake.answer(LIST, stdout=networks)
    model = SettingsModel(wifi=Wifi(run=fake.run))
    model.open()
    return model, fake


def labels(model):
    return [row.label for row in model.rows]


def values(model):
    return {row.label: row.value for row in model.rows}


def press(model, *keys):
    for key in keys:
        model.press(key)


def to_wifi(model):
    press(model, "Down", "Return")


def test_the_wifi_page_is_in_the_menu_only_when_there_is_wifi_to_drive():
    model, fake = make()
    assert labels(model) == ["Sound", "Wi-Fi", "Back"]
    assert fake.calls == []

    hidden = SettingsModel()
    hidden.open()
    assert "Wi-Fi" not in labels(hidden)


def test_the_page_lists_every_network_then_refresh_and_back():
    model, fake = make()

    to_wifi(model)

    assert model.title == "Wi-Fi"
    assert labels(model) == ["HomeNet", "Neighbour", "Cafe", "Refresh", "Back"]
    assert values(model) == {
        "HomeNet": "Connected, secured, 82%",
        "Neighbour": "Secured, 55%",
        "Cafe": "Open, 40%",
        "Refresh": "",
        "Back": "",
    }
    assert fake.calls == [LIST]


def test_enter_on_a_secured_network_asks_for_the_password_and_connects_nothing_yet():
    model, fake = make()
    to_wifi(model)
    press(model, "Down", "Return")

    assert model.title == "Connect to Neighbour"
    assert model.typing is True
    assert fake.calls == [LIST]


def test_submitting_the_password_connects_with_an_exact_argument_list_and_shows_the_result():
    model, fake = make()
    to_wifi(model)
    press(model, "Down", "Return")

    model.submit_password("my pass; word")

    assert fake.calls[1] == connect("Neighbour", "my pass; word")
    assert model.typing is False
    assert model.title == "Wi-Fi"
    assert model.message == "Connected to Neighbour."
    assert fake.calls[2:] == [LIST]


def test_a_wrong_password_shows_nmclis_reason_and_keeps_the_prompt_without_the_password():
    model, fake = make()
    fake.answer(
        connect("Neighbour", "hunter2"),
        stderr="Error: Connection activation failed: Secrets were required: hunter2\n",
        returncode=4,
    )
    to_wifi(model)
    press(model, "Down", "Return")

    model.submit_password("hunter2")

    assert "Connection activation failed" in model.message
    assert "hunter2" not in model.message
    assert model.typing is True
    assert model.title == "Connect to Neighbour"


def test_an_empty_password_is_not_sent():
    model, fake = make()
    to_wifi(model)
    press(model, "Down", "Return")

    model.submit_password("")

    assert model.message
    assert model.typing is True
    assert fake.calls == [LIST]


def test_escape_on_the_prompt_goes_back_to_the_list_without_connecting():
    model, fake = make()
    to_wifi(model)
    press(model, "Down", "Return")

    press(model, "Escape")

    assert model.typing is False
    assert model.title == "Wi-Fi"
    assert model.selected == 1
    assert [c for c in fake.calls if "connect" in c] == []


def test_the_cancel_row_does_the_same_as_escape():
    model, _ = make()
    to_wifi(model)
    press(model, "Down", "Return")
    assert labels(model) == ["Cancel"]

    press(model, "Return")

    assert model.title == "Wi-Fi"


def test_an_open_network_connects_at_once_without_a_password():
    model, fake = make()
    to_wifi(model)
    press(model, "Down", "Down", "Return")

    assert fake.calls[1] == connect("Cafe")
    assert model.typing is False
    assert model.message == "Connected to Cafe."


def test_enter_on_the_network_you_are_already_on_runs_nothing():
    model, fake = make()
    to_wifi(model)

    press(model, "Return")

    assert fake.calls == [LIST]
    assert model.typing is False


def test_a_failed_open_connection_shows_the_message():
    model, fake = make()
    fake.answer(connect("Cafe"), stderr="Error: Timeout expired.\n", returncode=3)
    to_wifi(model)

    press(model, "Down", "Down", "Return")

    assert "Timeout expired" in model.message


def test_refresh_asks_for_a_rescan_and_lists_again():
    model, fake = make()
    to_wifi(model)
    press(model, "Down", "Down", "Down", "Return")

    assert fake.calls == [LIST, RESCAN, LIST]
    assert model.selected == 3


def test_nmcli_failing_shows_a_message_and_there_is_still_a_way_out():
    model, _ = make(listing_fails=True)

    to_wifi(model)

    assert "NetworkManager is not running" in model.message
    assert labels(model) == ["Refresh", "Back"]


def test_no_networks_found_says_so():
    model, _ = make("")

    to_wifi(model)

    assert labels(model) == ["Refresh", "Back"]
    assert model.message == "No Wi-Fi networks found."


def test_escape_goes_back_to_the_menu_with_wifi_highlighted():
    model, _ = make()
    to_wifi(model)

    press(model, "Escape")

    assert model.title == "Settings"
    assert model.selected == 1
    assert model.is_open


def test_a_click_on_a_network_does_what_enter_does():
    model, fake = make()
    to_wifi(model)

    model.click(2)

    assert fake.calls[1] == connect("Cafe")


def test_a_password_submitted_when_no_prompt_is_open_is_ignored():
    model, fake = make()
    to_wifi(model)

    model.submit_password("x")

    assert fake.calls == [LIST]
    assert model.typing is False
