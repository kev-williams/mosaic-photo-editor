"""Colour checks: which colour space a photo is in, and how a finished file compares with the original.

Colours are compared in Lab, where a distance of about 2 is the smallest difference people notice side by side.
The limits below were set on portraits, crowds, a poster and stage photos: WebP and JPEG at quality 82 pass,
files pushed to quality 40-55 and most GIFs don't."""
from __future__ import annotations

import io
import struct
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageCms

REFERENCE = "mosaic_reference"      # Image.info keys, set by core.load
COLOUR_NOTE = "mosaic_colour_note"
REFERENCE_SIZE = 768                # px, copy of the original kept for the comparison
COLOUR_SHIFT = 3.5                  # colour distance in the worst 1% of the picture, over small areas
COLOUR_MEAN = 2.0                   # colour distance over the whole picture
ORIGINAL_SHIFT = 4.0                # the same against the original photo, where crop edges differ a little anyway
DETAIL = 0.85                       # structural similarity in the weakest 5% of the picture (1 = identical)

GUESSED = "the photo's colour profile can't be read, so its colours may be wrong"
UNSTATED = "the photo doesn't say which colour space it uses, so check its colours"
CMYK = "the photo is in print colours (CMYK) without a colour profile, so its colours are an estimate"
_FLAGS = ImageCms.Flags.BLACKPOINTCOMPENSATION


@lru_cache(maxsize=1)
def adobe_rgb() -> bytes:
    """Colour profile with the published Adobe RGB (1998) primaries and gamma. Cameras set to Adobe RGB often
    say so in EXIF only, without embedding a profile."""
    def fixed(*values):
        return b"".join(struct.pack(">i", round(v * 65536)) for v in values)

    def xyz(*values):
        return b"XYZ \0\0\0\0" + fixed(*values)

    name = b"Adobe RGB compatible\0"
    curve = b"curv\0\0\0\0" + struct.pack(">IH", 1, 563) + b"\0\0"
    tags = [(b"desc", b"desc\0\0\0\0" + struct.pack(">I", len(name)) + name + b"\0" * 78),
            (b"cprt", b"text\0\0\0\0No copyright\0"), (b"wtpt", xyz(0.9642, 1.0, 0.8249)),
            (b"rXYZ", xyz(0.60974, 0.31111, 0.01947)), (b"gXYZ", xyz(0.20528, 0.62567, 0.06087)),
            (b"bXYZ", xyz(0.14919, 0.06322, 0.74457)), (b"rTRC", curve), (b"gTRC", curve), (b"bTRC", curve)]
    table, body, start = struct.pack(">I", len(tags)), b"", 132 + 12 * len(tags)
    for tag, data in tags:
        table += tag + struct.pack(">II", start + len(body), len(data))
        body += data + b"\0" * (-len(data) % 4)
    head = struct.pack(">I4sI4s4s4s", start + len(body), b"\0" * 4, 0x02100000, b"mntr", b"RGB ", b"XYZ ")
    head += struct.pack(">6H", 2026, 1, 1, 0, 0, 0) + b"acsp" + b"\0" * 28 + fixed(0.9642, 1.0, 0.8249)
    return head.ljust(128, b"\0") + table + body


def exif_space(exif: Image.Exif) -> str:
    """'adobe', 'unstated' or '' (sRGB, or nothing said) from the EXIF colour tags."""
    try:
        index = str(exif.get_ifd(0xA005).get(1, "")).strip("\0 ")
        if index == "R03":
            return "adobe"
        return "unstated" if exif.get_ifd(0x8769).get(0xA001) == 0xFFFF else ""
    except Exception:                                    # damaged EXIF
        return ""


def reference(img: Image.Image, icc: bytes | None):
    """Small copy of the original pixels in their own colour space, kept for compare(). None when it can't be
    compared this way (transparent photos)."""
    if img.mode not in ("RGB", "CMYK", "L"):
        return None
    k = min(1.0, REFERENCE_SIZE / max(img.size))
    size = (max(1, round(img.width * k)), max(1, round(img.height * k)))
    return (img.resize(size, Image.BOX) if k < 1 else img.copy()), icc


@lru_cache(maxsize=8)
def _to_lab(icc: bytes | None, mode: str):
    source = ImageCms.ImageCmsProfile(io.BytesIO(icc) if icc else ImageCms.createProfile("sRGB"))
    return ImageCms.buildTransform(source, ImageCms.ImageCmsProfile(ImageCms.createProfile("LAB", 5000)), mode, "LAB",
                                   ImageCms.Intent.RELATIVE_COLORIMETRIC, _FLAGS)


def _lab(img: Image.Image, icc: bytes | None) -> np.ndarray:
    if img.mode == "L" and not icc:
        img = img.convert("RGB")
    a = np.asarray(ImageCms.applyTransform(img, _to_lab(icc, img.mode)))
    light = a[..., :1].astype(np.float32) * (100 / 255)
    return np.concatenate([light, a[..., 1:].astype(np.int8).astype(np.float32)], axis=2)


def _distance(a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    d = np.linalg.norm(a - b, axis=2)
    return float(d.mean()), float(np.percentile(d, 99))


def _similarity(a: np.ndarray, b: np.ndarray) -> float:
    """Structural similarity (SSIM) of the lightness, in the weakest 5% of the picture."""
    a, b = (cv2.cvtColor(x, cv2.COLOR_RGB2GRAY).astype(np.float32) for x in (a, b))

    def blur(x):
        return cv2.GaussianBlur(x, (11, 11), 1.5)
    ma, mb = blur(a), blur(b)
    va, vb, both = blur(a * a) - ma * ma, blur(b * b) - mb * mb, blur(a * b) - ma * mb
    s = ((2 * ma * mb + 6.5) * (2 * both + 58.5)) / ((ma * ma + mb * mb + 6.5) * (va + vb + 58.5))
    h, w = s.shape
    return float(np.percentile(cv2.resize(s, (max(1, w // 16), max(1, h // 16)), interpolation=cv2.INTER_AREA), 5))


def flat(img: Image.Image) -> Image.Image:
    """RGB copy on white, as a page shows a transparent picture."""
    if img.mode == "RGB":
        return img
    img = img.convert("RGBA")
    bg = Image.new("RGB", img.size, "white")
    bg.paste(img, mask=img.getchannel("A"))
    return bg


def encoding_loss(made: Image.Image, saved: Image.Image) -> list[str]:
    """What saving did to the picture: `made` is what was encoded, `saved` is the file read back."""
    a, b = np.asarray(flat(made)), np.asarray(flat(saved))
    size = (max(1, a.shape[1] // 8), max(1, a.shape[0] // 8))
    mean, worst = _distance(*(cv2.cvtColor(cv2.resize(x, size, interpolation=cv2.INTER_AREA).astype(np.float32) / 255,
                                           cv2.COLOR_RGB2LAB) for x in (a, b)))
    out = []
    if worst > COLOUR_SHIFT or mean > COLOUR_MEAN:
        out.append("some colours shift")
    if _similarity(a, b) < DETAIL:
        out.append("fine detail is lost")
    return out


def differs_from_original(ref, box, saved: Image.Image) -> bool:
    """True when the finished file's colours differ from the original photo's, read with the photo's own colour
    profile. `box` is the crop as shares of the photo (0-1) and must lie inside it."""
    img, icc = ref
    shape = saved.height / saved.width
    small, grid = (256, max(1, round(256 * shape))), (8, max(1, round(8 * shape)))
    area = (box[0] * img.width, box[1] * img.height, box[2] * img.width, box[3] * img.height)
    # averaged over large areas, in Lab: colour only, not edges
    mean, worst = _distance(*(cv2.resize(x, grid, interpolation=cv2.INTER_AREA) for x in (
        _lab(img.resize(small, Image.BOX, box=area), icc), _lab(flat(saved).resize(small, Image.BOX), None))))
    return mean > COLOUR_MEAN or worst > ORIGINAL_SHIFT
