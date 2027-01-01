"""Colours survive conversion, and losses are reported. Test pictures are generated."""
import io
import struct

import numpy as np
import pytest
from helpers import image, rainbow
from PIL import Image, ImageCms

from mosaic import core, quality

SWATCHES = [(200, 30, 40), (30, 150, 60), (40, 60, 190), (230, 190, 40), (220, 170, 140), (128, 128, 128)]
SRGB = ImageCms.createProfile("sRGB")
FULL = core.Settings(crop=core.NO_CROP, crop_cap_kb=0, quality=95, sharpen=False)


def swatches() -> Image.Image:
    img = Image.new("RGB", (600, 400))
    for i, c in enumerate(SWATCHES):
        img.paste(c, (i % 3 * 200, i // 3 * 200, i % 3 * 200 + 200, i // 3 * 200 + 200))
    return img


def colours(img) -> list:
    img = img.convert("RGB")
    return [img.getpixel((i % 3 * 200 + 100, i // 3 * 200 + 100)) for i in range(6)]


def close(img, limit=4) -> bool:
    return all(abs(a - b) <= limit for got, want in zip(colours(img), SWATCHES) for a, b in zip(got, want))


def in_adobe(img) -> Image.Image:
    return ImageCms.profileToProfile(img, SRGB, ImageCms.ImageCmsProfile(io.BytesIO(quality.adobe_rgb())),
                                     renderingIntent=1)


def saved(img, fmt="JPEG", **kw) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt, **({"quality": 98, "subsampling": 0} if fmt == "JPEG" else {}), **kw)
    return buf.getvalue()


def camera_exif(index: bytes) -> bytes:
    """Colour space 'uncalibrated' plus the interoperability index, laid out as cameras write it."""
    def entry(tag, kind, n, value):
        return struct.pack(">HHI", tag, kind, n) + value
    main = struct.pack(">H", 1) + entry(0x8769, 4, 1, struct.pack(">I", 26)) + b"\0" * 4
    exif = (struct.pack(">H", 2) + entry(0xA001, 3, 1, struct.pack(">HH", 0xFFFF, 0))
            + entry(0xA005, 4, 1, struct.pack(">I", 56)) + b"\0" * 4)
    return b"Exif\0\0MM\0*" + struct.pack(">I", 8) + main + exif + struct.pack(">H", 1) + entry(
        1, 2, 4, index + b"\0") + b"\0" * 4


def convert(data: bytes, s=FULL, **kw) -> core.Output:
    o = core.make_crop(data, "a.jpg", s, "a", **kw)
    assert o.data, o.note
    return o


def result(o) -> Image.Image:
    return Image.open(io.BytesIO(o.data))


@pytest.mark.parametrize("fmt", ["webp", "jpeg", "png"])
@pytest.mark.parametrize("marked", ["profile", "exif"])
def test_adobe_rgb_keeps_its_colours(fmt, marked):
    how = {"icc_profile": quality.adobe_rgb()} if marked == "profile" else {"exif": camera_exif(b"R03")}
    o = convert(saved(in_adobe(swatches()), **how), core.replace(FULL, fmt=fmt))
    assert close(result(o)), colours(result(o))
    assert fmt == "webp" or not o.warning       # WebP halves colour resolution, which hard edges like these show


def test_unsure_colours_are_reported():
    assert quality.UNSTATED in convert(saved(swatches(), exif=camera_exif(b"XXX"))).warning
    assert quality.GUESSED in convert(saved(swatches(), "PNG", icc_profile=b"broken" * 50)).warning
    o = convert(saved(swatches().convert("CMYK")))
    assert quality.CMYK in o.warning and quality.CMYK in o.note
    assert not convert(saved(swatches())).warning


def test_colours_beyond_srgb_are_reported():
    o = convert(saved(Image.new("RGB", (600, 400), (0, 255, 0)), icc_profile=quality.adobe_rgb()))
    assert "less vivid" in o.warning


def test_normal_quality_passes_and_heavy_compression_is_reported():
    detailed = image(1200, 900).effect_spread(6)
    s = core.replace(FULL, quality=82)
    assert not convert(saved(detailed), core.replace(s, fmt="png")).warning
    assert not convert(saved(image(1200, 900)), s).warning
    small = convert(saved(detailed), core.replace(s, crop_cap_kb=30))
    assert small.quality < core.LOW_QUALITY and "size cap lowered quality" in small.warning
    assert "compared with the original" in convert(saved(detailed), core.replace(s, quality=10)).warning
    assert "256 colours" in convert(saved(rainbow()), core.replace(s, fmt="gif")).warning


def test_a_wrong_conversion_would_be_caught(monkeypatch):
    """The check reads the original with its own profile, so it notices when the engine gets colours wrong."""
    monkeypatch.setattr(core, "to_srgb", lambda img, icc: (img, None))
    assert convert(saved(in_adobe(swatches()), icc_profile=quality.adobe_rgb())).warning


def test_tight_crops_are_not_false_alarms():
    data = saved(image(1500, 1100).effect_spread(3))
    for box in ((403.5, 211.2, 803.5, 477.9), (10, 10, 310, 210), (600, 300, 1500, 900)):
        s = core.replace(FULL, crop=core.CROP_PRESETS[1], fmt="png", sharpen=True)
        assert not convert(data, s, manual_box=box).warning


def test_jpeg_keeps_full_colour_when_it_fits():
    data, s = saved(image()), core.replace(FULL, fmt="jpeg", quality=82)
    free = convert(data, s)
    assert result(free).layer[0][1:3] == (1, 1)                    # 4:4:4
    tight = convert(data, core.replace(s, crop_cap_kb=free.bytes_out // 1024 - 1))
    assert tight.quality == 82 and tight.status == "ok"            # colour resolution goes before quality
    assert result(tight).layer[0][1:3] == (2, 2)


def _extended(photo, glow, pads=(120, 60, 60, 0)):
    """What the extender makes of `photo` when the AI paints its new areas `glow` levels too light."""
    import cv2

    from mosaic import ai
    top, left, right, bottom = pads
    made = cv2.copyMakeBorder(photo, top, bottom, left, right, cv2.BORDER_REPLICATE).astype(np.float32) + glow
    return ai._smooth_edges(made, photo, pads)


@pytest.mark.parametrize("light", ["flat", "to the side", "from above"])
def test_extended_backdrop_has_no_band_or_seam(light):
    y, x = np.mgrid[0:400, 0:500].astype(np.float32)
    level = {"flat": 180 + 0 * x, "to the side": 120 + 0.16 * x, "from above": 120 + 0.2 * y}[light]
    photo = np.repeat(level[..., None], 3, 2).astype(np.uint8)
    photo[150:, 180:320] = (190, 140, 120)                                      # a person
    out = _extended(photo, glow=9)
    assert np.array_equal(out[120:, 60:560], photo)                             # the photo itself is kept
    whole = out[:, 70:200].mean(2)
    assert np.abs(whole[:112] - whole[121]).max() < 2.5                         # no band above it
    for a, b in ((out[120:, 57], out[120:, 60]), (out[120:, 562], out[120:, 559]), (out[117], out[120])):
        assert np.abs(a - b).max() < 3                                          # no seam on any side


def test_extender_keeps_what_is_not_backdrop():
    """Hair that the AI continued above the photo is not wiped out or tinted close to the edge."""
    from mosaic import ai
    photo = np.full((300, 400, 3), 180, np.uint8)
    photo[:, 180:220] = 40
    made = np.full((400, 400, 3), 189, np.float32)
    made[60:100, 180:220] = 40
    made[100:] = photo
    out = ai._smooth_edges(made, photo, (100, 0, 0, 0))
    assert abs(out[96, 200].mean() - 40) < 12
    assert abs(out[96, 100].mean() - 180) < 2


def test_extended_clothing_starts_without_a_line():
    """Below a portrait: a patterned shirt between two strips of backdrop."""
    from mosaic import ai
    rng = np.random.default_rng(1)
    photo = np.full((300, 400, 3), 120, np.uint8)
    photo[:, 60:340] = np.where(rng.random((300, 280, 1)) < 0.3, 235, 170)
    made = np.concatenate([photo, photo[::-1][:120]]).astype(np.float32)
    out = ai._smooth_edges(made, photo, (0, 0, 0, 120))
    for part in (slice(5, 50), slice(80, 320), slice(350, 395)):
        assert abs(out[301:306, part].mean() - photo[-5:, part].mean()) < 4
