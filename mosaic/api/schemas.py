"""What the page sends and receives. The frontend's TypeScript types are generated from these."""
from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .. import core, options
from ..core import Settings

Shape = Literal["profile", "landscape", "hero", "social", "square", "full", "custom"]
Page = Literal["upload", "batch"]
Box = tuple[float, float, float, float]
Px = Annotated[int, Field(ge=16, le=10000)]
SHAPES = [p.slug for p in core.CROP_PRESETS] + ["custom"]


class In(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


# --------------------------------------------------------------------------- settings
class ByRatio(In):
    by: Literal["ratio"] = "ratio"
    width: int = Field(4, ge=1, le=100)
    height: int = Field(5, ge=1, le=100)
    max_width: Px = 1200


class ByPixels(In):
    by: Literal["pixels"]
    width: Px = 1200
    height: Px = 1500


class Draft(In):
    """Every choice in the settings panel. Custom size is either by ratio or by pixels, never both."""
    fmt: Literal["webp", "jpeg", "png", "gif"] = "webp"
    quality: int = Field(82, ge=1, le=100)
    lossless: bool = False
    sharpen: bool = True
    keep_meta: bool = False
    clean_names: bool = True
    add_variant: bool = True
    add_dims: bool = False
    prefix: str = Field("", max_length=100)
    shape: Shape = "full"
    longest_side: Px = core.NO_CROP.max_size[0]
    custom_size: Annotated[Union[ByRatio, ByPixels], Field(discriminator="by")] = ByRatio()
    custom_label: str = Field("custom", max_length=60)
    cap_kb: int | None = Field(None, ge=0, le=20000, description="null = recommended for the shape, 0 = no cap")
    anchor: Literal["face", "top", "center"] = "face"
    head_size: bool | None = Field(None, description="null = on for Profile, off for other shapes")
    head_percent: int = Field(int(core.HEAD_FRAC * 100), ge=25, le=55)
    replace_background: bool = False
    background_consent: bool = Field(False, description="the person said yes to using AI on the background")
    background_color: str = "#FFFFFF"
    background_headroom: bool = True
    extend: bool = False
    extend_fill: Literal["ai", "plain"] = "ai"
    extend_color: str = "#FFFFFF"
    extend_top: int = Field(10, ge=0, le=50)
    extend_side: int = Field(0, ge=0, le=50)
    extend_bottom: int = Field(0, ge=0, le=50)

    @field_validator("background_color", "extend_color")
    @classmethod
    def _hex(cls, v: str) -> str:
        if (c := options.norm_hex(v)) is None:
            raise ValueError("Not a valid hex code. Use 6 characters, e.g. #F2F2F2.")
        return c

    @field_validator("prefix")
    @classmethod
    def _prefix(cls, v: str) -> str:
        if any(c in "/\\:" or ord(c) < 32 for c in v) or v.strip().startswith("."):
            raise ValueError("The prefix can't start with a dot or contain / \\ or :")
        return v


def crop_preset(d: Draft) -> core.CropPreset:
    if d.shape == "full":
        return options.whole_photo(d.longest_side)
    if d.shape == "custom":
        c = d.custom_size
        if c.by == "pixels":
            return options.custom_by_pixels(c.width, c.height, d.custom_label)
        return options.custom_by_ratio(c.width, c.height, c.max_width, d.custom_label)
    return options.preset(d.shape)


def extend_limits(shape: Shape) -> dict[str, int]:
    """Highest allowed extension in percent. Portraits: clothing is only lengthened a little."""
    portrait = shape == "profile"
    return {"top": 50, "side": 15 if portrait else 50, "bottom": 10 if portrait else 50}


def to_settings(d: Draft, ai_ok: bool) -> Settings:
    """The settings that really apply: choices that don't belong together are left out, as in the panel."""
    crop = crop_preset(d)
    portrait, cropped = d.shape == "profile", crop.ratio is not None
    lossy = options.is_lossy(d.fmt, d.lossless)
    anchor = d.anchor if cropped else "center"
    if anchor == "face" and not core.FACE_DETECTION_AVAILABLE:
        anchor = "top"
    head_on = d.head_size if d.head_size is not None else portrait
    s = dict(crop=crop, anchor=anchor, head_frac=d.head_percent / 100 if anchor == "face" and head_on else 0.0,
             crop_cap_kb=(crop.cap_kb if d.cap_kb is None else d.cap_kb) if lossy else 0, quality=d.quality,
             lossless=d.lossless and d.fmt == "webp", sharpen=d.sharpen, keep_meta=d.keep_meta,
             clean_names=d.clean_names, add_variant=d.add_variant, add_dims=d.add_dims, prefix=d.prefix, fmt=d.fmt)
    if portrait and d.replace_background and d.background_consent and ai_ok:
        s.update(white_bg=True, extend_top=d.background_headroom, bg_color=d.background_color)
    if cropped and d.extend and (d.extend_fill == "plain" or ai_ok):
        most = extend_limits(d.shape)
        s.update(ai_extend=True, ext_top=min(d.extend_top, most["top"]) / 100,
                 ext_side=min(d.extend_side, most["side"]) / 100,
                 ext_bottom=min(d.extend_bottom, most["bottom"]) / 100,
                 ext_fill=d.extend_color if d.extend_fill == "plain" else "")
    return Settings(**s)


class Resolved(BaseModel):
    """What a draft means, for the captions and disabled fields in the panel."""
    shape_slug: str
    ratio: tuple[int, int] | None
    max_size: tuple[int, int]
    size_caption: str
    recommended_cap_kb: int
    cap_kb: int
    head_size: bool
    extend_limits: dict[str, int]
    enabled: dict[str, bool]
    ai_missing: str | None


def resolve(d: Draft, ai_ok: bool, install_hint: str) -> Resolved:
    s, crop = to_settings(d, ai_ok), crop_preset(d)
    (mw, mh), r = crop.max_size, crop.ratio
    if r is None:
        caption = (f"No cropping: the whole photo is kept. Photos longer than {mw} px on either side are reduced; "
                   "smaller photos keep their resolution.")
    elif d.shape == "custom" and d.custom_size.by == "pixels":
        caption = (f"Output is exactly {mw} × {mh} px (shape {r[0]}:{r[1]}). Photos smaller than that keep their "
                   "resolution: they are not enlarged.")
    else:
        caption = (f"Crops to {r[0]}:{r[1]}. Images larger than {mw} × {mh} px are reduced to it; smaller images "
                   "keep their resolution.")
    wants_ai = d.replace_background or (d.extend and d.extend_fill == "ai")
    lossy = options.is_lossy(d.fmt, d.lossless)
    return Resolved(
        shape_slug=crop.slug, ratio=r, max_size=crop.max_size, size_caption=caption, recommended_cap_kb=crop.cap_kb,
        cap_kb=s.crop_cap_kb, head_size=bool(s.head_frac), extend_limits=extend_limits(d.shape),
        enabled=dict(quality=lossy, cap=lossy, lossless=d.fmt == "webp", crop=r is not None,
                     head=s.anchor == "face", background=d.shape == "profile" and ai_ok, extend=r is not None,
                     extend_ai=ai_ok),
        ai_missing=install_hint if wants_ai and not ai_ok else None)


# --------------------------------------------------------------------------- requests
class Context(In):
    """Settings plus the answers to 'same name, different files': name -> photo id to keep, or 'all'."""
    settings: Draft = Draft()
    choices: dict[str, str] = {}


class PhotoContext(Context):
    page: Page = "upload"


class CropBox(PhotoContext):
    box: Box


class CropStep(PhotoContext):
    action: Literal["more", "less", "left", "right", "in", "out", "reset"]


class FolderChoice(In):
    which: Literal["origin", "destination"]
    path: str | None = Field(None, max_length=4096, description="null = the default destination")


class FolderPick(In):
    which: Literal["origin", "destination"]


class ScanRequest(Context):
    recursive: bool = False


class GridQuery(Context):
    filter: Literal["all", "attention", "no_face", "adjusted", "not_adjusted", "seen", "new"] = "all"
    sort: Literal["name", "name_desc", "newest", "oldest", "largest", "attention"] = "name"
    search: str = Field("", max_length=200)
    page: int = Field(1, ge=1)


class ConvertRequest(Context):
    save_report: bool = False


class ReportRequest(Context):
    job_id: str | None = Field(None, description="a finished batch")
    scan_id: str | None = Field(None, description="a folder that has not been converted")


class SamplePoint(In):
    item_id: str
    x: float = Field(ge=0, le=1, description="share of the width")
    y: float = Field(ge=0, le=1, description="share of the height")


class Preferences(In):
    theme: Literal["light", "dark"]


class Reveal(In):
    target: Literal["saved", "batch", "timings"]
    id: str | None = None


class EmptyFolders(In):
    confirm: Literal["empty input and output"]


# --------------------------------------------------------------------------- responses
class Problem(BaseModel):
    code: str
    message: str
    field: str | None = None


class Ok(BaseModel):
    ok: bool = True


class Health(BaseModel):
    ok: bool
    app: str
    api_version: int


class JobView(BaseModel):
    id: str
    kind: str
    state: Literal["queued", "running", "cancelling", "cancelled", "done", "failed"]
    done: int
    total: int
    current: str
    message: str
    error: str | None


class ItemView(BaseModel):
    id: str
    name: str
    bytes: int
    size: tuple[int, int] | None
    error: str
    browsed: bool


class Added(BaseModel):
    items: list[ItemView]
    added: int
    message: str


class Conflict(BaseModel):
    name: str
    choice: str
    options: list[ItemView]


class Skipped(BaseModel):
    source: str
    note: str


class Editor(BaseModel):
    """Everything the crop editor needs. All boxes are in pixels of the full-size photo."""
    id: str
    name: str
    size: tuple[int, int]
    ratio: tuple[int, int] | None
    pad: tuple[int, int, int]
    box: tuple[int, int, int, int]
    auto_box: tuple[int, int, int, int]
    manual: bool
    eye_line: float | None
    fill: str | None
    photo_url: str


class Rendered(BaseModel):
    """One finished photo (page 'upload') or its preview (page 'batch')."""
    id: str
    source: str
    status: str
    note: str
    warning: str = ""
    """Colour or detail lost compared with the original; empty when none was found. Also part of `note`."""
    label: str
    attention: bool
    manual: bool
    seen: str | None
    filename: str
    folder: str
    mime: str
    source_size: tuple[int, int] | None
    size: tuple[int, int] | None
    bytes_in: int
    bytes_out: int
    quality: int | None
    image_url: str | None
    thumb_url: str | None
    before_url: str | None
    download_url: str | None


class Processing(BaseModel):
    job: JobView
    conflicts: list[Conflict]
    skipped: list[Skipped]
    unreadable: list[ItemView]
    left_out: list[str] = Field(description="photo ids left out: duplicates, and files not kept in a name clash")


class Folder(BaseModel):
    path: str
    label: str
    exists: bool


class Folders(BaseModel):
    origin: Folder
    destination: Folder
    destination_is_default: bool
    default_destination: Folder
    recent_origins: list[Folder]
    recent_destinations: list[Folder]
    can_pick: bool


class ScanView(BaseModel):
    id: str
    images: int
    bytes: int
    to_create: int
    existing: int
    seen: int
    adjusted: int
    conflicts: list[Conflict]
    skipped: list[Skipped]
    unreadable: list[ItemView]
    read_errors: list[str]
    output_folder: str


class Tile(BaseModel):
    id: str
    name: str
    label: str | None
    attention: bool
    manual: bool
    seen: str | None
    thumb_url: str | None


class Grid(BaseModel):
    """ready = false: the filter or sorting needs every crop first; ask again when the job is done.
    job = previews still being made for this page; each arrives as a 'preview' event."""
    ready: bool
    tiles: list[Tile]
    total: int
    unfiltered: int
    page: int
    pages: int
    job: JobView | None


class ReportRow(BaseModel):
    source: str
    output: str
    variant: str
    source_dimensions: str
    output_dimensions: str
    source_kb: float
    output_kb: float | None
    saved_pct: int | None
    quality: int | None
    crop: str
    status: str
    note: str


class BatchResult(BaseModel):
    seconds: float
    folder: str
    report: str | None
    converted: int
    not_started: int
    bytes_out: int
    rows: list[ReportRow]


class JobDetail(BaseModel):
    job: JobView
    scan: ScanView | None = None
    batch: BatchResult | None = None
    file_url: str | None = None


class Saved(BaseModel):
    id: str
    path: str


class Color(BaseModel):
    color: str


class TimingRow(BaseModel):
    step: str
    runtime: str
    times: int
    median_s: float
    average_s: float


class Status(BaseModel):
    ai_available: bool
    ai_state: str
    ai_device: str | None
    input_files: int
    output_files: int
    history_count: int
    history_days: int
    timings: list[TimingRow]
    timings_url: str


class Emptied(BaseModel):
    removed: int
    errors: list[str]


class PresetView(BaseModel):
    slug: str
    name: str
    ratio: tuple[int, int] | None
    max_size: tuple[int, int] | None
    cap_kb: int


class FormatView(BaseModel):
    id: str
    label: str
    help: str


class CapAdvice(BaseModel):
    use: str
    cap: str


class Notes(BaseModel):
    title: str
    items: list[str]


class NewVersion(BaseModel):
    version: str
    size: int
    notes: list[Notes]


class UpdateView(BaseModel):
    can_install: bool
    how: str = Field(description="what to do instead when can_install is false")
    checked: bool
    error: str | None
    available: NewVersion | None
    ready: str | None = Field(description="version that is used from the next launch")
    failed: str | None = Field(description="version that was undone because it could not start")
    job: str | None = Field(description="the installation that is running, or the last one")
    can_restart: bool


class Bootstrap(BaseModel):
    app: str
    version: str
    api_version: int
    theme: Literal["light", "dark"]
    presets: list[PresetView]
    formats: list[FormatView]
    cap_advice: list[CapAdvice]
    defaults: dict[str, Draft]
    input_extensions: list[str]
    max_upload_bytes: int
    ai_available: bool
    ai_hint: str
    face_detection: bool
    can_pick: bool
    can_reveal: bool
    can_quit: bool
    in_docker: bool
    batch_job: str | None = Field(description="a batch that is still running, e.g. after the page was reloaded")
    events_url: str
