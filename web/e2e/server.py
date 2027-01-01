"""Starts the real server for the browser tests, with generated photos and temporary folders only."""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
work = Path(os.environ["MOSAIC_E2E_DIR"])
state = tempfile.mkdtemp(prefix="mosaic-e2e-")
os.environ.update(MOSAIC_PHOTOS_DIR=f"{state}/photos", MOSAIC_STATE_DIR=f"{state}/state",
                  MOSAIC_LOG_DIR=f"{state}/logs", MOSAIC_AI_FAKE="1", MOSAIC_RELEASES=f"file://{work}/releases")

from types import ModuleType  # noqa: E402

from helpers import photo, rainbow  # noqa: E402

trash = ModuleType("send2trash")                  # test files must not end up in the real Trash
trash.send2trash = lambda p: shutil.rmtree(p) if os.path.isdir(p) else os.unlink(p)
sys.modules["send2trash"] = trash

from mosaic import native, update  # noqa: E402
from mosaic.api.__main__ import main  # noqa: E402
from mosaic.paths import write_json  # noqa: E402


def prepare(info, step, check):                   # tests/test_update.py tests the real one
    for i in range(11):
        check()
        step("Downloading", i, 10)
        time.sleep(.15)
    update.WORK.mkdir(exist_ok=True)
    write_json(update.STATE, {"version": info["version"], "phase": "ready"})


update.can_install, update.prepare = lambda: True, prepare
native.in_window, native.restart_app = lambda: True, lambda: update.STATE.unlink()
shutil.rmtree(work / "releases", ignore_errors=True)

work.mkdir(parents=True, exist_ok=True)
(work / "photos-dir.txt").write_text(f"{state}/photos")
for i, (w, h) in enumerate([(900, 1200), (1500, 1000), (800, 800)]):
    (work / f"Portrait {i + 1}.jpg").write_bytes(photo(w=w, h=h, seed=i + 3))
rainbow().save(work / "Colours.png")
(work / "broken.jpg").write_bytes(b"not a photo")
sys.exit(main())
