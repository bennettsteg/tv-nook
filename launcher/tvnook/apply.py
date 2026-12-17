"""Lets the Launcher (running as `tv`) ask for the browser Policy to be rebuilt.

`sudo_policy_step(run)` returns the step a TilesStore calls after saving: it runs exactly
`sudo -n /usr/lib/tv-nook/tv-nook-policy-helper`, one of the two commands the sudoers rule
allows. `run` is passed in, not imported, so tests can hand in a stand-in.
"""

from tvnook.helper import PolicyError
from tvnook.paths import HELPER_FILE


def sudo_policy_step(run, helper_file=HELPER_FILE):
    """Return a function that runs the Policy helper and raises PolicyError if it fails."""

    def step():
        # -n: never ask for a password (there is nobody to type one); fail instead.
        result = run(["sudo", "-n", helper_file])
        if result.returncode != 0:
            # Show the helper's own message, or its exit code if it said nothing.
            detail = (result.stderr or "").strip() or f"exit code {result.returncode}"
            raise PolicyError(detail)

    return step
