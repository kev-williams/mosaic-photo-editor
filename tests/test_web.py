"""Serving the built interface."""
import base64
import hashlib
import json

import pytest
from fastapi.testclient import TestClient
from helpers import HOST, TOKEN

from mosaic.api import API_VERSION
from mosaic.api.app import create_app
from mosaic.paths import PREFS_FILE

PAGE = '<!doctype html><html data-theme="light"><head></head><body><script>go()</script><script src="/a.js"></script>'


@pytest.fixture
def build(tmp_path, monkeypatch):
    out = tmp_path / "out"
    (out / "_next" / "static").mkdir(parents=True)
    for name in ("index.html", "batch.html", "404.html"):
        (out / name).write_text(PAGE + name)
    (out / "_next" / "static" / "a.js").write_text("1")
    (out / "mosaic-build.json").write_text(json.dumps({"api_version": API_VERSION}))
    (tmp_path / "secret.txt").write_text("secret")
    (out / "link.txt").symlink_to(tmp_path / "secret.txt")
    monkeypatch.setenv("MOSAIC_WEB_DIR", str(out))
    PREFS_FILE.unlink(missing_ok=True)
    return out


def web(**kw):
    return TestClient(create_app(TOKEN, {HOST}), base_url=f"http://{HOST}", **kw)


def test_pages_and_policy(build):
    c = web()
    r = c.get("/")
    digest = base64.b64encode(hashlib.sha256(b"go()").digest()).decode()
    csp = r.headers["content-security-policy"]
    assert r.status_code == 200 and r.text.endswith("index.html")
    assert f"script-src 'self' 'sha256-{digest}';" in csp and "frame-ancestors 'none'" in csp and "http" not in csp
    assert TOKEN not in r.text                                          # the launcher hands it over, not the page
    assert c.get("/batch").text.endswith("batch.html") and c.get("/batch/").status_code == 200
    js = c.get("/_next/static/a.js")
    assert js.headers["content-type"].startswith("text/javascript") and "immutable" in js.headers["cache-control"]
    assert c.get("/nothing").status_code == 404 and c.get("/nothing").text.endswith("404.html")
    assert c.get("/api/nothing").status_code == 401                     # never a page


@pytest.mark.parametrize("path", ["/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/link.txt",
                                  "//etc/passwd"])
def test_nothing_outside_the_build(build, path):
    r = web().get(path)
    assert r.status_code == 404 and "secret" not in r.text


def test_other_hosts_get_no_page(build):
    assert web().get("/", headers={"Host": "evil.example"}).status_code == 403


def test_theme_is_in_the_page(build):
    PREFS_FILE.write_text('{"theme": "dark"}')
    assert 'data-theme="dark"' in web().get("/").text
    PREFS_FILE.unlink()


def test_docker_page_brings_the_token(build, monkeypatch):
    monkeypatch.setattr("mosaic.api.web.IN_DOCKER", True)
    assert f'<meta name="mosaic-token" content="{TOKEN}">' in web().get("/").text


@pytest.mark.parametrize("content,words", [(None, "built yet"), ('{"api_version": 999}', "another version")])
def test_missing_or_old_build(build, content, words):
    (build / "mosaic-build.json").unlink()
    if content:
        (build / "mosaic-build.json").write_text(content)
    r = web().get("/")
    assert r.status_code == 503 and words in r.text


def test_types_match_the_api():
    """web/openapi.json must be the current schema; the frontend's types are generated from it."""
    from pathlib import Path

    from mosaic.api.schema import schema
    saved = json.loads((Path(__file__).resolve().parents[1] / "web" / "openapi.json").read_text())
    assert saved == json.loads(json.dumps(schema())), "run: python -m mosaic.api.schema > web/openapi.json"
