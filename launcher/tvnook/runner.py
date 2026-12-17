"""The subprocess boundary: the one function that runs an external command.

`run(args, timeout=None, background=False)` takes a list of arguments, never a shell string, so no
text can be read as a command, and returns `Result(returncode, stdout, stderr)`. A missing program
is code 127 and a timeout is 124, so callers handle failures one way. `background=True` starts the
command and returns at once, which is how an App launches.
"""

import subprocess
from dataclasses import dataclass

NOT_FOUND = 127  # the shell's "command not found" code, so a missing program is just a failure
TIMED_OUT = 124  # what `timeout(1)` uses; run() reports a command that ran out of time with it


class ActionError(RuntimeError):
    """A viewer's request failed (sound, Wi-Fi, power, browser). The message is for them."""


@dataclass(frozen=True)
class Result:
    returncode: int
    stdout: str = ""
    stderr: str = ""


def describe_failure(what, result):
    """A message for a command that failed: `what` plus the first line of its stderr, if any."""
    detail = (result.stderr or "").strip().splitlines()
    return f"{what}: {detail[0]}" if detail else what


def run_checked(run, args, error, what, *, timeout=None):
    """Run `args` with `run`; raise `error(describe_failure(what, result))` if it fails."""
    result = run(args, timeout=timeout)
    if result.returncode != 0:
        raise error(describe_failure(what, result))
    return result


def check_args(args):
    """Refuse anything that is not a non-empty list of strings."""
    if isinstance(args, (str, bytes)) or not isinstance(args, (list, tuple)):
        raise TypeError("run() takes a list of arguments, not a shell string")
    if not args:
        raise ValueError("run() needs at least the program name")
    if not all(isinstance(arg, str) for arg in args):
        raise TypeError("every argument must be a string")


def run(args, *, timeout=None, background=False, env=None):
    """Run `args` (a list) and return a Result. `env` replaces the environment (default: inherit).

    Waits and captures output, unless `background=True`: then it starts the command on its own
    and returns at once (how an App is launched).
    """
    check_args(args)
    try:
        if background:
            subprocess.Popen(  # noqa: S603 - argument list, no shell
                list(args),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,  # not tied to the Launcher's process group
            )
            return Result(0)
        done = subprocess.run(
            list(args), capture_output=True, text=True, timeout=timeout, check=False, env=env
        )
    except FileNotFoundError:
        return Result(NOT_FOUND, "", f"{args[0]}: command not found")
    except subprocess.TimeoutExpired:
        return Result(TIMED_OUT, "", f"{args[0]}: timed out")
    return Result(done.returncode, done.stdout, done.stderr)
