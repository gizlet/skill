# Shared runtimes and runner-based apps

Gizlet OS keeps reusable engines, emulators, language runtimes and compatibility layers out of the base OS image (`Runtime 1`) as `kind = "runtime"` packages in the Gizlet Store. An app names the runtime that runs it as `runner`, and any further ones as `runtimes`; the Store resolves the dependency closure, and handhelds and the desktop Launchers install each runtime once for all profiles, under `/var/lib/gizlet/device/packages/runtimes/<id>/`.

Use `kind = "runtime"` for engines and layers shared **across different gizlets**. Use [asset slots](desktop-packages.md#shared-asset-packs) (`[[assets]]`) for **one gizlet's own** art, audio, levels, optional DLCs, or user-supplied local game data and ROMs; a runtime cannot declare `[[assets]]`.

The [package specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) is the source of truth for every field. For existing games and PortMaster packages, follow the [porting guide](porting.md).

## Official shared runtimes

Each is a `github.com/gizlet/runtime-*` repository, built against `Runtime 1` without duplicating its `libc6`, Mesa, ALSA or `libSDL2`. Use the source key in `runner` or `runtimes`.

| Source key (`runner` / `runtimes`) | Package ID | Role | Entry / `mount_names` |
| --- | --- | --- | --- |
| `github.com/gizlet/runtime-retroarch` | `io.gizlet.runtime-retroarch` | RetroArch (KMSDRM/EGL/GLES3/ALSA) with free libretro cores: `nestopia` (NES), `bsnes_mercury_performance` (SNES), `mgba` (GBA), `gambatte` (GB/GBC), `beetle_pce_fast` (PC Engine), `beetle_wswan` (WonderSwan) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"` |
| `github.com/gizlet/runtime-rag` | `io.gizlet.runtime-rag` | RAG · Retro Again: a native Rust + raylib + rayui retro runtime for NES, GB/GBC and GBA (`--core nestopia`, `gambatte` or `mgba`, or inferred from the ROM extension) with rewind, instant replay, bullet time and a layered HD-2D view; also runs on macOS, Windows and the web | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"` |
| `github.com/gizlet/runtime-ppsspp` | `io.gizlet.runtime-ppsspp` | PPSSPP + slim SDL3 for PSP games and homebrew (`.elf`, `.pbp`, `.iso`, `.cso`) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"` |
| `github.com/gizlet/runtime-flycast` | `io.gizlet.runtime-flycast` | Flycast (GLES3, ARM64 JIT) for Dreamcast, NAOMI and Atomiswave (`.cdi`, `.gdi`, `.chd`, `.elf`, `.zip`) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"` |
| `github.com/gizlet/runtime-bunjs` | `io.gizlet.runtime-bunjs` | Bun JavaScript/TypeScript runner, also mountable; child `bun`/`bunx` calls stay on `Runtime 1` | `entry = "bin/gizlet-bun"`, `rootfs = "runtime.sqfs"`, `mount_names = ["bun.squashfs", "bunjs.squashfs"]` |
| `github.com/gizlet/runtime-godot4` | `io.gizlet.runtime-godot4` | Godot 4 runner for 4.2–4.4 `.pck` (GLES3, Wayland, X11, ALSA); pulls `runtime-westonpack` (`--no-weston` skips it) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `runtimes = ["github.com/gizlet/runtime-westonpack"]`, `mount_names = ["godot_4.3.squashfs", "godot_4.2.squashfs", "godot_4.4.squashfs"]` |
| `github.com/gizlet/runtime-frt` | `io.gizlet.runtime-frt` | Godot 3.5 FRT runner (KMSDRM/GLES2) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["frt_3.5.2.squashfs", "frt_3.5.squashfs"]` |
| `github.com/gizlet/runtime-love` | `io.gizlet.runtime-love` | LÖVE 11.5 + LuaJIT runner | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["love_11.5.squashfs", "love_11.4.squashfs"]` |
| `github.com/gizlet/runtime-gmloader` | `io.gizlet.runtime-gmloader` | 64-bit GameMaker runner (`gmloader-next`) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["gmloader-next.squashfs", "gmloader.squashfs"]` |
| `github.com/gizlet/runtime-python` | `io.gizlet.runtime-python` | CPython 3.11 + `pygame-ce` runner | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["python_3.11.squashfs", "python3.squashfs"]` |
| `github.com/gizlet/runtime-mono` | `io.gizlet.runtime-mono` | Mono + FNA native libraries runner (`--desktop-gl` with `runtime-westonpack`) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["mono-6.12.0.122-aarch64.squashfs", "mono-6.12.squashfs", "mono.squashfs"]` |
| `github.com/gizlet/runtime-box64` | `io.gizlet.runtime-box64` | Box64 x86_64-to-ARM64 runner (`--weston` with `runtime-westonpack`) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["box64.squashfs"]` |
| `github.com/gizlet/runtime-westonpack` | `io.gizlet.runtime-westonpack` | **Support-only.** Weston + XWayland compositor (`westonwrap.sh`) with a non-root `libseat` fallback and matching desktop `libGL` | no `entry`, `rootfs = "runtime.sqfs"`, `mount_names = ["weston_pkg_0.2.squashfs", "weston_pkg_0.3.squashfs", "weston.squashfs"]` |
| `github.com/gizlet/runtime-java` | `io.gizlet.runtime-java` | **Support-only.** OpenJDK 21 JRE | no `entry`, `rootfs = "runtime.sqfs"`, `mount_names = ["zulu17.squashfs", "jre17.squashfs", "zulu17.48.15-ca-jre17.0.10-linux.squashfs", "zulu17.54.21-ca-jre17.0.13-linux.squashfs"]` |
| `github.com/gizlet/runtime-java8` | `io.gizlet.runtime-java8` | **Support-only.** OpenJDK 8 JRE | no `entry`, `rootfs = "runtime.sqfs"`, `mount_names = ["jre8.squashfs", "zulu8.squashfs", "zulu8.86.0.25-ca-jdk8.0.452-linux.squashfs"]` |
| `github.com/gizlet/runtime-pm` | `io.gizlet.runtime-pm` | **Frozen, for existing packages only.** PortMaster container runner. New ports use a native launcher or a direct runner ([porting guide](porting.md)) | `entry = "bin/pm"`, `rootfs = "runtime.sqfs"` |

The engine runners (`godot4`, `frt`, `love`, `gmloader`, `python`, `mono`, `box64`) take `--gptk=<relpath>` for keyboard/mouse mapping and keep `mount_names` for composed ports; their flags are in the [porting guide](porting.md#direct-runner-engine-table). Support-only runtimes have no `entry`: declare them in `runtimes`, never as `runner`.

## Packaging a runner-based app

A runner-based app is still `kind = "app"`, on the Games or Apps shelves with its own `GIZLET_SAVE_DIR`; it ships content instead of an executable.

### JavaScript / TypeScript (`runtime-bunjs`)

Gizlet OS has no system `bun`, so a JavaScript or TypeScript app declares the runner and points `entry` at its script:

```toml
id = "dev.example.js-tool"
name = "Example Bun Tool"
version = "1.0.0"
kind = "app"
category = "app"
subcategories = ["utility"]
description = "A lightweight JavaScript/TypeScript handheld utility powered by Gizlet's shared Bun runtime."
color = "#c27a3e"
license = "MIT"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.jpg"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "基于质子 OS 共享 Bun 运行时的轻量 JavaScript/TypeScript 掌机工具。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "dpad"
action = "Navigate"
actions = { zh-CN = "选择" }

[[controls]]
button = "a"
action = "Confirm"
actions = { zh-CN = "确认" }

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-bunjs"
entry = "index.js"
```

`bin/gizlet-bun` keeps `--entry` inside `--dir` and redirects `HOME`, `TMPDIR`, `BUN_INSTALL_CACHE_DIR` and the XDG directories under `--save`, so it runs unprivileged against a read-only app directory.

### Direct engine runner (Godot, LÖVE, GameMaker, Python, Mono, Box64)

Set `runner` to the engine runtime and point `entry` at the content; no shell script and no `port.sqfs`. The [porting guide](porting.md) covers native and multi-runtime ports.

```toml
id = "dev.example.godot-game"
name = "Example Godot Game"
version = "1.0.0"
kind = "app"
category = "game"
platform = "native" # "port" when game data is supplied separately via [[assets]]
subcategories = ["platformer"]
description = "An original Godot 4 handheld platformer packaged for Gizlet OS with the direct Godot 4 runner."
color = "#2d5a7b"
license = "MIT"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.jpg"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "使用质子 OS 直跑 Godot 4 运行时打包的原创平台跳跃游戏。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "dpad"
action = "Move"
actions = { zh-CN = "移动" }

[[controls]]
button = "a"
action = "Jump"
actions = { zh-CN = "跳跃" }

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-godot4" # pulls runtime-westonpack
entry = "game.pck"
args = ["--gptk=controls.gptk"] # omit for native gamepad games
```

### Emulator homebrew (RetroArch, RAG, PPSSPP, Flycast)

The rest of `gizlet.toml` is as above; set `platform` to the system:

```toml
platform = "nes"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-retroarch" # or github.com/gizlet/runtime-rag
entry = "rom/game.nes"
args = ["--core", "nestopia"]
```

- `runtime-retroarch` takes `--core` with one of its cores, or infers it from the ROM extension (`.nes`/`.fds`/`.unf`/`.unif`, `.sfc`/`.smc`, `.gba`, `.gb`/`.gbc`, `.pce`, `.ws`/`.wsc`).
- `runtime-rag` takes `--core nestopia`, `gambatte` or `mgba`, or infers it the same way for NES, GB/GBC and GBA; a `.zip` holding one ROM works too.
- `runtime-ppsspp` (`platform = "psp"`, `entry = "rom/game.elf"` or an `.iso`/`.cso`/`.pbp`) and `runtime-flycast` (`platform = "dc"`, `"naomi"` or `"atomiswave"`, `entry = "rom/game.cdi"` or `.gdi`/`.chd`/`.elf`/`.zip`) need no `args`; Flycast forwards optional flags such as `["-config", "config:rend.WideScreen=yes"]` before the content path.

### Rules for runner-based apps

- **`manifest.json`** copies `platform`, `runner`, `runtimes`, `args` and `payload` verbatim from `gizlet.toml`, with `"schema": 3` and `"kind": "app"` (`4` or `5` when the package also has [asset slots](desktop-packages.md#shared-asset-packs)).
- **`entry`** is a canonical relative path: the script for `runtime-bunjs`, the content file for an engine runner (`data/game.pck`, `game.love`, `game.apk`, `main.py`, `game.exe`), the ROM or disc image for an emulator. Without `payload`, it must be in the `.gzl`, in a required hosted `.gzla`, or at or under a required local slot’s `mount`. With `payload`, it is inside that SquashFS image.
- **`runner`** is a lowercase source key (`github.com/<owner>/<repo>` or `gizlet.io/<owner>/<slug>`) of a ready runtime with an `entry`. **`runtimes`** lists up to 16 more, resolved transitively without cycles; native apps can use them too ([porting guide](porting.md#type-3-multi-runtime-composition)).
- **`args`** (with `runner` only): up to 32 strings of at most 1024 characters, passed after `--`. **`payload`** (with `runner` only): one SquashFS file at the `.gzl` root; do not use it for `port` shells.
- **`platform`** (any `kind = "app"`): `native` (default), `port` (game data supplied via `[[assets]]`), `portmaster` (existing `runtime-pm` packages only), `nes`, `snes`, `gb`, `gba`, `pce`, `wswan`, `psp`, `dc`, `naomi` or `atomiswave`. It drives the platform filters on Gizlet OS and in the Stores.
- A runner-based app needs no web package: the project check does not ask for one.

### Copyright and DMCA compliance

Never commit, upload or distribute copyrighted commercial ROMs, console BIOS files or unlicensed game assets, in a `.gzl` or a hosted `.gzla`. Publish original games, homebrew, ports whose files you may redistribute, or shells whose game data stays on the player's device (`download = false` [asset slots](desktop-packages.md#shared-asset-packs)), and record licenses in `ASSETS.md` / `NOTICE.md`.

Gizlet's DMCA policy is at https://gizlet.io/dmca (`dmca@gizlet.io`). Infringing releases are taken down (`unpublished` or `blocked`), and accounts or GitHub owners with three active takedowns are suspended.

## Building a shared runtime (`kind = "runtime"`)

### Runnable runner

```toml
id = "io.gizlet.runtime-example"
name = "Example Runner Runtime"
version = "0.1.0"
kind = "runtime"
description = "Shared example container runner for Gizlet OS, reusing Runtime 1."
color = "#2E3B4E"
license = "MIT"
runtime = 1

[names]
zh-CN = "示例运行器运行时"

[descriptions]
zh-CN = "复用 Runtime 1 的质子 OS 共享示例运行器运行时。"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/launch"
rootfs = "runtime.sqfs"
```

### Support-only runtime (no `entry`)

```toml
id = "io.gizlet.runtime-support"
name = "Example Support Runtime"
version = "1.0.0"
kind = "runtime"
description = "Shared support SquashFS mounted via runtimes for Gizlet OS apps."
color = "#478CBF"
license = "MIT"
runtime = 1

[names]
zh-CN = "示例支撑运行时"

[descriptions]
zh-CN = "供应用通过 runtimes 挂载的质子 OS 共享支撑运行时。"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
rootfs = "runtime.sqfs"
mount_names = ["support_1.0.squashfs"]
```

Its `manifest.json` has `"schema": 3`, `"kind": "runtime"`, and the same fields:

```json
{
  "schema": 3,
  "kind": "runtime",
  "id": "io.gizlet.runtime-support",
  "name": "Example Support Runtime",
  "names": { "zh-CN": "示例支撑运行时" },
  "version": "1.0.0",
  "description": "Shared support SquashFS mounted via runtimes for Gizlet OS apps.",
  "descriptions": { "zh-CN": "供应用通过 runtimes 挂载的质子 OS 共享支撑运行时。" },
  "color": "#478CBF",
  "runtime": 1,
  "target": "aarch64-unknown-linux-gnu",
  "tier": "lite",
  "rootfs": "runtime.sqfs",
  "mount_names": ["support_1.0.squashfs"]
}
```

### Runtime package rules

- `kind = "runtime"` and `runtime = 1` are required; `category`, `subcategories`, `tags`, `platform`, `background`, `web_play`, `assets`, `settings`, `capabilities`, `runner`, `args` and `payload` are not allowed.
- Every package declares `rootfs`, a SquashFS image. `entry` is set on runners (in the `.gzl` or inside `rootfs`) and left out on support-only runtimes; a runtime may have both `entry` and `mount_names`.
- `mount_names`: up to 16 single-segment file names, exposed in `GIZLET_RUNTIMES_JSON`. `runtimes`: up to 16 dependencies without cycles.
- Runtimes never appear in Explore, search, rankings or the launcher shelves, so they need no icon, cover, screenshots, controls or about pages. `scripts/dev.sh` handles `build`, `test` and `package` (no `run`).

### Build and sandbox invariants

Every official runtime repository follows these:

1. **Reproducible Bazel + `@gizlet_os` builds**: depend on `gizlet_os` (`debian_packages`, `debian_rootfs`, `krun_action`) in `MODULE.bazel`, so Apple silicon macOS (`libkrun`) and ARM64 Linux CI run the same hermetic build without network access inside actions.
2. **Runtime 1 alignment**: lock Debian packages to the same `forky` arm64 snapshot as [`gizlet/os/runtime/packages.json`](https://github.com/gizlet/os/blob/main/runtime/packages.json).
3. **No duplicate system libraries**: never bundle `libc6`, `ld-linux-aarch64.so.1`, Mesa (`libEGL*`, `libGLES*`, `libgbm*`, `libdrm*`, `dri/*`), ALSA (`libasound*`), PipeWire client libraries or `libSDL2*`. Bind `GIZLET_RUNTIME_1` and its `lib/ld-linux-aarch64.so.1`, or launch through `$GIZLET_RUNTIME_1/bin/gizlet-run`.
4. **Non-root**: run under an unprivileged UID (20000 and up) with `NoNewPrivileges`, read-only app and runtime mounts, no `/etc/passwd` entry, and no `/dev/uinput`. Keep writable caches, `XDG_RUNTIME_DIR` and state under `GIZLET_SAVE_DIR` (or `/tmp`).
5. **Audio through PipeWire**: see [Audio](#audio) below.
6. **Corresponding source**: keep upstream license notices and attach `*-NOTICE.md` and `*-source.tar` to releases for every GPL/LGPL and Debian component in `runtime.sqfs`.

## Runner contract

Before starting a runner-backed app, Gizlet OS loop-mounts the runner's `rootfs`, every transitive dependency's `rootfs` and the app's optional `payload` read-only under `/run/gizlet/mnt/`, sets the working directory to `GIZLET_APP_DIR`, and runs the runner's `entry` as the app's user:

```sh
<entry> run --dir=<app_or_payload_dir> --entry=<manifest.entry> --save=<save_dir> [-- <manifest.args...> <extra_args...>]
```

`--dir` is `GIZLET_PAYLOAD_ROOT` when the app has a `payload`, otherwise `GIZLET_APP_DIR`; `--` appears when there are arguments.

| Variable | Value |
| --- | --- |
| `GIZLET_APP_ID` | The app's ID |
| `GIZLET_APP_DIR`, `GIZLET_SAVE_DIR`, `GIZLET_SHARED_DIR` | The read-only package, the profile's saves, and the optional shared content directory; see [storage layout](development.md#storage-layout-and-directory-variables) |
| `GIZLET_LANG`, `GIZLET_SWAP_AB` | The profile's language, and `"1"` when A and B are swapped ([input guide](desktop-input.md#gizlet-os-xpad-and-gizlet_swap_ab)) |
| `GIZLET_RUNTIME_1` | The active `Runtime 1` root |
| `GIZLET_RUNNER_ROOT` | Mount point of the runner's `rootfs` |
| `GIZLET_PAYLOAD_ROOT` | Mount point of the app's `payload`, unset without one |
| `GIZLET_RUNTIMES_JSON` | `[{"id":"...","mount_names":["..."],"path":"/run/gizlet/mnt/..."}]` for every mounted runtime |
| `GIZLET_BROKER` | Socket for brokered `gizlet` CLI calls |
| `GIZLET_UINPUT_SOCK` | The app's own virtual-input broker socket (below) |

Native apps without `runner` also get `GIZLET_RUNTIME_1` and `GIZLET_RUNTIMES_JSON` (for their `runtimes`). Read paths from these variables; never hard-code `/data` or `/media/tf1`. Gizlet OS (`v0.37.0+`) does **not** inject `SDL_GAMECONTROLLERCONFIG`: `gizlet-inputd` exposes a canonical Linux `xpad` Xbox 360 virtual gamepad (`045e:028e`, `Microsoft X-Box 360 pad`) that SDL2/SDL3 recognizes natively, while apps decode face buttons and `GIZLET_SWAP_AB` through [gizlet/device-input](desktop-input.md#gizlet-os-xpad-and-gizlet_swap_ab) (do not inject legacy `r36s_Gamepad` mappings or overwrite `SDL_GAMECONTROLLERCONFIG`).

### Audio

Gizlet OS mixes and routes all audio through a system-wide PipeWire + WirePlumber graph (speaker, headphones, USB and Bluetooth, switching live). `Runtime 1` carries the PipeWire ALSA client plugins and routes ALSA's `default` device to PipeWire, so a program started through `gizlet-run` with `Runtime 1`'s libraries plays through ALSA's `default` and needs nothing else.

A runner that starts its program in its own mount or user namespace must make the same graph reachable:

- Bind-mount `/run/pipewire` read-only into the container when it exists (alongside `/dev/snd`, `/dev/dri`, `/dev/input` and `/run/udev`).
- Export, with `<rt1>` the `Runtime 1` path inside the container: `PIPEWIRE_RUNTIME_DIR=/run/pipewire`, `PIPEWIRE_CONFIG_DIR=<rt1>/share/pipewire`, `PIPEWIRE_MODULE_DIR=<rt1>/lib/pipewire-0.3` and `SPA_PLUGIN_DIR=<rt1>/lib/spa-0.2`, beside `ALSA_CONFIG_PATH=<rt1>/share/alsa/alsa.conf`.

`runtime-retroarch`'s `src/container.c` and `runtime-rag`'s `src/launch/container.c` do exactly this.

### Sandbox and virtual input

Every app and runner runs as its own UID with `NoNewPrivileges`, the device groups (`input`, `video`, `render`, `audio`), read-only package and runtime mounts, and a `0700` save directory. `/dev/uinput` is `0600 root:root`, so a program that needs a virtual keyboard, mouse or gamepad uses the per-app broker in `GIZLET_UINPUT_SOCK`. It accepts only the app's UID, allows at most four devices, tags them as virtual so system input ignores them, never forwards system keys (power, volume, brightness, `BTN_MODE`, media keys) or console and VT-switch chords, and destroys the devices when the app exits. `gptokeyb2` and `libinterpose.aarch64.so` in `$GIZLET_RUNTIME_1` speak this protocol, so `--gptk=<relpath>` and native port launchers need no container.

## Dependencies, cleanup and TF cards

- **Store resolution**: publishing rejects a `runner` or `runtimes` reference that is missing, not ready, not a runtime, has no `entry` (for `runner`), is on the wrong channel (stable apps need stable runtimes), or forms a cycle. `/install` and `/api/v1/updates` return the topologically ordered `runtimes[]`, so clients install runtimes first.
- **Cleanup**: uninstalling an app leaves its runtimes installed. **Settings → Runtimes → Clean Unused** on Gizlet OS removes the ones no installed app or service needs, directly or transitively; removing a runtime still in use is refused.
- **Desktop Launchers and TF cards**: Gizlet for macOS and Windows install runtimes in dependency order beside the apps when they write a card or install over the network, so a card prepared on a computer runs emulator and runner-based games offline. They also leave unused runtimes until removed explicitly.

## Local verification

Run the [project check](../scripts/check-project.py) with Python 3.11+:

```sh
python3 scripts/check-project.py PROJECT_DIR
```

It checks the runtime and runner fields in `gizlet.toml` (`kind = "runtime"`, `platform`, `rootfs`, `runner`, `runtimes`, `args`, `payload`, `mount_names`) and asset slots, and the built `.gzl` files in `dist/`: matching `manifest.json` fields and schema, the runner `entry` present in the package, a mounted `.gzla` or a local slot, and `rootfs` and `payload` images with SquashFS headers.
