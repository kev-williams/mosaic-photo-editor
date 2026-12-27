"""Shared by the API tests. Images are generated: no photos in the repository."""
import io
import os
import time

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from mosaic.api.app import create_app
from mosaic.api.security import TOKEN_HEADER

TOKEN = "test-token-" + "x" * 32
HOST = "127.0.0.1:8599"
HEADERS = {TOKEN_HEADER: TOKEN, "Origin": f"http://{HOST}"}


def image(w=900, h=1200, seed=1, mode="RGB") -> Image.Image:
    rng = np.random.default_rng(seed)
    img = Image.new("RGB", (w, h), (205, 205, 210))
    d = ImageDraw.Draw(img)
    d.ellipse((w * .38, h * .18, w * .62, h * .48), fill=tuple(int(v) for v in rng.integers(90, 220, 3)))
    d.rectangle((w * .25, h * .5, w * .75, h), fill=(40, 50, 80))
    a = np.asarray(img, dtype=np.int16) + rng.integers(-10, 10, (h, w, 3))
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    if mode == "RGBA":
        alpha = Image.new("L", (w, h), 0)
        ImageDraw.Draw(alpha).ellipse((w * .1, h * .1, w * .9, h * .9), fill=255)
        img.putalpha(alpha)
    return img


def rainbow() -> Image.Image:
    """Every hue in many strengths: more colours than a GIF can hold."""
    img = Image.new("HSV", (600, 400))
    d = ImageDraw.Draw(img)
    for x in range(600):
        for y in range(0, 400, 10):
            d.rectangle((x, y, x, y + 9), fill=(x * 255 // 599, 80 + y * 175 // 400, 230))
    return img.convert("RGB")


def photo(fmt="JPEG", **kw) -> bytes:
    buf = io.BytesIO()
    image(**kw).save(buf, fmt, quality=92)
    return buf.getvalue()


def client() -> TestClient:
    return TestClient(create_app(TOKEN, {HOST}), base_url=f"http://{HOST}", headers=HEADERS,
                      raise_server_exceptions=False)


def state(c):
    return c.app.state.mosaic


def upload(c, *files) -> list[dict]:
    r = c.post("/api/items/upload", files=[("files", f) for f in files])
    assert r.status_code == 200, r.text
    return r.json()["items"]


def finish(c, job: dict, timeout=60) -> dict:
    """Wait for a job; returns its details."""
    end = time.time() + timeout
    while time.time() < end:
        d = c.get(f"/api/jobs/{job['id']}").json()
        if d["job"]["state"] in ("done", "failed", "cancelled"):
            return d
        time.sleep(0.02)
    raise AssertionError(f"job did not finish: {d['job']}")


def ok(r):
    assert r.status_code < 300, r.text
    return r.json()


def folder(tmp_path, name="Shoot", **files) -> str:
    d = tmp_path / name
    d.mkdir()
    for file, data in files.items():
        (d / file).write_bytes(data)
    return os.path.realpath(d)
