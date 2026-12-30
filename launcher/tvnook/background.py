import threading
import traceback


class Background:
    def __init__(self, deliver=None):
        self._deliver = deliver
        self.busy = False
        self.on_idle = None

    def start(self, work, done):
        if self.busy:
            return False
        if self._deliver is None:
            done(work())
            return True
        self.busy = True
        threading.Thread(target=self._run, args=(work, done), daemon=True).start()
        return True

    def _run(self, work, done):
        try:
            result = work()
        except Exception:
            traceback.print_exc()
            self._deliver(self._finish)
        else:
            self._deliver(lambda: self._finish(done, result))

    def _finish(self, done=None, result=None):
        self.busy = False
        if done is not None:
            done(result)
        if self.on_idle is not None:
            self.on_idle()
