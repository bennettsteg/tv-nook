"""Background: run one slow job away from the GTK thread, with no GTK in it.

Saving a Tile can wait up to ten seconds for its website's icon, and connecting to Wi-Fi
up to a minute. Done on the GTK thread the window would freeze meanwhile. A Background
runs such a job on a worker thread and hands the result back through `deliver`, which in
the window is `GLib.idle_add` (so the result is handled on the GTK main loop). While a job
runs `busy` is true and the models ignore input.

Without `deliver` (the default, and what the tests use) the job runs at once and its result
is handled before `start()` returns, so the models behave exactly as if nothing were slow.
"""

import threading
import traceback


class Background:
    def __init__(self, deliver=None):
        self._deliver = deliver  # deliver(callable): run it on the GTK main loop; None: inline
        self.busy = False
        self.on_idle = None  # called on the main loop after every job, so the view can redraw

    def start(self, work, done):
        """Run `work()` and then `done(its result)`. False if another job is still running.

        Only `work` runs on the worker thread: it must not touch the window or the models'
        state beyond what it is given. `done` always runs where `deliver` puts it.
        """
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
            traceback.print_exc()  # a bug, not an expected failure: log it, free the window
            self._deliver(self._finish)
        else:
            self._deliver(lambda: self._finish(done, result))

    def _finish(self, done=None, result=None):
        self.busy = False
        if done is not None:
            done(result)
        if self.on_idle is not None:
            self.on_idle()
