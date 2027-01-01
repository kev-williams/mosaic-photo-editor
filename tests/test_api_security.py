"""Who may use the API, and which files it touches."""
import json
import os
import threading
import time

import pytest
from helpers import HEADERS, HOST, TOKEN, client, folder, ok, photo, state, upload

from mosaic import paths
from mosaic.api.schema import schema
from mosaic.api.security import SIGNABLE, TOKEN_HEADER, Signer
from mosaic.api.work import Bus, Cache, Turnstile


@pytest.fixture(scope="module")
def c():
    with client() as c:
        yield c


def raw(c, method, path, headers, **kw):
    """A request with exactly these headers (the client normally adds the token and Origin)."""
    clean = {k: v for k, v in c.headers.items() if k.lower() not in (TOKEN_HEADER, "origin")}
    old, c.headers = c.headers, {**clean, **headers}
    try:
        return c.request(method, path, **kw)
    finally:
        c.headers = old


ROUTES = [(method.upper(), path) for path, ops in schema()["paths"].items() for method in ops
          if path != "/api/health"]


@pytest.mark.parametrize("method,path", ROUTES)
def test_every_route_needs_the_token(c, method, path):
    path = path.replace("{kind}", "photo").replace("{", "").replace("}", "")
    for headers in ({"Origin": f"http://{HOST}"}, {"Origin": f"http://{HOST}", TOKEN_HEADER: "wrong"}):
        r = raw(c, method, path, headers)
        assert r.status_code == 401 and r.json()["code"] == "bad_token"


def test_health_is_open_and_says_little(c):
    r = raw(c, "GET", "/api/health", {})
    assert r.status_code == 200 and set(r.json()) == {"ok", "app", "api_version"}


@pytest.mark.parametrize("host", ["evil.example:8599", "127.0.0.1", "127.0.0.1:1", ""])
def test_other_hosts_are_refused(c, host):
    assert raw(c, "GET", "/api/health", {"Host": host}).json()["code"] == "bad_host"


@pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://127.0.0.1:3000", f"https://{HOST}"])
def test_other_origins_are_refused(c, origin):
    for method, path in (("GET", "/api/items"), ("POST", "/api/system/clear-cache")):
        r = raw(c, method, path, {TOKEN_HEADER: TOKEN, "Origin": origin})
        assert r.status_code == 403 and r.json()["code"] == "bad_origin"


def test_changes_need_an_origin(c):
    assert raw(c, "POST", "/api/system/clear-cache", {TOKEN_HEADER: TOKEN}).json()["code"] == "bad_origin"


def test_signed_addresses(c):
    item = upload(c, ("a.jpg", photo(w=60, h=80)))[-1]
    url = ok(c.post(f"/api/items/{item['id']}/editor", json={}))["photo_url"]
    r = raw(c, "GET", url, {})
    assert r.status_code == 200 and r.headers["cache-control"] == "private, no-store"
    base, sig = url.split("?")
    other_photo = base[:-1] + ("1" if base.endswith("0") else "0")
    for bad in (base, base + "?sig=0", url + "&x=1", f"{other_photo}?{sig}", f"/api/items?{sig}", f"{url}&{sig}"):
        assert raw(c, "GET", bad, {}).status_code == 401
    other = Signer("another-launch-" + "y" * 32).url(base)
    assert raw(c, "GET", other, {}).status_code == 401
    assert raw(c, "POST", url, {"Origin": f"http://{HOST}"}).status_code == 401      # reading only
    assert all(p != "/api/" for p in SIGNABLE)


def test_no_docs_pages_or_cors(c):
    for p in ("/docs", "/redoc", "/openapi.json"):
        r = c.get(p)                                                  # 503 when the interface isn't built
        assert r.status_code in (404, 503) and "swagger" not in r.text.lower() and "openapi" not in r.text.lower()
    assert not any(k.startswith("access-control") for k in c.get("/api/items").headers)


def test_errors_have_one_shape(c):
    r = c.post("/api/settings/resolve", json={"background_color": "#12"})
    assert r.status_code == 422
    assert r.json() == {"code": "invalid", "field": "background_color",
                        "message": "Not a valid hex code. Use 6 characters, e.g. #F2F2F2."}
    assert c.get("/api/nothing").json()["code"] == "http"


# --------------------------------------------------------------------------- files
@pytest.mark.parametrize("bad", ["/", "/etc", "/usr/local/x", str(paths.STATE_DIR), str(paths.STATE_DIR / "models"),
                                 str(paths.LOG_DIR), "../../escape", "/tmp/../etc",
                                 os.path.dirname(os.path.dirname(os.path.abspath(__file__)))])
def test_destination_may_not_be_app_or_system(c, bad):
    r = c.post("/api/folders/set", json={"which": "destination", "path": bad})
    assert r.status_code == 422 and r.json()["code"] == "not_allowed"


def test_destination_through_a_link_is_checked(c, tmp_path):
    (tmp_path / "link").symlink_to("/etc")
    r = c.post("/api/folders/set", json={"which": "destination", "path": str(tmp_path / "link" / "x")})
    assert r.json()["code"] == "not_allowed"


def test_origin_must_exist(c, tmp_path):
    for bad in (str(tmp_path / "nope"), "", None, "relative"):
        assert c.post("/api/folders/set", json={"which": "origin", "path": bad}).json()["code"] == "no_folder"


@pytest.mark.parametrize("prefix", ["../up", "a/b", "a\\b", ".hidden", "a\nb"])
def test_prefix_cannot_change_the_folder(c, prefix):
    assert c.post("/api/settings/resolve", json={"prefix": prefix}).status_code == 422


def test_upload_names_never_become_paths(c):
    name = "../../../evil.jpg"
    item = upload(c, (name, photo(w=50, h=50)))[-1]
    kept = state(c).item(item["id"])
    assert item["name"] == "evil.jpg"
    assert os.path.dirname(kept.path) == str(state(c).folder)
    assert os.stat(state(c).folder).st_mode & 0o077 == 0                    # nobody else can look inside
    assert c.post("/api/items/upload", files=[("files", ("x.sh", b"#!"))]).status_code == 415


def test_unknown_ids(c):
    assert c.post("/api/items/nope/editor", json={}).status_code == 404
    assert c.get("/api/jobs/nope").status_code == 404
    assert c.post("/api/system/reveal", json={"target": "saved", "id": "/etc/passwd"}).status_code == 404


def test_removing_a_browsed_photo_keeps_the_original(c, tmp_path, monkeypatch):
    d = folder(tmp_path, **{"mine.jpg": photo(w=60, h=60), ".hidden.jpg": b"x", "notes.txt": b"x"})
    monkeypatch.setattr("mosaic.native.browse", lambda *a: [d, d + "/mine.jpg"])
    c.delete("/api/items")
    added = ok(c.post("/api/items/browse"))
    assert added["added"] == 1 and [i["name"] for i in added["items"]] == ["mine.jpg"]
    assert ok(c.post("/api/items/browse"))["added"] == 0                    # not twice
    c.delete(f"/api/items/{added['items'][0]['id']}")
    assert ok(c.get("/api/items")) == [] and os.path.exists(d + "/mine.jpg")


def test_empty_folders_needs_the_exact_confirmation(c, monkeypatch):
    calls = []
    monkeypatch.setattr("mosaic.api.app.empty_folder", lambda f: (calls.append(f), (2, []))[1])
    assert c.post("/api/system/empty-folders", json={}).status_code == 422
    assert calls == []
    r = ok(c.post("/api/system/empty-folders", json={"confirm": "empty input and output"}))
    assert r["removed"] == 4 and calls == [paths.INPUT_DIR, paths.OUTPUT_DIR]


def test_closing_removes_dropped_photos():
    with client() as c:
        upload(c, ("a.jpg", photo(w=50, h=50)))
        kept = state(c).folder
        assert any(kept.iterdir())
    assert not kept.exists()


# --------------------------------------------------------------------------- building blocks
def test_cache_limits_and_single_making():
    cache, made = Cache(10, 100, len), []

    def make():
        made.append(1)
        time.sleep(0.05)
        return b"x" * 60
    threads = [threading.Thread(target=cache.get, args=("a", make)) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(made) == 1
    cache.get("b", make)
    assert cache.peek("a") is None and cache.peek("b")                      # 120 bytes is over the limit
    with pytest.raises(ZeroDivisionError):
        cache.get("c", lambda: 1 / 0)
    assert cache.get("c", lambda: b"fine") == b"fine"


def test_one_ai_run_at_a_time_most_urgent_first():
    gate, order, inside = Turnstile(), [], []

    def run(name, priority):
        with gate.turn(priority):
            inside.append(name)
            assert len(inside) == 1
            time.sleep(0.03)
            order.append(name)
            inside.remove(name)
    threads = [threading.Thread(target=run, args=a) for a in (("first", 1), ("later", 1), ("later2", 1), ("now", 0))]
    for t in threads:
        t.start()
        time.sleep(0.005)
    [t.join() for t in threads]
    assert order == ["first", "now", "later", "later2"]


def test_events_are_replayed_after_a_reconnect():
    import asyncio
    from contextlib import aclosing

    async def read(bus, last, n):
        out = []
        async with aclosing(bus.listen(last)) as stream:
            async for e in stream:
                out.append(e)
                if len(out) == n:
                    break
        return out

    async def main():
        bus = Bus(keep=3)
        for i in range(5):
            bus.publish("job", {"n": i})
        assert [e[1:] for e in await read(bus, 3, 3)] == [("hello", {}), ("job", {"n": 3}), ("job", {"n": 4})]
        assert (await read(bus, 1, 2))[1][1] == "resync"                    # too old: the page must reload its data
        assert (await read(bus, 99, 2))[1][1] == "resync"                   # from an earlier launch
        assert bus.listeners == 0
        bus.close()
        assert await read(bus, None, 1) == []
    asyncio.run(main())


def test_schema_is_stable_json():
    assert json.dumps(schema(), sort_keys=True) == json.dumps(schema(), sort_keys=True)
    assert HEADERS[TOKEN_HEADER] == TOKEN
