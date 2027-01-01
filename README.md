# Gizlet Skills

[简体中文](README.zh-CN.md)

Use a coding agent to install the Gizlet desktop app, prepare or update a Gizlet OS system card in the app, or build and publish an original handheld game or app.

Send your agent a request like one of these.

> Use https://github.com/gizlet/skill to create a game and publish it to the Gizlet Store.
>
> Use https://github.com/gizlet/skill to publish this game to the Gizlet Store from my computer. I don't have a GitHub account.
>
> Use the latest version of https://github.com/gizlet/skill to update this repository to the current Gizlet conventions. Set up CI so every merge into main publishes a development release and a version tag publishes a stable release.
>
> Use https://github.com/gizlet/skill to check this repository and fix everything that does not follow the Gizlet conventions.
>
> Use https://github.com/gizlet/skill to optimize this game on my handheld. Turning the camera stutters. Which cause would you test first, and how would you measure it?
>
> I inserted a TF card. Use https://github.com/gizlet/skill to identify it and help me install Gizlet OS.
>
> Use https://github.com/gizlet/skill to install the Gizlet desktop app on this computer.

An agent with GitHub or Git access can open the relevant skill and follow its guides directly. [Development](skills/gizlet-dev/SKILL.md) · [System card setup](skills/gizlet-flash/SKILL.md) · [Desktop installation](skills/gizlet-desktop/SKILL.md)

For recurring use, install all three skills for Codex with a recent GitHub CLI.

```sh
gh skill install gizlet/skill --all --agent codex --scope user
```

| Task | Guide |
| --- | --- |
| Choose a project and talk through the intended audience | [Decision tree](skills/gizlet-dev/references/decision-tree.md) |
| Define the gameplay, write a scene, or design an app | [Design](skills/gizlet-dev/references/design.md) |
| Create the project repository and its first commit | [Project setup](skills/gizlet-dev/references/project-setup.md) |
| Find game art, interface icons, and sounds | [CC0 asset catalog](skills/gizlet-dev/references/cc0-assets.md) |
| Build locally and test on handhelds | [Development](skills/gizlet-dev/references/development.md) |
| Run a JS/TS app, an engine game or emulator homebrew on a shared runtime, or build one | [Shared runtimes guide](skills/gizlet-dev/references/runtimes.md) |
| Port an existing game or migrate a PortMaster package | [Porting guide](skills/gizlet-dev/references/porting.md) |
| Ship Gizlet OS, web and optional Mac and Windows packages, with asset slots for `.gzla` packs, optional DLCs and local game data | [Platform guide](skills/gizlet-dev/references/desktop-packages.md) |
| Publish for browser play (gizlet.io player, GitHub Pages) and optional standalone Mac and Windows installers | [Distribution workflows](skills/gizlet-dev/references/distribution.md) |
| Read the keyboard and controllers on Gizlet OS (`xpad`, `GIZLET_SWAP_AB`), desktop, and web through `gizlet/device-input` | [Input guide](skills/gizlet-dev/references/desktop-input.md) |
| Keep music or radio playing after the player goes home on Gizlet OS | [Background audio](skills/gizlet-dev/references/background-audio.md) |
| Build a custom home launcher, a handheld Store installer, or an app that asks Gizlet OS for its apps, status, files, saves, asset scans, or Store installs | [Custom launchers](skills/gizlet-dev/references/custom-launchers.md) and the [launcher sample](skills/gizlet-dev/assets/launcher-sample/) |
| Diagnose stutter or optimize a slow interaction | [Performance guide](skills/gizlet-dev/references/performance.md) |
| Check an existing repository, fix what breaks the conventions, upgrade it, and publish | [Check and fix guide](skills/gizlet-dev/references/migration.md) and [release guide](skills/gizlet-dev/references/release.md) |
| Publish from your computer with only a Gizlet account, or from GitHub with GitHub Actions | [Release guide](skills/gizlet-dev/references/release.md): [from this computer](skills/gizlet-dev/references/release-local.md) or [with GitHub](skills/gizlet-dev/references/release-github.md) |
| Identify a TF card, install or update Gizlet OS in the desktop app, and check first boot | [Flashing skill](skills/gizlet-flash/SKILL.md) |
| Install the Gizlet Launcher for macOS or Windows | [Desktop skill](skills/gizlet-desktop/SKILL.md) |

When you work on a Gizlet in its own checkout, the agent reuses that repository. When you start a project outside its own Gizlet checkout, the agent guides you through creating a dedicated local Git repository. Its first commit holds a runnable skeleton with `README.md`, `AGENTS.md`, `gizlet.toml`, and the license you choose. Later changes refine it in separate commits. If you request publication, the agent first asks which of two routes the gizlet takes, once:

- **From this computer**, you need only a Gizlet account. After you click Allow on gizlet.io, the agent builds the packages locally and uploads them with `gizlet-publish.py`. Each upload stamps `<version>-dev.<build>` locally (zero-copy) and publishes a development build; when you ask for a stable release, it points the stable channel at that build immediately (or rolls back to the previous stable build). You can later bind a GitHub repository in the publish console, so pushes upload builds too.
- **With GitHub**, the agent can create the GitHub repository once the owner, name, and visibility are clear. If you need a GitHub account or need to sign in, the agent guides you through the browser. GitHub Actions publishes to the Store using its own identity: every push to `main` releases `<version>-dev.<run number>` to the Store's development channel, and pushing the tag `v<version>` releases the stable version.

Handheld playtesting requires a physical device.
