"""Updates: finding a new version, preparing it, changing to it at launch and going back."""
import hashlib
import json
import sys
import tarfile

import pytest
from helpers import client, finish, ok

from mosaic import native, update
from mosaic.api import web

mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="uses macOS file functions")
NEW = "99.0.0"
SCRIPT = "#!/bin/sh\n"


class Restarted(Exception):
    pass


@pytest.fixture
def home(tmp_path, monkeypatch):
    """An installed copy, and a folder that stands in for the GitHub releases."""
    state, releases = tmp_path / "state", tmp_path / "releases"
    for name in ("app", "venv/bin"):
        (state / name).mkdir(parents=True)
    (state / "app" / "RELEASE").write_text("2.0.0")
    (state / "venv" / "bin" / "python").symlink_to("/bin/sh")
    for name, path in dict(STATE_DIR=state, APP=state / "app", VENV=state / "venv", WORK=state / "update",
                           STATE=state / "update" / "state.json", FAILED=state / "failed.json",
                           LOCK=state / "lock").items():
        monkeypatch.setattr(update, name, path)
    monkeypatch.setattr(update, "RELEASES", f"file://{releases}")
    monkeypatch.setenv("MOSAIC_RELEASES", "test")
    monkeypatch.setattr(update, "can_install", lambda: True)
    monkeypatch.setattr(update, "FREE_NEEDED", 0)

    def again():
        update._lock.close()                    # what starting another program does
        raise Restarted
    monkeypatch.setattr(update, "_again", again)
    (releases / "latest" / "download").mkdir(parents=True)
    return state


def publish(home, version=NEW, install=SCRIPT, launcher=SCRIPT, **changes):
    src = home.parent / "src"
    (src / "scripts").mkdir(parents=True, exist_ok=True)
    (src / "RELEASE").write_text(version + "\n")
    (src / "launcher.py").write_text(launcher)
    for name, text in (("install.sh", install), ("build-app.sh", SCRIPT)):
        (src / "scripts" / name).write_text(text)
        (src / "scripts" / name).chmod(0o755)
    releases = home.parent / "releases"
    folder = releases / "download" / f"v{version}"
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / f"mosaic-{version}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(src, ".")
    data = archive.read_bytes()
    info = dict(version=version, size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                notes=[dict(title="Added", items=["Something"])])
    (releases / "latest" / "download" / "update.json").write_text(json.dumps({**info, **changes}))


def version(home) -> tuple:
    return tuple(update._version_in(home / n) for n in ("app", "venv"))


@mac_only
def test_finds_only_newer_versions(home):
    publish(home)
    assert update.look()["version"] == NEW and update.look()["notes"][0]["items"] == ["Something"]
    publish(home, version="0.9.0")
    assert update.look() is None
    assert update._key("2.10.0") > update._key("2.9.9")


@mac_only
@pytest.mark.parametrize("bad", [{"version": "99.0"}, {"sha256": "abc"}, {"size": 0}, {"size": 10 ** 12},
                                 {"notes": None}])
def test_bad_information_is_refused(home, bad):
    publish(home, **bad)
    with pytest.raises(update.UpdateError):
        update.look()


@mac_only
def test_no_answer_is_explained(home):
    with pytest.raises(update.UpdateError, match="GitHub"):
        update.look()


@mac_only
def test_changes_at_the_next_launch_and_not_before(home):
    publish(home)
    update.prepare(update.look())
    assert update.ready() == NEW and version(home) == ("2.0.0", "")
    with pytest.raises(Restarted):
        update.at_launch()
    assert version(home) == (NEW, NEW) and update.on_trial()
    update.at_launch()
    update.confirm()
    assert not (home / "update").exists() and version(home) == (NEW, NEW) and not update.last_failed()
    update.at_launch()


@mac_only
def test_goes_back_when_the_new_version_never_starts(home):
    publish(home)
    update.prepare(update.look())
    with pytest.raises(Restarted):
        update.at_launch()
    for _ in range(update.TRIES):
        update.at_launch()
    with pytest.raises(Restarted):
        update.at_launch()
    assert version(home) == ("2.0.0", "") and update.last_failed() == NEW and not (home / "update").exists()
    update.at_launch()


@mac_only
@pytest.mark.parametrize("swaps_done", [0, 1, 2])
def test_an_interrupted_change_is_finished(home, monkeypatch, swaps_done):
    publish(home)
    update.prepare(update.look())
    real, count = update._swap, []

    def swap(a, b):
        if len(count) == swaps_done:
            raise KeyboardInterrupt
        count.append(1)
        real(a, b)
    with monkeypatch.context() as mp:
        mp.setattr(update, "_swap", swap)
        try:
            update.at_launch()
        except (KeyboardInterrupt, Restarted):
            update._lock.close()
    if swaps_done < 2:
        with pytest.raises(Restarted):
            update.at_launch()
    assert version(home) == (NEW, NEW)
    with monkeypatch.context() as mp:           # and the same on the way back
        count.clear()
        mp.setattr(update, "_swap", swap)
        try:
            update.undo()
        except KeyboardInterrupt:
            pass
    if swaps_done < 2:
        with pytest.raises(Restarted):
            update.at_launch()
    assert version(home) == ("2.0.0", "")


@mac_only
@pytest.mark.parametrize("problem, message", [
    (dict(sha256="0" * 64), "damaged"),
    (dict(install=SCRIPT + "echo No space; exit 1\n"), "No space"),
    (dict(launcher=SCRIPT + "exit 1\n"), "did not start"),
])
def test_a_problem_leaves_everything_as_it_was(home, problem, message):
    publish(home, **problem)
    with pytest.raises(update.UpdateError, match=message):
        update.prepare(update.look())
    assert version(home) == ("2.0.0", "") and not (home / "update").exists() and update.ready() is None


@mac_only
def test_only_one_open_copy_can_change_the_version(home):
    publish(home)
    update.prepare(update.look())
    import fcntl
    with open(update.LOCK, "w") as other:
        fcntl.flock(other, fcntl.LOCK_SH)
        update.at_launch()
        assert version(home) == ("2.0.0", "") and update.ready() == NEW


@mac_only
def test_check_install_cancel_and_restart(home, monkeypatch):
    restarts = []
    monkeypatch.setattr(native, "in_window", lambda: True)
    monkeypatch.setattr(native, "restart_app", lambda: restarts.append(1))
    publish(home, install=SCRIPT + "sleep 30\n")
    with client() as c:
        assert ok(c.post("/api/update/check"))["available"]["version"] == NEW
        assert c.post("/api/update/restart").status_code == 409
        job = ok(c.post("/api/update/install"))
        assert c.post("/api/update/install").json()["code"] == "busy"
        ok(c.delete(f"/api/jobs/{job['id']}"))
        assert finish(c, job)["job"]["state"] == "cancelled"
        publish(home)
        ok(c.post("/api/update/check"))
        finish(c, ok(c.post("/api/update/install")))
        assert ok(c.get("/api/update"))["ready"] == NEW
        ok(c.post("/api/update/restart"))
        assert restarts == [1]


def test_a_project_folder_is_never_updated():
    assert not update.can_install()
    with pytest.raises(update.UpdateError):
        update.prepare(dict(version=NEW, size=1, sha256=""))
    with client() as c:
        assert "git pull" in ok(c.get("/api/update"))["how"]
        assert c.post("/api/update/check").json()["code"] == "not_here"
        assert c.post("/api/update/install").status_code == 409


def test_a_release_uses_its_own_interface(tmp_path, monkeypatch):
    monkeypatch.delenv("MOSAIC_WEB_DIR", raising=False)
    monkeypatch.setattr(web, "__file__", str(tmp_path / "mosaic" / "api" / "web.py"))
    (tmp_path / "RELEASE").write_text("2.0.0")
    assert web.build_folder() == tmp_path.resolve() / "web" / "out"
