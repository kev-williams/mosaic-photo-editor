"""Logic shared by the interfaces: options, saved crops, names, batches."""
import json
import threading
from dataclasses import replace

import pytest
from helpers import photo

from mosaic import adjustments, batch, core, options, render, sources
from mosaic.paths import write_bytes


@pytest.mark.parametrize("typed,colour", [("#abc", "#AABBCC"), ("f2f2f2", "#F2F2F2"), (" #C8343E ", "#C8343E"),
                                          ("#12", None), ("red", None), ("#12345G", None), ("", None)])
def test_hex(typed, colour):
    assert options.norm_hex(typed) == colour


def test_custom_sizes():
    r = options.custom_by_ratio(4, 5, 1200, "Team Page")
    assert (r.slug, r.ratio, r.max_size) == ("team-page", (4, 5), (1200, 1500))
    p = options.custom_by_pixels(1200, 1500, "")
    assert (p.slug, p.ratio, p.max_size) == ("custom", (4, 5), (1200, 1500))


def test_saved_crops_keep_their_file_format(tmp_path):
    file = tmp_path / "crop-adjustments.json"
    old = {"/photos/Jane | 1.jpg|4000x6000|2:3": [100, 200, 2100, 3200]}
    file.write_text(json.dumps(old))
    store = adjustments.Store(file)
    key = adjustments.adj_key("/photos/Jane | 1.jpg", (4000, 6000), (2, 3))
    assert store.get(key) == (100, 200, 2100, 3200)
    store.set("dropped-photo|10x10|1:1", (0, 0, 10, 10))
    store.set("/b.jpg|10x10|1:1", (0, 0, 10, 10))
    assert json.loads(file.read_text()) == {**old, "/b.jpg|10x10|1:1": [0, 0, 10, 10]}


def test_steps_move_and_zoom():
    box, size = (300, 300, 700, 900), (1200, 1600)
    up = adjustments.step(box, "more", size, (2, 3), 0)
    assert up == [300, 288, 700, 888]                                  # 2% of the crop height
    assert adjustments.step(box, "right", size, (2, 3), 0)[0] == 312
    closer = adjustments.step(box, "in", size, (2, 3), 0)
    assert closer[2] - closer[0] == 384
    with pytest.raises(ValueError):
        adjustments.step(box, "sideways", size, (2, 3), 0)


def src(i, name, size=(10, 10)):
    return core.Source(str(i), name, i * 100, size)


def test_keep_all_never_reuses_another_photos_name():
    """Jane.jpg + Jane.png used to give jane-2, the name "Jane 2.jpg" already had."""
    photos = [src(1, "Jane.jpg", (20, 20)), src(2, "Jane.png"), src(3, "Jane 2.jpg"), src(4, "jane.webp", (5, 5))]
    conflicts = core.find_duplicates(photos, core.Settings())
    taken = core.names_in_use(photos)
    for c in conflicts:
        core.apply_choice(c, "all", taken)
    assert [x.base for x in photos] == ["jane", "jane-3", "jane-2", "jane-4"]


def test_preview_and_output_frame_a_face_alike(tmp_path, monkeypatch):
    """Both must look for the face in the same decode: a detector's answer changes a little with size."""
    seen = []

    def detect(img):
        seen.append(img.size)
        wobble = (img.width % 97) / 1000
        w, h = img.size
        return w * (.4 + wobble), h * .25, w * .2, h * .18, h * .33
    monkeypatch.setattr(core, "detect_face", detect)
    p = tmp_path / "a.jpg"
    p.write_bytes(photo(w=3000, h=4000))
    s = core.Settings()
    _, auto, _ = render.preview_item(str(p), (3000, 4000), s, None, "k")
    out = core.make_crop(str(p), "a.jpg", s, "a")
    assert seen[0] == seen[1]
    assert auto == out.crop_box


def test_half_written_files_never_get_their_name(tmp_path, monkeypatch):
    target = tmp_path / "x" / "a.webp"
    write_bytes(target, b"done")
    assert target.read_bytes() == b"done"

    def full(*_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr("mosaic.paths.os.replace", full)
    with pytest.raises(OSError):
        write_bytes(tmp_path / "x" / "b.webp", b"half")
    assert [p.name for p in target.parent.iterdir()] == ["a.webp"]


def make_batch(tmp_path, n=6):
    d = tmp_path / "in"
    d.mkdir()
    out = []
    for i in range(n):
        p = d / f"p{i}.jpg"
        p.write_bytes(photo(w=300, h=400, seed=i))
        s = core.Source(str(p), p.name, p.stat().st_size, (300, 400))
        s.base = f"p{i}"
        out.append(s)
    return out


def test_batch_cancel_keeps_finished_files(tmp_path):
    jobs, stop, s = make_batch(tmp_path, 8), threading.Event(), replace(core.Settings(), anchor="center")
    res = batch.run(jobs, s, tmp_path / "out", [], True, {}, {}, "t",
                    lambda n, total, o: stop.set() if n == 2 else None, stop.is_set)
    files = list((tmp_path / "out" / "profile").iterdir())
    assert 2 <= len(files) < 8
    assert len(files) == len(res.outputs) and res.not_started == 8 - len(files)
    assert (tmp_path / "out" / res.report).exists()


def test_batch_reports_a_removed_photo_and_goes_on(tmp_path):
    jobs = make_batch(tmp_path, 3)
    (tmp_path / "in" / "p1.jpg").unlink()
    res = batch.run(jobs, core.Settings(), tmp_path / "out", [], False, {}, {}, "t")
    assert [o.status for o in res.outputs] == ["ok", "error", "ok"]


def test_adjusted_photos_always_run_again(tmp_path):
    jobs, s = make_batch(tmp_path, 2), core.Settings()
    batch.run(jobs, s, tmp_path / "out", [], False, {}, {}, "t")
    folder = tmp_path / "out" / "profile"
    assert batch.plan(jobs, s, folder, {})[0] == []
    store = {adjustments.adj_key(jobs[1].id, (300, 400), (2, 3)): [0, 0, 200, 300]}
    assert batch.plan(jobs, s, folder, store)[0] == [jobs[1]]


def test_paths_as_people_paste_them():
    assert sources.normalize_path("'/a/b c/'") == "/a/b c"
    assert sources.normalize_path("/a/b\\ c") == "/a/b c"
    assert sources.normalize_path("file:///a/b%20c") == "/a/b c"


def test_transparent_png_before_view(tmp_path):
    p = tmp_path / "t.png"
    p.write_bytes(photo("PNG", w=200, h=200, mode="RGBA"))
    s = core.Settings(crop=core.NO_CROP)
    assert render.before_image(core.load(str(p))[0], (200, 200), s, (0, 0, 200, 200))[:2] == b"\xff\xd8"
