"""What the page shows about updates. The work itself is in mosaic/update.py."""
from __future__ import annotations

import threading

from .. import native, update
from . import schemas as m


class Updates:
    def __init__(self, jobs, publish):
        self.jobs, self._publish = jobs, publish
        self._found: dict | None = None
        self._checked, self._error = False, None
        self._job: str | None = None
        self._lock = threading.Lock()

    def view(self) -> m.UpdateView:
        found = self._found and m.NewVersion(version=self._found["version"], size=self._found["size"],
                                             notes=self._found["notes"])
        return m.UpdateView(can_install=update.can_install(), how=update.how_to_update(), checked=self._checked,
                            error=self._error, available=found or None, ready=update.ready(),
                            failed=update.last_failed(), job=self._job,
                            can_restart=native.in_window())

    def changed(self) -> None:
        self._publish("update", self.view().model_dump())

    def check(self, asked: bool = True) -> None:
        """asked: the user pressed the button, so they also hear why it didn't work."""
        with self._lock:
            try:
                self._found, self._error, self._checked = update.look(), None, True
                if not self.jobs.running("update"):
                    self._job = None
            except update.UpdateError as e:
                self._error = str(e) if asked else None
        self.changed()

    def check_at_launch(self) -> None:
        if update.can_install():
            threading.Thread(target=self.check, args=(False,), name="mosaic-update-check", daemon=True).start()

    def install(self):
        found = self._found

        def run(job):
            self._job = job.id
            self.changed()

            def step(text, done=0, total=0):
                if (text, done, total) != (job.message, job.done, job.total):
                    job.update(message=text, done=done, total=total)
            update.prepare(found, step, job.check)
        return self.jobs.start("update", run, alone=True, then=self.changed)
