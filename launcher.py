#!/usr/bin/env python3
"""Start Mosaic Photo-Editor in its own window.

What it does:
  1. Starts the app server (mosaic.api) on this computer only (127.0.0.1, a free port). Only pages
     opened with this launch's random key can use it.
  2. Opens a native macOS window (pywebview / WebKit) showing it. The Dock icon, Cmd+Q and
     closing the window all quit the app; the server stops with it and all memory is freed.
  3. Gives the app native folder pickers (as a sheet on the window) through a small local
     bridge protected by a random key.

Options:
  --browser   open in your default browser instead of a window. The app then quits by itself
              5 minutes after the last browser tab is closed, or with Quit in the app menu.
  --self-check   start the server, open the page once and stop (used to test an update).
  --port N    preferred port (default 8501; the next free one is used if it is taken).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import secrets
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from mosaic import APP_NAME, __version__, update  # noqa: E402
from mosaic.paths import LOG_DIR, PREFS_FILE, ensure, read_json  # noqa: E402

ICON = ROOT / "assets" / "AppIcon.icns"
LOG_FILE = LOG_DIR / "mosaic-photo-editor.log"
LOG_MAX = 5 * 1024 * 1024
IDLE_EXIT_S = 300
NEEDS_INSTALL = "The app was updated. Run ./scripts/install.sh in the app folder, then open the app again."


def _icon_svg() -> str:
    try:
        return (ROOT / "assets" / "icon.svg").read_text()
    except OSError:
        return ""


# Shown in the window while the app starts. The status line is updated by boot() as it goes.
LOADING_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
body { margin:0; height:100vh; display:flex; align-items:center; justify-content:center; overflow:hidden;
  font:15px -apple-system, BlinkMacSystemFont, sans-serif; color:#5A2A1E; background:#FFF5EF; }
.b { text-align:center; width:340px; }
.i { width:96px; height:96px; margin:0 auto 18px; animation:p 1.8s ease-in-out infinite; }
.i svg { width:100%; height:100%; filter:drop-shadow(0 8px 18px rgba(142,36,48,.25)); }
.t { font-size:24px; font-weight:700; color:#C8343E; letter-spacing:-.01em; }
.t span { font-weight:400; color:#5A2A1E; }
.m { margin-top:6px; min-height:20px; color:#6B534C; }
.bar { margin:22px auto 0; width:220px; height:4px; border-radius:2px; background:#F2D4C4; overflow:hidden; }
.bar::after { content:""; display:block; width:40%; height:100%; border-radius:2px;
  background:#C8343E; animation:s 1.2s ease-in-out infinite; }
.dark { color:#ECE8E3; background:#121212; } .dark .t { color:#F2A93B; } .dark .t span { color:#ECE8E3; }
.dark .m { color:#ACA59D; } .dark .bar { background:#303030; } .dark .bar::after { background:#F2A93B; }
@media (prefers-reduced-motion: reduce) { .i, .bar::after { animation:none; } .bar::after { width:100%; } }
@keyframes s { 0% { transform:translateX(-100%); } 100% { transform:translateX(250%); } }
@keyframes p { 0%,100% { transform:scale(1); } 50% { transform:scale(1.04); } }
</style></head><body class="THEME"><div class="b"><div class="i">ICON</div>
<div class="t">Mosaic <span>Photo-Editor</span></div><div class="m" id="msg">Starting...</div>
<div class="bar" id="bar"></div></div></body></html>""".replace("ICON", _icon_svg())


def log(msg: str):
    try:
        with open(LOG_FILE, "a") as fh:
            fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} launcher: {msg}\n")
    except OSError:
        pass


def free_port(preferred: int) -> int:
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free port")


def packages_ready() -> bool:
    """False after an update that needs new packages, until scripts/install.sh has run."""
    return all(importlib.util.find_spec(m) for m in ("fastapi", "uvicorn", "python_multipart"))


def start_server(port: int, extra_env: dict) -> subprocess.Popen:
    ensure()
    if LOG_FILE.exists() and LOG_FILE.stat().st_size > LOG_MAX:
        LOG_FILE.replace(LOG_FILE.with_suffix(".old.log"))
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1",
           "MOSAIC_PARENT_PID": str(os.getpid()), **extra_env}       # the server quits when this process ends
    out = open(LOG_FILE, "a")
    cmd = [sys.executable, "-m", "mosaic.api", "--port", str(port)]
    log(f"starting {APP_NAME} {__version__} on port {port}")
    return subprocess.Popen(cmd, cwd=str(ROOT), env=env, stdout=out, stderr=subprocess.STDOUT,
                            start_new_session=True)


def wait_ready(port: int, proc: subprocess.Popen, timeout: float = 120) -> bool:
    url = f"http://127.0.0.1:{port}/api/health"
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.1)
    return False


def stop_server(proc: subprocess.Popen | None):
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=8)
    except Exception:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            pass
    log("server stopped")


# --------------------------------------------------------------------------- native bridge
class Bridge:
    """Tiny local HTTP service the app calls for things only the window can do."""

    def __init__(self):
        self.token = secrets.token_hex(24)
        self.window = None
        self.on_quit = None
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def _reply(self, code, payload):
                body = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                if self.client_address[0] != "127.0.0.1" or not secrets.compare_digest(
                        self.headers.get("X-Mosaic-Token", ""), bridge.token):
                    return self._reply(403, {"error": "forbidden"})
                url = urllib.parse.urlparse(self.path)
                q = dict(urllib.parse.parse_qsl(url.query))
                try:
                    if url.path == "/pick-folder":
                        return self._reply(200, {"paths": bridge.dialog("folder", q.get("start", ""))})
                    if url.path == "/pick-files":
                        return self._reply(200, {"paths": bridge.dialog("files", q.get("start", ""))})
                    if url.path == "/browse":
                        return self._reply(200, {"paths": bridge.browse(q.get("start", ""))})
                    if url.path == "/restart":
                        self._reply(200, {"ok": True})
                        update.reopen_after(os.getpid())
                        threading.Timer(0.3, bridge.quit).start()
                        return None
                    if url.path == "/quit":
                        self._reply(200, {"ok": True})
                        threading.Timer(0.3, bridge.quit).start()
                        return None
                except Exception as e:
                    return self._reply(500, {"error": str(e)})
                return self._reply(404, {"error": "not found"})

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def dialog(self, kind: str, start: str):
        import webview
        if self.window is None:
            return []
        folder = getattr(getattr(webview, "FileDialog", None), "FOLDER", None) or webview.FOLDER_DIALOG
        opener = getattr(getattr(webview, "FileDialog", None), "OPEN", None) or webview.OPEN_DIALOG
        start = start if start and os.path.isdir(start) else str(Path.home() / "Pictures")
        if kind == "folder":
            res = self.window.create_file_dialog(folder, directory=start)
        else:
            res = self.window.create_file_dialog(
                opener, directory=start, allow_multiple=True,
                file_types=("Images (*.jpg;*.jpeg;*.png;*.tif;*.tiff;*.heic;*.heif;*.webp;*.avif;*.bmp;*.gif)",))
        return [str(p) for p in (res or [])]

    def browse(self, start: str):
        """macOS open panel that accepts photos and folders together (pywebview's dialogs can't)."""
        start = start if start and os.path.isdir(start) else str(Path.home() / "Pictures")
        try:
            import AppKit
            import Foundation
            from PyObjCTools import AppHelper
        except ImportError:
            return self.dialog("files", start)
        result: dict = {}
        done = threading.Event()

        def run():
            try:
                panel = AppKit.NSOpenPanel.openPanel()
                panel.setCanChooseFiles_(True)
                panel.setCanChooseDirectories_(True)
                panel.setAllowsMultipleSelection_(True)
                panel.setCanCreateDirectories_(False)
                panel.setPrompt_("Open")
                panel.setMessage_("Choose photos, or a folder of photos")
                panel.setDirectoryURL_(Foundation.NSURL.fileURLWithPath_(start))
                try:
                    import UniformTypeIdentifiers as uti
                    panel.setAllowedContentTypes_([uti.UTType.typeWithIdentifier_("public.image"),
                                                   uti.UTType.typeWithIdentifier_("public.folder")])
                except Exception:
                    pass
                AppKit.NSApp.activateIgnoringOtherApps_(True)
                if panel.runModal() == AppKit.NSModalResponseOK:
                    result["paths"] = [str(u.path()) for u in panel.URLs()]
            except Exception as e:
                log(f"browse failed: {e}")
            finally:
                done.set()

        AppHelper.callAfter(run)
        done.wait()
        return result.get("paths", [])

    def quit(self):
        if self.on_quit:
            self.on_quit()


# --------------------------------------------------------------------------- modes
def _mac_app_name():
    """Show the app's name (not 'Python') in the menu bar."""
    try:
        from Foundation import NSBundle
        bundle = NSBundle.mainBundle()
        info = bundle.localizedInfoDictionary() or bundle.infoDictionary()
        if info is not None:
            info["CFBundleName"] = APP_NAME
    except Exception:
        pass


def _on_stop_signal(stop):
    """Call stop() when asked to quit by a signal. Python's own handlers wait for the main thread, which
    is busy inside the Mac's window loop, so a thread listens for the signal instead."""
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, lambda *_: None)     # an exit raised inside a window callback would crash
    r, w = os.pipe()
    os.set_blocking(w, False)
    signal.set_wakeup_fd(w)

    def listen():
        os.read(r, 1)
        stop()
        os._exit(0)
    threading.Thread(target=listen, daemon=True).start()


def run_window(port: int) -> int:
    import webview
    bridge = Bridge()
    proc_box: dict = {}
    dark = read_json(PREFS_FILE, {}).get("theme") == "dark"
    loading = LOADING_HTML.replace("THEME", "dark" if dark else "light")
    ready = packages_ready()

    def stopped(message: str) -> str:
        return loading.replace("Starting...", message).replace('<div class="bar" id="bar"></div>', "")

    window = webview.create_window(APP_NAME, html=loading if ready else stopped(NEEDS_INSTALL),
                                   width=1440, height=920, min_size=(1080, 700),
                                   background_color="#121212" if dark else "#FFF5EF", text_select=True, zoomable=True)
    bridge.window = window
    bridge.on_quit = window.destroy
    # Cmd+Q ends the process without running the finally below, so also stop the server when the
    # window closes (the server's parent watchdog in mosaic.api is the last line of defence).
    closed = threading.Event()
    window.events.closed += closed.set
    window.events.closed += lambda: stop_server(proc_box.get("proc"))

    def status(text: str):
        try:
            window.evaluate_js(f"document.getElementById('msg').textContent = {json.dumps(text)}")
        except Exception:
            pass

    def boot():
        t0 = time.time()
        token = secrets.token_hex(24)
        proc = start_server(port, {"MOSAIC_LAUNCHER_URL": bridge.url, "MOSAIC_LAUNCHER_TOKEN": bridge.token,
                                   "MOSAIC_API_TOKEN": token})
        proc_box["proc"] = proc
        status("Starting the photo engine...")
        if not wait_ready(port, proc):
            if update.on_trial() and not closed.is_set():       # a new version that can't start: use the last one
                stop_server(proc)
                update.undo(log)
                update.reopen_after(os.getpid())
                return window.destroy()
            window.load_html(stopped(f"Could not start. See the log: {LOG_FILE}"))
            return
        window.events.loaded.wait(15)                 # don't race the loading screen's own first load
        status("Opening...")
        log(f"server ready in {time.time() - t0:.1f} s")
        try:
            from mosaic import timing
            timing.log("app start", time.time() - t0, detail="window")
        except Exception:
            pass
        update.confirm()
        window.load_url(f"http://127.0.0.1:{port}/#token={token}")
        proc.wait()                                    # server stopped (e.g. crashed): close the window
        log(f"server exited with {proc.returncode}")
        window.destroy()

    _on_stop_signal(lambda: stop_server(proc_box.get("proc")))
    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    _mac_app_name()
    try:
        webview.start(boot if ready else None, icon=str(ICON) if ICON.exists() else None, private_mode=True)
    finally:
        stop_server(proc_box.get("proc"))
    return 0


def run_browser(port: int) -> int:
    if not packages_ready():
        print(NEEDS_INSTALL, file=sys.stderr)
        return 1
    token = secrets.token_hex(24)
    proc = start_server(port, {"MOSAIC_IDLE_EXIT": str(IDLE_EXIT_S), "MOSAIC_API_TOKEN": token})
    if not wait_ready(port, proc):
        if update.on_trial():
            stop_server(proc)
            update.undo(log)
            print("The update could not start, so the last version was put back. Open the app again.", file=sys.stderr)
            return 1
        print(f"{APP_NAME} could not start. See {LOG_FILE}", file=sys.stderr)
        stop_server(proc)
        return 1
    update.confirm()
    url = f"http://127.0.0.1:{port}/"
    print(f"{APP_NAME} is running at {url}  (quits {IDLE_EXIT_S // 60} minutes after the last tab closes)")
    webbrowser.open(f"{url}#token={token}")
    try:
        return proc.wait()
    except KeyboardInterrupt:
        return 0
    finally:
        stop_server(proc)


def self_check() -> int:
    """0 when this copy starts and shows its page. Older versions run this before they change to a new one,
    so the option has to stay."""
    if not packages_ready():
        return 1
    if sys.platform == "darwin":
        import webview  # noqa: F401
    port = free_port(0)
    proc = start_server(port, {"MOSAIC_API_TOKEN": secrets.token_hex(24)})
    try:
        if not wait_ready(port, proc, timeout=60):
            return 1
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10) as r:
            return 0 if r.status == 200 else 1
    finally:
        stop_server(proc)


def main() -> int:
    ap = argparse.ArgumentParser(description=f"Start {APP_NAME}")
    ap.add_argument("--browser", action="store_true", help="open in the default browser instead of a window")
    ap.add_argument("--self-check", action="store_true", help="test that this copy starts, then stop")
    ap.add_argument("--port", type=int, default=int(os.environ.get("MOSAIC_PORT", 8501)))
    args = ap.parse_args()
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):          # stop the server too when asked to quit
        signal.signal(sig, lambda *_: sys.exit(0))
    if args.self_check:
        return self_check()
    update.at_launch(log)
    port = free_port(args.port)
    if not args.browser:
        try:
            import webview  # noqa: F401
        except Exception as e:
            log(f"window not available ({e}); using the browser")
            args.browser = True
    if not packages_ready():
        log(NEEDS_INSTALL)
    return (run_browser if args.browser else run_window)(port)


if __name__ == "__main__":
    sys.exit(main())
