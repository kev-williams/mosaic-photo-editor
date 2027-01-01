"""Turning choices in the interface into core.Settings. No interface code."""
from __future__ import annotations

import math
import re

import numpy as np
from PIL import Image

from . import ai, core
from .core import CROP_PRESETS, NO_CROP, CropPreset, Settings

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")
CUSTOM_CAP_KB = 200
FORMAT_HELP = {"webp": "WebP: smallest files, best for websites.",
               "jpeg": "JPEG: for email, social media, print and older systems.",
               "png": "PNG: lossless and much larger for photos. Best for graphics.",
               "gif": "GIF: 256 colours only, photos will look grainy."}


def norm_hex(v: str) -> str | None:
    """'#abc', 'abc' or 'AABBCC' -> '#AABBCC'; None when it isn't a hex colour."""
    v = v.strip()
    if not HEX_RE.match(v):
        return None
    v = v.lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    return "#" + v.upper()


def mean_color(img: Image.Image, x: int, y: int) -> str:
    """Eyedropper: average of the 5 x 5 pixels around a point."""
    patch = np.asarray(img)[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3).mean(0)
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in patch)


# --------------------------------------------------------------------------- shapes
def preset(slug: str) -> CropPreset:
    return next(p for p in CROP_PRESETS if p.slug == slug)


def whole_photo(longest: int) -> CropPreset:
    return CropPreset(NO_CROP.name, NO_CROP.slug, None, (longest, longest), NO_CROP.cap_kb)


def custom_by_ratio(w: int, h: int, max_width: int, label: str) -> CropPreset:
    return CropPreset("Custom", core.slugify(label) or "custom", (w, h),
                      (max_width, max(1, round(max_width * h / w))), CUSTOM_CAP_KB)


def custom_by_pixels(width: int, height: int, label: str) -> CropPreset:
    g = math.gcd(width, height)
    return CropPreset("Custom", core.slugify(label) or "custom", (width // g, height // g), (width, height),
                      CUSTOM_CAP_KB)


def is_lossy(fmt: str, lossless: bool) -> bool:
    return fmt == "jpeg" or (fmt == "webp" and not lossless)


# --------------------------------------------------------------------------- what the settings switch on
def mask_fn_for(s: Settings):
    return ai.mask_for if s.white_bg else None


def extend_fn_for(s: Settings):
    return ai.extended if (s.ai_extend and not s.white_bg and not s.ext_fill) else None


def needs_ai(s: Settings) -> bool:
    return bool(mask_fn_for(s) or extend_fn_for(s))


def has_effect(s: Settings) -> bool:
    return bool(s.white_bg or s.ai_extend)


def fill_pads(size, s: Settings):
    """How far crops may go beyond the photo with the current settings."""
    return core.pads(size, s) if has_effect(s) else (0, 0, 0)


def editor_fill(s: Settings) -> str | None:
    """Colour for the area beyond the photo in the editor (None = checkerboard: AI will generate it)."""
    if s.white_bg:
        return s.bg_color
    if s.ai_extend and s.ext_fill:
        return s.ext_fill
    return None


def eye_guide(s: Settings) -> float | None:
    """Where the editor draws the eye line, as a share of the crop height."""
    return core.EYE_Y if (s.crop.slug == "profile" and s.anchor == "face") else None


def progress_note(s: Settings, text: str) -> str:
    """Progress text, saying so when the AI models are still loading (first use after starting)."""
    if needs_ai(s) and ai.warm_state() in ("idle", "loading"):
        return text + "  ·  loading the AI models, the first photo takes a little longer"
    return text
