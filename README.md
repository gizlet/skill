# Gizlet Developer Skill

[简体中文](README.zh-CN.md)

Build an original handheld game or app with a coding agent, then package it and publish it to the Gizlet Store. Start a fresh project or bring an existing repository up to date.

Send your agent a request like one of these.

> Use https://github.com/gizlet/skill to create a game and publish it to the Gizlet Store.
>
> Use the latest version of https://github.com/gizlet/skill to update this repository to the current Gizlet conventions. Set up CI so merges into main build the project and publish new versions.

An agent with GitHub or Git access can open the skill and follow its guides directly. [Skill instructions](skills/gizlet-dev/SKILL.md)

For recurring use, install the skill for Codex with a recent GitHub CLI.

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

When you work on a Gizlet in its own checkout, the agent reuses that repository. When you start a project outside its own Gizlet checkout, the agent guides you through creating a dedicated local Git repository. If you request publication, it can create the GitHub repository once the owner, name, and visibility are clear. If you need a GitHub account or need to sign in, the agent guides you through the browser. GitHub Actions publishes to the Store using its own identity. Handheld playtesting requires a physical device.
