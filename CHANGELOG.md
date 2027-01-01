# Changelog

All notable changes to Mosaic Photo-Editor. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/).

## [2.0.0] - Unreleased

### Added
- Local API (`mosaic/api/`) for the new interface. It listens on this computer only and needs a token that
  changes at every launch.
- Every finished file is compared with the original photo. If colours shift or fine detail is lost, the result
  says so and what to change.
- **New interface** (`web/`, React). The photo is in the centre and the settings are on the right. The crop
  editor shows the result while you drag. Light and dark theme. It has everything the earlier one had, and:
  - Batch: **Cancel**, and the run goes on while you use the Upload page.
  - Drop whole folders on Upload.
  - The full crop editor in Batch, with buttons and keys to go to the next photo.
- **Updates in the app.** It checks GitHub for a newer version when it opens, shows what changed, and installs it
  while you work. A version that can't start is undone. Copies that run from the source code never change.
- Installing takes one line in Terminal, without git.
- The installer downloads the ready-made interface that matches your copy of the code; `--build-web` builds it
  on your Mac instead.

### Changed
- macOS 13.3 and Python 3.11 are now the oldest supported versions. Run `./scripts/install.sh` after updating;
  until then the app only shows a reminder to do so.
- Docker uses the new interface.
- Logic moved out of the interface into `mosaic/options.py`, `adjustments.py`,
  `sources.py`, `render.py` and `batch.py`. Saved crops and settings files keep their format.

### Removed
- The Streamlit interface (`app.py`, `mosaic/ui/`) and its packages. The installer removes them from the app's
  Python environment.

### Fixed
- The app now also stops its server when it is ended by a signal, such as `kill`.
- **Hold to empty Input and Output** no longer deletes files for good if the Trash can't be used.
- Extend canvas with AI: a faint light or dark band could show in a studio backdrop along the photo's old
  edge. New areas now start from the exact backdrop colour and follow its light, without steps.
- Photos taken in Adobe RGB came out dull when the camera only noted it in EXIF, without a colour profile.
- Print (CMYK) photos without a colour profile had wrong colours. They now use the macOS standard CMYK
  profile, with a note that colours are an estimate.
- A damaged colour profile, or a colour space the photo doesn't name, is now reported.
- JPEG keeps full colour detail at every quality when the file fits the size cap (files are about 15-20%
  larger). GIF colours are closer to the photo.
- Duplicates: **Keep all** could give a photo a name that another photo already had, so one file was
  missing from the output.
- Batch previews look for faces at the same size as the converted files, so both are framed alike.

## [1.2.0] - 2026-12-05

### Added
- **Dark mode** toggle (top right): black, graphite and amber theme. It switches straight away and is
  remembered between launches.
- Extend canvas: **Plain colour** fill with colour picker, hex code, eyedropper and White button. Works
  without the AI models; best for studio or graphic backdrops.

### Changed
- Crop editor redesigned: fits its column, corner and edge handles, snap guides, live size readout,
  pinch / Cmd+scroll / +/- zoom and an icon toolbar. The result panel matches the editor's size and no
  longer fades while it refreshes.
- Upload starts with Shape **None (whole photo)**.
- AI extender: generated backdrop is smoothed on every extended side; flat backdrops (e.g. white studio
  walls) get a clean solid fill instead of grey gradients at the edges.

### Fixed
- **Apply changes** now applies a hex code typed into a colour field straight away, without pressing
  Enter first (before, it needed a second click).
- Quitting the app window (Cmd+Q) no longer leaves the server running with the AI models loaded.
- The app sometimes didn't work when first opened: it now waits for the loading screen.
- Upload: loaded file names no longer sit under the **Browse...** button.
- Manual crop offsets beyond the photo were lost in the output with plain-colour fill.
- Crash previewing transparent PNGs when Shape is None.

## [1.1.0] - 2026-10-31

### Added
- Shape **None (whole photo)**: converts and resizes without cropping (set the longest side).
- Batch: **Image Previews** filters (needs attention, no face found, adjusted, not adjusted, processed
  before, new), search by file name, and sorting.
- Click any thumbnail to open it in the crop editor (Upload and Batch).

### Changed
- The output format is now the first setting in the Output section (a dropdown, WebP by default).
- Batch: **Convert** moved to the bottom of the Output section; it applies any changed settings first.
- Batch: **Origin Folder** and **Destination Folder** are single dropdowns with up to 4 recent folders
  and **Choose Folder...** at the end. Files that already exist are always skipped.
- Upload: **Browse...** sits in the middle of the drop area; the start-up hint text is gone.
- Thumbnail warnings are spelled out (for example "Too little space above the head") and no longer cut off.
- Removed the example file name under the settings.

### Fixed
- Batch: **Done** now closes the crop editor.

## [1.0.1] - 2026-10-31

### Added
- Timing log (sidebar > Timing log): how long app start, AI warm-up, each AI run, each photo and each
  batch take, saved to `timings.csv` in the logs folder. Use it to compare the Mac app with Docker.
  Set `MOSAIC_TIMING_LOG=0` to turn it off.

### Changed
- Much faster start: the app no longer loads the AI libraries just to check they are installed.
- AI models now load in the background as soon as the app opens, so the first background replacement
  or extension no longer waits for them. Progress bars say when the models are still loading.
- New start-up screen with the app icon and progress while the app opens.
- Upload: one **Browse...** button for photos and whole folders, under a larger drop area.
- Larger logo and name, top left.
- Settings panel: shorter. The EXIF note is now a **?** you can hover.
- Folder file counts in the settings panel are cached, so settings stay quick with large Output folders.

### Fixed
- The top of the page was hidden behind the navigation bar.
- On Apple silicon Macs the app icon could start the app in Intel mode (Rosetta), so it failed to load.

## [1.0.0] - 2026-10-31

First public release.

### Added
- Native Mac app: opens in its own window from an app icon; closing the window, Cmd+Q or **Quit** stops it.
- Upload and Batch pages with a top navigation bar.
- Consistent headshot framing with face detection (head size and eye line), six crop shapes plus custom.
- Crop editor: drag, resize from the corners, arrow keys, and one-click headroom, zoom and move buttons.
  Changes show straight away.
- Before / after comparison for background replacement and the AI extender.
- AI background replacement (BiRefNet-portrait) with colour picker, hex code and eyedropper.
- AI extender (LaMa) for all shapes; portraits are lengthened below without generating clothing.
- AI runs inside the app on the Apple GPU; results cached per photo so crop changes are instant.
- **Apply changes**: set several options, then process once.
- Output as WebP, JPEG, PNG or GIF, with optional file-size caps.
- Native folder and file pickers on both pages.
- Processing history (SQLite): a **!** marks photos already exported with the same format and size in
  the last 7 days.
- Hold-to-confirm button to move everything in the Input and Output folders to the Trash.
- Docker setup as an alternative (without AI features).
- Privacy guards: allowlist `.gitignore`, pre-commit and CI checks that block photos and data files.
