"""Tells whether TV Nook runs inside a container (a Proxmox LXC) or on a full machine.

Settings uses it to hide the Wi-Fi page in a container. The installer decides seatd or logind with
the same command (`systemd-detect-virt --container`).
"""

from tvnook import runner

DETECT = ["systemd-detect-virt", "--container"]
_BARE_METAL = 1  # the command prints "none" and exits with 1 outside a container


def in_container(run=runner.run):
    """True in a container, False on a full machine (a VM counts as one).

    Only a clean "none" means not a container; any other failure counts as a container, because
    hiding a page that might have worked beats showing one that cannot.
    """
    return run(DETECT, timeout=10).returncode != _BARE_METAL
