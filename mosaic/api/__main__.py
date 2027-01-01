"""Runs the server:  MOSAIC_API_TOKEN=<random> python -m mosaic.api --port 8502

The token comes from the environment, not the command line, which other programs can read.
"""
from __future__ import annotations

import argparse
import os
import secrets
import sys
import threading
import time

import uvicorn

from .. import ai
from ..paths import IN_DOCKER
from .app import create_app


class Server(uvicorn.Server):
    """Closes the pages' event streams first; otherwise quitting would wait for them."""

    def handle_exit(self, sig, frame):
        self.config.app.state.mosaic.jobs.cancel_all()
        self.config.app.state.mosaic.bus.close()
        super().handle_exit(sig, frame)


def _watch_parent(parent: int):
    """App window: stop as soon as the launcher that started the server is gone (Cmd+Q, a crash), so no
    server keeps running with the AI models loaded."""
    while True:
        time.sleep(2)
        if os.getppid() != parent:
            os._exit(0)


def _watch_idle(server: Server, idle_s: int):
    """Browser mode: stop when no page has been open for idle_s seconds."""
    last_seen = time.time()
    st = server.config.app.state.mosaic
    while True:
        time.sleep(min(15, idle_s))
        if st.bus.listeners or st.jobs.running("convert") or st.jobs.running("update"):
            last_seen = time.time()
        elif time.time() - last_seen > idle_s:
            server.should_exit = True
            return


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m mosaic.api")
    ap.add_argument("--port", type=int, required=True)
    port = ap.parse_args().port
    token = os.environ.pop("MOSAIC_API_TOKEN", "")      # not passed on to programs we start
    if IN_DOCKER and not token:                         # no launcher there: the page itself carries the token
        token = secrets.token_hex(24)
    if len(token) < 32:
        print("MOSAIC_API_TOKEN must be set to at least 32 random characters.", file=sys.stderr)
        return 2
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    hosts |= {h.strip() for h in os.environ.get("MOSAIC_ALLOWED_HOSTS", "").split(",") if h.strip()}
    app = create_app(token, hosts)
    # In a container 127.0.0.1 can't be reached from outside it; docker-compose.yml publishes the port to
    # 127.0.0.1 of the computer only.
    server = Server(uvicorn.Config(app, host="0.0.0.0" if IN_DOCKER else "127.0.0.1", port=port, access_log=False,
                                   log_level="warning", server_header=False, timeout_graceful_shutdown=3))
    if os.environ.get("MOSAIC_AI_PRELOAD", "1") != "0":
        ai.warm_up_async()
    if parent := int(os.environ.get("MOSAIC_PARENT_PID", "0") or 0):
        threading.Thread(target=_watch_parent, args=(parent,), daemon=True).start()
    if idle := int(os.environ.get("MOSAIC_IDLE_EXIT", "0") or 0):
        threading.Thread(target=_watch_idle, args=(server, idle), daemon=True).start()
    server.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
