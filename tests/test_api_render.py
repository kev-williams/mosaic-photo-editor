"""The API must give exactly the bytes core.py gives, for every kind of setting."""
import io
import zipfile

import numpy as np
import pytest
from helpers import client, finish, ok, photo, state, upload
from PIL import Image

from mosaic import ai, core, history, options, render
from mosaic.api import schemas as m
from mosaic.paths import OUTPUT_DIR


@pytest.fixture(scope="module")
def c():
    with client() as c:
        yield c


@pytest.fixture(scope="module")
def item(c):
    return upload(c, ("Jane DOE_01.JPG", photo()))[0]


BG = dict(shape="profile", replace_background=True, background_consent=True, background_color="#ff8800")
CASES = {
    "defaults": {},
    "whole photo, small": dict(longest_side=500),
    "profile": dict(shape="profile"),
    "landscape centre": dict(shape="landscape", anchor="center"),
    "hero top": dict(shape="hero", anchor="top"),
    "social jpeg": dict(shape="social", fmt="jpeg", quality=92, cap_kb=0),
    "square png": dict(shape="square", fmt="png"),
    "square gif": dict(shape="square", fmt="gif"),
    "lossless": dict(shape="square", lossless=True),
    "tight cap": dict(shape="profile", cap_kb=20, quality=95),
    "custom ratio": dict(shape="custom", custom_size=dict(by="ratio", width=4, height=5, max_width=400)),
    "custom pixels": dict(shape="custom", custom_size=dict(by="pixels", width=640, height=360), custom_label="TV"),
    "names": dict(shape="square", clean_names=False, prefix="faculty", add_dims=True, add_variant=False),
    "exif, no sharpening": dict(shape="square", keep_meta=True, sharpen=False),
    "background": BG,
    "extend ai": dict(shape="landscape", extend=True, extend_top=30, extend_side=40),
    "extend plain": dict(shape="hero", extend=True, extend_fill="plain", extend_color="0a0", extend_side=50),
}


def expected(c, item, draft: dict, box=None) -> core.Output:
    """The same photo straight through core.py."""
    ai.clear_caches()
    s = m.to_settings(m.Draft(**draft), True)
    path = state(c).item(item["id"]).path
    return core.make_crop(path, item["name"], s, core.base_name(item["name"], s), box, item["bytes"],
                          options.mask_fn_for(s), "check", options.extend_fn_for(s),
                          core.load(path, draft=render.WORK_DRAFT))


@pytest.mark.parametrize("name", CASES)
def test_same_bytes_as_core(c, item, name):
    draft = CASES[name]
    want = expected(c, item, draft)
    assert want.data, want.note
    got = ok(c.post(f"/api/items/{item['id']}/render", json={"settings": draft}))
    assert c.get(got["image_url"]).content == want.data
    down = c.get(got["download_url"])
    assert down.content == want.data and down.headers["content-type"] == want.mime
    assert want.filename in down.headers["content-disposition"]
    assert (got["filename"], got["status"], got["quality"], tuple(got["size"]), got["bytes_out"], got["note"]) == (
        want.filename, want.status, want.quality, want.out_size, want.bytes_out, want.note)
    assert c.get(got["thumb_url"]).content[:2] == b"\xff\xd8"


@pytest.mark.parametrize("draft,box", [
    (dict(shape="profile"), (100, 150, 500, 750)),
    (dict(shape="landscape", extend=True, extend_fill="plain", extend_color="#00FF00", extend_top=50),
     (0, -500, 900, 100)),
    (dict(shape="landscape", extend=True, extend_top=50), (0, -500, 900, 100)),
    (BG, (100, -250, 700, 650)),
])
def test_manual_crops_also_beyond_the_photo(c, item, draft, box):
    url = f"/api/items/{item['id']}"
    ed = ok(c.put(f"{url}/crop", json={"settings": draft, "box": box}))
    assert ed["manual"] and ed["box"] != ed["auto_box"]
    if box[1] < 0:
        assert ed["box"][1] < 0
    want = expected(c, item, draft, tuple(ed["box"]))
    got = ok(c.post(f"{url}/render", json={"settings": draft}))
    data = c.get(got["image_url"]).content
    assert data == want.data and got["manual"]
    if draft.get("extend_fill") == "plain":
        r, g, b = Image.open(io.BytesIO(data)).convert("RGB").getpixel((5, 5))
        assert g > 240 and r < 20 and b < 20                             # the offset shows in the result
    back = ok(c.post(f"{url}/crop/step", json={"settings": draft, "action": "reset"}))
    assert not back["manual"] and back["box"] == back["auto_box"]


def test_a_changed_crop_gets_a_new_address(c, item):
    ctx, url = {"settings": {"shape": "square"}}, f"/api/items/{item['id']}"
    first = ok(c.post(f"{url}/render", json=ctx))
    ok(c.post(f"{url}/crop/step", json={**ctx, "action": "in"}))
    second = ok(c.post(f"{url}/render", json=ctx))
    assert first["image_url"] != second["image_url"]
    assert c.get(first["image_url"]).content != c.get(second["image_url"]).content
    ok(c.post(f"{url}/crop/step", json={**ctx, "action": "reset"}))


def test_pictures_survive_clearing_the_cache(c, item):
    got = ok(c.post(f"/api/items/{item['id']}/render", json={"settings": {"shape": "square"}}))
    before = c.get(got["image_url"]).content
    ok(c.post("/api/system/clear-cache"))
    assert c.get(got["image_url"]).content == before


def test_background_needs_a_yes(c, item):
    s = m.to_settings(m.Draft(shape="profile", replace_background=True), True)
    assert not s.white_bg
    assert m.to_settings(m.Draft(**BG), True).white_bg
    assert not m.to_settings(m.Draft(**{**BG, "shape": "square"}), True).white_bg          # profile only
    assert not m.to_settings(m.Draft(**BG), False).white_bg


def test_plain_extension_works_without_the_ai_packages():
    s = m.to_settings(m.Draft(shape="hero", extend=True, extend_fill="plain", extend_color="#fff"), False)
    assert s.ai_extend and s.ext_fill == "#FFFFFF"
    assert not m.to_settings(m.Draft(shape="hero", extend=True), False).ai_extend


def test_portrait_limits_and_disabled_settings(c):
    s = m.to_settings(m.Draft(shape="profile", extend=True, extend_side=50, extend_bottom=50), True)
    assert (s.ext_side, s.ext_bottom) == (0.15, 0.10)
    r = ok(c.post("/api/settings/resolve", json={"fmt": "png", "shape": "full"}))
    assert not r["enabled"]["quality"] and not r["enabled"]["crop"] and r["cap_kb"] == 0
    assert "No cropping" in r["size_caption"]


def test_custom_size_is_ratio_or_pixels_never_both(c):
    both = {"by": "pixels", "width": 100, "height": 100, "max_width": 500}
    assert c.post("/api/settings/resolve", json={"shape": "custom", "custom_size": both}).status_code == 422


def test_transparent_png_with_shape_none(c):
    item = upload(c, ("logo.png", photo("PNG", w=300, h=300, mode="RGBA")))[-1]
    got = ok(c.post(f"/api/items/{item['id']}/render", json={}))
    assert Image.open(io.BytesIO(c.get(got["image_url"]).content)).mode == "RGBA"
    assert c.get(got["before_url"]).status_code == 200
    c.delete(f"/api/items/{item['id']}")


@pytest.mark.parametrize("ext,fmt", [("heic", "HEIF"), ("avif", "AVIF"), ("webp", "WEBP"), ("tif", "TIFF"),
                                     ("bmp", "BMP"), ("gif", "GIF")])
def test_input_formats(c, ext, fmt):
    item = upload(c, (f"in.{ext}", photo(fmt, w=128, h=160)))[-1]
    assert item["size"] == [128, 160], item["error"]
    assert ok(c.post(f"/api/items/{item['id']}/render", json={}))["status"] == "ok"
    c.delete(f"/api/items/{item['id']}")


def test_low_quality_and_over_cap_are_explained(c, item):
    r = ok(c.post(f"/api/items/{item['id']}/render", json={"settings": dict(shape="profile", cap_kb=1)}))
    assert r["status"] == "over cap" and "could not reach 1 KB" in r["note"]


def test_eyedropper(c):
    buf = io.BytesIO()
    Image.fromarray(np.full((100, 100, 3), (10, 200, 30), np.uint8)).save(buf, "PNG")
    n = len(ok(c.get("/api/items")))
    ref = ok(c.post("/api/color/reference", files={"file": ("t.png", buf.getvalue())}))
    assert ok(c.post("/api/color/sample", json={"item_id": ref["id"], "x": 1, "y": 0.5}))["color"] == "#0AC81E"
    assert len(ok(c.get("/api/items"))) == n                              # a reference is not a photo on the page


def test_process_duplicates_zip_and_report(c):
    c.delete("/api/items")
    a, b = photo(w=200, h=300), photo(w=100, h=150, seed=2)
    items = upload(c, ("Jane.jpg", a), ("jane.JPG", a), ("Jane.png", b), ("Jane 2.jpg", photo(w=90, h=90)),
                   ("broken.jpg", b"not a photo"))
    ctx = {"settings": {"shape": "square"}, "choices": {"jane": "all"}}
    p = ok(c.post("/api/upload/process", json=ctx))
    assert finish(c, p["job"])["job"]["done"] == 3
    assert [x["note"] for x in p["skipped"]] == ["duplicate of Jane.jpg"]
    assert [x["name"] for x in p["unreadable"]] == ["broken.jpg"]
    assert p["conflicts"][0]["choice"] == "all"
    assert p["left_out"] == [items[1]["id"]]                                # the exact copy; the page hides it
    assert c.post(f"/api/items/{items[1]['id']}/render", json=ctx).json()["code"] == "left_out"

    history.clear()
    url = finish(c, ok(c.post("/api/exports/zip", json=ctx)))["file_url"]
    assert history.stats()[0] == 0                                        # recorded when it is downloaded
    names = zipfile.ZipFile(io.BytesIO(c.get(url).content)).namelist()
    assert sorted(names) == ["square/jane-2-square.webp", "square/jane-3-square.webp", "square/jane-square.webp"]
    c.get(url)
    assert history.stats()[0] == 3

    csv = c.get(finish(c, ok(c.post("/api/exports/report", json=ctx)))["file_url"]).content.decode("utf-8-sig")
    assert csv.splitlines()[0] == ("source,output,variant,source_dimensions,output_dimensions,source_kb,output_kb,"
                                   "saved_pct,quality,crop,status,note")
    assert len(csv.splitlines()) == 1 + 3 + 1

    keep = {**ctx, "choices": {"jane": items[2]["id"]}}
    p = ok(c.post("/api/upload/process", json=keep))
    assert finish(c, p["job"])["job"]["done"] == 2                          # Jane.png and Jane 2.jpg
    assert p["left_out"] == [items[0]["id"], items[1]["id"]]


def test_save_download_and_seen_marks(c):
    c.delete("/api/items")
    history.clear()
    item = upload(c, ("Bob.jpg", photo(w=200, h=300, seed=5)))[0]
    ctx = {"settings": {"shape": "square"}}
    saved = ok(c.post(f"/api/items/{item['id']}/save", json=ctx))
    file = OUTPUT_DIR / "square" / "bob-square.webp"
    assert file.exists() and saved["path"].endswith("square/bob-square.webp")
    got = ok(c.post(f"/api/items/{item['id']}/render", json=ctx))
    assert file.read_bytes() == c.get(got["image_url"]).content
    assert got["seen"] is None                                            # not for work of this launch
    c.get(got["download_url"])
    c.get(got["download_url"])
    assert history.stats()[0] == 2                                        # one save, one download
    with client() as later:
        again = upload(later, ("Bob.jpg", photo(w=200, h=300, seed=5)))[0]
        r = ok(later.post(f"/api/items/{again['id']}/render", json=ctx))
        assert "previously processed" in r["seen"]
