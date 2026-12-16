"""Runs one slow job (saving a Tile, a Wi-Fi connect) on a worker thread, with no GTK in it.

The result is handed back through `deliver` (`GLib.idle_add` in the window) so it is handled on the
GTK main loop, and `busy` is true meanwhile so the models ignore input. Without `deliver` (the
tests) the job runs at once.
"""

import threading
import traceback


class Background:
    def __init__(self, deliver=None):
        self._deliver = deliver  # deliver(callable): run it on the GTK main loop; None: inline
        self.busy = False
        self.on_idle = None  # called on the main loop after every job, so the view can redraw

    def start(self, work, done):
        """Run `work()` then `done(its result)`; False if a job is still running.

        Only `work` runs on the worker thread, so it must not touch the window or the models.
        """
        if self.busy:
            return False
        if self._deliver is None:
            done(work())
            return True
        self.busy = True
        threading.Thread(
            target=self._run, args=(work, done), daemon=True
        ).start()  # dies with the app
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
