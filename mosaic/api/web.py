"""Serves the interface: the static files `npm run build` makes in web/out. Node isn't needed to run them.

Only files that were in the build when the server started are served, looked up by name, so an address
can never reach another file. Each page gets a content security policy that allows its own inline
scripts by hash and nothing from outside.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import mimetypes
import os
import re
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, PlainTextResponse, Response

from ..paths import IN_DOCKER, PREFS_FILE, STATE_DIR, read_json
from . import API_VERSION

INLINE = re.compile(rb"<script(?![^>]*\ssrc=)[^>]*>(.*?)</script>", re.S)
TYPES = {".js": "text/javascript", ".css": "text/css", ".txt": "text/plain", ".svg": "image/svg+xml",
         ".json": "application/json", ".woff2": "font/woff2", ".ico": "image/x-icon"}
REPAIR = "Run ./scripts/install.sh in the app folder, then open the app again."
MESSAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Mosaic Photo-Editor</title>
<style>body{{font:16px -apple-system,sans-serif;max-width:34rem;margin:20vh auto;padding:0 1rem}}</style>
<h1>The interface can't be shown</h1><p>{}</p></html>"""


def build_folder() -> Path:
    """The copy scripts/install.sh put with the app's data, or one built in web/. The newer one is used."""
    custom = os.environ.get("MOSAIC_WEB_DIR", "").strip()
    if custom:
        return Path(custom).expanduser()

    root = Path(__file__).resolve().parents[2]
    if (root / "RELEASE").is_file():                    # a release carries its own
        return root / "web" / "out"

    def made(folder: Path) -> float:
        try:
            return (folder / "mosaic-build.json").stat().st_mtime
        except OSError:
            return 0
    return max(root / "web" / "out", STATE_DIR / "web", key=made)


def policy(page: bytes) -> str:
    hashes = sorted({base64.b64encode(hashlib.sha256(s).digest()).decode() for s in INLINE.findall(page)})
    scripts = " ".join(["'self'", *(f"'sha256-{h}'" for h in hashes)])
    # Styles: Radix and Motion place elements with style attributes, which hashes can't cover.
    return (f"default-src 'none'; script-src {scripts}; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Web:
    def __init__(self, folder: Path, token: str):
        self.token = token
        self.pages: dict[str, tuple[bytes, str]] = {}
        self.files: dict[str, Path] = {}
        self.problem = ""
        try:
            made_for = json.loads((folder / "mosaic-build.json").read_text())["api_version"]
        except (OSError, ValueError, KeyError):
            self.problem = "It hasn't been built yet. " + REPAIR
            return
        if made_for != API_VERSION:
            self.problem = "It belongs to another version of the app. " + REPAIR
            return
        root = folder.resolve()
        for p in sorted(root.rglob("*")):
            if not p.is_file() or not p.resolve().is_relative_to(root):
                continue
            name = "/" + p.relative_to(root).as_posix()
            if p.suffix == ".html":
                data = p.read_bytes()
                self.pages["/" if name == "/index.html" else name[:-5]] = (data, policy(data))
            else:
                self.files[name] = p

    def page(self, name: str, status: int = 200) -> Response:
        data, csp = self.pages[name]
        theme = "dark" if read_json(PREFS_FILE, {}).get("theme") == "dark" else "light"
        data = data.replace(b'data-theme="light"', f'data-theme="{theme}"'.encode(), 1)     # right from the first frame
        if IN_DOCKER:                                       # no launcher there to hand over the token
            data = data.replace(b"<head>", f'<head><meta name="mosaic-token" content="{html.escape(self.token)}">'
                                .encode(), 1)
        return HTMLResponse(data, status, {"Content-Security-Policy": csp, "Cache-Control": "no-store",
                                           "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})

    def respond(self, request: Request) -> Response:
        if request.method not in ("GET", "HEAD"):
            return PlainTextResponse("Method not allowed", 405)
        path = request.scope["path"]
        if self.problem:
            return HTMLResponse(MESSAGE.format(self.problem), 503, {"Cache-Control": "no-store"})
        path = path.rstrip("/") or "/"
        if path in self.pages:
            return self.page(path)
        if (file := self.files.get(path)) is not None:
            forever = path.startswith("/_next/static/")     # their names change with their content
            kind = TYPES.get(file.suffix) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            return FileResponse(file, media_type=kind, headers={
                "Cache-Control": "public, max-age=31536000, immutable" if forever else "no-cache",
                "X-Content-Type-Options": "nosniff"})
        return self.page("/404", 404) if "/404" in self.pages else PlainTextResponse("Not found", 404)
