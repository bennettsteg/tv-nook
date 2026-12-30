import subprocess
from dataclasses import dataclass

NOT_FOUND = 127
TIMED_OUT = 124


class ActionError(RuntimeError):
    pass


@dataclass(frozen=True)
class Result:
    returncode: int
    stdout: str = ""
    stderr: str = ""


def describe_failure(what, result):
    detail = (result.stderr or "").strip().splitlines()
    return f"{what}: {detail[0]}" if detail else what


def run_checked(run, args, error, what, *, timeout=None):
    result = run(args, timeout=timeout)
    if result.returncode != 0:
        raise error(describe_failure(what, result))
    return result


def check_args(args):
    if isinstance(args, (str, bytes)) or not isinstance(args, (list, tuple)):
        raise TypeError("run() takes a list of arguments, not a shell string")
    if not args:
        raise ValueError("run() needs at least the program name")
    if not all(isinstance(arg, str) for arg in args):
        raise TypeError("every argument must be a string")


def run(args, *, timeout=None, background=False, env=None):
    check_args(args)
    try:
        if background:
            subprocess.Popen(
                list(args),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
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
