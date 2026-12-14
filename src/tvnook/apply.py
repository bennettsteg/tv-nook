"""How the Launcher (running as the `tv` user) asks for the Policy to be rebuilt.

`sudo_policy_step(run)` returns the "Policy step" a TilesStore calls after saving
its Tiles file. The step runs the one root helper through sudo. The sudoers rule
(share/sudoers/tv-nook) allows exactly that command and nothing else.

`run` is the project's one subprocess function: it takes a list of arguments (never
a shell string) and returns something with `.returncode` and `.stderr`, like
subprocess.CompletedProcess. It is passed in, not imported, so the subprocess
boundary stays in one place and tests can hand in a stand-in.
"""

from tvnook.helper import PolicyError
from tvnook.paths import HELPER_FILE


def sudo_policy_step(run, helper_file=HELPER_FILE):
    """Return a function that runs the Policy helper and raises PolicyError if it fails."""

    def step():
        # -n: never ask for a password (there is nobody to type one); fail instead.
        result = run(["sudo", "-n", helper_file])
        if result.returncode != 0:
            detail = (result.stderr or "").strip() or f"exit code {result.returncode}"
            raise PolicyError(detail)

    return step
