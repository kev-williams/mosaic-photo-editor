"""Running work without blocking the server: cache, the AI turnstile, events, jobs."""
from __future__ import annotations

import asyncio
import heapq
import itertools
import secrets
import threading
from collections import OrderedDict, deque
from concurrent.futures import Future
from contextlib import contextmanager

NOW, LATER = 0, 1                 # priorities: the photo being looked at goes before background work


class Cache:
    """Least-recently-used cache with an entry and a byte limit. When several threads ask for the same
    missing value, one makes it and the others wait."""

    def __init__(self, max_entries: int, max_bytes: int | None = None, size=lambda v: 0, keep=lambda v: True):
        self._max, self._max_bytes, self._size, self._keep = max_entries, max_bytes, size, keep
        self._data: OrderedDict = OrderedDict()
        self._making: dict = {}
        self._bytes = 0
        self._generation = 0
        self._lock = threading.Lock()

    def peek(self, key):
        """The value if it is there (never makes it), else None."""
        with self._lock:
            hit = self._data.get(key)
            if hit is None:
                return None
            self._data.move_to_end(key)
            return hit[0]

    def get(self, key, make):
        with self._lock:
            hit = self._data.get(key)
            if hit is not None:
                self._data.move_to_end(key)
                return hit[0]
            fut = self._making.get(key)
            mine = fut is None
            if mine:
                fut = self._making[key] = Future()
            generation = self._generation
        if not mine:
            return fut.result()
        try:
            value = make()
        except BaseException as e:
            with self._lock:
                self._making.pop(key, None)
            fut.set_exception(e)
            raise
        with self._lock:
            self._making.pop(key, None)
            if generation == self._generation and self._keep(value):
                self._data[key] = (value, self._size(value))
                self._bytes += self._data[key][1]
                while len(self._data) > self._max or (self._max_bytes and self._bytes > self._max_bytes
                                                      and len(self._data) > 1):
                    self._bytes -= self._data.popitem(last=False)[1][1]
        fut.set_result(value)
        return value

    def clear(self):
        with self._lock:
            self._data.clear()
            self._bytes = 0
            self._generation += 1           # results still being made are for the old generation


class Turnstile:
    """Lets one thread through at a time, the most urgent first. Keeps AI work to one job at a time."""

    def __init__(self):
        self._cond, self._queue, self._count, self._busy = threading.Condition(), [], itertools.count(), False

    @contextmanager
    def turn(self, priority: int):
        with self._cond:
            me = (priority, next(self._count))
            heapq.heappush(self._queue, me)
            while self._busy or self._queue[0] != me:
                self._cond.wait()
            heapq.heappop(self._queue)
            self._busy = True
        try:
            yield
        finally:
            with self._cond:
                self._busy = False
                self._cond.notify_all()


# --------------------------------------------------------------------------- events
class Bus:
    """Sends events to every open page. Keeps the latest ones, so a page that reconnects misses nothing."""

    def __init__(self, keep: int = 2000):
        self._kept: deque = deque(maxlen=keep)
        self._id, self._subs, self._lock, self._closed = 0, {}, threading.Lock(), False

    def publish(self, event: str, data: dict) -> None:
        with self._lock:
            self._id += 1
            item = (self._id, event, data)
            self._kept.append(item)
            for queue, loop in self._subs.values():
                self._put(loop, queue, item)

    @staticmethod
    def _put(loop, queue, item):
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:                        # that page's event loop has stopped
            pass

    @property
    def listeners(self) -> int:
        return len(self._subs)

    async def listen(self, last_id: int | None = None):
        """Yields (id, event, data). When events after last_id are no longer kept, starts with 'resync'."""
        queue: asyncio.Queue = asyncio.Queue()
        me = object()
        with self._lock:
            if self._closed:
                return
            missed, first = [], self._id
            if last_id is not None and last_id != self._id:
                oldest = self._kept[0][0] if self._kept else self._id + 1
                if last_id > self._id or last_id < oldest - 1:
                    missed = [(self._id, "resync", {})]
                else:
                    missed = [e for e in self._kept if e[0] > last_id]
            self._subs[me] = (queue, asyncio.get_running_loop())
        try:
            yield first if last_id is None else last_id, "hello", {}
            for item in missed:
                yield item
            while (item := await queue.get()) is not None:
                yield item
        finally:
            with self._lock:
                self._subs.pop(me, None)

    def close(self):
        with self._lock:
            self._closed = True
            for queue, loop in self._subs.values():
                self._put(loop, queue, None)


# --------------------------------------------------------------------------- jobs
class Cancelled(Exception):
    pass


class Job:
    def __init__(self, kind: str, publish):
        self.id, self.kind = secrets.token_hex(8), kind
        self.state, self.done, self.total, self.current, self.message = "queued", 0, 0, "", ""
        self.error: str | None = None
        self.result = None                          # plain data for the page
        self.payload = None                         # Python objects kept for reports
        self._cancel, self._publish = threading.Event(), publish

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    @property
    def active(self) -> bool:
        return self.state in ("queued", "running", "cancelling")

    def view(self) -> dict:
        return dict(id=self.id, kind=self.kind, state=self.state, done=self.done, total=self.total,
                    current=self.current, message=self.message, error=self.error)

    def update(self, **changes):
        for k, v in changes.items():
            setattr(self, k, v)
        self._publish("job", self.view())

    def check(self):
        if self.cancelled:
            raise Cancelled

    def cancel(self):
        if self.active:
            self._cancel.set()
            now = "Stopping" if self.kind == "update" else "Stopping after the current photo"
            self.update(state="cancelling", message=now)


class Jobs:
    KEEP = 40

    def __init__(self, publish):
        self._publish, self._jobs, self._lock = publish, OrderedDict(), threading.Lock()

    def start(self, kind: str, fn, alone: bool = False, replace: bool = False, then=None) -> Job:
        """Run fn(job) in a thread. alone: refuse (RuntimeError) while one of this kind runs.
        replace: cancel earlier ones of this kind, whose results nobody waits for any more.
        then: called when it has ended, however it ended."""
        with self._lock:
            same = [j for j in self._jobs.values() if j.kind == kind and j.active]
            if alone and same:
                raise RuntimeError("already running")
            job = Job(kind, self._publish)
            self._jobs[job.id] = job
            for old in [j for j in self._jobs.values() if not j.active][:max(0, len(self._jobs) - self.KEEP)]:
                del self._jobs[old.id]
        if replace:
            for j in same:
                j.cancel()

        def run():
            job.update(state="cancelling" if job.cancelled else "running")
            try:
                fn(job)
                job.update(state="cancelled" if job.cancelled else "done", current="", message="")
            except Cancelled:
                job.update(state="cancelled", current="", message="")
            except Exception as e:
                job.update(state="failed", error=str(e) or type(e).__name__, current="", message="")
            if then:
                then()
        threading.Thread(target=run, name=f"mosaic-{kind}", daemon=True).start()
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def running(self, kind: str) -> str | None:
        """Id of the job of this kind that is running, if any."""
        with self._lock:
            return next((j.id for j in self._jobs.values() if j.kind == kind and j.active), None)

    def cancel_all(self):
        with self._lock:
            jobs = list(self._jobs.values())
        for j in jobs:
            j.cancel()
