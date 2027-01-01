# Gizlet Skills

[English](README.md)

用编程 agent 安装 Gizlet 桌面程序，在程序里制作或更新 Gizlet OS 系统卡，或制作原创掌机游戏和应用并发布到 Gizlet 商店。

可以直接给 agent 发下面这样的请求。

> 根据 https://github.com/gizlet/skill 创建一个游戏并发布到 Gizlet 商店。
>
> 根据 https://github.com/gizlet/skill 从我的电脑把这个游戏直接发布到 Gizlet 商店。我没有 GitHub 账号。
>
> 根据 https://github.com/gizlet/skill 的最新版本，把当前仓库升级到最新的 Gizlet 项目规范，并配置 CI，让每次合并到 main 都发布开发版，打版本 tag 时发布稳定版。
>
> 根据 https://github.com/gizlet/skill 检查当前仓库，并修复所有不符合 Gizlet 规范的地方。
>
> 用 https://github.com/gizlet/skill 优化性能。这个游戏在掌机上转镜头时会卡，先判断最值得查的原因，再给一个能验证它的测试方法。
>
> 我插了一张 TF 卡。请根据 https://github.com/gizlet/skill 帮我识别这张卡并安装 Gizlet OS。
>
> 请根据 https://github.com/gizlet/skill 在这台电脑上安装 Gizlet 桌面版。

能访问 GitHub 或使用 Git 的 agent 可以直接读取相关 Skill 并按指南操作。[开发 Skill](skills/gizlet-dev/SKILL.md) · [系统卡设置 Skill](skills/gizlet-flash/SKILL.md) · [桌面版安装 Skill](skills/gizlet-desktop/SKILL.md)

如果经常使用，可以通过较新版本的 GitHub CLI 将三个 Skill 安装到 Codex。

```sh
gh skill install gizlet/skill --all --agent codex --scope user
```

| 任务 | 指南 |
| --- | --- |
| 选题并梳理目标用户和使用场景 | [决策树](skills/gizlet-dev/references/decision-tree.md) |
| 设计玩法、撰写剧本或规划应用功能 | [设计指南](skills/gizlet-dev/references/design.md) |
| 创建项目仓库并完成首次提交 | [项目初始化指南](skills/gizlet-dev/references/project-setup.md) |
| 寻找游戏美术、界面图标和音效 | [CC0 素材目录](skills/gizlet-dev/references/cc0-assets.md) |
| 在本地构建并在掌机上测试 | [开发指南](skills/gizlet-dev/references/development.md) |
| 用共享运行时运行 JS/TS 应用、引擎游戏或模拟器自制游戏，或构建共享运行时 | [共享运行时指南](skills/gizlet-dev/references/runtimes.md) |
| 移植现有游戏或迁移 PortMaster 包 | [移植指南](skills/gizlet-dev/references/porting.md) |
| 打包 Gizlet OS、网页及可选的 Mac / Windows 包，用资源槽放 `.gzla` 资源包、可选 DLC 和本地游戏数据 | [平台打包指南](skills/gizlet-dev/references/desktop-packages.md) |
| 发布网页端试玩（gizlet.io 播放器、GitHub Pages）及可选的 Mac / Windows 独立安装包 | [跨平台发布指南](skills/gizlet-dev/references/distribution.md) |
| 在 Gizlet OS（`xpad`、`GIZLET_SWAP_AB`）、桌面端和网页端通过 `gizlet/device-input` 读取键盘和手柄 | [输入指南](skills/gizlet-dev/references/desktop-input.md) |
| 在 Gizlet OS 上回到主页后，让音乐、电台继续播放 | [后台播放指南](skills/gizlet-dev/references/background-audio.md) |
| 做自定义主屏启动器、掌机商店安装器，或让应用向 Gizlet OS 申请应用列表、状态、文件、存档、资源扫描或商店安装等权限 | [自定义启动器指南](skills/gizlet-dev/references/custom-launchers.md)与[启动器样板](skills/gizlet-dev/assets/launcher-sample/) |
| 定位卡顿，优化掉帧或响应慢的操作 | [性能优化指南](skills/gizlet-dev/references/performance.md) |
| 检查现有仓库、修复不符合规范的部分、升级并发布 | [检查与修复指南](skills/gizlet-dev/references/migration.md)、[发布指南](skills/gizlet-dev/references/release.md) |
| 只用 Gizlet 账号从本机直接发布，或通过 GitHub Actions 发布 | [发布指南](skills/gizlet-dev/references/release.md)：[本机直接发布](skills/gizlet-dev/references/release-local.md)或[用 GitHub 发布](skills/gizlet-dev/references/release-github.md) |
| 识别 TF 卡，在桌面程序里安装或更新 Gizlet OS，并验证能否开机 | [刷机 Skill](skills/gizlet-flash/SKILL.md) |
| 安装 macOS 或 Windows 版 Gizlet Launcher | [桌面版安装 Skill](skills/gizlet-desktop/SKILL.md) |

在已有 Gizlet 项目的仓库里继续开发时，agent 会复用该仓库。如果从普通目录或其他仓库开始新项目，agent 会引导你创建独立的本地 Git 仓库。首次提交包含可运行的项目骨架，以及 `README.md`、`AGENTS.md`、`gizlet.toml` 和你选择的许可证，之后的改动分步提交。需要发布时，agent 会先问你走哪条路线，只问一次：

- **从这台电脑直接发布**：只需要 Gizlet 账号。你在 gizlet.io 上点「允许」之后，agent 在本机打包，用 `gizlet-publish.py` 本地零拷贝写入 `<version>-dev.<build>` 并上传为开发版 build；你说要发稳定版时，agent 直接把稳定版指针切到该 build（或随时秒级回滚到上一稳定版）。以后可以在发布台绑定 GitHub 仓库，让推送也自动上传 build。
- **用 GitHub 发布**：agent 会确认 GitHub 仓库归属、名称和可见性，再创建 GitHub 仓库。如果你需要注册或登录 GitHub，agent 会引导你在浏览器里完成。GitHub Actions 使用自己的身份发布到商店：每次 push 到 `main` 都向商店的开发通道发布 `<version>-dev.<run number>`，推送 tag `v<version>` 时发布稳定版。

掌机试玩需要实体设备。
