"""Batch page over the API, and the real server process."""
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest
from helpers import client, finish, folder, ok, photo, state

from mosaic import ai, core, history, native, options
from mosaic.adjustments import adj_key
from mosaic.api import schemas as m
from mosaic.api.security import TOKEN_HEADER, Signer
from mosaic.paths import ADJ_FILE

PROFILE = {"settings": {"shape": "profile"}}


@pytest.fixture
def c():
    ADJ_FILE.unlink(missing_ok=True)
    history.clear()
    with client() as c:
        yield c


def scan(c, origin, tmp_path, recursive=False, **ctx) -> dict:
    ok(c.post("/api/folders/set", json={"which": "origin", "path": origin}))
    ok(c.post("/api/folders/set", json={"which": "destination", "path": str(tmp_path / "out")}))
    d = finish(c, ok(c.post("/api/batch/scan", json={**PROFILE, "recursive": recursive, **ctx})))
    assert d["scan"], d
    return d["scan"]


def grid(c, scan_id, **q) -> dict:
    g = ok(c.post(f"/api/batch/{scan_id}/query", json={**PROFILE, **q}))
    if g["job"]:
        finish(c, g["job"])
        g = ok(c.post(f"/api/batch/{scan_id}/query", json={**PROFILE, **q}))
    return g


def shoot(tmp_path, n=5) -> str:
    return folder(tmp_path, **{f"p{i}.jpg": photo(w=300 + i, h=400, seed=i) for i in range(n)})


@pytest.mark.parametrize("draft", [
    dict(shape="profile"),
    dict(shape="square", fmt="jpeg", quality=91, cap_kb=0),
    dict(shape="profile", replace_background=True, background_consent=True, background_color="#123456"),
    dict(shape="landscape", extend=True, extend_side=30),
])
def test_converted_files_equal_core(c, tmp_path, draft):
    origin = shoot(tmp_path, 3)
    ctx = {"settings": draft}
    sc = scan(c, origin, tmp_path, **ctx)
    d = finish(c, ok(c.post(f"/api/batch/{sc['id']}/convert", json={**ctx, "save_report": True})))
    assert d["job"]["state"] == "done" and d["batch"]["converted"] == 3
    s = m.to_settings(m.Draft(**draft), True)
    ai.clear_caches()
    for i in range(3):
        name, path = f"p{i}.jpg", f"{origin}/p{i}.jpg"
        want = core.make_crop(path, name, s, f"p{i}", None, os.path.getsize(path), options.mask_fn_for(s), path,
                              options.extend_fn_for(s))
        assert (tmp_path / "out" / s.crop.slug / want.filename).read_bytes() == want.data
    assert (tmp_path / "out" / d["batch"]["report"]).exists()
    assert history.stats()[0] == 3


def test_second_run_skips_but_adjusted_run_again(c, tmp_path):
    origin = shoot(tmp_path, 3)
    sc = scan(c, origin, tmp_path)
    assert (sc["images"], sc["to_create"], sc["existing"]) == (3, 3, 0)
    finish(c, ok(c.post(f"/api/batch/{sc['id']}/convert", json=PROFILE)))
    after = ok(c.post(f"/api/batch/{sc['id']}/summary", json=PROFILE))
    assert (after["to_create"], after["existing"]) == (0, 3)
    d = finish(c, ok(c.post(f"/api/batch/{sc['id']}/convert", json=PROFILE)))
    assert d["job"]["state"] == "failed" and "Nothing to convert" in d["job"]["error"]
    tile = grid(c, sc["id"])["tiles"][1]
    ed = ok(c.post(f"/api/items/{tile['id']}/crop/step", json={**PROFILE, "page": "batch", "action": "in"}))
    assert ed["manual"]
    saved = json.loads(ADJ_FILE.read_text())
    assert saved == {adj_key(f"{origin}/p1.jpg", (301, 400), (2, 3)): ed["box"]}
    d = finish(c, ok(c.post(f"/api/batch/{sc['id']}/convert", json=PROFILE)))
    assert d["batch"]["converted"] == 1
    assert sorted(r["status"] for r in d["batch"]["rows"]) == ["ok", "skipped", "skipped"]


def test_existing_saved_crops_are_used(tmp_path):
    origin = shoot(tmp_path, 2)
    ADJ_FILE.write_text(json.dumps({f"{origin}/p0.jpg|300x400|2:3": [10, 20, 210, 320]}))
    with client() as c:
        sc = scan(c, origin, tmp_path)
        assert sc["adjusted"] == 1
        tile = grid(c, sc["id"], filter="adjusted")["tiles"][0]
        ed = ok(c.post(f"/api/items/{tile['id']}/editor", json={**PROFILE, "page": "batch"}))
        assert ed["manual"] and ed["box"] == [10, 20, 210, 320]
    ADJ_FILE.unlink()


def test_filters_search_and_sorting(c, tmp_path, monkeypatch):
    def detect(img):                                     # a face only in even photos, close to the top edge in p2
        i = round(img.width) - 300
        w, h = img.size
        top, eyes = (.02, .1) if i == 2 else (.3, .42)
        return (w * .3, h * top, w * .3, h * .3, h * eyes) if i % 2 == 0 else None
    monkeypatch.setattr(core, "detect_face", detect)
    origin = shoot(tmp_path, 5)
    for i in range(5):
        os.utime(f"{origin}/p{i}.jpg", (1000 + (i * 7) % 5, 1000 + (i * 7) % 5))
    sid = scan(c, origin, tmp_path)["id"]

    def names(**q):
        return [t["name"][:2] for t in grid(c, sid, **q)["tiles"]]
    first = ok(c.post(f"/api/batch/{sid}/query", json={**PROFILE, "filter": "attention"}))
    assert not first["ready"] and first["job"]
    assert names(filter="no_face") == ["p1", "p3"]
    assert names(filter="attention") == ["p2"]
    assert names(sort="attention")[0] == "p2"
    assert names(sort="name_desc") == ["p4", "p3", "p2", "p1", "p0"]
    assert names(sort="newest") == names(sort="oldest")[::-1]
    assert names(search="P3") == ["p3"]
    assert names(filter="new") == ["p0", "p1", "p2", "p3", "p4"] and names(filter="seen") == []
    assert names(filter="adjusted") == [] and len(names(filter="not_adjusted")) == 5
    none = {"settings": {"shape": "full"}}
    assert len(ok(c.post(f"/api/batch/{sid}/query", json={**none, "filter": "no_face"}))["tiles"]) == 5


def test_pages(c, tmp_path, monkeypatch):
    small = photo(w=40, h=50)
    origin = folder(tmp_path, **{f"n{i:03}.jpg": small + bytes([i]) for i in range(65)})
    sid = scan(c, origin, tmp_path)["id"]
    g = grid(c, sid, page=3)
    assert (g["total"], g["pages"], g["page"], len(g["tiles"])) == (65, 3, 3, 5)
    assert all(t["thumb_url"] for t in g["tiles"])
    assert c.get(g["tiles"][0]["thumb_url"]).status_code == 200
    assert grid(c, sid, page=99)["page"] == 3


def test_what_a_scan_finds(c, tmp_path):
    a = photo(w=200, h=300)
    origin = folder(tmp_path, **{"a.jpg": a, "A.png": photo("PNG", w=100, h=100), "bad.jpg": b"nope", ".x.jpg": a,
                                 "t.txt": b"x"})
    sub = Path(origin) / "sub"
    sub.mkdir()
    (sub / "a.jpg").write_bytes(a)
    (tmp_path / "out").mkdir()
    sc = scan(c, origin, tmp_path)
    assert sc["images"] == 3 and len(sc["unreadable"]) == 1 and "damaged" in sc["read_errors"][0]
    sc = scan(c, origin, tmp_path, recursive=True)
    assert sc["images"] == 4
    assert [x["note"] for x in sc["skipped"]] == ["name clash, kept a.jpg", "duplicate of a.jpg"]
    assert sc["conflicts"][0]["name"] == "a" and len(sc["conflicts"][0]["options"]) == 2
    inside = {"which": "destination", "path": str(sub)}
    ok(c.post("/api/folders/set", json=inside))
    d = finish(c, ok(c.post("/api/batch/scan", json={**PROFILE, "recursive": True})))
    assert d["scan"]["images"] == 3                                       # the destination is not read


def test_cancel_and_only_one_batch(c, tmp_path, monkeypatch):
    origin = shoot(tmp_path, 12)
    real, started = core.make_crop, threading.Event()

    def slow(*a, **k):
        started.set()
        time.sleep(0.1)
        return real(*a, **k)
    monkeypatch.setattr(core, "make_crop", slow)
    sid = scan(c, origin, tmp_path)["id"]
    job = ok(c.post(f"/api/batch/{sid}/convert", json=PROFILE))
    assert c.post(f"/api/batch/{sid}/convert", json=PROFILE).json()["code"] == "busy"
    assert c.post("/api/system/empty-folders", json={"confirm": "empty input and output"}).json()["code"] == "busy"
    assert started.wait(10)
    assert ok(c.get("/api/bootstrap"))["batch_job"] == job["id"]            # a reloaded page finds it again
    ok(c.delete(f"/api/jobs/{job['id']}"))
    d = finish(c, job)
    files = [f for f in os.listdir(tmp_path / "out" / "profile")]
    assert d["job"]["state"] == "cancelled" and 0 < len(files) < 12
    assert d["batch"]["not_started"] == 12 - len(files) and not any(f.endswith(".part") for f in files)


def test_ai_runs_one_at_a_time(c, tmp_path, monkeypatch):
    real, now, most = ai.predict_mask, [], []

    def watched(img):
        now.append(1)
        most.append(len(now))
        time.sleep(0.02)
        now.pop()
        return real(img)
    monkeypatch.setattr(ai, "predict_mask", watched)
    ai.clear_caches()
    ctx = {"settings": dict(shape="profile", replace_background=True, background_consent=True)}
    sid = scan(c, shoot(tmp_path, 6), tmp_path, **ctx)["id"]
    finish(c, ok(c.post(f"/api/batch/{sid}/convert", json=ctx)))
    assert len(most) == 6 and max(most) == 1


def test_ai_errors_do_not_loop_or_stop_the_grid(c, tmp_path, monkeypatch):
    def offline(*_):
        raise RuntimeError("offline")
    monkeypatch.setattr(ai, "mask_for", offline)
    ctx = {"settings": dict(shape="profile", replace_background=True, background_consent=True)}
    sid = scan(c, shoot(tmp_path, 2), tmp_path, **ctx)["id"]
    g = grid(c, sid, filter="attention", **ctx)
    assert g["ready"] and [t["label"] for t in g["tiles"]] == ["AI could not run"] * 2


def test_batch_editor_preview(c, tmp_path):
    sid = scan(c, shoot(tmp_path, 1), tmp_path)["id"]
    tile = grid(c, sid)["tiles"][0]
    r = ok(c.post(f"/api/items/{tile['id']}/render", json={**PROFILE, "page": "batch"}))
    assert r["download_url"] is None and c.get(r["image_url"]).content[:2] == b"\xff\xd8"


def test_folders_follow_the_origin(c, tmp_path, monkeypatch):
    origin = shoot(tmp_path, 1)
    ok(c.post("/api/folders/set", json={"which": "destination", "path": str(tmp_path / "x")}))
    f = ok(c.post("/api/folders/set", json={"which": "origin", "path": f"'{origin}/'"}))
    assert f["destination_is_default"] and f["destination"]["path"].endswith("Output/Shoot")
    assert f["recent_origins"][0]["path"] == origin
    monkeypatch.setattr(native, "can_pick", lambda: True)
    monkeypatch.setattr(native, "pick_folder", lambda *a: None)
    assert ok(c.post("/api/folders/pick", json={"which": "origin"}))["origin"]["path"] == origin     # cancelled
    assert state(c).destination is None


# --------------------------------------------------------------------------- the real server
class Running:
    def __init__(self, tmp_path, **env):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.token = secrets.token_hex(24)
        self.base = f"http://127.0.0.1:{self.port}"
        self.headers = {TOKEN_HEADER: self.token, "Origin": self.base}
        self.log = open(tmp_path / "server.log", "w+")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "mosaic.api", "--port", str(self.port)], stdout=self.log, stderr=self.log,
            cwd=Path(__file__).resolve().parents[1],
            env={**os.environ, "MOSAIC_API_TOKEN": self.token, "MOSAIC_STATE_DIR": str(tmp_path / "state"), **env})
        for _ in range(300):
            try:
                if httpx.get(f"{self.base}/api/health").status_code == 200:
                    return
            except httpx.TransportError:
                time.sleep(0.1)
        raise AssertionError("server did not start")


@pytest.fixture
def server(tmp_path):
    made = []

    def start(**env):
        made.append(Running(tmp_path, **env))
        return made[-1]
    yield start
    for r in made:
        if r.proc.poll() is None:
            r.proc.kill()
        r.proc.wait()
        r.log.close()


def test_server_events_and_quick_stop(server, tmp_path):
    r = server()
    url = Signer(r.token).url("/api/events")
    kinds, connected = [], threading.Event()

    def listen():
        try:
            with httpx.stream("GET", r.base + url, timeout=20) as resp:
                assert resp.headers["content-type"].startswith("text/event-stream")
                for line in resp.iter_lines():
                    if line.startswith("event: "):
                        kinds.append(line[7:])
                        connected.set()
        except httpx.TransportError:
            pass
    t = threading.Thread(target=listen)
    t.start()
    assert connected.wait(10)
    httpx.post(f"{r.base}/api/items/upload", headers=r.headers, files={"files": ("a.jpg", photo(w=80, h=80))})
    job = httpx.post(f"{r.base}/api/upload/process", headers=r.headers, json={}).json()["job"]
    end = time.time() + 15
    while time.time() < end and "result" not in kinds:
        time.sleep(0.05)
    assert kinds[0] == "hello" and "job" in kinds and "result" in kinds, (job, kinds)
    t0 = time.time()
    r.proc.send_signal(signal.SIGTERM)                       # with a page still open
    r.proc.wait(timeout=10)
    assert time.time() - t0 < 5
    t.join(5)
    assert list((tmp_path / "state" / "session-uploads").iterdir()) == []
    r.log.seek(0)
    assert r.token not in r.log.read()


def test_server_only_listens_on_this_computer(server):
    r = server()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))                      # sends nothing; tells our address on the network
            address = s.getsockname()[0]
        except OSError:
            pytest.skip("no network")
    if address.startswith("127."):
        pytest.skip("no network")
    with socket.socket() as s:
        s.settimeout(2)
        assert s.connect_ex((address, r.port)) != 0


def test_server_stops_with_its_launcher(server):
    r = server(MOSAIC_PARENT_PID="1")                       # not our process: as if the launcher had gone
    r.proc.wait(timeout=8)


def test_server_needs_a_token(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "MOSAIC_API_TOKEN"}
    p = subprocess.run([sys.executable, "-m", "mosaic.api", "--port", "1"], env=env, capture_output=True, timeout=30,
                       cwd=Path(__file__).resolve().parents[1])
    assert p.returncode == 2
