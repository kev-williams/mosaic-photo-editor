"""Who may use the API. It reads and writes local files, so every call must prove it comes from the
app's own page:

- a random token per launch, in the X-Mosaic-Token header;
- the Host header must be the app's own address (stops DNS rebinding);
- the Origin header must be the app's own page on every request that changes something, and may not be
  another site on any request.

<img>, downloads and EventSource can't send headers. For those the API hands out signed URLs: an HMAC
of the exact address made with the launch token. They only work for GET, on that address, this launch.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from urllib.parse import parse_qsl, quote, urlencode

TOKEN_HEADER = "x-mosaic-token"
OPEN_PATHS = {"/api/health"}
SIGNABLE = ("/api/events", "/api/media/", "/api/download/", "/api/exports/files/", "/api/timings.csv")


class Signer:
    def __init__(self, token: str):
        if len(token) < 32:
            raise ValueError("the API token must be at least 32 characters")
        self._token = token.encode()

    def check_token(self, value: str) -> bool:
        return hmac.compare_digest(value.encode("utf-8", "replace"), self._token)

    def _sig(self, path: str, params: list[tuple[str, str]]) -> str:
        msg = json.dumps([path, sorted(params)]).encode()
        return hmac.new(self._token, msg, hashlib.sha256).hexdigest()

    def url(self, path: str, **params: str) -> str:
        """Signed address for a GET request."""
        assert path.startswith(SIGNABLE)
        items = list(params.items())
        return quote(path) + "?" + urlencode([*items, ("sig", self._sig(path, items))])

    def check_url(self, path: str, query: str) -> bool:
        if not path.startswith(SIGNABLE):
            return False
        params = parse_qsl(query, keep_blank_values=True)
        sigs = [v for k, v in params if k == "sig"]
        rest = [(k, v) for k, v in params if k != "sig"]
        return len(sigs) == 1 and hmac.compare_digest(sigs[0].encode(), self._sig(path, rest).encode())


class Guard:
    """ASGI middleware: refuses a request before any of its body is read."""

    def __init__(self, app, signer: Signer, hosts: set[str]):
        self.app, self.signer, self.hosts = app, signer, {h.lower() for h in hosts}
        self.origins = {f"http://{h}" for h in self.hosts}

    def refusal(self, scope) -> tuple[int, str, str] | None:
        names = [k.decode("latin-1").lower() for k, _ in scope["headers"]]
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        if names.count("host") != 1 or headers["host"].lower() not in self.hosts:
            return 403, "bad_host", "This address is not allowed."
        reading = scope["method"] in ("GET", "HEAD")
        origin = headers.get("origin")
        if (origin is not None or not reading) and (origin or "").lower() not in self.origins:
            return 403, "bad_origin", "Requests from other pages are not allowed."
        path = scope["path"]
        if not (path == "/api" or path.startswith("/api/")) or path in OPEN_PATHS:
            return None
        if self.signer.check_token(headers.get(TOKEN_HEADER, "")):
            return None
        if reading and self.signer.check_url(path, scope["query_string"].decode("latin-1")):
            return None
        return 401, "bad_token", "Open Mosaic Photo-Editor again from its icon."

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":                  # the app has none
            await send({"type": "websocket.close", "code": 1008})
            return
        refused = self.refusal(scope) if scope["type"] == "http" else None
        if refused is None:
            await self.app(scope, receive, send)
            return
        status, code, message = refused
        body = json.dumps({"code": code, "message": message, "field": None}).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
