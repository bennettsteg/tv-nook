"""The subprocess boundary: the one function that runs an external command.

All Sway, Browser and Settings code runs commands through `run()` and nothing
else. It takes a list of arguments, never a shell string, so no text can ever be
read as a command (there is no shell to read it).
"""

import subprocess
from dataclasses import dataclass

# The exit code shells use for "command not found". We reuse it so callers can
# treat a missing program like any other failed command.
NOT_FOUND = 127
# The exit code `timeout(1)` uses; run() reports a command that ran out of time with it.
TIMED_OUT = 124


@dataclass(frozen=True)
class Result:
    returncode: int
    stdout: str = ""
    stderr: str = ""


def describe_failure(what, result):
    """A message for a command that failed: `what` plus the first line of its stderr, if any."""
    detail = (result.stderr or "").strip().splitlines()
    return f"{what}: {detail[0]}" if detail else what


def check_args(args):
    """Refuse anything that is not a non-empty list of strings."""
    if isinstance(args, (str, bytes)) or not isinstance(args, (list, tuple)):
        raise TypeError("run() takes a list of arguments, not a shell string")
    if not args:
        raise ValueError("run() needs at least the program name")
    if not all(isinstance(arg, str) for arg in args):
        raise TypeError("every argument must be a string")


def run(args, *, timeout=None, background=False):
    """Run `args` (a list) and return a Result.

    Waits for the command and captures its output, unless `background=True`: then
    the command is started on its own and run() returns at once with returncode 0
    (that is how an App is launched; it keeps running until it is closed).
    """
    check_args(args)
    try:
        if background:
            subprocess.Popen(  # noqa: S603 - argument list, no shell
                list(args),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return Result(0)
        done = subprocess.run(
            list(args), capture_output=True, text=True, timeout=timeout, check=False
        )
    except FileNotFoundError:
        return Result(NOT_FOUND, "", f"{args[0]}: command not found")
    except subprocess.TimeoutExpired:
        return Result(TIMED_OUT, "", f"{args[0]}: timed out")
    return Result(done.returncode, done.stdout, done.stderr)
