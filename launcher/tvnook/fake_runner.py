from tvnook.runner import Result, check_args


class FakeRunner:
    def __init__(self):
        self.calls = []
        self.envs = []
        self._answers = {}

    def answer(self, args, stdout="", stderr="", returncode=0):
        self._answers.setdefault(tuple(args), []).append(Result(returncode, stdout, stderr))

    def run(self, args, *, timeout=None, background=False, env=None):
        check_args(args)
        self.calls.append(list(args))
        self.envs.append(env)
        queue = self._answers.get(tuple(args))
        if not queue:
            return Result(0)
        return queue.pop(0) if len(queue) > 1 else queue[0]
