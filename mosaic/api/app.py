"""The routes. Plain `def` routes run in worker threads, so image work never blocks the event loop."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterable
from contextlib import aclosing, asynccontextmanager
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, FastAPI, File, Header, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from starlette.exceptions import HTTPException

from .. import APP_NAME, __version__, ai, core, history, native, options, timing
from ..paths import IN_DOCKER, INPUT_DIR, IS_MAC, OUTPUT_DIR, PREFS_FILE
from ..paths import count_files, empty_folder, read_json, write_json
from . import API_VERSION
from . import schemas as m
from .security import Guard, Signer
from .state import MAX_UPLOAD, ApiError, State
from .web import Web, build_folder

log = logging.getLogger("mosaic.api")
NO_STORE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
# 422 has a text of its own: Python's differs between versions, and the generated types must not
api = APIRouter(prefix="/api", responses={422: {"model": m.Problem, "description": "Invalid request"},
                                          "default": {"model": m.Problem}})


def state(request: Request) -> State:
    return request.app.state.mosaic


def attachment(name: str) -> dict:
    plain = name.encode("ascii", "replace").decode().replace('"', "'").replace("\\", "_").replace("?", "_")
    value = f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}"
    return {**NO_STORE, "Content-Disposition": value}


# --------------------------------------------------------------------------- app
@api.get("/health")
def health() -> m.Health:
    return m.Health(ok=True, app=APP_NAME, api_version=API_VERSION)


@api.get("/bootstrap")
def bootstrap(request: Request) -> m.Bootstrap:
    st = state(request)
    theme = read_json(PREFS_FILE, {}).get("theme")
    presets = [m.PresetView(slug=p.slug, name=p.name, ratio=p.ratio, max_size=p.max_size, cap_kb=p.cap_kb)
               for p in core.CROP_PRESETS]
    presets.append(m.PresetView(slug="custom", name="Custom", ratio=None, max_size=None, cap_kb=options.CUSTOM_CAP_KB))
    return m.Bootstrap(
        app=APP_NAME, version=__version__, api_version=API_VERSION, theme=theme if theme == "dark" else "light",
        presets=presets,
        formats=[m.FormatView(id=k, label=v, help=options.FORMAT_HELP[k]) for k, v in core.FORMAT_LABELS.items()],
        cap_advice=[m.CapAdvice(use=u, cap=c) for u, c in core.RECOMMENDED_CAPS],
        defaults={"upload": m.Draft(shape="full"), "batch": m.Draft(shape="profile")},
        input_extensions=sorted(core.INPUT_EXTS), max_upload_bytes=MAX_UPLOAD, ai_available=ai.available(),
        ai_hint=ai.INSTALL_HINT, face_detection=core.FACE_DETECTION_AVAILABLE, can_pick=native.can_pick(),
        can_reveal=IS_MAC, can_quit=native.in_window() or not IN_DOCKER, in_docker=IN_DOCKER,
        batch_job=st.jobs.running("convert"), events_url=st.signer.url("/api/events"))


@api.get("/events", response_class=EventSourceResponse)
async def events(request: Request, last_event_id: Annotated[str | None, Header()] = None,
                 ) -> AsyncIterable[ServerSentEvent]:
    """The one event stream: job, result, preview, photo_error, ai, update, resync."""
    last = int(last_event_id) if (last_event_id or "").isdigit() else None
    async with aclosing(state(request).bus.listen(last)) as stream:      # stop listening when the page goes
        async for n, event, data in stream:
            yield ServerSentEvent(id=str(n), event=event, data=data)
            if event == "hello":                    # a new page hears only of changes, so tell it where things stand
                yield ServerSentEvent(event="ai", data={"state": ai.warm_state()})


@api.post("/settings/resolve")
def resolve_settings(draft: m.Draft) -> m.Resolved:
    return m.resolve(draft, ai.available(), ai.INSTALL_HINT)


@api.put("/preferences")
def preferences(prefs: m.Preferences) -> m.Ok:
    write_json(PREFS_FILE, {**read_json(PREFS_FILE, {}), "theme": prefs.theme})
    return m.Ok()


# --------------------------------------------------------------------------- photos on the Upload page
@api.get("/items")
def items(request: Request) -> list[m.ItemView]:
    st = state(request)
    return [st.view(i) for i in st.upload_items()]


@api.post("/items/upload")
def upload(request: Request, files: Annotated[list[UploadFile], File()]) -> m.Added:
    st, new, refused = state(request), [], []
    for f in files:
        try:
            new.append(st.add_upload(f.filename or "", f.file))
        except ApiError as e:
            refused.append(e)
    if refused and not new:
        raise refused[0]
    st.show_on_upload(new)
    return m.Added(items=[st.view(i) for i in st.upload_items()], added=len(new),
                   message=" ".join(e.message for e in refused))


@api.post("/items/browse")
def browse(request: Request) -> m.Added:
    st = state(request)
    added, folders = st.add_paths(native.browse("Choose photos, or a folder of photos", str(INPUT_DIR)))
    note = f"Added {added} photo(s)" + (f" from {folders} folder(s)." if folders else ".")
    return m.Added(items=[st.view(i) for i in st.upload_items()], added=added,
                   message=note if added else "No new photos were added.")


@api.delete("/items")
def clear_items(request: Request, browsed_only: bool = False) -> m.Ok:
    state(request).remove(browsed_only=browsed_only)
    return m.Ok()


@api.delete("/items/{item_id}")
def remove_item(request: Request, item_id: str) -> m.Ok:
    state(request).remove([item_id])
    return m.Ok()


@api.post("/upload/process", status_code=202)
def process(request: Request, ctx: m.Context) -> m.Processing:
    st = state(request)
    return st.process(st.settings(ctx.settings), ctx.choices)


# --------------------------------------------------------------------------- one photo
@api.post("/items/{item_id}/editor")
def editor(request: Request, item_id: str, ctx: m.PhotoContext) -> m.Editor:
    st = state(request)
    return st.editor(st.item(item_id), st.settings(ctx.settings), ctx.page)


@api.put("/items/{item_id}/crop")
def set_crop(request: Request, item_id: str, req: m.CropBox) -> m.Editor:
    st = state(request)
    item, s = st.item(item_id), st.settings(req.settings)
    st.set_crop(item, s, req.box)
    return st.editor(item, s, req.page)


@api.post("/items/{item_id}/crop/step")
def step_crop(request: Request, item_id: str, req: m.CropStep) -> m.Editor:
    st = state(request)
    item, s = st.item(item_id), st.settings(req.settings)
    st.step_crop(item, s, req.page, req.action)
    return st.editor(item, s, req.page)


@api.post("/items/{item_id}/render")
def render_item(request: Request, item_id: str, ctx: m.PhotoContext) -> m.Rendered:
    st = state(request)
    s = st.settings(ctx.settings)
    if ctx.page == "batch":
        item = st.item(item_id)
        return st.rendered_preview(item, s, st.seen([item], s).get(item.id))
    item, src = st.one(item_id, s, ctx.choices)
    return st.rendered(item, src, s, st.seen([item], s).get(item.id))


@api.post("/items/{item_id}/save")
def save(request: Request, item_id: str, ctx: m.Context) -> m.Saved:
    st = state(request)
    s = st.settings(ctx.settings)
    return st.save(*st.one(item_id, s, ctx.choices), s)


@api.get("/media/{kind}/{key}", response_class=Response)
def media(request: Request, kind: Literal["photo", "result", "thumb", "before", "preview", "large"], key: str):
    data, mime = state(request).media_data(kind, key)
    return Response(data, media_type=mime, headers=NO_STORE)


@api.get("/download/{key}", response_class=Response)
def download(request: Request, key: str):
    o = state(request).download(key)
    return Response(o.data, media_type=o.mime, headers=attachment(o.filename))


# --------------------------------------------------------------------------- eyedropper
@api.post("/color/reference")
def color_reference(request: Request, file: UploadFile) -> m.ItemView:
    """Another image to pick a colour from, e.g. a graphic template. It isn't added to the page."""
    st = state(request)
    item = st.add_upload(file.filename or "", file.file)
    st.readable(item)
    return st.view(item)


@api.post("/color/sample")
def color_sample(request: Request, p: m.SamplePoint) -> m.Color:
    st = state(request)
    item = st.item(p.item_id)
    st.readable(item)
    return m.Color(color=st.sample(item, p.x, p.y))


# --------------------------------------------------------------------------- zip and report
@api.post("/exports/zip", status_code=202)
def export_zip(request: Request, ctx: m.Context) -> m.JobView:
    st = state(request)
    return m.JobView(**st.zip(st.settings(ctx.settings), ctx.choices).view())


@api.post("/exports/report", status_code=202)
def export_report(request: Request, req: m.ReportRequest) -> m.JobView:
    return m.JobView(**state(request).report(req).view())


@api.get("/exports/files/{key}", response_class=FileResponse)
def export_file(request: Request, key: str):
    name, mime, path = state(request).file(key)
    return FileResponse(path, media_type=mime, headers=attachment(name))


# --------------------------------------------------------------------------- folders and batch
@api.get("/folders")
def folders(request: Request) -> m.Folders:
    return state(request).folders()


@api.post("/folders/pick")
def pick_folder(request: Request, req: m.FolderPick) -> m.Folders:
    st = state(request)
    if not native.can_pick():
        raise ApiError(409, "no_picker", "There is no folder picker here. Type the path instead.")
    if req.which == "origin":
        path = native.pick_folder("Choose the folder with your photos", str(st.origin))
    else:
        path = native.pick_folder("Choose where converted files go", str(OUTPUT_DIR))
    return st.set_folder(req.which, path) if path else st.folders()


@api.post("/folders/set")
def set_folder(request: Request, req: m.FolderChoice) -> m.Folders:
    return state(request).set_folder(req.which, req.path)


@api.post("/batch/scan", status_code=202)
def scan(request: Request, req: m.ScanRequest) -> m.JobView:
    st = state(request)
    return m.JobView(**st.start_scan(st.settings(req.settings), req.choices, req.recursive).view())


@api.post("/batch/{scan_id}/summary")
def scan_summary(request: Request, scan_id: str, ctx: m.Context) -> m.ScanView:
    """The counts again for other settings or duplicate choices, without reading the folder."""
    st = state(request)
    return st.scan_view(st.scan(scan_id), st.settings(ctx.settings), ctx.choices)


@api.post("/batch/{scan_id}/query")
def grid(request: Request, scan_id: str, q: m.GridQuery) -> m.Grid:
    st = state(request)
    return st.grid(st.scan(scan_id), q)


@api.post("/batch/{scan_id}/convert", status_code=202)
def convert(request: Request, scan_id: str, req: m.ConvertRequest) -> m.JobView:
    st = state(request)
    return m.JobView(**st.convert(st.scan(scan_id), st.settings(req.settings), req.choices, req.save_report).view())


@api.get("/jobs/{job_id}")
def job(request: Request, job_id: str) -> m.JobDetail:
    j = state(request).jobs.get(job_id)
    if j is None:
        raise ApiError(404, "gone", "That task is no longer known.")
    detail = j.result or m.JobDetail(job=j.view())
    return detail.model_copy(update={"job": m.JobView(**j.view())})


@api.delete("/jobs/{job_id}")
def cancel_job(request: Request, job_id: str) -> m.JobView:
    j = state(request).jobs.get(job_id)
    if j is None:
        raise ApiError(404, "gone", "That task is no longer known.")
    j.cancel()
    return m.JobView(**j.view())


# --------------------------------------------------------------------------- maintenance
@api.get("/system/status")
def status(request: Request) -> m.Status:
    info = ai.status()
    rows = [m.TimingRow(step=r["step"], runtime=r["runtime"], times=r["times"], median_s=r["median s"],
                        average_s=r["average s"]) for r in timing.summary()]
    return m.Status(
        ai_available=info["available"], ai_state=info["warm"], ai_device=info["device"],
        input_files=count_files(INPUT_DIR), output_files=count_files(OUTPUT_DIR), history_count=history.stats()[0],
        history_days=history.RECENT_DAYS, timings=rows, timings_url=state(request).signer.url("/api/timings.csv"))


@api.post("/system/clear-cache")
def clear_cache(request: Request) -> m.Ok:
    state(request).clear_caches()
    return m.Ok()


@api.post("/system/empty-folders")
def empty_folders(request: Request, req: m.EmptyFolders) -> m.Emptied:
    """Moves everything in Input and Output to the Trash. The page asks for a press and hold first."""
    if state(request).jobs.running("convert"):
        raise ApiError(409, "busy", "Wait until the batch has finished, or cancel it first.")
    removed, errors = 0, []
    for folder in (INPUT_DIR, OUTPUT_DIR):
        n, e = empty_folder(folder)
        removed += n
        errors += e
    return m.Emptied(removed=removed, errors=errors)


@api.post("/system/reveal")
def reveal(request: Request, req: m.Reveal) -> m.Ok:
    state(request).reveal(req)
    return m.Ok()


@api.post("/system/quit")
def quit_app(request: Request) -> m.Ok:
    if IN_DOCKER:
        raise ApiError(409, "docker", "Stop the container to close the app.")
    state(request).close()
    native.quit_app()
    return m.Ok()


@api.get("/update")
def update_view(request: Request) -> m.UpdateView:
    return state(request).updates.view()


@api.post("/update/check")
def update_check(request: Request) -> m.UpdateView:
    """Asks GitHub for the newest version. Nothing about this computer or its photos is sent."""
    updates = state(request).updates
    if not updates.view().can_install:
        raise ApiError(409, "not_here", updates.view().how)
    updates.check()
    return updates.view()


@api.post("/update/install")
def update_install(request: Request) -> m.JobView:
    updates = state(request).updates
    if not updates.view().available:
        raise ApiError(409, "none", "There is no new version to install.")
    try:
        return m.JobView(**updates.install().view())
    except RuntimeError:
        raise ApiError(409, "busy", "The update is already being installed.") from None


@api.post("/update/restart")
def update_restart(request: Request) -> m.Ok:
    st = state(request)
    if st.jobs.running("convert"):
        raise ApiError(409, "busy", "A batch is still running. Wait for it to finish, or cancel it first.")
    if not st.updates.view().ready:
        raise ApiError(409, "none", "There is no new version to change to.")
    if not native.in_window():
        raise ApiError(409, "browser", "Quit the app and open it again to finish the update.")
    native.restart_app()
    return m.Ok()


@api.delete("/history")
def clear_history() -> m.Ok:
    history.clear()
    return m.Ok()


@api.delete("/timings")
def clear_timings() -> m.Ok:
    timing.clear()
    return m.Ok()


@api.get("/timings.csv", response_class=Response)
def timings_csv():
    return Response(timing.csv_bytes(), media_type="text/csv", headers=attachment("mosaic-timings.csv"))


# --------------------------------------------------------------------------- putting it together
async def _watch_ai(st: State):
    """Tells the pages when the AI models start loading, are ready, or could not load."""
    last = None
    while True:
        now = ai.warm_state()
        if now != last:
            last = now
            st.bus.publish("ai", {"state": now})
        await asyncio.sleep(0.5)


def problem(status: int, code: str, message: str, field: str | None = None) -> JSONResponse:
    return JSONResponse(m.Problem(code=code, message=message, field=field).model_dump(), status_code=status)


def create_app(token: str, hosts: set[str]) -> FastAPI:
    """hosts: the addresses ("127.0.0.1:8501") under which the page may be opened."""
    signer = Signer(token)
    st = State(signer)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        history.prune()
        watcher = asyncio.create_task(_watch_ai(st))
        st.updates.check_at_launch()
        yield
        watcher.cancel()
        st.close()

    # no docs pages: they load scripts from the internet. The schema is made by mosaic.api.schema.
    app = FastAPI(title=APP_NAME, version=str(API_VERSION), docs_url=None, redoc_url=None, openapi_url=None,
                  lifespan=lifespan)
    app.state.mosaic = st
    app.include_router(api)
    web = Web(build_folder(), token)

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def interface(request: Request, path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Not found")
        return web.respond(request)

    app.add_middleware(Guard, signer=signer, hosts=hosts)

    @app.exception_handler(ApiError)
    async def on_api_error(_, e: ApiError):
        return problem(e.status, e.code, e.message, e.field)

    @app.exception_handler(RequestValidationError)
    async def on_invalid(_, e: RequestValidationError):
        first = e.errors()[0]
        where = [str(p) for p in first["loc"] if p not in ("body", "query", "path", "settings")]
        return problem(422, "invalid", first["msg"].removeprefix("Value error, "), ".".join(where) or None)

    @app.exception_handler(HTTPException)
    async def on_http(_, e: HTTPException):
        return problem(e.status_code, "http", str(e.detail))

    @app.exception_handler(Exception)
    async def on_error(_, e: Exception):
        log.error("request failed", exc_info=e)
        return problem(500, "error", "Something went wrong. Details are in the log.")

    return app
