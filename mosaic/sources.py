"""Finding photos on disk: folder listings, read errors in plain words, recent folders."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote

from . import core
from .paths import INPUT_DIR, OUTPUT_DIR, RECENT_FILE, RECENT_OUT_FILE, read_json, write_json

RECENT_KEEP = 8


def is_photo(p: Path) -> bool:
    return p.suffix.lower() in core.INPUT_EXTS and not p.name.startswith(".")


def photos_in(folder: str | Path) -> list[str]:
    """Photos directly inside a folder."""
    try:
        return sorted(str(p) for p in Path(folder).iterdir() if is_photo(p) and p.is_file())
    except OSError:
        return []


def batch_photos(in_dir: Path, out_dir: Path, recursive: bool) -> list[Path]:
    """Photos in the origin folder, leaving out the destination folder when it lies inside it."""
    pattern = in_dir.rglob("*") if recursive else in_dir.glob("*")
    return sorted(p for p in pattern if is_photo(p) and p.is_file() and out_dir not in p.parents)


def explain_read_error(e: Exception) -> str:
    msg = f"{type(e).__name__}: {e}"
    errno = getattr(e, "errno", None)
    if isinstance(e, PermissionError) or errno in (1, 13):
        return ("macOS blocked access (privacy permission). Allow it in System Settings > Privacy & Security > "
                f"Files and Folders, then try again. [{msg}]")
    if errno in (11, 35) or "deadlock" in str(e).lower() or "timed out" in str(e).lower():
        return ("file is in iCloud/OneDrive but not downloaded to this Mac. In Finder, right-click the folder > "
                f"Download Now. [{msg}]")
    if type(e).__name__ == "UnidentifiedImageError":
        return f"not a supported image, or the file is damaged. [{msg}]"
    return msg


def probe_info(path: str):
    """(dimensions, error) - reads the header and the first bytes so access problems show up here."""
    try:
        with open(path, "rb") as fh:
            fh.read(1024)
        return core.probe(path), ""
    except Exception as e:
        return None, explain_read_error(e)


def normalize_path(raw: str) -> str:
    """Accept paths as copied from Finder, dragged into Terminal (escaped spaces) or quoted."""
    p = raw.strip().strip("'\"").replace("\\ ", " ")
    if p.startswith("file://"):
        p = unquote(p[7:])
    return os.path.expanduser(p).rstrip("/") or "/"


def short_path(p: str) -> str:
    home = str(Path.home())
    return "~" + p[len(home):] if p == home or p.startswith(home + "/") else p


def folder_label(p: str) -> str:
    """'Shoot  ·  ~/Pictures/Mosaic Photo-Editor/Input': folder name first, so long paths stay readable."""
    q = Path(p)
    return f"{q.name or p}  ·  {short_path(str(q.parent))}" if q.name else p


def default_destination(in_dir: Path) -> Path:
    return OUTPUT_DIR / (in_dir.name if in_dir != INPUT_DIR else "Batch")


# --------------------------------------------------------------------------- recent folders
def _remember(file: Path, path: str) -> None:
    write_json(file, ([path] + [p for p in read_json(file, []) if p != path])[:RECENT_KEEP])


def recent_origins() -> list[str]:
    return read_json(RECENT_FILE, [])[:RECENT_KEEP]


def recent_destinations() -> list[str]:
    return read_json(RECENT_OUT_FILE, [])[:RECENT_KEEP]


def remember_origin(path: str) -> None:
    _remember(RECENT_FILE, path)


def remember_destination(path: str) -> None:
    _remember(RECENT_OUT_FILE, path)
