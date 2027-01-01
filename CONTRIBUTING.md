# Contributing to Mosaic Photo-Editor

Thanks for helping. Bug reports, ideas and pull requests are all welcome.

## Privacy first: no photos in the repository

Photos of people are personal data and often someone else's copyright. This repository is set up so
they can't be committed by accident:

- `.gitignore` is an **allowlist**: every file is ignored unless it is listed there. When you add a new
  source file, add it to `.gitignore` on purpose.
- A pre-commit check (`scripts/check-privacy.sh`) blocks image, raw, video and data files, `.env`
  files, files with image data under another name, and anything over 5 MB. The installer turns it on;
  in a fresh clone run `git config core.hooksPath .githooks`. Please don't bypass it with `--no-verify`.
- CI runs the same check on every pull request.
- Tests generate their test images in memory. Never add sample photos.
- In issues, describe the problem or share a screenshot of the interface. Only attach a photo of a
  person if you have their permission, and prefer stock photos with a clear licence.

## Development setup

```bash
git clone https://github.com/kev-williams/mosaic-photo-editor.git
cd mosaic-photo-editor
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt          # add -r requirements-ai.txt for the AI features
git config core.hooksPath .githooks
(cd web && npm ci --ignore-scripts && npm run build)      # needs Node 22.12 or later
python launcher.py                          # add --browser to use your browser
```

`MOSAIC_AI_FAKE=1 python launcher.py` swaps the AI models for simple stand-ins (an oval mask and
repeated edge pixels), so you can work on the interface without downloading 1 GB of models.

Use `MOSAIC_PHOTOS_DIR` and `MOSAIC_STATE_DIR` to keep test runs away from your real folders.

## Checks

```bash
ruff check .
pytest
scripts/check-privacy.sh --all
```

## The interface

Building needs Node 22.12 or later; running the app doesn't. After a change in `web/`, run `npm run build`
there and open the app again: it uses the newest build. After a change to the API, update the types with `python -m mosaic.api.schema > web/openapi.json` and
`npm run types`. The checks are `npm run lint`, `npm run typecheck`, `npm test` and `npm run e2e` (first
`npx playwright install webkit chromium`; set `MOSAIC_PYTHON` to your virtual environment's Python).

## Code layout

- `mosaic/core.py` is pure image processing with no interface code, so it can be reused by a
  command-line tool or a future native app. Keep it that way.
- `mosaic/ai.py` holds the models. Results are cached per photo; keep expensive work out of
  per-crop code paths so editing stays instant.
- `mosaic/options.py`, `adjustments.py`, `sources.py`, `render.py` and `batch.py` hold settings,
  saved crops, folders, previews and batch runs. No interface code here either.
- `mosaic/api/` is the local API for the interface (FastAPI). `security.py` checks every request,
  `state.py` does the work, `app.py` holds the routes. `python -m mosaic.api.schema` prints the schema.
- `web/` is the interface: a static export of Next.js that `mosaic/api/web.py` serves. Colours come
  only from the tokens in `web/src/app/globals.css`. Python decides everything about crops, names and
  files; the page only shows it.
- Interface text: plain, short, no emoji. British spelling is used throughout.

## Pull requests

- One change per pull request, with a short description of what and why.
- Add or update tests for behaviour changes.
- Add a line to `CHANGELOG.md` under an `Unreleased` heading.

## Releases (maintainers)

Installed copies offer every release to their users the next time the app opens, so test it first. The
`CHANGELOG.md` section of the version is what they read as "what's new": keep it plain. Releases are made from
`main`. To withdraw a bad version, release the last good code again with a higher number.

`scripts/package-app.sh` packs what the app downloads. Never remove `launcher.py --self-check`,
`scripts/install.sh --packages-only` or the `RELEASE` file: older copies rely on them to change to a new version.

Bump `__version__` in `mosaic/__init__.py`, add the version to `CHANGELOG.md`, then run
`./scripts/release.sh`. CI publishes the built interface for every change on `main` in the `web-builds`
prerelease, where the installer finds it by the git hash of `web/`; a release carries its own copy.
