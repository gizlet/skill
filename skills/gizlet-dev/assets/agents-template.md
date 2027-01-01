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
- Keep `version` plain, without a `-` or `+` suffix. Follow the project's [publishing route](https://github.com/gizlet/skill/blob/main/skills/gizlet-dev/references/release.md). Confirm the intended release and channel before publishing.
- Design for the handheld's D-pad, A, and B on every screen, with keyboard equivalents on desktop. Lay out from the screen's actual size, never a fixed resolution: the same package runs on every Gizlet OS handheld ([gizlet.io/install](https://gizlet.io/install)) and desktop windows of any size, so check at least 640×480, 1024×768, a non-4:3 screen such as 720×720, and a resized desktop window. Confirm and back follow the Launcher's A/B setting in `GIZLET_SWAP_AB`.
- Read the keyboard and controllers through `gizlet-device-input >= v2.4.0` (or `rayui >= v0.13.0` / `game-kit >= v0.4.0`, or `flutter_gizlet >= v0.4.2` + `gizlet_device_input` `ref: v2.4.0` for Flutter; see gizlet/skill's `references/desktop-input.md`), which decodes Gizlet OS `v0.37.0+`'s canonical Linux `xpad` virtual gamepad and applies `GIZLET_SWAP_AB` / `GIZLET_INPUT_CONFIG` once everywhere. Do not add a key table of the app's own, do not swap `GIZLET_SWAP_AB` a second time, do not inject `SDL_GAMECONTROLLERCONFIG` / `r36s_Gamepad` overrides, and do not read keys in the browser build.
- For a web target, check `./scripts/dev.sh web` and test browser play before publishing.
- Keep personal state under `GIZLET_SAVE_DIR`. Public resources may use `GIZLET_SHARED_DIR` when available. Choose localized text from `GIZLET_LANG`.
- Ship only code and assets the project may redistribute. Record each third-party asset in `ASSETS.md` and keep the license notices of copied code.
- Keep `README.md` and this file current when commands, controls, structure, or rules change.

Started with [gizlet/skill](https://github.com/gizlet/skill) at SKILL_REVISION. Use its migration guide to adopt newer conventions.
