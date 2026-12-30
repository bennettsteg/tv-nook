from tvnook import runner

DETECT = ["systemd-detect-virt", "--container"]
_BARE_METAL = 1  # the command prints "none" and exits with 1 outside a container


def in_container(run=runner.run):
    return run(DETECT, timeout=10).returncode != _BARE_METAL
