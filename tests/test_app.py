"""The app menu's maintenance items, and the launcher."""
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from helpers import client, finish, folder, ok, photo, upload

import launcher
from mosaic import ai, history, timing
from mosaic.api import state as api_state
from mosaic.paths import empty_folder

PROFILE = {"settings": {"shape": "profile"}}


@pytest.fixture
def c():
    history.clear()
    timing.clear()
    with client() as c:
        yield c


def test_photos_over_the_limit_are_refused(c, monkeypatch):
    monkeypatch.setattr(api_state, "MAX_UPLOAD", 1000)
    files = [("files", ("big.jpg", b"x" * 1001, "image/jpeg"))]
    r = c.post("/api/items/upload", files=files)
    assert r.status_code == 413 and r.json()["code"] == "too_large" and ok(c.get("/api/items")) == []


def test_history_and_timings_can_be_read_and_cleared(c):
    item = upload(c, ("Bob.jpg", photo(w=200, h=300, seed=5)))[0]
    ok(c.post(f"/api/items/{item['id']}/save", json=PROFILE))
    timing.log("test step", 1.5)
    s = ok(c.get("/api/system/status"))
    assert s["history_count"] == 1 and "test step" in [t["step"] for t in s["timings"]]
    csv = c.get(s["timings_url"])
    assert csv.headers["content-type"].startswith("text/csv") and b"test step" in csv.content
    ok(c.delete("/api/history"))
    ok(c.delete("/api/timings"))
    s = ok(c.get("/api/system/status"))
    assert s["history_count"] == 0 and s["timings"] == []


def test_clear_cache_unloads_the_ai(c, monkeypatch):
    monkeypatch.setattr(ai, "_model", object())
    monkeypatch.setattr(ai, "_lama", object())
    ok(c.post("/api/system/clear-cache"))
    assert ai._model is None and ai._lama is None


def test_batch_marks_photos_of_an_earlier_launch(c, tmp_path):
    origin = folder(tmp_path, **{f"p{i}.jpg": photo(w=300 + i, h=400, seed=i) for i in range(3)})

    def scan(c):
        ok(c.post("/api/folders/set", json={"which": "origin", "path": origin}))
        ok(c.post("/api/folders/set", json={"which": "destination", "path": str(tmp_path / "out")}))
        return finish(c, ok(c.post("/api/batch/scan", json=PROFILE)))["scan"]
    first = scan(c)
    finish(c, ok(c.post(f"/api/batch/{first['id']}/convert", json=PROFILE)))
    Path(origin, "p9.jpg").write_bytes(photo(w=310, h=400, seed=9))
    with client() as later:
        sc = scan(later)
        assert sc["seen"] == 3 and sc["existing"] == 3 and sc["to_create"] == 1
        for name, expected in (("seen", ["p0.jpg", "p1.jpg", "p2.jpg"]), ("new", ["p9.jpg"])):
            q = {**PROFILE, "filter": name}
            assert [t["name"] for t in ok(later.post(f"/api/batch/{sc['id']}/query", json=q))["tiles"]] == expected


def test_without_the_trash_nothing_is_deleted(tmp_path, monkeypatch):
    (tmp_path / "a.txt").write_text("x")
    monkeypatch.setitem(sys.modules, "send2trash", None)
    removed, errors = empty_folder(tmp_path)
    assert removed == 0 and "Trash" in errors[0] and (tmp_path / "a.txt").exists()


def test_launcher_says_when_the_installer_has_to_run(monkeypatch, capsys):
    assert launcher.packages_ready()
    monkeypatch.setattr(launcher.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(launcher, "start_server", lambda *a: pytest.fail("started without its packages"))
    assert launcher.run_browser(1) == 1 and "install.sh" in capsys.readouterr().err


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP, signal.SIGINT])
def test_a_stop_signal_stops_the_server_first(sig):
    code = ("import launcher, signal\n"
            "launcher._on_stop_signal(lambda: print('stopped', flush=True))\n"
            "print('ready', flush=True)\n"
            "while True: signal.pause()\n")
    p = subprocess.Popen([sys.executable, "-c", code], cwd=Path(launcher.__file__).parent,
                         stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline() == "ready\n"
    time.sleep(.1)
    p.send_signal(sig)
    assert p.stdout.read() == "stopped\n" and p.wait(5) == 0
