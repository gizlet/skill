# PROJECT_NAME

PURPOSE_SENTENCE Setup, controls, and key files are in [README.md](README.md).

## Commands

Run these from the repository root. `./scripts/dev.sh test` must pass before each commit. Also run `./scripts/dev.sh package` after changing the build, packaging, assets, or `gizlet.toml`.

| Command | Does |
| --- | --- |
| `./scripts/dev.sh run` | RUN_DESCRIPTION |
| `./scripts/dev.sh build` | BUILD_DESCRIPTION |
| `./scripts/dev.sh test` | TEST_DESCRIPTION |
| `./scripts/dev.sh package` | Writes the `.gzl` packages declared in `gizlet.toml` to `dist/` |

## Gizlet rules

- `gizlet.toml` describes the app for the Store and devices, as the [format specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) defines. Keep `id`, the package targets, and the save layout compatible with released versions.
- Every push to `main` publishes the development release `<version>-dev.<run number>` through CI, to the Store's dev channel. The tag `v<version>` on a commit in `main` publishes the stable release; after it, open a pull request that raises `version`. Keep `version` plain, without a `-` or `+` suffix, and change it only after a stable release or for an agreed release.
- Design for the handheld's D-pad, A, and B on every screen, with keyboard equivalents on desktop. Lay out from the screen's actual size, never a fixed resolution: the same package runs on every Gizlet OS handheld ([gizlet.io/install](https://gizlet.io/install)) and desktop windows of any size, so check at least 640×480, 1024×768, a non-4:3 screen such as 720×720, and a resized desktop window. Confirm and back follow the Launcher's A/B setting in `GIZLET_SWAP_AB`.
- Read the keyboard and controllers through gizlet/device-input (gizlet/skill's `references/desktop-input.md`), which applies the player's mapping everywhere. Do not add a key table of the app's own, and do not read keys in the browser build.
- Keep the web build (`./scripts/dev.sh web`) working, so the app can be played at gizlet.io before installing.
- Keep personal state under `GIZLET_SAVE_DIR`. Public resources may use `GIZLET_SHARED_DIR` when available. Choose localized text from `GIZLET_LANG`.
- Ship only code and assets the project may redistribute. Record each third-party asset in `ASSETS.md` and keep the license notices of copied code.
- Keep `README.md` and this file current when commands, controls, structure, or rules change.

Started with [gizlet/skill](https://github.com/gizlet/skill) at SKILL_REVISION. Use its migration guide to adopt newer conventions.
