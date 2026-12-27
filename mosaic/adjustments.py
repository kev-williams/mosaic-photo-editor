"""Hand-made crops: "<path>|<width>x<height>|<shape>" -> [left, top, right, bottom] in full-size pixels.
Those of photos on disk are saved, so they survive restarts. The file format must not change."""
from __future__ import annotations

import threading
from pathlib import Path

from . import core
from .paths import ADJ_FILE, read_json, write_json

NUDGE = 0.02      # move step, share of crop height
ZOOM = 0.96       # zoom-in factor per click
_MOVES = {"more": (0, -1), "less": (0, 1), "left": (-1, 0), "right": (1, 0)}


def adj_key(src_id: str, dims, ratio) -> str:
    shape = f"{ratio[0]}:{ratio[1]}" if ratio else "whole"
    return f"{src_id}|{dims[0]}x{dims[1]}|{shape}"


def load(path: Path = ADJ_FILE) -> dict:
    return read_json(path, {})


def save(store: dict, path: Path = ADJ_FILE) -> None:
    write_json(path, {k: v for k, v in store.items() if k.startswith("/")})


def step(box, action: str, size, ratio, pad) -> list[int]:
    """One click on a move button (more / less headroom, left, right) or zoom button (in, out)."""
    l, t, r, b = box
    w, h = r - l, b - t
    if action in _MOVES:
        dx, dy = (v * NUDGE * h for v in _MOVES[action])
        l, t, r, b = l + dx, t + dy, r + dx, b + dy
    elif action in ("in", "out"):
        f = ZOOM if action == "in" else 1 / ZOOM
        cx, cy = (l + r) / 2, (t + b) / 2
        l, r, t, b = cx - w * f / 2, cx + w * f / 2, cy - h * f / 2, cy + h * f / 2
    else:
        raise ValueError(f"unknown step: {action}")
    return list(core.fit_ratio((l, t, r, b), ratio, size, pad))


class Store:
    """Thread-safe crop adjustments, written to disk on every change."""

    def __init__(self, path: Path = ADJ_FILE):
        self._path, self._lock, self._data = path, threading.Lock(), load(path)

    def get(self, key: str):
        with self._lock:
            v = self._data.get(key)
            return tuple(v) if v else None

    def set(self, key: str, box) -> None:
        with self._lock:
            self._data[key] = [int(v) for v in box]
            save(self._data, self._path)

    def remove(self, key: str) -> None:
        with self._lock:
            if self._data.pop(key, None) is not None:
                save(self._data, self._path)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._data)
