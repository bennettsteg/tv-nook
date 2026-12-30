import json
import sys

from tvnook import runner
from tvnook.config import DEFAULT_PATH, ConfigError, load_config
from tvnook.runner import describe_failure

GET_INPUTS = ["swaymsg", "-t", "get_inputs", "-r"]


class RemoteError(RuntimeError):
    pass


def remote_prefix(config):
    if not config.remote_vendor_id or not config.remote_product_id:
        return None
    return f"{int(config.remote_vendor_id, 16)}:{int(config.remote_product_id, 16)}:"


def apply_remote(config, run=runner.run):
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
