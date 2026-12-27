"""What one running app knows: its photos, folders, caches, jobs. All image work goes through here."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import shutil
import threading
import time
import zipfile
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from pathlib import Path

from PIL import Image

from .. import adjustments, ai, batch, core, history, native, options, render, sources, timing
from ..adjustments import adj_key
from ..core import Output, Settings, Source
from ..paths import INPUT_DIR, LOG_DIR, MODELS_DIR, OUTPUT_DIR, STATE_DIR, is_inside, write_bytes
from . import schemas as m
from .security import Signer
from .updates import Updates
from .work import LATER, NOW, Bus, Cache, Job, Jobs, Turnstile

APP_DIR = Path(__file__).resolve().parents[2]
UPLOADS = STATE_DIR / "session-uploads"      # dropped photos, removed when the app quits
MAX_UPLOAD = 500 * 1024 * 1024
PER_PAGE = 30
BACKGROUND_WORKERS = min(3, os.cpu_count() or 2)      # decodes at once: caps memory
SYSTEM_DIRS = [Path(p) for p in ("/System", "/Library", "/Applications", "/usr", "/bin", "/sbin", "/etc", "/dev",
                                 "/opt", "/private/etc", "/cores", "/boot", "/proc", "/sys", "/lib")]
MB = 1024 * 1024


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.field = status, code, message, field


@dataclass(frozen=True)
class Item:
    id: str
    path: str
    name: str
    browsed: bool                    # False: dropped, so it lives in the session folder


@dataclass
class Scan:
    id: str
    items: list[Item]
    out_dir: Path


@dataclass
class Resolved:
    """Photos after the duplicate choices."""
    all: list[Source]
    keep: list[Source]
    unreadable: list[Source]
    rows: list[Output]
    conflicts: list[m.Conflict]


def _image_bytes(loaded) -> int:
    img = loaded[0]
    return img.width * img.height * len(img.getbands())


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


class State:
    def __init__(self, signer: Signer):
        self.signer, self.session = signer, secrets.token_hex(6)
        self._secret = secrets.token_bytes(16)
        self.bus = Bus()
        self.jobs = Jobs(self.bus.publish)
        self.updates = Updates(self.jobs, self.bus.publish)
        self.pool = ThreadPoolExecutor(BACKGROUND_WORKERS, thread_name_prefix="mosaic-image")
        self.ai_turn = Turnstile()
        self.crops = adjustments.Store()
        self._lock = threading.RLock()
        self._items: dict[str, Item] = {}                      # every photo this launch has shown
        self._upload: OrderedDict[str, None] = OrderedDict()   # those on the Upload page
        self._scans: OrderedDict[str, Scan] = OrderedDict()
        self._media: OrderedDict[str, tuple] = OrderedDict()   # address -> how to make it (again)
        self._files: OrderedDict[str, tuple] = OrderedDict()   # finished zips and reports
        self.saved: OrderedDict[str, str] = OrderedDict()
        self._recorded: set[tuple] = set()
        self._failed: tuple = (None, 0.0, {})
        self.folder = UPLOADS / str(os.getpid())
        self._clean_old_uploads()
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        origins = [p for p in sources.recent_origins() if os.path.isdir(p)]
        self.origin = Path(origins[0]) if origins else INPUT_DIR
        self.destination: Path | None = None                   # None: follows the origin's name

        self.work = Cache(4, 512 * MB, _image_bytes)
        self.outputs = Cache(300, 512 * MB, lambda o: len(o.data or b""), keep=lambda o: o.status != "error")
        self.previews = Cache(1500, 128 * MB, lambda v: len(v[0]), keep=lambda v: "AI error" not in v[2])
        self.images = Cache(1200, 128 * MB, len)
        self.frames = Cache(3000)
        self.info = Cache(5000)
        self.prints = Cache(5000)

    # ----------------------------------------------------------------------- housekeeping
    def _clean_old_uploads(self):
        """Dropped photos left by a launch that crashed. Only folders of processes that are gone."""
        if not UPLOADS.is_dir():
            return
        for d in UPLOADS.iterdir():
            if d.name.isdigit() and not d.is_symlink() and (int(d.name) == os.getpid() or not _alive(int(d.name))):
                shutil.rmtree(d, ignore_errors=True)

    def close(self):
        self.jobs.cancel_all()
        self.pool.shutdown(wait=False, cancel_futures=True)
        self.bus.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def clear_caches(self):
        for c in (self.work, self.outputs, self.previews, self.images, self.frames, self.info, self.prints):
            c.clear()
        ai.clear_caches()
        ai.unload()
        core.release_memory()

    def _keep(self, store: OrderedDict, key: str, value, most: int):
        with self._lock:
            store[key] = value
            store.move_to_end(key)
            while len(store) > most:
                store.popitem(last=False)

    # ----------------------------------------------------------------------- photos
    def _id(self, path: str) -> str:
        return hmac.new(self._secret, path.encode("utf-8", "surrogateescape"), hashlib.sha256).hexdigest()[:20]

    def register(self, path: str, name: str | None = None, browsed: bool = True) -> Item:
        item = Item(self._id(path), path, name or os.path.basename(path), browsed)
        with self._lock:
            return self._items.setdefault(item.id, item)

    def item(self, item_id: str) -> Item:
        with self._lock:
            item = self._items.get(item_id)
        if item is None or not os.path.isfile(item.path):
            raise ApiError(404, "photo_gone", "This photo is no longer there. It may have been moved or removed.")
        return item

    @staticmethod
    def crop_id(item: Item) -> str:
        """Photos on disk are known by their path (so saved crops keep working), dropped ones by id."""
        return item.path if item.browsed else item.id

    def source(self, item: Item) -> Source:
        st = os.stat(item.path)
        dims, err = self.info.get((item.path, st.st_mtime_ns, st.st_size), lambda: sources.probe_info(item.path))
        return Source(self.crop_id(item), item.name, st.st_size, dims, error=err)

    def readable(self, item: Item) -> Source:
        src = self.source(item)
        if not src.dims:
            raise ApiError(422, "unreadable", f"{item.name}: not a supported image, or the file is damaged.")
        return src

    def view(self, item: Item, src: Source | None = None) -> m.ItemView:
        src = src or self.source(item)
        return m.ItemView(id=item.id, name=item.name, bytes=src.nbytes, size=src.dims, error=src.error,
                          browsed=item.browsed)

    def upload_items(self) -> list[Item]:
        with self._lock:
            items = [self._items[i] for i in self._upload]
        return [i for i in items if os.path.isfile(i.path)]

    def add_paths(self, paths: list[str]) -> tuple[int, int]:
        """Photos and folders chosen in the picker. Returns (photos added, folders)."""
        new, folders = [], 0
        for p in paths:
            if os.path.isdir(p):
                folders += 1
                new += sources.photos_in(p)
            elif Path(p).suffix.lower() in core.INPUT_EXTS and os.path.isfile(p):
                new.append(p)
        added = 0
        for p in dict.fromkeys(new):
            item = self.register(p)
            with self._lock:
                if item.id not in self._upload:
                    self._upload[item.id] = None
                    added += 1
        return added, folders

    def add_upload(self, name: str, stream) -> Item:
        """A dropped photo: copied to this launch's private folder under a name of our own."""
        name = os.path.basename(name.replace("\\", "/")).strip() or "photo"
        ext = Path(name).suffix.lower()
        if ext not in core.INPUT_EXTS or name.startswith("."):
            raise ApiError(415, "not_a_photo", f"{name}: this file type is not supported.")
        path = self.folder / f"{secrets.token_hex(10)}{ext}"
        size = 0
        try:
            with open(path, "xb") as out:
                while chunk := stream.read(MB):
                    size += len(chunk)
                    if size > MAX_UPLOAD:
                        raise ApiError(413, "too_large", f"{name}: photos can be up to {MAX_UPLOAD // MB} MB.")
                    out.write(chunk)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return self.register(str(path), name, browsed=False)

    def show_on_upload(self, items: list[Item]):
        with self._lock:
            for i in items:
                self._upload[i.id] = None

    def remove(self, ids: list[str] | None = None, browsed_only: bool = False):
        """Take photos off the Upload page. Originals stay; only our own copies of dropped ones go."""
        with self._lock:
            chosen = [self._items[i] for i in (ids if ids is not None else list(self._upload)) if i in self._upload]
            chosen = [i for i in chosen if i.browsed or not browsed_only]
            for i in chosen:
                del self._upload[i.id]
                if not i.browsed:
                    del self._items[i.id]
        for i in chosen:
            if not i.browsed and is_inside(Path(i.path), self.folder):
                Path(i.path).unlink(missing_ok=True)

    # ----------------------------------------------------------------------- settings
    def settings(self, draft: m.Draft) -> Settings:
        return m.to_settings(draft, ai.available())

    def ai_fns(self, s: Settings, priority: int):
        """The AI functions these settings need, one run at a time across the whole app."""
        def gated(fn):
            def run(*args):
                with self.ai_turn.turn(priority):
                    return fn(*args)
            return run
        mask, extend = options.mask_fn_for(s), options.extend_fn_for(s)
        return gated(mask) if mask else None, gated(extend) if extend else None

    def resolve(self, items: list[Item], s: Settings, choices: dict[str, str]) -> Resolved:
        """Leave out duplicates and apply the choices for name clashes."""
        by_id, all_ = {}, []
        for i in items:
            try:
                src = self.source(i)
            except OSError:                              # removed since the list was made
                continue
            by_id[src.id] = i
            all_.append(src)
        clashes = core.find_duplicates(all_, s)
        taken = core.names_in_use(all_)
        conflicts = []
        for c in clashes:
            name = c[0].base
            ids = {by_id[x.id].id: x.id for x in c}
            choice = choices.get(name, "")
            choice = choice if choice == "all" or choice in ids else by_id[c[0].id].id
            conflicts.append(m.Conflict(name=name, choice=choice, options=[self.view(by_id[x.id], x) for x in c]))
            core.apply_choice(c, ids.get(choice, choice), taken)
        left = [x for x in all_ if not x.duplicate_of]
        return Resolved(all_, [x for x in left if x.dims], [x for x in left if not x.dims],
                        core.duplicate_rows(all_), conflicts)

    def item_of(self, src: Source) -> Item:
        return self.item(self._id(src.id)) if src.id.startswith("/") else self.item(src.id)

    def fingerprint(self, item: Item) -> str:
        try:
            st = os.stat(item.path)
            return self.prints.get((item.path, st.st_mtime_ns, st.st_size), lambda: core.fingerprint(item.path))
        except OSError:
            return ""

    def seen(self, items: list[Item], s: Settings) -> dict[str, str]:
        """Photo id -> 'processed before' text."""
        prints = {i.id: self.fingerprint(i) for i in items}
        rows = history.recent([p for p in prints.values() if p], s.spec, self.session)
        return {i: history.describe(rows[p]) for i, p in prints.items() if p in rows}

    # ----------------------------------------------------------------------- crops
    def work_image(self, item: Item):
        """Reduced decode used while editing one photo; shared by the editor, previews and output."""
        return self.work.get((item.path, os.path.getmtime(item.path)),
                             lambda: core.load(item.path, draft=render.WORK_DRAFT))

    def ai_key(self, item: Item) -> str:
        return f"{self.crop_id(item)}|{os.path.getmtime(item.path)}"

    def saved_box(self, item: Item, src: Source, s: Settings):
        return self.crops.get(adj_key(src.id, src.dims, s.crop.ratio)) if s.crop.ratio else None

    def auto_box(self, item: Item, src: Source, s: Settings, page: m.Page):
        """The automatic crop, from the same decode the finished file uses: the Upload page works on
        the editor's image, a batch on a smaller one."""
        def make():
            img = (self.work_image(item) if page == "upload" else core.load(item.path, draft=core.DETECT_SIZE))[0]
            return core.auto_frame(img, src.dims, s, options.fill_pads(src.dims, s))[0]
        return self.frames.get((item.path, os.path.getmtime(item.path), s, page), make)

    def set_crop(self, item: Item, s: Settings, box):
        src = self.readable(item)
        if not s.crop.ratio:
            raise ApiError(409, "no_crop", "Shape is None: the whole photo is kept, so there is nothing to crop.")
        l, t, r, b = box
        if r - l < 1 or b - t < 1 or max(abs(v) for v in box) > 1_000_000:
            raise ApiError(422, "bad_crop", "The crop is empty or outside the photo.", "box")
        self.crops.set(adj_key(src.id, src.dims, s.crop.ratio),
                       core.fit_ratio(box, s.crop.ratio, src.dims, options.fill_pads(src.dims, s)))

    def step_crop(self, item: Item, s: Settings, page: m.Page, action: str):
        src = self.readable(item)
        if not s.crop.ratio:
            raise ApiError(409, "no_crop", "Shape is None: the whole photo is kept, so there is nothing to crop.")
        key = adj_key(src.id, src.dims, s.crop.ratio)
        if action == "reset":
            self.crops.remove(key)
            return
        box = self.crops.get(key) or self.auto_box(item, src, s, page)
        self.crops.set(key, adjustments.step(box, action, src.dims, s.crop.ratio, options.fill_pads(src.dims, s)))

    def editor(self, item: Item, s: Settings, page: m.Page) -> m.Editor:
        src = self.readable(item)
        pad = options.fill_pads(src.dims, s)
        auto = self.auto_box(item, src, s, page)
        saved = self.saved_box(item, src, s)
        return m.Editor(id=item.id, name=item.name, size=src.dims, ratio=s.crop.ratio, pad=core.pad3(pad),
                        box=core.fit_ratio(saved, s.crop.ratio, src.dims, pad) if saved else auto, auto_box=auto,
                        manual=saved is not None, eye_line=options.eye_guide(s), fill=options.editor_fill(s),
                        photo_url=self.media("photo", item))

    # ----------------------------------------------------------------------- results
    def output(self, item: Item, src: Source, s: Settings, box, priority: int = NOW) -> Output:
        """The finished file. src.base must be set (see resolve); box = hand-made crop or None."""
        mask, extend = self.ai_fns(s, priority)
        return self.outputs.get(
            (item.path, os.path.getmtime(item.path), s, src.base, box),
            lambda: core.make_crop(item.path, item.name, s, src.base, box, src.nbytes, mask, self.ai_key(item),
                                   extend, self.work_image(item)))

    def before(self, item: Item, s: Settings, box) -> bytes:
        return self.images.get(("before", item.path, os.path.getmtime(item.path), s, tuple(box)),
                               lambda: render.before_image(self.work_image(item)[0], core.probe(item.path), s, box))

    def preview_key(self, item: Item, src: Source, s: Settings, box):
        return item.path, os.path.getmtime(item.path), s, box

    def preview(self, item: Item, src: Source, s: Settings, box, priority: int = NOW):
        """Quick batch preview: (thumbnail, automatic box, label)."""
        mask, extend = self.ai_fns(s, priority)
        return self.previews.get(self.preview_key(item, src, s, box),
                                 lambda: render.preview_item(item.path, src.dims, s, box, self.ai_key(item),
                                                             mask, extend))

    def _remember(self, kind: str, what: tuple) -> str:
        """Name for one exact picture, and how to make it, so it also works after it left the cache."""
        try:
            changed = os.path.getmtime(what[0].path)
        except FileNotFoundError:                          # removed while it was being made
            self.item(what[0].id)
            raise
        key = hashlib.sha256(repr((kind, what, changed)).encode()).hexdigest()[:32]
        self._keep(self._media, key, (kind, what), 20000)
        return key

    def media(self, kind: str, *what) -> str:
        return self.signer.url(f"/api/media/{kind}/{self._remember(kind, what)}")

    def media_data(self, kind: str, key: str) -> tuple[bytes, str]:
        with self._lock:
            found = self._media.get(key)
        if found is None or found[0] != kind:
            raise ApiError(404, "gone", "This picture is no longer available.")
        item, *rest = found[1]
        self.item(item.id)
        if kind == "photo":
            def make():
                img = self.work_image(item)[0].copy()
                img.thumbnail((1600, 1600), Image.LANCZOS)
                return render.jpeg(render.flatten(img), 88)
            return self.images.get((kind, item.path, os.path.getmtime(item.path)), make), "image/jpeg"
        if kind == "before":
            return self.before(item, *rest), "image/jpeg"
        if kind == "preview":
            return self.preview(item, *rest)[0], "image/jpeg"
        if kind == "large":
            return self.large_preview(item, *rest), "image/jpeg"
        o = self.output(item, *rest)
        if not o.data:
            raise ApiError(422, "failed", o.note)
        if kind == "thumb":
            return self.images.get((kind, key), lambda: render.thumbnail(o.data)), "image/jpeg"
        return o.data, o.mime

    def rendered(self, item: Item, src: Source, s: Settings, seen: str | None, priority: int = NOW) -> m.Rendered:
        box = self.saved_box(item, src, s)
        o = self.output(item, src, s, box, priority)
        label, attention = render.friendly_label(o.crop)
        manual, ok = o.crop.startswith("manual"), o.data is not None
        return m.Rendered(
            id=item.id, source=item.name, status=o.status, note=o.note, warning=o.warning, label=label,
            attention=attention, manual=manual, seen=seen, filename=o.filename, folder=o.folder, mime=o.mime,
            source_size=o.src_size, size=o.out_size, bytes_in=o.bytes_in, bytes_out=o.bytes_out, quality=o.quality,
            image_url=self.media("result", item, src, s, box) if ok else None,
            thumb_url=self.media("thumb", item, src, s, box) if ok else None,
            before_url=self.media("before", item, s, o.crop_box)
            if ok and (options.has_effect(s) or not s.crop.ratio) else None,
            download_url=self.download_url(item, src, s, box) if ok else None)

    def large_preview(self, item: Item, src: Source, s: Settings, box, priority: int = NOW) -> bytes:
        def make():
            img = self.work_image(item)[0]
            k = img.width / src.dims[0]
            mask, extend = self.ai_fns(s, priority)
            return render.jpeg(core.render_crop(img, tuple(v * k for v in box), s, render.EDIT_MAX, False, mask,
                                                self.ai_key(item), extend), 90)
        return self.images.get(("large", item.path, os.path.getmtime(item.path), s, tuple(box)), make)

    def rendered_preview(self, item: Item, s: Settings, seen: str | None) -> m.Rendered:
        """Batch editor: the result at preview quality. The file itself is made by Convert."""
        src = self.readable(item)
        ed = self.editor(item, s, "batch")
        try:
            self.large_preview(item, src, s, ed.box)
            url, note = self.media("large", item, src, s, ed.box), ""
        except Exception as e:
            url, note = None, str(e)
        box = self.saved_box(item, src, s)
        label, attention = render.friendly_label(self.preview(item, src, s, box)[2])
        return m.Rendered(
            id=item.id, source=item.name, status="ok" if url else "error", note=note, label=label,
            attention=attention, manual=ed.manual, seen=seen, filename="", folder=s.crop.slug, mime="image/jpeg",
            source_size=src.dims, size=None, bytes_in=src.nbytes, bytes_out=0, quality=None, image_url=url,
            thumb_url=self.media("preview", item, src, s, box),
            before_url=self.media("before", item, s, ed.box) if options.has_effect(s) else None, download_url=None)

    # ----------------------------------------------------------------------- files
    def download_url(self, item: Item, src: Source, s: Settings, box) -> str:
        return self.signer.url(f"/api/download/{self._remember('result', (item, src, s, box))}")

    def download(self, key: str) -> Output:
        with self._lock:
            found = self._media.get(key)
        if found is None or found[0] != "result":
            raise ApiError(404, "gone", "This download is no longer available.")
        item, src, s, box = found[1]
        o = self.output(self.item(item.id), src, s, box)
        if not o.data:
            raise ApiError(422, "failed", o.note)
        self._record_once(key, "download", [(item, src, o)], s)
        return o

    def _record_once(self, key: str, action: str, made: list, s: Settings):
        """The window may fetch one download twice; history lists it once."""
        with self._lock:
            if (key, action) in self._recorded:
                return
            self._recorded.add((key, action))
        history.record([render.history_row(self.session, action, src, self.fingerprint(i), o, s)
                        for i, src, o in made])

    def save(self, item: Item, src: Source, s: Settings) -> m.Saved:
        o = self.output(item, src, s, self.saved_box(item, src, s))
        if not o.data:
            raise ApiError(422, "failed", o.note)
        path = OUTPUT_DIR / o.folder / o.filename
        if not is_inside(path, OUTPUT_DIR) or path.name != o.filename:
            raise ApiError(422, "bad_name", "That file name can't be used.")
        write_bytes(path, o.data)
        history.record([render.history_row(self.session, "save", src, self.fingerprint(item), o, s, str(path))])
        sid = secrets.token_hex(8)
        self._keep(self.saved, sid, str(path), 200)
        return m.Saved(id=sid, path=sources.short_path(str(path)))

    def one(self, item_id: str, s: Settings, choices: dict[str, str]) -> tuple[Item, Source]:
        """A photo on the Upload page with its output name, which depends on the others there."""
        item = self.item(item_id)
        self.readable(item)
        r = self.resolve(self.upload_items(), s, choices)
        src = next((x for x in r.keep if x.id == self.crop_id(item)), None)
        if src is None:
            raise ApiError(409, "left_out", f"{item.name} is left out as a duplicate.")
        return item, src

    def process(self, s: Settings, choices: dict[str, str]) -> m.Processing:
        """Make every photo on the Upload page; each result is sent as a 'result' event."""
        r = self.resolve(self.upload_items(), s, choices)

        def run(job: Job):
            job.update(total=len(r.keep), message=options.progress_note(s, "Converting"))
            items = [(self.item_of(x), x) for x in r.keep]
            seen = self.seen([i for i, _ in items], s)

            def make(item, src):
                if job.cancelled:
                    return None
                return self.rendered(item, src, s, seen.get(item.id), LATER)
            futures = {self.pool.submit(make, i, x): i for i, x in items}
            self._collect(job, futures, "result")
            core.release_memory()

        job = self.jobs.start("process", run, replace=True)
        return m.Processing(job=job.view(), conflicts=r.conflicts, skipped=self._skipped(r.rows),
                            unreadable=[self.view(self.item_of(x), x) for x in r.unreadable],
                            left_out=[self._id(x.id) if x.id.startswith("/") else x.id
                                      for x in r.all if x.duplicate_of])

    def _collect(self, job: Job, futures: dict, event: str):
        """Report results as they come. One failing photo doesn't stop the others."""
        left = set(futures)
        while left:
            done, left = wait(left, return_when="FIRST_COMPLETED")
            for f in done:
                if f.cancelled() or (f.exception() is None and f.result() is None):
                    continue
                item = futures[f]
                if (e := f.exception()) is not None:
                    self.bus.publish("photo_error", {"job_id": job.id, "id": item.id, "message": str(e)})
                else:
                    self.bus.publish(event, {"job_id": job.id, "item": f.result().model_dump(mode="json")})
                job.update(done=job.done + 1, current=item.name)
            if job.cancelled:
                for f in left:
                    f.cancel()
        job.check()

    @staticmethod
    def _skipped(rows: list[Output]) -> list[m.Skipped]:
        return [m.Skipped(source=o.source, note=o.note) for o in rows]

    # ----------------------------------------------------------------------- zip and report
    def keep_file(self, name: str, mime: str, data: bytes, on_fetch=None) -> str:
        key = secrets.token_hex(16)
        path = self.folder / f"export-{key}"
        path.write_bytes(data)
        self._add_file(key, name, mime, path, on_fetch)
        return self.signer.url(f"/api/exports/files/{key}")

    def _add_file(self, key, name, mime, path, on_fetch):
        with self._lock:
            self._files[key] = (name, mime, path, on_fetch)
            old = [self._files.popitem(last=False)[1] for _ in range(max(0, len(self._files) - 5))]
        for _, _, p, _ in old:
            p.unlink(missing_ok=True)

    def file(self, key: str):
        with self._lock:
            found = self._files.get(key)
        if found is None or not found[2].exists():
            raise ApiError(404, "gone", "This download is no longer available. Prepare it again.")
        if found[3]:
            found[3]()
        return found[:3]

    def _all_outputs(self, s: Settings, choices: dict[str, str], job: Job):
        r = self.resolve(self.upload_items(), s, choices)
        job.update(total=len(r.keep))
        made = []
        for src in r.keep:
            job.check()
            item = self.item_of(src)
            o = self.output(item, src, s, self.saved_box(item, src, s), LATER)
            made.append((item, src, o))
            job.update(done=len(made), current=item.name)
        return r, made

    def zip(self, s: Settings, choices: dict[str, str]) -> Job:
        def run(job: Job):
            _, made = self._all_outputs(s, choices, job)
            made = [x for x in made if x[2].data]
            if not made:
                raise ApiError(409, "nothing", "There are no finished photos to put in a zip.")
            key = secrets.token_hex(16)
            path = self.folder / f"export-{key}"
            with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
                for _, _, o in made:
                    z.writestr(f"{o.folder}/{o.filename}", o.data)
            light = [(i, x, replace(o, data=None)) for i, x, o in made]
            self._add_file(key, "mosaic-photo-editor.zip", "application/zip", path,
                           lambda: self._record_once(key, "zip", light, s))
            job.result = m.JobDetail(job=job.view(), file_url=self.signer.url(f"/api/exports/files/{key}"))
        return self.jobs.start("zip", run, replace=True)

    def report(self, req: m.ReportRequest) -> Job:
        """CSV of a finished batch, of a scanned folder, or of the Upload page."""
        old, scan = None, None
        if req.job_id:
            old = self.jobs.get(req.job_id)
            if old is None or not isinstance(old.payload, batch.Result):
                raise ApiError(404, "gone", "The result of that batch is no longer available.")
        elif req.scan_id:
            scan = self.scan(req.scan_id)
        s = self.settings(req.settings)

        def run(job: Job):
            if old:
                rows = old.payload.outputs + old.payload.skipped
            elif scan:
                r = self.resolve(scan.items, s, req.choices)
                _, exists = batch.plan(r.keep, s, scan.out_dir / s.crop.slug, self.crops.snapshot())
                rows = r.rows + exists + batch.unreadable_rows(r.unreadable)
            else:
                r, made = self._all_outputs(s, req.choices, job)
                rows = [o for _, _, o in made] + r.rows
            url = self.keep_file(batch.report_name(), "text/csv", core.report_csv(rows))
            job.result = m.JobDetail(job=job.view(), file_url=url)
        return self.jobs.start("report", run, replace=True)

    # ----------------------------------------------------------------------- folders
    def out_dir(self) -> Path:
        return self.destination or sources.default_destination(self.origin)

    def folders(self) -> m.Folders:
        def view(p) -> m.Folder:
            return m.Folder(path=str(p), label=sources.folder_label(str(p)), exists=os.path.isdir(p))
        default = sources.default_destination(self.origin)
        return m.Folders(
            origin=view(self.origin), destination=view(self.out_dir()),
            destination_is_default=self.destination is None, default_destination=view(default),
            recent_origins=[view(p) for p in sources.recent_origins() if os.path.isdir(p)][:4],
            recent_destinations=[view(p) for p in sources.recent_destinations() if p != str(default)][:4],
            can_pick=native.can_pick())

    def set_folder(self, which: str, raw: str | None) -> m.Folders:
        if which == "origin":
            path = Path(sources.normalize_path(raw or ""))
            if not raw or not path.is_absolute() or not path.is_dir():
                raise ApiError(422, "no_folder", f"Can't find {raw or 'the folder'}. Choose another folder.", "path")
            if not os.access(path, os.R_OK | os.X_OK):
                raise ApiError(422, "no_access", sources.explain_read_error(PermissionError(13, "Not allowed")), "path")
            self.origin, self.destination = path, None    # the destination follows the origin's name again
            sources.remember_origin(str(path))
        elif raw is None:
            self.destination = None
        else:
            path = Path(sources.normalize_path(raw))
            path = path if path.is_absolute() else OUTPUT_DIR / path
            self.check_destination(path)
            self.destination = path
            sources.remember_destination(str(path))
        return self.folders()

    @staticmethod
    def check_destination(path: Path):
        """Converted files may go anywhere of yours, but not into the app, its data or the system."""
        real = path.resolve()
        private = [APP_DIR, STATE_DIR, LOG_DIR, MODELS_DIR, *SYSTEM_DIRS]
        if real == Path("/") or ".." in path.parts or any(is_inside(real, d) for d in private):
            raise ApiError(422, "not_allowed", "Converted files can't be saved there. Choose another folder.", "path")
        if real.exists() and not real.is_dir():
            raise ApiError(422, "no_folder", "That is a file, not a folder.", "path")

    # ----------------------------------------------------------------------- batch
    def scan(self, scan_id: str) -> Scan:
        with self._lock:
            scan = self._scans.get(scan_id)
        if scan is None:
            raise ApiError(404, "gone", "This folder has to be read again.")
        return scan

    def start_scan(self, s: Settings, choices: dict[str, str], recursive: bool) -> Job:
        origin, out_dir = self.origin, self.out_dir()
        if not origin.is_dir():
            raise ApiError(422, "no_folder", f"Can't find {origin}. Choose another folder.", "origin")
        self.check_destination(out_dir)

        def run(job: Job):
            items = [self.register(str(p)) for p in sources.batch_photos(origin, out_dir, recursive)]
            job.update(total=len(items), message="Reading photos")
            for n, i in enumerate(items, 1):
                job.check()
                try:
                    self.source(i)
                    self.fingerprint(i)
                except OSError:
                    pass
                if n % 20 == 0 or n == len(items):
                    job.update(done=n, current=i.name)
            scan = Scan(secrets.token_hex(8), items, out_dir)
            self._keep(self._scans, scan.id, scan, 5)
            job.result = m.JobDetail(job=job.view(), scan=self.scan_view(scan, s, choices))
        return self.jobs.start("scan", run, replace=True)

    def scan_view(self, scan: Scan, s: Settings, choices: dict[str, str]) -> m.ScanView:
        r = self.resolve(scan.items, s, choices)
        folder, store = scan.out_dir / s.crop.slug, self.crops.snapshot()
        jobs, exists = batch.plan(r.keep, s, folder, store)
        return m.ScanView(
            id=scan.id, images=len(r.all), bytes=sum(x.nbytes for x in r.all), to_create=len(jobs),
            existing=len(exists), seen=len(self.seen([self.item_of(x) for x in r.keep], s)),
            adjusted=sum(adj_key(x.id, x.dims, s.crop.ratio) in store for x in r.keep), conflicts=r.conflicts,
            skipped=self._skipped(r.rows), unreadable=[self.view(self.item_of(x), x) for x in r.unreadable],
            read_errors=sorted({x.error.split(" [")[0] for x in r.unreadable}),
            output_folder=sources.short_path(str(folder)))

    def grid(self, scan: Scan, q: m.GridQuery) -> m.Grid:
        """One page of the preview grid. Previews not made yet are made in the background."""
        s = self.settings(q.settings)
        r = self.resolve(scan.items, s, q.choices)
        pairs = [(self.item_of(x), x) for x in r.keep if q.search.strip().lower() in x.filename.lower()]
        cropped = s.crop.ratio is not None
        flt = q.filter if cropped or q.filter in ("seen", "new") else "all"
        order = q.sort if cropped or q.sort != "attention" else "name"
        pre = {i.id: self.previews.peek(self.preview_key(i, x, s, self.saved_box(i, x, s))) for i, x in pairs}
        if flt in ("attention", "no_face") or order == "attention":
            missing = [(i, x) for i, x in pairs if pre[i.id] is None]
            # a preview that can't be cached (AI error) must not make the page ask for ever
            failed = self._failed_previews(s)
            missing = [(i, x) for i, x in missing if i.id not in failed]
            if missing:
                return m.Grid(ready=False, tiles=[], total=0, unfiltered=len(r.keep), page=1, pages=1,
                              job=self.start_previews(missing, s).view())
            pre.update({i: failed[i] for i in pre if pre[i] is None and i in failed})
        seen = self.seen([i for i, _ in pairs], s)
        manual = {i.id: self.saved_box(i, x, s) is not None for i, x in pairs}

        def label(i: Item) -> str:
            return pre[i.id][2] if pre[i.id] else ""

        def attention(i: Item) -> bool:
            return render.friendly_label(label(i))[1] and not manual[i.id]
        test = {"all": lambda i: True, "attention": attention,
                "no_face": lambda i: label(i).startswith("no face") and not manual[i.id],
                "adjusted": lambda i: manual[i.id], "not_adjusted": lambda i: not manual[i.id],
                "seen": lambda i: i.id in seen, "new": lambda i: i.id not in seen}[flt]
        rows = [(i, x) for i, x in pairs if test(i)]
        key = {"name": lambda p: p[0].name.lower(), "name_desc": lambda p: p[0].name.lower(),
               "newest": lambda p: -os.path.getmtime(p[0].path), "oldest": lambda p: os.path.getmtime(p[0].path),
               "largest": lambda p: -p[1].nbytes,
               "attention": lambda p: (not attention(p[0]), p[0].name.lower())}[order]
        rows.sort(key=key, reverse=order == "name_desc")
        pages = max(1, (len(rows) - 1) // PER_PAGE + 1)
        page = min(q.page, pages)
        shown = rows[(page - 1) * PER_PAGE: page * PER_PAGE]
        missing = [(i, x) for i, x in shown if pre[i.id] is None]
        return m.Grid(ready=True, tiles=[self.tile(i, x, s, pre[i.id], seen.get(i.id)) for i, x in shown],
                      total=len(rows), unfiltered=len(r.keep), page=page, pages=pages,
                      job=self.start_previews(missing, s).view() if missing else None)

    def tile(self, item: Item, src: Source, s: Settings, pre, seen: str | None) -> m.Tile:
        label, attention = render.friendly_label(pre[2]) if pre else (None, False)
        box = self.saved_box(item, src, s)
        manual = box is not None
        return m.Tile(id=item.id, name=item.name, label=label, attention=attention and not manual, manual=manual,
                      seen=seen, thumb_url=self.media("preview", item, src, s, box) if pre else None)

    def _failed_previews(self, s: Settings) -> dict:
        settings, when, failed = self._failed
        return failed if settings == s and time.time() - when < 60 else {}

    def start_previews(self, pairs: list[tuple[Item, Source]], s: Settings) -> Job:
        seen = self.seen([i for i, _ in pairs], s)

        def run(job: Job):
            job.update(total=len(pairs), message=options.progress_note(s, "Checking crops"))
            failed: dict = {}

            def make(item, src):
                if job.cancelled:
                    return None
                pre = self.preview(item, src, s, self.saved_box(item, src, s), LATER)
                if "AI error" in pre[2]:
                    failed[item.id] = pre
                return self.tile(item, src, s, pre, seen.get(item.id))
            self._collect(job, {self.pool.submit(make, i, x): i for i, x in pairs}, "preview")
            self._failed = (s, time.time(), failed)
        return self.jobs.start("previews", run, replace=True)

    def convert(self, scan: Scan, s: Settings, choices: dict[str, str], save_report: bool) -> Job:
        self.check_destination(scan.out_dir)

        def run(job: Job):
            r = self.resolve(scan.items, s, choices)
            store = self.crops.snapshot()
            todo, exists = batch.plan(r.keep, s, scan.out_dir / s.crop.slug, store)
            skipped = r.rows + exists + batch.unreadable_rows(r.unreadable)
            if not todo:
                raise ApiError(409, "nothing", "Nothing to convert: every file already exists in the destination "
                                               "folder.")
            job.update(total=len(todo), message=options.progress_note(s, "Converting"))
            prints = {x.id: self.fingerprint(self.item_of(x)) for x in todo}
            mask, extend = self.ai_fns(s, LATER)
            res = batch.run(todo, s, scan.out_dir, skipped, save_report, prints, store, self.session,
                            lambda n, total, o: job.update(done=n, current=o.source), lambda: job.cancelled,
                            mask, extend)
            made = [o for o in res.outputs if o.status in ("ok", "over cap")]
            job.payload = res
            self._keep(self.saved, job.id, res.out, 200)
            job.result = m.JobDetail(job=job.view(), batch=m.BatchResult(
                seconds=round(res.secs, 1), folder=sources.short_path(res.out), report=res.report,
                converted=len(made), not_started=res.not_started, bytes_out=sum(o.bytes_out for o in made),
                rows=[m.ReportRow(**o.row()) for o in res.outputs + res.skipped]))
        try:
            return self.jobs.start("convert", run, alone=True)
        except RuntimeError:
            raise ApiError(409, "busy", "A batch is already running.") from None

    # ----------------------------------------------------------------------- eyedropper
    def sample(self, item: Item, x: float, y: float) -> str:
        def small():
            img = render.flatten(self.work_image(item)[0])
            img.thumbnail((640, 480), Image.LANCZOS)
            return img
        img = small()
        return options.mean_color(img, min(int(x * img.width), img.width - 1), min(int(y * img.height), img.height - 1))

    def reveal(self, req: m.Reveal):
        if req.target == "timings":
            path = str(timing.LOG_FILE)
        else:
            with self._lock:
                path = self.saved.get(req.id or "")
        if not path or not os.path.exists(path):
            raise ApiError(404, "gone", "That file is no longer there.")
        native.reveal(path)

