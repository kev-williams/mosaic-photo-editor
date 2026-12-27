"""Pictures for the interface: before view, batch previews, thumbnails, labels.
Nothing is cached here; the API keeps these results."""
from __future__ import annotations

import io

from PIL import Image

from . import core
from .core import Output, Settings, Source
from .options import extend_fn_for, fill_pads, mask_fn_for

EDIT_MAX = (760, 600)    # px, crop editor canvas at most (it scales down to fit its column)
WORK_DRAFT = 2400        # px, decode size used while editing (enough for every preset)
THUMB_SIZE = (240, 360)
WARN_TEXT = {"needs headroom": "Too little space above the head",
             "check hair": "Check the hair at the top edge",
             "AI error": "AI could not run"}


def flatten(img: Image.Image, color=(255, 255, 255)) -> Image.Image:
    """RGB copy; transparent areas show `color` (JPEG has no transparency)."""
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, color)
        bg.paste(img, mask=img.getchannel("A"))
        return bg
    return img.convert("RGB")


def jpeg(img: Image.Image, quality: int) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def friendly_label(label: str) -> tuple[str, bool]:
    """(text for a thumbnail, needs attention). Problems are spelled out in plain words."""
    problems = [text for token, text in WARN_TEXT.items() if token in label]
    if problems:
        return "; ".join(problems), True
    return label.replace("no face, top", "no face found"), False


def before_image(img: Image.Image, full, s: Settings, box) -> bytes:
    """The same crop without background replacement or AI (extension areas as a checkerboard),
    for the before / after comparison."""
    k = img.width / full[0]
    target = core.scaled_size((box[2] - box[0], box[3] - box[1]), s.crop.max_size)
    out = core.render_crop(img, tuple(v * k for v in box), s, target, False, effects=False, fill="checker")
    return jpeg(flatten(out), 90)


def thumbnail(data: bytes, size: int = 360, background: str = "#FFF1E9") -> bytes:
    """Small JPEG of a finished file (output files can be large)."""
    img = Image.open(io.BytesIO(data))
    img.thumbnail((size, size), Image.LANCZOS)
    return jpeg(flatten(img, background), 82)


def preview_item(path: str, dims, s: Settings, box, key: str, mask_fn=None, extend_fn=None):
    """Fast preview from a reduced decode. Returns (thumb JPEG, auto_box, label); boxes in full-size pixels.
    Decodes like core.make_crop does, so the preview frames a face exactly like the converted file."""
    img, _, _ = core.load(path, draft=core.DETECT_SIZE)
    k = img.width / dims[0]
    pad = fill_pads(dims, s)
    auto, label = core.auto_frame(img, dims, s, pad)
    use = core.fit_ratio(box, s.crop.ratio, dims, pad) if box else auto
    boxk = tuple(v * k for v in use)
    try:
        if s.ai_extend and not s.white_bg and core.top_edge_busy(img, boxk):
            label += ", check hair"
        thumb = core.render_crop(img, boxk, s, THUMB_SIZE, False, mask_fn or mask_fn_for(s), key,
                                 extend_fn or extend_fn_for(s))
    except Exception as e:                       # AI not available: show the plain crop and say why
        thumb = core.render_crop(img, boxk, s, THUMB_SIZE, effects=False, fill="checker")
        label += f", AI error: {e}"
    return jpeg(thumb, 85), auto, label


def history_row(session: str, action: str, src: Source, fp: str, o: Output, s: Settings,
                path: str | None = None) -> dict:
    w, h = src.dims or (None, None)
    ow, oh = o.out_size or (None, None)
    return dict(session=session, action=action, source_name=src.filename, source_fp=fp, source_bytes=src.nbytes,
                source_width=w, source_height=h, spec=s.spec, output_name=o.filename, output_format=s.fmt,
                output_width=ow, output_height=oh, output_bytes=o.bytes_out, quality=o.quality, crop=o.crop,
                output_path=path)
