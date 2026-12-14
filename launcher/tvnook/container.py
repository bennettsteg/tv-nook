"""Container detection: is TV Nook running inside a container (a Proxmox LXC) or on bare metal?

Settings uses it to hide the Wi-Fi page in a container, where the network belongs to the
host and there is no Wi-Fi hardware to drive. The packaging decides seatd or logind with
the same command at install time (`systemd-detect-virt --container`).
"""

from tvnook import runner

DETECT = ["systemd-detect-virt", "--container"]
_BARE_METAL = 1  # the command prints "none" and exits with 1 outside a container


def in_container(run=runner.run):
    """True in a container, False on bare metal.

    Only a clean "none" answer means bare metal. If the command is missing or fails
    in any other way the answer is unknown, and unknown counts as a container: it is
    better to hide a page that might have worked than to show one that cannot.
    """
    return run(DETECT, timeout=10).returncode != _BARE_METAL
