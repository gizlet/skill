---
name: gizlet-dev
description: Create, design, build, package, or publish an original Gizlet game or app, diagnose stutter and optimize performance, prepare Gizlet Store metadata and listing art, or check and upgrade an existing Gizlet project.
---

# Gizlet Developer

Match the user's language. Resolve linked files relative to this skill directory. When given the GitHub repository URL, read this file and the relevant references from that source. For a request to use the latest skill, resolve the official repository's current default-branch commit, read it at that commit, and use the same revision for its guides, templates, and scripts. Report the revision used for a migration.

## Choose the route

- **Browser play or standalone desktop downloads** → [distribution guide](references/distribution.md). Every app that can run in a browser ships a web package so it can be played at gizlet.io; use the guide when planning a new app's channels or adding them to an existing repository.

- **New or undecided** → [decision tree](references/decision-tree.md). Start from what the user already said, even when that is only "develop an app". Interview the user with questions whose answers change the project, then write the goal and have the user confirm it before you build or publish anything.
- **Design a game, write a scene, or design an app** → [design](references/design.md). Deliver only the stage requested when the user asks to discuss.
- **Write or update `gizlet.toml` metadata** → [Store classification](references/store-listing.md#classification). Fill in `kind`, the app's `category`, optional `platform` (for any `kind = "app"`, defaulting to `native`), and any matching `subcategories` from the official catalog.
- **Design or update a Store card or listing art** → [Store card art](references/design.md#store-card-art) for the shell color, repeatable pattern, and icon.
- **Build or extend** → [development](references/development.md). When sourcing art or audio, use the [CC0 catalog](references/cc0-assets.md). For the Gizlet OS package, optional Windows and macOS packages, and [asset slots (`.gzla`, optional DLCs, local `download = false` assets, and `[[assets.detect]]`, Schema 4/5)](references/desktop-packages.md#shared-asset-packs), use the [platform guide](references/desktop-packages.md). For keyboard and controller input anywhere, follow the [input guide](references/desktop-input.md): read them through gizlet/device-input, so the player's key and controller settings reach the app. For browser play, follow [the gizlet.io player](references/distribution.md#play-in-the-gizletio-player).
- **Package a JavaScript/TypeScript (`runtime-bunjs`), direct-runner, or emulator game/app, or build a shared runtime (`kind = "runtime"`, Schema 3)** → [shared runtimes guide](references/runtimes.md) for all 15 official shared runtimes (noting `io.gizlet.runtime-pm` is frozen/legacy), Bun extraction from the base OS, `runner`, `runtimes`, `payload`, `args`, `platform`, `mount_names`, the unified runner CLI contract, non-root `GIZLET_UINPUT_SOCK` sandbox rules, copyright/DMCA rules, and Schema 5 shell packages (`download = false` local game data / ROM slots with `[[assets.detect]]`).
- **Port an existing game or migrate a PortMaster package** → [porting guide](references/porting.md). Do not use the frozen legacy `io.gizlet.runtime-pm` runtime for new ports; choose a native AArch64 launcher (`entry = "bin/launch"`, optional `runtimes = [...]`) or a direct single-engine runner (`runner = "github.com/gizlet/runtime-*"`), use `platform = "port"` when game data is supplied via `[[assets]]`, keep copyrighted files local (`download = false`), and omit `port.sqfs`.
- **Share public content between profiles or download after exit** → [shared directories and downloads](references/shared-downloads.md).
- **Keep music, radio or other audio playing after the player goes home** → [background audio](references/background-audio.md): declare `background = ["audio"]` in `gizlet.toml` and `manifest.json`, and report a media session.
- **Build a custom home launcher, or an app that asks Gizlet OS for its apps, status, files or saves** → [custom launchers](references/custom-launchers.md): declare `permissions` in `gizlet.toml` and `manifest.json`, use the host proxy in `GIZLET_HOST_SOCK`, and test beside `gizlet host mock`; start from the [launcher sample](assets/launcher-sample/).
- **Add text or icons to a raylib UI** → [Gizlet Sans](references/development.md#shared-fonts-for-raylib) for system font loading and compatibility with desktop and older Runtime images.
- **Optimize performance or investigate a slowdown** → use the [performance guide](references/performance.md) to recommend one likely cause, a test that can rule it out, and a stopping condition. For a diagnosis-only request, deliver that plan.
- **Check, fix, or upgrade an existing repo** → [check and fix guide](references/migration.md), starting with its project check script. Skip the creative interview unless the user also wants product changes.
- **Publish** → [release](references/release.md) (decide the route first), with a complete [Store listing](references/store-listing.md). On the GitHub route, check GitHub access early while continuing work that can run locally. Resume from the first unmet prerequisite once the user completes an interactive step.

## Choose the project repository

For build, migration, and publication requests, resolve the repository for the game or app before writing files or pushing. Inspect the Git root with `git rev-parse --show-toplevel` and check for a root `gizlet.toml` that describes the requested project.

- If the user is working on the Gizlet in that checkout, reuse its repository. If the user names a different target or explicitly asks to adopt an existing non-Gizlet project, use the named project.
- For a new game or app without a matching repository, guide the user to create a dedicated project. Once the project name is clear, use the working directory if it is empty or is a Git repository with no commits and no files, which the user likely prepared for the project. Otherwise initialize a local Git repository on `main` in a separate directory, outside any unrelated checkout. Make the initial commit on `main` as the [project setup guide](references/project-setup.md) describes. For a requested publication on the GitHub route, follow the [GitHub repository setup](references/release-github.md#github-repository-setup) to create the corresponding remote and point its Website URL at its `gizlet.io` page. Continue local work while the user finishes account registration or browser authorization.
- For publication or migration of an existing project whose checkout cannot be identified, ask where its repository or source is. Use it as the source for the requested work.

For a new build-and-publish request, use the decision tree: interview the user, write the goal for review and wait for the user to confirm it. Only then make the initial commit, and refine, test, package, publish, and verify the exact release in the Store. Use explicitly chosen defaults when the user delegates the design, and list them in the goal.

Use the current Gizlet schema and runtime as the source of truth. Report local, CI, Store, and real-device verification based on the checks actually performed.
