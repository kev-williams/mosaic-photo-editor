"""Batch conversion: which photos to convert, and converting them. Originals are only read."""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import core, history, timing
from .adjustments import adj_key
from .core import Output, Settings, Source
from .options import extend_fn_for, mask_fn_for
from .paths import write_bytes
from .render import history_row

WORKERS = int(os.environ.get("WORKERS", min(4, os.cpu_count() or 2)))
SLOTS = threading.BoundedSemaphore(int(os.environ.get("FULL_SIZE_WORKERS", 2)))   # caps peak memory


@dataclass
class Result:
    outputs: list[Output]
    skipped: list[Output]
    secs: float
    out: str
    report: str | None = None
    not_started: int = 0            # photos left when the batch was cancelled


def report_name() -> str:
    return f"mosaic-report-{datetime.now():%Y%m%d-%H%M}.csv"


def plan(keep: list[Source], s: Settings, folder: Path, store: dict) -> tuple[list[Source], list[Output]]:
    """(photos to convert, rows for files that already exist). Hand-adjusted crops always run again."""
    jobs, exists = [], []
    for src in keep:
        size = core.planned_size(src.dims, s)
        redo = adj_key(src.id, src.dims, s.crop.ratio) in store
        if not redo and core.output_exists(folder, src.base, s, s.crop.slug, size):
            exists.append(Output(src.filename, s.crop.slug, core.output_name(src.base, s, s.crop.slug, size), None,
                                 src.dims, None, src.nbytes, status="skipped", note="already exists"))
        else:
            jobs.append(src)
    return jobs, exists


def unreadable_rows(sources: list[Source]) -> list[Output]:
    return [Output(x.filename, "-", "", None, None, None, x.nbytes, status="error",
                   note=f"could not read file: {x.error}") for x in sources]


def run(jobs: list[Source], s: Settings, out_dir: Path, skipped: list[Output], save_report: bool, fps: dict,
        store: dict, session: str, on_progress=None, cancelled=lambda: False, mask_fn=None,
        extend_fn=None) -> Result:
    """Convert `jobs` into out_dir/<shape>. on_progress(done, total, Output) runs after each photo.
    When cancelled() turns true no new photo starts; photos already being converted are finished."""
    folder = out_dir / s.crop.slug
    mask_fn, extend_fn = mask_fn or mask_fn_for(s), extend_fn or extend_fn_for(s)

    def work(src: Source):
        with SLOTS:
            if cancelled():
                return src, None
            try:
                box = store.get(adj_key(src.id, src.dims, s.crop.ratio))
                o = core.make_crop(src.id, src.filename, s, src.base, tuple(box) if box else None, src.nbytes,
                                   mask_fn, f"{src.id}|{os.path.getmtime(src.id)}", extend_fn)
                if o.data:
                    write_bytes(folder / o.filename, o.data)
                    o.data = None                          # free memory, the file is on disk
            except OSError as e:                           # photo removed, disk full, folder not writable
                o = Output(src.filename, s.crop.slug, "", None, None, None, src.nbytes, status="error", note=str(e))
        return src, o

    t0, outputs, rows = time.time(), [], []
    try:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for f in as_completed([pool.submit(work, src) for src in jobs]):
                src, o = f.result()
                if o is None:
                    continue
                outputs.append(o)
                if o.status in ("ok", "over cap"):
                    rows.append(history_row(session, "batch", src, fps.get(src.id, ""), o, s,
                                            str(folder / o.filename)))
                if on_progress:
                    on_progress(len(outputs), len(jobs), o)
    finally:
        history.record(rows)
        core.release_memory()
    outputs.sort(key=lambda o: o.source)
    res = Result(outputs, skipped, 0.0, str(folder), not_started=len(jobs) - len(outputs))
    if save_report:
        res.report = report_name()
        write_bytes(out_dir / res.report, core.report_csv(outputs + skipped))
    res.secs = time.time() - t0
    kind = "cut-out" if mask_fn else "extend" if extend_fn else "off"
    timing.log("batch", res.secs, detail=f"ai={kind}; {len(outputs)} photos; {WORKERS} workers; "
                                         f"{res.secs / max(1, len(outputs)):.2f} s per photo; {s.fmt} {s.crop.slug}")
    return res
