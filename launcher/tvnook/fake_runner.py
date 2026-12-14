"""A stand-in for runner.run() so tests never start a real program.

    fake = FakeRunner()
    fake.answer(["ps", "-eo", "pid=,args="], stdout="123 brave --user-data-dir=/x\\n")
    Browser(fake.run, ...)

It records every argument list it is given in `calls` (tests assert on those)
and replies with canned output. Commands nobody prepared an answer for succeed
with empty output.
"""

from tvnook.runner import Result, check_args


class FakeRunner:
    def __init__(self):
        self.calls = []
        self._answers = {}

    def answer(self, args, stdout="", stderr="", returncode=0):
        """Prepare a reply for `args`. Several answers for the same command are
        played in the order given; the last one then repeats."""
        self._answers.setdefault(tuple(args), []).append(Result(returncode, stdout, stderr))

    def run(self, args, *, timeout=None, background=False):
        check_args(args)  # same refusal of shell strings as the real function
        self.calls.append(list(args))
        queue = self._answers.get(tuple(args))
        if not queue:
            return Result(0)
        return queue.pop(0) if len(queue) > 1 else queue[0]
