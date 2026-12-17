"""A stand-in for runner.run() so tests never start a real program.

It records every argument list in `calls` and replies with canned output from `answer()`.
Commands nobody prepared an answer for succeed with empty output.
"""

from tvnook.runner import Result, check_args


class FakeRunner:
    def __init__(self):
        self.calls = []
        self.envs = []  # the env each call got (None: inherited), same order as `calls`
        self._answers = {}

    def answer(self, args, stdout="", stderr="", returncode=0):
        """Prepare a reply for `args`; several are played in order, then the last repeats."""
        self._answers.setdefault(tuple(args), []).append(Result(returncode, stdout, stderr))

    def run(self, args, *, timeout=None, background=False, env=None):
        check_args(args)  # same refusal of shell strings as the real function
        self.calls.append(list(args))
        self.envs.append(env)
        queue = self._answers.get(tuple(args))
        if not queue:
            return Result(0)
        return queue.pop(0) if len(queue) > 1 else queue[0]
