from tvnook.helper import PolicyError
from tvnook.paths import HELPER_FILE


def sudo_policy_step(run, helper_file=HELPER_FILE):

    def step():
        result = run(["sudo", "-n", helper_file])
        if result.returncode != 0:
            detail = (result.stderr or "").strip() or f"exit code {result.returncode}"
            raise PolicyError(detail)

    return step
