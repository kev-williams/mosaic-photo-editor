<p align="center">
  <img src="assets/logo.svg" alt="Mosaic Photo-Editor" width="460">
</p>

<p align="center">
  <b>Convert, crop and size photos for websites and social media, in batches, on your own Mac.</b><br>
  Consistent headshots every time. AI background replacement and extension. Nothing leaves your computer.
</p>

<p align="center">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-C8343E"></a>
  <img alt="macOS 13.3+" src="https://img.shields.io/badge/macOS-13.3%2B-E06A35">
  <img alt="Python 3.11 to 3.13" src="https://img.shields.io/badge/python-3.11%E2%80%933.13-B8263A">
  <a href="https://github.com/kev-williams/mosaic-photo-editor/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/kev-williams/mosaic-photo-editor?color=D9453B"></a>
</p>

---

## Why Mosaic Photo-Editor

Staff pages, speaker lists and social posts look best when every photo is framed the same way.
Mosaic Photo-Editor finds each face and crops every photo so heads are the same size and sit at the
same height, then saves small, sharp files ready for the web.

- **Consistent headshots.** Face detection places the eyes about a third of the way down and sizes
  every head the same. Fine-tune any crop by dragging the frame.
- **Shapes for every use.** Profile 2:3, landscape 3:2, hero 16:9, social 1.91:1, square, or your own.
- **Small files.** WebP (default), JPEG, PNG or GIF, with an optional file-size cap per image.
- **AI background replacement.** Swap any backdrop for a plain colour (picker, hex code or eyedropper).
- **AI extender.** Not enough room above the head? It generates matching backdrop, and lengthens
  clothing below without smudging buttons or seams.
- **Batches.** Point it at a folder of hundreds of photos and review them in a grid before converting.
- **Remembers your work.** Photos you already exported in the last 7 days are marked.
- **Private.** Runs entirely on your Mac. No accounts, no uploads, no tracking.

## Install (macOS)

You need macOS 13.3 or later and Python 3.11 to 3.13
([Homebrew](https://brew.sh): `brew install python@3.12`). Apple silicon is recommended for the AI features.

Open Terminal and run:

```bash
/bin/zsh -c "$(curl -fsSL https://github.com/kev-williams/mosaic-photo-editor/releases/latest/download/install-mosaic.sh)"
```

The installer sets everything up and adds **Mosaic Photo-Editor** to `~/Applications`. Drag it to the
Dock. It opens in its own window; close the window (or press Cmd+Q, or use **Quit** in the app menu)
and it stops completely, freeing all memory.

### Updates

When the app opens, it asks GitHub whether there is a newer version. If so, **Update available** appears at the
top: it shows what changed and installs the version while you keep working. The new version is tested before it
is used, and starts with **Restart now** or the next time you open the app. If it can't start, the last version
is put back. Photos, saved crops, settings and history are not touched. **Check for updates...** in the app menu
looks again at any time.

### From the source code

To change the code yourself, install from a copy of the repository. Such a copy never updates itself.

```bash
git clone https://github.com/kev-williams/mosaic-photo-editor.git "$HOME/Applications/Mosaic Photo-Editor"
cd "$HOME/Applications/Mosaic Photo-Editor"
./scripts/install.sh
```

Update it with `git pull` and `./scripts/install.sh` again (only what changed is reinstalled). The installer
downloads the ready-made interface for your version. If there is none, it builds one, which needs
[Node](https://nodejs.org) 22.12 or later (`brew install node`).

## Using it

```mermaid
flowchart LR
    A["Photos<br>(drop, open a folder,<br>or Batch)"] --> B["Face detection<br>and framing"]
    B --> C["Optional AI<br>background / extender"]
    C --> D["Adjust any crop<br>(drag, nudge, zoom)"]
    D --> E["Save WebP / JPEG /<br>PNG / GIF"]
```

**Upload** is for quick jobs. Drop photos or folders on the main area, or press **Browse...** to pick
photos and folders together. The photo is in the centre, its result next to it, and all settings are on the
right. Click a photo in the strip at the bottom to open it.

- Drag the frame to move it, or a corner or edge to resize it. The result follows while you drag. It snaps
  to the centre and the edges; hold Option to stop that. The dashed line shows where the eyes should sit.
- The buttons below the photo move and zoom in small, exact steps. So do the arrow keys (Shift for bigger
  steps), **+** and **-**, pinching, and Cmd+scroll. The keyboard button lists all shortcuts.
- **Before / After** compares the result with the plain crop when background replacement or an extension is
  on (areas the AI will fill show as a checkerboard).
- **Download**, or **Save to Output**. A note says when a photo was already processed with the same format and
  size in the last 7 days. **Zip** and **CSV report** cover all photos.

**Batch** converts whole folders. Pick the **Origin folder** and **Destination folder** (each lists your
recent folders, with **Choose folder...** at the end). Check the crops in the previews: filter by *Needs
attention*, *No face found*, *Adjusted*, *Processed before* and more, search by name, sort, and click a photo
to adjust it. Then press **Convert**, which also applies settings you have just changed. You see the progress
and can **Cancel**: finished files stay, and pressing Convert again does the rest. Files go to
`Output/<folder name>/<shape>/` by default; files that already exist are skipped, except for photos you
adjusted by hand. A CSV report is optional.

### Settings

Settings are grouped from top to bottom: **Output** (format, quality), **Crop** (shape, position, file-size
cap), **Head and face** and **Background** (AI), **Extend canvas** and **File names**. Shape **None (whole
photo)** skips cropping and only resizes. The format applies straight away; for everything else, change as many
as you like, then press **Apply changes**: photos are only processed once.

The app menu (top right) has **Clear cache and unload AI**, **Storage and history...** and **Quit**. Storage and
history shows the record of processed files and the timing log, and can move everything in Input and Output to
the Trash (hold the button to confirm).

### Recommended file-size caps

| Use | Cap |
|---|---|
| Thumbnail or card (up to 600 px) | 30-80 KB |
| Profile headshot (800x1200) | 100-150 KB |
| Content or article image (1200 px) | 150-250 KB |
| Hero or full-width banner (1920 px) | 250-400 KB |

The cap lowers quality step by step until the file fits, never below 40. Every file is compared with the
original photo, and the result warns you if colours shift or fine detail is lost. JPEG files are usually
1.5-2x larger than WebP at the same quality.

## Where things are kept

| What | Where |
|---|---|
| The app (this repository) | wherever you cloned it, e.g. `~/Applications/Mosaic Photo-Editor` |
| App icon | `~/Applications/Mosaic Photo-Editor.app` |
| Your photos | `~/Pictures/Mosaic Photo-Editor/Input` and `Output` (you can also use any other folder) |
| Python environment, interface, AI models, history, crop adjustments | `~/Library/Application Support/Mosaic Photo-Editor` |
| Logs | `~/Library/Logs/Mosaic Photo-Editor` (includes `timings.csv`, see Storage and history in the app menu) |

Photos never live inside the app folder, so they can't end up in git. Every location can be changed with an
environment variable (`MOSAIC_PHOTOS_DIR`, `MOSAIC_STATE_DIR`, `MOSAIC_LOG_DIR`).

## AI features

AI runs inside the app on your Mac's GPU (Apple Metal), or on an NVIDIA GPU or the CPU elsewhere. Models
download once, on first use. Each time the app opens they load in the background, so they are ready by
the time you need them (set `MOSAIC_AI_PRELOAD=0` to load them only on first use and save memory).

| Feature | Model | Licence | Download |
|---|---|---|---|
| Background replacement | [BiRefNet-portrait](https://huggingface.co/ZhengPeng7/BiRefNet-portrait) | MIT | about 900 MB |
| AI extender | [LaMa](https://github.com/advimman/lama) (big-lama) | Apache-2.0 | about 200 MB |
| Face detection (always included) | [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) | MIT | 230 KB, in this repo |

Results are cached per photo, so after the first pass moving or zooming a crop is instant.
**Clear cache and unload AI** in the app menu also frees the models.

Want to try a different or fine-tuned cut-out model? Set `MOSAIC_AI_MODEL` to its Hugging Face id
(for example a BiRefNet variant). The model code is in [`mosaic/ai.py`](mosaic/ai.py).

## Docker (optional)

Prefer a container, or not on a Mac? Docker runs everything except the AI features (Docker can't use the
Mac's GPU).

```bash
cp docker/env.example docker/.env      # optional: change folders
docker compose -f docker/docker-compose.yml up -d --build
```

Open http://localhost:8501. Stop with `docker compose -f docker/docker-compose.yml down`.

## Uninstall

```bash
"$HOME/Library/Application Support/Mosaic Photo-Editor/app/scripts/uninstall.sh"
```

(In a copy of the repository: `./scripts/uninstall.sh`.)

Removes the app icon, the Python environment and the interface, and asks before removing models and history. Your photos
are never touched.

## Privacy

- Everything runs on your computer. Photos are never uploaded anywhere.
- No analytics: Hugging Face telemetry is switched off.
- The app only answers its own window: it listens on this computer only, and needs a key that is new at every
  launch. The pages can't load anything from outside.
- While the app runs it uses the internet for two things only: the one-time model download (Hugging Face and
  GitHub) when you first use an AI feature, and updates from GitHub. The update check only asks for the newest
  version number; it sends nothing about you, your Mac or your photos.
- The history database stores file names, sizes and dates, never image data.
- This repository refuses photos: `.gitignore` is an allowlist and a pre-commit check blocks image, raw,
  video and data files (see [CONTRIBUTING.md](CONTRIBUTING.md)).

## Project layout

| Path | What it does |
|---|---|
| `launcher.py` | Opens the app in its own window and stops it when the window closes |
| `mosaic/core.py` | Image processing: framing, cropping, extension, encoding. No interface code |
| `mosaic/ai.py` | AI models (background cut-out, extender) with per-photo caching |
| `mosaic/history.py` | SQLite history of processed files |
| `mosaic/update.py` | Checks for, prepares and changes to new versions |
| `mosaic/api/` | Local API (FastAPI) between the interface and the image processing |
| `web/` | Interface (React, Next.js as static files): Upload and Batch pages, crop editor, settings |
| `scripts/` | Install, build the app icon, uninstall, privacy check, release |
| `docker/` | Container setup (optional) |
| `tests/`, `web/e2e/` | Tests (photos are generated) |

## Contributing

Ideas, bug reports and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), and please
never attach photos of real people to issues unless you have their permission.

## License

[MIT](LICENSE). Third-party models and libraries keep their own licences: see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
