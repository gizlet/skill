# Gizlet Developer Skill

Build an original handheld game or app with a coding agent, then package it and publish it to the Gizlet Store. Start a fresh project or bring an existing repository up to date.

Give your agent the repository link and a request:

> 根据 https://github.com/gizlet/skill 创建一个游戏并发布到 Gizlet 商店。
>
> 根据 https://github.com/gizlet/skill 的最新版本，把当前仓库升级成标准 Gizlet 项目，让合并到 main 后自动构建并发布。

An agent with GitHub or Git access can open [the skill instructions](skills/gizlet-dev/SKILL.md) and follow the linked guides directly. For recurring use, a recent GitHub CLI can install the skill for Codex:

```sh
gh skill install gizlet/skill gizlet-dev --agent codex --scope user
```

| Task | Guide |
| --- | --- |
| Choose a project and talk through the intended audience | [Decision tree](skills/gizlet-dev/references/decision-tree.md) |
| Define the gameplay, write a scene, or design an app | [Design](skills/gizlet-dev/references/design.md) |
| Find game art, interface icons, and sounds | [CC0 asset catalog](skills/gizlet-dev/references/cc0-assets.md) |
| Build locally and test on handhelds | [Development](skills/gizlet-dev/references/development.md) |
| Upgrade an existing repository and publish | [Migration](skills/gizlet-dev/references/migration.md) and [release guide](skills/gizlet-dev/references/release.md) |

The release guide covers GitHub registration, GitHub CLI setup, repository access, and Store verification. GitHub Actions performs the Store publish using its own identity. A physical device is needed for handheld playtesting.
