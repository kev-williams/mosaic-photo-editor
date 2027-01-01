"""Updates for copies installed from a GitHub release (scripts/get-app.sh). Standard library only: the
launcher uses this before anything else.

    <app data>/app       the running version: code, built interface, and RELEASE with its version number
    <app data>/venv      its Python packages
    <app data>/update    the next version while it is prepared; the last one until the new one has started

A new version is prepared next to the running one: downloaded, checked against its SHA-256, given a copy of the
packages brought up to date by its own installer, and started once as a test. Only then is it marked ready. The
swap happens at the next launch, before anything is loaded, and is undone if the new version can't start.
A copy that runs from a project folder (git) is never changed.
"""
from __future__ import annotations

import ctypes
import fcntl
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import APP_NAME, REPO_URL, __version__
from .paths import IN_DOCKER, IS_MAC, STATE_DIR, read_json, write_json

ROOT = Path(__file__).resolve().parents[1]
APP, VENV, WORK = STATE_DIR / "app", STATE_DIR / "venv", STATE_DIR / "update"
STATE, FAILED, LOCK = WORK / "state.json", STATE_DIR / "update-failed.json", STATE_DIR / "update.lock"
RELEASES = os.environ.get("MOSAIC_RELEASES", "").rstrip("/") or f"{REPO_URL}/releases"
VERSION = re.compile(r"\d{1,4}\.\d{1,4}\.\d{1,4}")
MAX_SIZE = 300 * 1024 * 1024
FREE_NEEDED = 2 * 1024 ** 3
TRIES = 2                           # starts a new version gets before the last one is put back
_lock = None                        # held open while the app runs


class UpdateError(Exception):
    """Its text is shown to the user."""


def can_install() -> bool:
    return (IS_MAC and (ROOT / "RELEASE").is_file() and ROOT == APP.resolve()
            and Path(sys.prefix).resolve() == VENV.resolve())


def how_to_update() -> str:
    """For copies that don't update themselves."""
    if can_install():
        return ""
    if IN_DOCKER:
        return "To update, run git pull in the project folder, then build and start the container again."
    return "This copy runs from the project folder. To update it, run git pull and then ./scripts/install.sh there."


def _key(version: str) -> tuple:
    return tuple(int(n) for n in version.split("."))


# --------------------------------------------------------------------------- looking for a new version
def _run(cmd: list, check=lambda: None, env: dict | None = None, tick=lambda: None) -> tuple[int, str]:
    """Runs a program, calling check() (which raises to cancel) and tick() meanwhile."""
    with tempfile.TemporaryFile("w+") as out:
        p = subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                             env=env, start_new_session=True)
        try:
            while p.poll() is None:
                check()
                tick()
                time.sleep(0.1)
        except BaseException:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
            raise
        out.seek(0)
        return p.returncode, out.read()


def _curl(url: str, to: Path, limit: int, **kw) -> None:
    # curl comes with macOS and uses its certificates and proxy settings; Python from python.org may have none
    protocols = [] if os.environ.get("MOSAIC_RELEASES") else ["--proto", "=https", "--proto-redir", "=https"]
    code, out = _run(["/usr/bin/curl", "-q", "-fsSL", *protocols, "--connect-timeout", 15, "--speed-limit", 1000,
                      "--speed-time", 30, "--max-filesize", limit, "-o", to, url], **kw)
    if code in (22, 37) or "returned error: 4" in out:              # not found (37: for a file, in tests)
        raise UpdateError("GitHub has no update to download. Try again later.")
    if code:
        raise UpdateError("GitHub can't be reached. Check your internet connection and try again.")


def look() -> dict | None:
    """The newest release when it is newer than this one: version, notes, size, sha256. Else None."""
    with tempfile.TemporaryDirectory() as d:
        _curl(f"{RELEASES}/latest/download/update.json", Path(d, "update.json"), 1024 * 1024)
        info = read_json(Path(d, "update.json"), None)
    try:
        found = dict(version=info["version"], size=int(info["size"]), sha256=info["sha256"], notes=[
            dict(title=str(n["title"]), items=[str(i) for i in n["items"]]) for n in info["notes"]])
        ok = (VERSION.fullmatch(found["version"]) and re.fullmatch("[0-9a-f]{64}", found["sha256"])
              and 0 < found["size"] <= MAX_SIZE)
    except (TypeError, KeyError, ValueError):
        ok = False
    if not ok:
        raise UpdateError("The update information on GitHub can't be read.")
    return found if _key(found["version"]) > _key(__version__) else None


# --------------------------------------------------------------------------- preparing it
def ready() -> str | None:
    """Version that will be used from the next launch."""
    st = read_json(STATE, {})
    return st.get("version") if st.get("phase") == "ready" else None


def last_failed() -> str | None:
    """Version that was undone because it could not start."""
    return read_json(FAILED, {}).get("version")


def prepare(info: dict, step=lambda text, done=0, total=0: None, check=lambda: None) -> None:
    """Get the new version ready in WORK. The running version isn't touched."""
    if not can_install():
        raise UpdateError(how_to_update())
    version, size = info["version"], info["size"]
    _discard()
    WORK.mkdir(parents=True)
    try:
        if shutil.disk_usage(WORK).free < FREE_NEEDED:
            raise UpdateError("There isn't enough free space on this Mac. Updating needs 2 GB.")
        archive, app, venv = WORK / "download.tar.gz", WORK / "app", WORK / "venv"

        def progress():
            step("Downloading", min(size, archive.stat().st_size if archive.exists() else 0), size)
        _curl(f"{RELEASES}/download/v{version}/mosaic-{version}.tar.gz", archive, size, check=check, tick=progress)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != info["sha256"]:
            raise UpdateError("The download is damaged. Try again.")
        app.mkdir()
        code, _ = _run(["/usr/bin/tar", "-xzf", archive, "-C", app], check)
        archive.unlink()
        if code or _version_in(app) != version:
            raise UpdateError("The download is incomplete. Try again later.")

        step("Installing packages")
        _clone(VENV, venv, check)
        env = {k: v for k, v in os.environ.items() if not k.startswith("MOSAIC_")}
        env["PYTHON"] = getattr(sys, "_base_executable", sys.executable)    # an app has no Homebrew in its PATH
        ai = "--yes" if (VENV / ".requirements-ai.txt.sha").exists() else "--no-ai"
        code, out = _run([app / "scripts" / "install.sh", "--packages-only", ai], check,
                         {**env, "MOSAIC_VENV": str(venv)})
        if code:
            lines = [ln.strip() for ln in out.splitlines() if ln.strip() and "[notice]" not in ln]
            raise UpdateError("Packages could not be installed. " + (lines[-1][:300] if lines else ""))
        (venv / "RELEASE").write_text(version)

        step("Testing the new version")
        with tempfile.TemporaryDirectory() as d:                    # not with the real settings and history
            own = {f"MOSAIC_{n}_DIR": f"{d}/{n}" for n in ("STATE", "PHOTOS", "LOG")}
            code, _ = _run([venv / "bin" / "python", app / "launcher.py", "--self-check"], check,
                           {**env, **own, "MOSAIC_AI_PRELOAD": "0", "PYTHONDONTWRITEBYTECODE": "1"})
        if code:
            raise UpdateError(f"Version {version} did not start in a test, so it was not installed.")
        check()
        write_json(STATE, {"version": version, "phase": "ready"})
        FAILED.unlink(missing_ok=True)
    except BaseException:
        _discard()
        raise


# --------------------------------------------------------------------------- swapping, at launch
def _version_in(folder: Path) -> str:
    try:
        return (folder / "RELEASE").read_text().strip()
    except OSError:
        return ""


def _clone(src: Path, to: Path, check=lambda: None) -> None:
    """Copy a folder. A clone on the Mac's own disk takes under a second and no space; file by file, the
    packages of the AI features take minutes."""
    if ctypes.CDLL(None).clonefile(os.fsencode(src), os.fsencode(to), ctypes.c_uint32(1)):     # 1 = CLONE_NOFOLLOW
        shutil.rmtree(to, ignore_errors=True)
        code, _ = _run(["/bin/cp", "-pR", src, to], check)
        if code:
            raise UpdateError("The app's packages could not be copied.")


def _discard() -> None:
    """Remove WORK. Deleting its many files takes a while, so another program does that."""
    if WORK.exists():
        WORK.rename(STATE_DIR / f"update-old-{time.time_ns()}")
    if old := list(STATE_DIR.glob("update-old-*")):
        subprocess.Popen(["/bin/rm", "-rf", *map(str, old)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)


def _swap(a: Path, b: Path) -> None:
    """Exchange two folders in one step, so the app is never missing, even if the power goes."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renamex_np(os.fsencode(a), os.fsencode(b), 2):          # 2 = RENAME_SWAP
        raise OSError(ctypes.get_errno(), f"Could not exchange {a} and {b}")


def _put(version: str, new: bool) -> None:
    """Put the new version in place (or the last one back). Can be repeated after an interruption."""
    for name, place in (("venv", VENV), ("app", APP)):
        if (_version_in(place) == version) != new:
            _swap(WORK / name, place)


def _again() -> None:
    os.execv(sys.executable, [sys.executable, str(APP / "launcher.py"), *sys.argv[1:]])


def at_launch(log=lambda text: None) -> None:
    """Called first by the launcher. May start the launcher again, from the other version."""
    global _lock
    if not can_install():
        return
    _lock = open(LOCK, "w")
    try:
        fcntl.flock(_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:                                 # the app is open a second time: change nothing now
        fcntl.flock(_lock, fcntl.LOCK_SH)
        return
    st = read_json(STATE, {})
    version, phase = st.get("version", ""), st.get("phase")
    try:
        if phase == "ready":
            log(f"changing to version {version}")
            _put(version, True)
            write_json(STATE, {"version": version, "phase": "trial", "tries": 0})
            _again()
        elif phase == "trial" and st.get("tries", 0) >= TRIES:
            undo(log)
            _again()
        elif phase == "trial":
            write_json(STATE, {**st, "tries": st.get("tries", 0) + 1})
        elif phase == "undo":                       # interrupted while putting the last version back
            undo(log)
            _again()
        else:                                       # left by an update that was stopped half-way
            _discard()
    except OSError as e:
        log(f"update could not be put in place: {e}")
    fcntl.flock(_lock, fcntl.LOCK_SH)


def on_trial() -> bool:
    return can_install() and read_json(STATE, {}).get("phase") == "trial"


def undo(log=lambda text: None) -> None:
    """Put the last version back after the new one could not start."""
    version = read_json(STATE, {})["version"]
    log(f"version {version} could not start; putting the last one back")
    write_json(STATE, {"version": version, "phase": "undo"})
    _put(version, False)
    write_json(FAILED, {"version": version})
    _discard()


def confirm() -> None:
    """The new version has started: forget the last one and give the app icon the new version number."""
    if on_trial():
        STATE.unlink(missing_ok=True)
        _discard()
        subprocess.Popen([str(APP / "scripts" / "build-app.sh")], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)


def reopen_after(pid: int) -> None:
    """Open the app again as soon as the process `pid` has ended."""
    app = Path(os.environ.get("MOSAIC_APP_DIR") or Path.home() / "Applications") / f"{APP_NAME}.app"
    subprocess.Popen(["/bin/sh", "-c", 'while kill -0 "$1" 2>/dev/null; do sleep 0.2; done; exec /usr/bin/open "$2"',
                      "sh", str(pid), str(app)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
