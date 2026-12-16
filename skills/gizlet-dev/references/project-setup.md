# Start a project repository

Scaffold [browser play](distribution.md#play-in-the-gizletio-player) for every app that can run in a browser, and the other [distribution workflows](distribution.md) the agreed channels need, alongside the game's build commands.

Use this guide once the scope and project name are agreed and the project repository check in the skill entry point calls for a new repository. Create the repository on `main` in its own directory and make an initial commit before building features. Later work refines that baseline in focused commits.

## Initial commit

| File | Contents |
| --- | --- |
| `README.md` | What the gizlet does and who it is for, the agreed first scope, toolchain versions and setup for each development host, the `scripts/dev.sh` commands, controls, key files, and the license with any asset credits. [Gizlet Live's README](https://github.com/gizlet/live/blob/b17a04a0603d65396b11e41dc33618f78fea982d/README.md) is an example. |
| `AGENTS.md` | Rules for coding agents, based on the [AGENTS.md template](../assets/agents-template.md). Replace its uppercase placeholders, list the stack's commands and checks, and adapt the device rules to the project's targets and stack as the [development guide](development.md) describes. Link to the README instead of repeating it. |
| `LICENSE` | The license the user chooses for the project's code. Ask when the request leaves it open and suggest MIT, which Gizlet's example apps use. Name the user or the GitHub owner and the current year in the notice. |
| `gizlet.toml` | `id`, `name`, `version = "0.1.0"`, `runtime`, the [Store classification](store-listing.md#classification), optional `[[assets]]` slots for multi-platform shared packs, optional hosted DLCs (`required = false`), or local user-supplied game data / ROMs (`download = false` + `[[assets.detect]]`, Schema 4/5 — see [asset slots](desktop-packages.md#shared-asset-packs); use `kind = "runtime"` in the [shared runtimes guide](runtimes.md) only for cross-project engines and interpreters), and the planned `[[packages]]`. Include Gizlet OS (required) and, for an app, the web package (`wasm32-unknown-emscripten`) of [browser play](distribution.md#play-in-the-gizletio-player); add Windows or macOS packages only if the project opts in, as the [platform guide](desktop-packages.md) describes. Follow the [format specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) and choose an `id` that can stay fixed after the first release. Keep `version` plain, without a `-` or `+` suffix: on the GitHub route, once CI is set up, the first push to `main` publishes the development release `0.1.0-dev.N`, and the stable channel has nothing to install until `v0.1.0` is tagged, as the [release guide](release-github.md#release-channels) describes. A hosted gizlet's first upload is `0.1.0-dev.1`, as the [local release guide](release-local.md#versions) describes. |
| `.gitignore` | The stack's build outputs, `dist/`, and local editor and OS files. |
| Project scaffold | The smallest app on the chosen stack that fills whatever screen or window it opens on and lays out from its size ([Screen size](development.md#screen-size)), with `scripts/dev.sh` and committed lockfiles. |

Keep the license notices of any example code you copy, and record third-party assets in `ASSETS.md` as the [CC0 catalog](cc0-assets.md) describes. Write the README and `AGENTS.md` in English unless the user chooses another language for the repository.

Run `./scripts/dev.sh test`, and `./scripts/dev.sh run` where a display is available, before committing. Commit locally. Push only as part of a requested publication, following the [release guide](release.md). Report the commit and anything still missing for release, such as the icon or description.

## Refine

Make each later step its own commit, or its own pull request once the repository uses them. Typical steps are the core loop or first flow, controls and device checks, art and audio, the [Store listing](store-listing.md), and CI and release. Keep `./scripts/dev.sh test` passing at each commit. When commands, controls, structure, or rules change, update `README.md` and `AGENTS.md` in the same change.
