# Gizlet 开发 Skill

[English](README.md)

用编程 agent 制作原创掌机游戏或应用，再打包并发布到 Gizlet 商店。你可以从零开始，也可以把现有仓库升级到当前的 Gizlet 项目规范。

可以直接给 agent 发下面这样的请求。

> 根据 https://github.com/gizlet/skill 创建一个游戏并发布到 Gizlet 商店。
>
> 根据 https://github.com/gizlet/skill 的最新版本，把当前仓库升级到最新的 Gizlet 项目规范，并配置 CI，让合并到 main 后自动构建，有新版本时自动发布。

能访问 GitHub 或使用 Git 的 agent 可以直接读取 Skill 并按指南操作。[Skill 说明](skills/gizlet-dev/SKILL.md)

如果经常使用，可以通过较新版本的 GitHub CLI 将 Skill 安装到 Codex。

```sh
gh skill install gizlet/skill gizlet-dev --agent codex --scope user
```

| 任务 | 指南 |
| --- | --- |
| 选题并梳理目标用户和使用场景 | [决策树](skills/gizlet-dev/references/decision-tree.md) |
| 设计玩法、撰写剧本或规划应用功能 | [设计指南](skills/gizlet-dev/references/design.md) |
| 寻找游戏美术、界面图标和音效 | [CC0 素材目录](skills/gizlet-dev/references/cc0-assets.md) |
| 在本地构建并在掌机上测试 | [开发指南](skills/gizlet-dev/references/development.md) |
| 升级现有仓库并发布 | [迁移指南](skills/gizlet-dev/references/migration.md)、[发布指南](skills/gizlet-dev/references/release.md) |

在已有 Gizlet 项目的仓库里继续开发时，agent 会复用该仓库。如果从普通目录或其他仓库开始新项目，agent 会引导你创建独立的本地 Git 仓库。需要发布时，agent 会确认 GitHub 仓库归属、名称和可见性，再创建 GitHub 仓库。如果你需要注册或登录 GitHub，agent 会引导你在浏览器里完成。GitHub Actions 使用自己的身份发布到商店。掌机试玩需要实体设备。
