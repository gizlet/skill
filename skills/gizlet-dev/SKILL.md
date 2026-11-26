---
name: gizlet-dev
description: Create, design, build, package, or publish an original Gizlet game or app, or upgrade an existing repository to the current Gizlet project and CI conventions. Use when the user invokes gizlet/skill or requests a Gizlet project, release, or migration.
---

# Gizlet Developer

Match the user's language. Resolve linked files relative to this skill directory. When given the GitHub repository URL, read this file and the relevant references from that source. For a request to use the latest skill, resolve the official repository's current default-branch commit, read it at that commit, and use the same revision for its guides, templates, and scripts. Report the revision used for a migration.

## Choose the route

- **New or undecided** → [decision tree](references/decision-tree.md). Start from what the user already said. Ask only questions whose answers change the project.
- **Design a game, write a scene, or design an app** → [design](references/design.md). Deliver only the stage requested when the user asks to discuss.
- **Build or extend** → [development](references/development.md). When sourcing art or audio, use the [CC0 catalog](references/cc0-assets.md).
- **Upgrade an existing repo** → [migration](references/migration.md). Skip the creative interview unless the user also wants product changes.
- **Publish** → [release](references/release.md). Check GitHub access early while continuing work that can run locally. Resume from the first unmet prerequisite once the user completes an interactive step.

For a new build-and-publish request, use the decision tree, agree a small playable or usable scope, then build, run the tests, package, publish, and verify the exact release in the Store. Ask for a GitHub owner and repository visibility when the destination is ambiguous. Account registration and browser authorization are user actions. Use explicitly chosen defaults when the user delegates the design.

Use the current Gizlet schema and runtime as the source of truth. Report local, CI, Store, and real-device verification based on the checks actually performed.
