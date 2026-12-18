# Shared runtimes and Schema 3 packages

Gizlet OS separates reusable engines, emulators, language runtimes, and compatibility layers from the base OS image (`Runtime 1`) as standalone `kind = "runtime"` packages distributed through the Gizlet Store. Apps declare the runner and engine runtimes they need in `gizlet.toml` and `manifest.json` under **Schema 3** (or **Schema 4/5** when the app also declares `[[assets]]` — hosted shared `.gzla` packs, optional DLCs, or local unhosted `download = false` game data / ROM slots; see [asset slots](desktop-packages.md#shared-asset-packs)); the Store resolves their dependency closure automatically, handhelds and desktop Launchers install each shared runtime once on the ext4 system state partition under `/var/lib/gizlet/device/packages/runtimes/<id>/` (`/data` remains a compatibility symlink to `/var/lib/gizlet`) across all profiles, and uninstalling the last dependent app garbage-collects unreferenced runtimes automatically.

Use `kind = "runtime"` for engines, interpreters, and compatibility layers shared **across different apps**. Use `[[assets]]` ([asset slots](desktop-packages.md#shared-asset-packs)) for **one app or service's own** art, audio, levels, optional DLCs, or user-supplied local game data / ROMs (`download = false` + `[[assets.detect]]`); a `kind = "runtime"` package itself cannot declare `[[assets]]`.

Check the [package specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) alongside this guide. For porting games or migrating off the frozen legacy `io.gizlet.runtime-pm` runner, follow the [porting guide](porting.md).

## Official shared runtimes

Gizlet ships **15** official `kind = "runtime"` packages (including the frozen legacy `runtime-pm` compatibility runner) built against Gizlet OS `Runtime 1` (Debian `forky` arm64 snapshot `20261208T000000Z`) with zero duplicate `libc6`, Mesa, ALSA, or `libSDL2`.

### Core runners and Phase 1 runtimes (5)

| Source key (`runner` / `runtimes`) | Package ID | Role | Entry / `mount_names` |
| --- | --- | --- | --- |
| `github.com/gizlet/runtime-pm` | `io.gizlet.runtime-pm` | **Frozen / legacy — do not use for new ports.** PortMaster container runner kept for existing installations only (Gizlet OS retains the `is_runtime_pm()` compatibility path): Rust `pm`, `$controlfolder` shims, bundled `gptokeyb2`, `gl4es`, unprivileged userns + `userxattr` OverlayFS + `LD_PRELOAD=/usr/lib/libpm_cow.so`. New/migrated ports use native `bin/launch` or a direct engine runner (see [porting guide](porting.md)) | `entry = "bin/pm"`, `rootfs = "runtime.sqfs"` |
| `github.com/gizlet/runtime-retroarch` | `io.gizlet.runtime-retroarch` | RetroArch 1.22.2 (KMSDRM/EGL/GLES3/ALSA) + 6 free Debian `forky` libretro cores: `nestopia` (NES), `bsnes_mercury_performance` (SNES), `mgba` (GBA), `gambatte` (GB/GBC), `beetle_pce_fast` (PC Engine), `beetle_wswan` (WonderSwan) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"` |
| `github.com/gizlet/runtime-ppsspp` | `io.gizlet.runtime-ppsspp` | Upstream PPSSPP v2.0 + slim SDL3 (`KMSDRM`/`EGL`/`GLES`/`ALSA`) for PSP games and homebrew (`.elf`, `.pbp`, `.iso`, `.cso`) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"` |
| `github.com/gizlet/runtime-flycast` | `io.gizlet.runtime-flycast` | Upstream Flycast v2.7 (GLES3, `Runtime 1` SDL2/ALSA/FreeType, ARM64 JIT) for Sega Dreamcast, NAOMI, and Atomiswave games and homebrew (`.cdi`, `.gdi`, `.chd`, `.elf`, `.zip`) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"` |
| `github.com/gizlet/runtime-frt` | `io.gizlet.runtime-frt` | Godot 3.5.2 FRT 2.1.0 direct engine runner (KMSDRM/GLES2; also mountable for legacy/composed ports) | `entry = "bin/launch"` (direct runner), `rootfs = "runtime.sqfs"`, `mount_names = ["frt_3.5.2.squashfs", "frt_3.5.squashfs"]` |

### Extended language, engine, and display runtimes — Phase 2 (10)

| Source key (`runner` / `runtimes`) | Package ID | Role | Entry / `mount_names` |
| --- | --- | --- | --- |
| `github.com/gizlet/runtime-bunjs` | `io.gizlet.runtime-bunjs` | Bun 1.4.5 JavaScript/TypeScript ARM64 runner and mountable runtime linking `Runtime 1` glibc. Replaces the removed base-OS `/usr/bin/bun`; supports both Gizlet Launcher runner mode (`bin/gizlet-bun run --dir=... --entry=... --save=...`) and direct `bun`/`bunx` passthrough via `libexec/gizlet-bun/path` shims | `entry = "bin/gizlet-bun"`, `rootfs = "runtime.sqfs"`, `mount_names = ["bun.squashfs", "bunjs.squashfs"]` |
| `github.com/gizlet/runtime-godot4` | `io.gizlet.runtime-godot4` | Godot 4.4.1 ARM64 direct engine runner (`GLES3`, Wayland, X11, ALSA, udev) compatible with Godot 4.2, 4.3, and 4.4 `.pck` packages. Transitively pulls `github.com/gizlet/runtime-westonpack` (`--no-weston` to skip) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `runtimes = ["github.com/gizlet/runtime-westonpack"]`, `mount_names = ["godot_4.3.squashfs", "godot_4.2.squashfs", "godot_4.4.squashfs"]` |
| `github.com/gizlet/runtime-love` | `io.gizlet.runtime-love` | LÖVE 11.5 (Love2D) + LuaJIT 2.1 ARM64 direct engine runner (GLES preferred, OpenAL Soft, FreeType, Ogg/Vorbis, Theora, MPG123, ModPlug) linking `Runtime 1` SDL2, Mesa, and ALSA | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["love_11.5.squashfs", "love_11.4.squashfs"]` |
| `github.com/gizlet/runtime-gmloader` | `io.gizlet.runtime-gmloader` | 64-bit GameMaker direct engine runner (`JohnnyonFlame/gmloader-next`) linking `Runtime 1` SDL2, Mesa, and ALSA plus non-Runtime-1 `libopenal`, `libzip`, `liblzma`, and `libpng` | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["gmloader-next.squashfs", "gmloader.squashfs"]` |
| `github.com/gizlet/runtime-mono` | `io.gizlet.runtime-mono` | Mono 6.14.1 (.NET Framework 4.x/4.7.2 BCL + Facades) and FNA native libraries (`libFNA3D.so.0`, `libFAudio.so.0`, `libtheorafile.so`) built against `Runtime 1` SDL2; direct runner (optional `--desktop-gl` with `runtime-westonpack`) or mountable in `runtimes` | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["mono-6.12.0.122-aarch64.squashfs", "mono-6.12.squashfs", "mono.squashfs"]` |
| `github.com/gizlet/runtime-westonpack` | `io.gizlet.runtime-westonpack` | **Support-only.** Weston 16 (`16.0.2`) + XWayland 24.1 (`24.1.15`) + `westonwrap.sh` lightweight compositor runtime; non-root `libseat` fallback (`seatd` socket -> `builtin` with `SEATD_VTBOUND=0` -> `noop`) and matching Mesa 26.2 `libGL`/`libGLX` for X11/GLX apps | `rootfs = "runtime.sqfs"`, no `entry`, `mount_names = ["weston_pkg_0.2.squashfs", "weston_pkg_0.3.squashfs", "weston.squashfs"]` |
| `github.com/gizlet/runtime-box64` | `io.gizlet.runtime-box64` | Box64 v0.4.4 ARM64 Dynarec x86_64-to-ARM64 direct runner with RK3326/Mali Panfrost `box64.box64rc` defaults and x86_64 guest libs, wrapping native `Runtime 1` GL/EGL/GLES, SDL2, and ALSA (optional `--weston` with `runtime-westonpack`) | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["box64.squashfs"]` |
| `github.com/gizlet/runtime-java` | `io.gizlet.runtime-java` | **Support-only.** OpenJDK 21 LTS ARM64 JRE with Mozilla root CA truststore (`cacerts`), DejaVu fallback fonts + auto Fontconfig, and static musl `Runtime 1` wrappers for `bin/*` and `jspawnhelper` | `rootfs = "runtime.sqfs"`, no `entry`, `mount_names = ["zulu17.squashfs", "jre17.squashfs", "zulu17.48.15-ca-jre17.0.10-linux.squashfs", "zulu17.54.21-ca-jre17.0.13-linux.squashfs"]` |
| `github.com/gizlet/runtime-java8` | `io.gizlet.runtime-java8` | **Support-only.** OpenJDK 8 ARM64 JRE for apps requiring the Java 8 class loader (separate from Java 21) | `rootfs = "runtime.sqfs"`, no `entry`, `mount_names = ["jre8.squashfs", "zulu8.squashfs", "zulu8.86.0.25-ca-jdk8.0.452-linux.squashfs"]` |
| `github.com/gizlet/runtime-python` | `io.gizlet.runtime-python` | CPython 3.11.18 + `pygame-ce` 2.5.8 ARM64 direct engine runner (NEON, compiled against `Runtime 1` SDL2 + `SDL2_image`/`SDL2_mixer`/`SDL2_ttf`/FreeType) with relocatable `bin/python3` wrapper and stripped, precompiled stdlib | `entry = "bin/launch"`, `rootfs = "runtime.sqfs"`, `mount_names = ["python_3.11.squashfs", "python3.squashfs"]` |

The 7 engine runtimes (`runtime-godot4`, `runtime-frt`, `runtime-love`, `runtime-gmloader`, `runtime-python`, `runtime-mono`, and `runtime-box64`) act as direct runners (`entry = "bin/launch"`, supporting `--gptk=<relpath>` once their direct-runner release and the updated Gizlet OS / Runtime 1 are installed) while keeping `mount_names` for backwards compatibility. Only `runtime-westonpack`, `runtime-java`, and `runtime-java8` remain support-only runtimes without `entry` (declare them in `runtimes = [...]`, not `runner`).

## Packaging a runner-based app (`kind = "app"`, Schema 3)

A runner-based app delegates execution to a shared `runner` runtime instead of shipping its own ELF executable. It still uses `kind = "app"`, appears on the Games/Apps shelves, and gets its own per-profile `GIZLET_SAVE_DIR`.

### JavaScript / TypeScript app example (`runtime-bunjs`)

> **Important:** `/usr/bin/bun` has been removed from the production `gizlet/os` base read-only `rootfs` (saving ~45 MiB on the OS image). Do **not** assume `bun` is preinstalled on the base system or use `#!/usr/bin/bun` directly without a runtime dependency. Any JavaScript or TypeScript Gizlet app must declare `runner = "github.com/gizlet/runtime-bunjs"` and set `entry` to its script path (such as `entry = "index.js"` or `entry = "src/main.ts"`) under Schema 3.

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

When launched, Gizlet OS invokes `bin/gizlet-bun run --dir=<app_or_payload_dir> --entry=index.js --save=<save_dir> [-- <args...>]`. `bin/gizlet-bun` validates that `--entry` stays inside `--dir` (rejecting `..` and symlink escapes), redirects `HOME`, `TMPDIR`, `BUN_INSTALL_CACHE_DIR`, and XDG directories under `--save` so unprivileged non-root execution works cleanly against read-only app directories, prepends `libexec/gizlet-bun/path` so child `bun`/`bunx` invocations stay routed through `Runtime 1`, and executes `bin/bun` via `Runtime 1`. PortMaster ports can also mount `github.com/gizlet/runtime-bunjs` as a `runtimes` dependency under `bun.squashfs` or `bunjs.squashfs`.

### Direct engine runner game example (Godot 3/4, LÖVE, GameMaker, Python, Mono, Box64)

> Do **not** use `runner = "github.com/gizlet/runtime-pm"` or `platform = "portmaster"` for new ports — `io.gizlet.runtime-pm` is frozen for existing installations only. For pure single-engine packages, set `runner` directly to the engine runtime and drop shell scripts and `port.sqfs`. For native C/C++ or multi-runtime ports, use `entry = "bin/launch"` with optional `runtimes = [...]`. See the [porting guide](porting.md) for all three blueprints and engine-specific flags.

```toml
id = "dev.example.godot-game"
name = "Example Godot Game"
version = "1.0.0"
kind = "app"
category = "game"
platform = "native" # use "port" when game data is supplied separately via [[assets]]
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
runner = "github.com/gizlet/runtime-godot4" # transitively pulls runtime-westonpack
entry = "game.pck"
args = ["--gptk=controls.gptk"] # omit for native gamepad games
```

Similarly, target `runtime-frt`, `runtime-love`, `runtime-gmloader`, `runtime-python`, `runtime-mono` (adding `runtimes = ["github.com/gizlet/runtime-westonpack"]` with `--desktop-gl` when needed), or `runtime-box64` (adding `runtime-westonpack` with `--weston` when needed). Legacy `runtime-pm` packages remain supported and continue exposing `runtimes` at `/run/pm/runtimes/<mount_name>`.

### RetroArch homebrew game example

```toml
id = "dev.example.nes-homebrew"
name = "Example NES Homebrew"
version = "1.0.0"
kind = "app"
category = "game"
platform = "nes"
subcategories = ["shooter"]
description = "An original 8-bit NES homebrew shooter built for Gizlet OS."
color = "#b83b3b"
license = "MIT"
runtime = 1
icon = "store/icon.png"
cover = "store/cover.jpg"
screenshots = ["store/s1.png", "store/s2.png", "store/s3.png"]

[descriptions]
zh-CN = "面向质子 OS 的原创 8 位 NES 自制射击游戏。"

[about]
en = "store/about.en.md"
zh-CN = "store/about.zh-CN.md"

[[controls]]
button = "dpad"
action = "Move"
actions = { zh-CN = "移动" }

[[controls]]
button = "a"
action = "Fire"
actions = { zh-CN = "射击" }

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-retroarch"
entry = "rom/game.nes"
args = ["--core", "nestopia"]
```

`runtime-retroarch` accepts `--core <name>` with any of its 6 built-in cores (`nestopia`, `bsnes_mercury_performance`, `mgba`, `gambatte`, `beetle_pce_fast`, `beetle_wswan`), or infers the core from the ROM extension (`.nes`/`.fds`/`.unf`/`.unif`, `.sfc`/`.smc`, `.gba`, `.gb`/`.gbc`, `.pce`, `.ws`/`.wsc`).

### PPSSPP homebrew game example

```toml
platform = "psp"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-ppsspp"
entry = "rom/game.elf"
```

`runtime-ppsspp` runs PSP homebrew/games such as `.elf`, `.pbp`, `.iso`, or `.cso` at `entry` and needs no extra `args` by default.

### Flycast Dreamcast / NAOMI / Atomiswave game example

```toml
platform = "dc" # or "naomi" / "atomiswave"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-flycast"
entry = "rom/game.cdi"
```

`runtime-flycast` runs Dreamcast, NAOMI, and Atomiswave homebrew/games such as `.cdi`, `.gdi`, `.chd`, `.elf`, or `.zip` at `entry` and needs no extra `args` by default (optional Flycast flags in `args`, such as `["-config", "config:rend.WideScreen=yes"]`, are forwarded before the content path).

### Schema 3 app rules

- **`manifest.json` must emit `"schema": 3` and `"kind": "app"`** whenever `platform`, `runner`, `runtimes`, `args`, or `payload` is declared (or `"schema": 4` / `"schema": 5` when the package also declares `assets = [...]`; see [asset slots](desktop-packages.md#shared-asset-packs)), and must copy those fields verbatim from `gizlet.toml`.
- **`entry` is always required and non-empty** on `app` packages (canonical relative POSIX path, no leading `/`, no `.` or `..` segments):
  - For `runtime-bunjs`, point to the JavaScript/TypeScript entry file (e.g. `entry = "index.js"` or `"src/main.ts"`).
  - For direct engine runners (`runtime-godot4`, `runtime-frt`, `runtime-love`, `runtime-gmloader`, `runtime-python`, `runtime-mono`, `runtime-box64`), point to the content file or guest binary (e.g. `data/game.pck`, `game.love`, `data.win`, `main.py`, `game.exe`; see [porting guide](porting.md)).
  - For legacy `runtime-pm` (frozen; do not use for new ports), point to the launch script (e.g. `entry = "port.sh"`).
  - For `runtime-retroarch`, point to the ROM file (e.g. `entry = "rom/game.nes"`).
  - For `runtime-ppsspp`, point to the PSP executable or disc image (e.g. `entry = "rom/game.elf"` or `"rom/game.iso"`).
  - For `runtime-flycast`, point to the Dreamcast / NAOMI / Atomiswave image or executable (e.g. `entry = "rom/game.cdi"`, `"rom/game.chd"`, `"rom/game.elf"`, or `"rom/game.zip"`).
  - When `runner` is set, the Store skips ELF executable checks on `entry`. If `payload` is omitted, `entry` must exist as a regular file in the outer `.gzl` zip, inside one of the package's mounted `.gzla` asset packs at `<mount>/<relpath>` (Schema 4/5), or at/under a `download = false` local asset slot's `mount` (Schema 5 shell packages such as single-file ROM shells or PortMaster shells). If `payload` is set, `entry` lives inside the mounted SquashFS `payload` image and need not exist in the outer zip.
- **`runner`** (apps only): canonical lowercase Gizlet source key (`github.com/<owner>/<repo>` or `gizlet.io/<owner>/<slug>`) referencing a ready `kind = "runtime"` package that declares an `entry`. Automatically included in the package's runtime dependency closure. (On-device `gizlet run` also resolves package IDs such as `io.gizlet.runtime-retroarch` for local sideloaded packages, while Store publishing requires lowercase source keys.)
- **`runtimes`** (apps and runtimes): optional list of up to 16 unique lowercase source keys referencing additional `kind = "runtime"` packages. Transitive dependencies are resolved topologically without cycles. Updated Gizlet OS also mounts `runtimes` read-only for native apps (without `runner`) at `/run/gizlet/mnt/<runtime_id>` and exports `GIZLET_RUNTIMES_JSON` (see [porting guide](porting.md)).
- **`args`** (apps with `runner` only): optional list of up to 32 strings (at most 1024 characters each) forwarded to the runner after `--`.
- **`payload`** (apps with `runner` only): optional single filename (no `/` or `..`, e.g. `payload = "port.sqfs"`) naming a SquashFS image (`hsqs` magic, regular file) at the root of the `.gzl`. Do not use `port.sqfs` on new `port` shell packages; lay small shell files flat inside the `.gzl` (see [porting guide](porting.md)).
- **`platform`** (top-level, for any `kind = "app"`, both `category = "game"` and `category = "app"`): one of `native` (default when omitted; self-contained, install-and-play), `port` (ported apps/games whose data is supplied separately via `[[assets]]`), `portmaster` (legacy compatibility for existing `runtime-pm` packages; do not use for new ports), `nes`, `snes`, `gb`, `gba`, `pce`, `wswan`, `psp`, `dc`, `naomi`, or `atomiswave`. Disallowed for `service` and `runtime`. Copied into `manifest.json` so the Gizlet OS Launcher's Games and Apps views (and Web/desktop Stores) can filter by platform.
- **No web package required**: runner-based apps depend on Gizlet OS shared runtimes (`aarch64-unknown-linux-gnu`), so `check-project.py` does not warn when they omit `wasm32-unknown-emscripten`.

### Copyright and DMCA compliance

Never commit, upload, or distribute copyrighted commercial ROMs, console BIOS files, or unlicensed game assets in a Gizlet Store repository or hosted gizlet. Only publish original games, homebrew, ports whose binaries and assets you are legally permitted to redistribute, or Schema 5 shell packages (`download = false` local asset slots with `[[assets.detect]]`, zero copyrighted files uploaded; see [asset slots](desktop-packages.md#shared-asset-packs)), with license notices recorded in `ASSETS.md` / `NOTICE.md`.

Gizlet publishes its DMCA notice-and-takedown policy at `https://gizlet.io/dmca` (`dmca@gizlet.io`). Infringing releases are taken down (`unpublished` or `blocked`), and accounts or GitHub owners with 3 active DMCA takedowns are suspended under the repeat-infringer policy.

## Building a shared runtime (`kind = "runtime"`, Schema 3)

### Runnable runner `gizlet.toml`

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

### Support-only runtime `gizlet.toml` (no `entry`)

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

Its corresponding `manifest.json` inside the `.gzl` must emit `"schema": 3` and `"kind": "runtime"`:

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

### Schema 3 runtime rules

- `kind = "runtime"` and `runtime = 1` are required.
- Disallowed fields: `category`, `subcategories`, `tags`, `platform`, `background`, `web_play`, `assets`, `settings`, `capabilities`, `runner`, `args`, `payload`.
- `[[packages]]` **must** declare `rootfs` (canonical relative path to a SquashFS image with `hsqs` magic, typically `"runtime.sqfs"`).
- `entry` is **optional**: set it on runnable runners (e.g. `entry = "bin/launch"`, `"bin/gizlet-bun"`, or legacy `"bin/pm"`, either in the outer `.gzl` or inside `rootfs`), and omit it (or set `null` in `manifest.json`) on support-only runtimes (`runtime-westonpack`, `runtime-java`, `runtime-java8`). A dual-role runtime such as `runtime-bunjs` or the 7 direct engine runtimes may declare both `entry` and `mount_names`.
- `mount_names` is optional (runtimes only): up to 16 single-segment filenames (no `/` or `..`, e.g. `["frt_3.5.2.squashfs", "frt_3.5.squashfs"]`) exposed to runners in `GIZLET_RUNTIMES_JSON`.
- `runtimes` is optional: a runtime may depend on up to 16 other runtimes without cycles.
- Discovery hiding: the Store forces every `kind = "runtime"` package out of Explore, featured lists, search, rankings, and launcher Games/Apps/Services shelves. Runtimes need no `icon`, `cover`, `screenshots`, `controls`, or `about` pages, and `scripts/dev.sh` handles `build`, `test`, and `package` (no `run`).

### Shared runtime invariants

Follow the contract established by all 15 official `gizlet/runtime-*` repositories (`runtime-pm` [frozen/legacy], `runtime-retroarch`, `runtime-ppsspp`, `runtime-flycast`, `runtime-frt`, `runtime-bunjs`, `runtime-godot4`, `runtime-love`, `runtime-gmloader`, `runtime-mono`, `runtime-westonpack`, `runtime-box64`, `runtime-java`, `runtime-java8`, and `runtime-python`):

1. **Reproducible Bazel + `@gizlet_os` builds**: depend on `gizlet_os` (`debian_packages`, `debian_rootfs`, `krun_action`) in `MODULE.bazel` so Apple Silicon macOS (`libkrun`) and ARM64 Linux CI (`ubuntu-24.04-arm` namespaces) run the exact same hermetic build with zero network access inside build actions. Do not invoke bare `mmdebstrap` outside Bazel.
2. **Runtime 1 snapshot alignment**: lock Debian packages against the same Debian `forky` arm64 snapshot as `gizlet/os/runtime/packages.json` (`20261208T000000Z`).
3. **Zero duplicate system libraries**: never bundle ARM64 `libc6`, `ld-linux-aarch64.so.1`, Mesa (`libEGL*`, `libGLES*`, `libgbm*`, `libdrm*`, `dri/*`), ALSA (`libasound*`), or `libSDL2*` inside `runtime.sqfs`. At runtime, bind `GIZLET_RUNTIME_1` (probing `/var/lib/gizlet/device/runtime/1` with `/data/device/runtime/1` fallback; `/data` remains a compatibility symlink to `/var/lib/gizlet`) and its dynamic linker `Runtime 1/lib/ld-linux-aarch64.so.1` to `/lib/ld-linux-aarch64.so.1` (or launch via `Runtime 1/bin/gizlet-run`).
4. **Non-root sandbox compatibility**: verify every runtime under an unprivileged UID (`UID >= 20000`, e.g. `20001`) with `NoNewPrivileges` (`PR_SET_NO_NEW_PRIVS=1`), read-only app and runtime mounts, no `/etc/passwd` entry assumption, and no direct `/dev/uinput` access. Keep all writable caches, runtime dirs (`XDG_RUNTIME_DIR`), and state under `GIZLET_SAVE_DIR` (or `/tmp`).
5. **Compliance & corresponding source**: preserve upstream license notices and attach `*-NOTICE.md` and `*-source.tar` to releases for all GPL/LGPL and Debian components shipped in `runtime.sqfs`.

### Unified runner CLI and environment contract

Before starting a runner-backed app, Gizlet OS (`launcher/src/apps.rs` `runner_command` and `launcher/src/cli.rs`) loop-mounts the runner's `rootfs`, every transitive runtime dependency's `rootfs`, and the app's optional `payload` read-only under `/run/gizlet/mnt/`. It locates `<runner.entry>` in the runner package directory (falling back to `<GIZLET_RUNNER_ROOT>/<entry>`), sets the working directory to `GIZLET_APP_DIR`, and invokes:

```sh
<entry> run --dir=<app_or_payload_dir> --entry=<manifest.entry> --save=<save_dir> [-- <manifest.args...> <extra_args...>]
```

(`--` is included whenever `manifest.args` or runtime extra arguments are non-empty; `--dir=` points to `GIZLET_PAYLOAD_ROOT` when `payload` is declared, otherwise `GIZLET_APP_DIR`.)

Gizlet OS passes these environment variables to the runner (and, on updated Gizlet OS, also exports `GIZLET_RUNTIME_1`, `GIZLET_RUNTIMES_JSON`, and `SDL_GAMECONTROLLERCONFIG` to native apps without `runner`; see [porting guide](porting.md)):

| Variable | Value |
| --- | --- |
| `GIZLET_APP_ID` | Reverse-DNS ID of the app being launched |
| `GIZLET_APP_DIR` | Read-only app package directory (`/media/tf1/apps/<id>/` on 4-partition TF1 cards; `/var/lib/gizlet/device/packages/apps/<id>/` on legacy 3-partition cards) |
| `GIZLET_SAVE_DIR` | Current profile's writable save directory (`/var/lib/gizlet/profiles/<profile>/apps/<id>/` on ext4, `0700` per-app UID sandbox; `/data` remains a compatibility symlink to `/var/lib/gizlet`) |
| `GIZLET_SHARED_DIR` | Optional [public content directory](shared-downloads.md) shared across profiles (`/media/tf1/shared/<id>/` on 4-partition exFAT TF1 cards, bind-mounted read-write exclusively for the owning app inside its mount namespace while `/media/*` stays read-only globally) |
| `GIZLET_LANG` | Active profile language code (`en`, `zh-CN`, ...) |
| `GIZLET_SWAP_AB` | `"1"` when A/B are swapped, `"0"` otherwise |
| `GIZLET_RUNTIME_1` | Active Gizlet OS `Runtime 1` root (e.g. `/var/lib/gizlet/device/runtime/1` or `/run/gizlet-ota-runtime`) |
| `GIZLET_RUNNER_ROOT` | Read-only SquashFS mount point of the runner's `rootfs` |
| `GIZLET_PAYLOAD_ROOT` | Read-only SquashFS mount point of the app's `payload` (unset when the app has no `payload`) |
| `GIZLET_RUNTIMES_JSON` | JSON array of mounted runtime dependencies: `[{"id":"...","mount_names":["..."],"path":"/run/gizlet/mnt/..."}]` |
| `GIZLET_BROKER` | Unix socket for brokered root `gizlet` CLI calls when running unprivileged |
| `GIZLET_UINPUT_SOCK` | Per-app Unix socket for brokered virtual input devices (`/run/gizlet/uinput/<short_hash>-<pid>.sock`, `0600` owned by app UID) when running unprivileged |

All environment variable names remain unchanged across 3-partition and 4-partition TF1 cards; apps and runtimes must read `GIZLET_APP_DIR`, `GIZLET_SAVE_DIR`, `GIZLET_SHARED_DIR`, and `GIZLET_RUNTIME_1` rather than hard-coding `/data` or `/media/tf1`.

### Non-root execution model and `GIZLET_UINPUT_SOCK` input broker

On Gizlet OS v0.7.2+, apps and runner-backed games never run as `root`:

- **Per-app unprivileged UID, mount namespace, & `NoNewPrivileges`**: every package receives a dedicated UID (`UID >= 20000`, `20000–59999`) with `NoNewPrivileges` (`PR_SET_NO_NEW_PRIVS=1`), supplementary device groups (`home`, `input`, `video`, `render`, `audio`), read-only package/runtime mounts, and `0700` ext4 save directories (`GIZLET_SAVE_DIR` under `/var/lib/gizlet/profiles/<profile>/apps/<id>/`). On 4-partition TF1 cards, `/media/*` stays read-only globally while the Launcher uses a private mount namespace (`CLONE_NEWNS`) to bind-mount only the owning app's `/media/tf1/shared/<id>/` (`GIZLET_SHARED_DIR`) read-write. Runtimes must not require root, `setuid`, or an `/etc/passwd` record (for example, `runtime-westonpack` selects `libseat` without root via `seatd` socket -> `builtin` with `SEATD_VTBOUND=0` -> `noop`, and `runtime-bunjs` redirects `HOME`, `TMPDIR`, `BUN_INSTALL_CACHE_DIR`, and XDG dirs under `--save`).
- **Private host devices (`PRIVATE_DEVICES`)**: Gizlet OS enforces `0600 root:root` on `/dev/uinput` and `/dev/gizlet-osd` before every launch. Unprivileged apps and runtimes can never open `/dev/uinput` directly.
- **Automatic `GIZLET_UINPUT_SOCK` host broker**: whenever `gizlet run` launches an unprivileged app, root-side `gizlet` starts a dedicated per-app virtual input broker at `/run/gizlet/uinput/<short_hash>-<pid>.sock` (`0600`, owned by the app's UID) and exports its path in `GIZLET_UINPUT_SOCK`. The broker authenticates every connection via `SO_PEERCRED` (`cred.uid == app_uid`), caps concurrent virtual devices at 4 per app, tags created devices with `BUS_VIRTUAL` (vendor `0x475a`, product `0x5549`) so privileged OS input consumers (`confirm`, `sysui`) ignore untrusted synthetic events, and immediately calls `UI_DEV_DESTROY` and unlinks the socket on client disconnect or app exit.
- **Transparent `gptokeyb2` integration in `runtime-pm`**: `runtime-pm` enters `CLONE_NEWUSER | CLONE_NEWPID | CLONE_NEWNS`, bind-mounts and forwards both `GIZLET_BROKER` and `GIZLET_UINPUT_SOCK` into the container, keeps package and runtime trees read-only (directing personal writes into `GIZLET_SAVE_DIR` and optional shared content into `GIZLET_SHARED_DIR`), and terminates all namespace descendants cleanly on exit. Its bundled `gptokeyb2` automatically detects `GIZLET_UINPUT_SOCK` and uses Wire Protocol v1 (`CREATE <kind> <name>` for `keyboard`/`mouse`/`combo`/`gamepad`, `EV <type> <code> <value>`, `DESTROY`) instead of opening `/dev/uinput`, so PortMaster `.gptk` scripts work unmodified without root.
- **Blocked system keys & VT switch chords**: the broker enforces strict per-device `EV_*` and key allowlists. It never registers or forwards system-reserved keys — including `KEY_POWER`, `KEY_POWER2`, `KEY_RESTART`, `BTN_MODE`, `KEY_VOLUMEUP`, `KEY_VOLUMEDOWN`, `KEY_MUTE`, `KEY_MICMUTE`, `KEY_SLEEP`, `KEY_SUSPEND`, `KEY_WAKEUP`, `KEY_SCREENLOCK`, `KEY_SYSRQ`, `KEY_SCROLLLOCK`, `KEY_RFKILL`, `KEY_BRIGHTNESSUP`, `KEY_BRIGHTNESSDOWN`, `KEY_HOMEPAGE`, and media control keys — and tracks modifier state across all broker devices to block console and VT-switch chords (`Ctrl+Alt+Delete`, `Ctrl+Alt+KPDot`, and `(Ctrl+)Alt+F1..F12`).
- **Shared Runtime 1 `gptokeyb2` (replacing `runtime-pm`):** on updated Gizlet OS / Runtime 1, `gptokeyb2` and `libinterpose.aarch64.so` ship directly in `$GIZLET_RUNTIME_1` and connect to `GIZLET_UINPUT_SOCK` automatically, so direct engine runners (`--gptk=<relpath>`) and native `bin/launch` ports do not need the frozen legacy `runtime-pm` container (see [porting guide](porting.md)).

## Dependency resolution, garbage collection, and TF card support

- **Store resolution**: `POST /api/v1/publish` and hosted build submit/promote reject any `runner` or `runtimes` reference that is missing, not `ready`, not `kind = "runtime"`, lacks `entry` (for `runner`), mismatches channel (`stable` apps require `stable` runtimes; `dev` accepts `stable` or `dev`), or forms a cycle. `/install` and `/api/v1/updates` return the topologically ordered `runtimes[]` closure so clients install runtimes before the app.
- **Refcount GC**: on Gizlet OS (`gizlet uninstall`) and offline TF cards (`gizlet-card` v0.4.0+), uninstalling an app automatically removes any runtime under `/var/lib/gizlet/device/packages/runtimes/` that is no longer referenced directly or transitively by any remaining app or service. Manual removal of a runtime still referenced by an installed package is refused.
- **Desktop TF card & inbox (`gizlet-card` v0.4.0+)**: Gizlet Launcher for macOS and Windows decode Schema 3 manifests and `runtimes[]`, prefetch and cache dependencies, install or stage runtimes in topological order on the ext4 system state partition (`device/packages/runtimes/<id>/`, with `origin.json`) alongside apps (stored under `apps/<id>/` on the exFAT `GIZLETDATA` partition on 4-partition cards), hide runtimes from app shelves while showing shared runtime usage, and run refcount GC on uninstall—so cards prepared on desktop boot straight into PortMaster and emulator games offline.

## Local verification

Run the [project check](../scripts/check-project.py) with Python 3.11+:

```sh
python3 scripts/check-project.py PROJECT_DIR
```

It validates Schema 3 `gizlet.toml` rules (`kind = "runtime"`, `platform`, `rootfs`, `runner`, `runtimes`, `args`, `payload`, `mount_names`) and Schema 4 shared asset rules (`[[assets]]`, `[[packages]].assets`, `.gzla` `asset.json` / `CHECKSUMS`, hash binding, cross-package path disjointness, and combined size/entry limits), checks any built `.gzl` files in `dist/` for `"schema": 3` or `"schema": 4` and matching `manifest.json` fields, verifies that runner-backed apps without `payload` include their declared `entry` file in the `.gzl` archive or a mounted `.gzla`, and verifies that declared `rootfs` and `payload` images exist inside the `.gzl` archive with SquashFS `hsqs` headers.
