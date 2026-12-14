"""The remote setup: find the remote among Sway's inputs by the ids in the config file.

The Sway config runs this at start and on reload:  exec_always python3 -m tvnook.remote

Sway's own config cannot read `/etc/tv-nook/tv-nook.conf`, and it names a device
`<vendor>:<product>:<name>` with the ids in DECIMAL, while the config file (and `lsusb`)
write them in hex. So this small program does the lookup: it reads the ids, asks Sway for
its inputs and makes sure every input of the remote is enabled. Nothing else needs the
remote's ids in the session; if a later setting is per-device, it goes in `apply_remote()`.
"""

import json
import sys

from tvnook import runner
from tvnook.config import DEFAULT_PATH, ConfigError, load_config
from tvnook.runner import describe_failure

GET_INPUTS = ["swaymsg", "-t", "get_inputs", "-r"]


class RemoteError(RuntimeError):
    """Sway did not answer as expected. The message is for the owner."""


def remote_prefix(config):
    """The start of Sway's identifier for the remote, or None if no ids are configured."""
    if not config.remote_vendor_id or not config.remote_product_id:
        return None
    return f"{int(config.remote_vendor_id, 16)}:{int(config.remote_product_id, 16)}:"


def apply_remote(config, run=runner.run):
    """Enable every Sway input that belongs to the remote. Returns their identifiers."""
    prefix = remote_prefix(config)
    if prefix is None:
        return []
    result = run(GET_INPUTS, timeout=10)
    if result.returncode != 0:
        raise RemoteError(describe_failure("Could not ask Sway for its inputs", result))
    try:
        found = [item["identifier"] for item in json.loads(result.stdout)]
    except (ValueError, TypeError, KeyError):
        raise RemoteError("Sway's input list could not be read.") from None
    mine = [identifier for identifier in found if identifier.startswith(prefix)]
    for identifier in mine:
        result = run(["swaymsg", "input", identifier, "events", "enabled"], timeout=10)
        if result.returncode != 0:
            raise RemoteError(describe_failure(f"Could not enable input {identifier}", result))
    return mine


def main(argv=None, *, run=runner.run, config_path=DEFAULT_PATH):
    """Entry point. Returns 0 (also when the remote is not plugged in) or 1 with a message."""
    try:
        config = load_config(config_path)
        mine = apply_remote(config, run)
    except (ConfigError, RemoteError) as error:
        print(f"tv-nook remote: {error}", file=sys.stderr)
        return 1
    if remote_prefix(config) and not mine:
        print("tv-nook remote: the remote was not found among Sway's inputs", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
