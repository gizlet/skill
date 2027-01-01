# Porting games and migrating from PortMaster

Use this guide when porting an existing game or migrating a PortMaster package to Gizlet OS. Check the [shared runtimes guide](runtimes.md), [asset slots](desktop-packages.md#shared-asset-packs), and the [package specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) alongside it.

> **`io.gizlet.runtime-pm` is frozen.** Do **not** depend on `github.com/gizlet/runtime-pm` for new or migrated ports; it stays only so existing packages keep working. New and migrated ports use one of **two runtime models**:
>
> 1. **Native app** — AArch64 ELF `entry = "bin/launch"` (or the game binary directly), no `runner`, optional `runtimes = [...]`.
> 2. **Direct engine runner app** — `runner = "github.com/gizlet/runtime-*"`, zero shell script.

## 30-second classification

Inspect the upstream port archive and pick one type:

| Type | What you have | Runtime model | `runner` | `runtimes` | `entry` |
| --- | --- | --- | --- | --- | --- |
| **Type 1 — Pure native** | C/C++/Rust ARM64 port or bridge loader (e.g. `sdlpal`, DevilutionX, OpenMW, the GTA: San Andreas port `gizlet.io/idy/gta-sa`) | Native app | omit | omit | `bin/launch` (or direct ELF if it already handles `GIZLET_SAVE_DIR` and needs no workspace symlinks) |
| **Type 2 — Pure single engine** | Content package for one shared engine: Godot 3/4 `.pck`, LÖVE `.love`, GameMaker archive or `.json` configuration, Python/Pygame `.py`, standard Mono/FNA `.exe`, single-binary Box64 `x86_64` ELF (or JS/TS via `runtime-bunjs`) | Direct engine runner app | `github.com/gizlet/runtime-*` | omit (or add `runtime-westonpack` when requested by `mono`/`box64`) | Content file path (e.g. `data/game.pck`) — zero shell script |
| **Type 3 — Multi-runtime / custom composition** | Multiple runtimes combined, custom `LD_PRELOAD` patchers, or a custom launcher/splash (e.g. Mono + Westonpack + `wavebank.so`, or LÖVE + Java + Westonpack + `budget.so`) | Native app | omit | `["github.com/gizlet/runtime-...", ...]` | `bin/launch` (AArch64 ELF) |

**Three support-only runtimes have no `entry`:** `github.com/gizlet/runtime-westonpack`, `github.com/gizlet/runtime-java` (OpenJDK 21), and `github.com/gizlet/runtime-java8` (OpenJDK 8). They cannot be passed to `runner`; declare them only in `runtimes = [...]` (or let another runtime such as `runtime-godot4` pull them transitively).

## `platform` semantics

`platform` is a player-facing shelf filter, not an engine tag. Never split `platform` by engine (`mono`, `java`, `godot4`, `love`, etc. are invalid).

| `platform` | When to use | Examples |
| --- | --- | --- |
| `native` | Self-contained, install-and-play apps and games whose full assets are legally bundled (default when omitted). Do **not** label `supertux` as `port`. | `overeaten`, `supertux` |
| `port` | Ported games and apps whose game data is separated from the shell package and supplied via `[[assets]]`. | `gizlet.io/idy/gta-sa`, zero-copyright Godot/Mono/Java/SDLPAL shells |
| `portmaster` | **Legacy compatibility only** for existing `runtime-pm` packages. Do **not** use for new or migrated ports. | Frozen `runtime-pm` packages |

Copy `platform` verbatim into `manifest.json` under Schema 3 (or Schema 5 when the package declares `[[assets]]` with Schema 5 fields).

## Copyright boundary, `.gzla`, and no `port.sqfs`

Apply a strict split between your launcher shell and third-party/commercial game data:

- **Allowed in Store `.gzl` (and `runtime-*`):** thin launchers (`bin/launch`), open-source engines and bridge loaders (e.g. the `gtasa` Android `.so` loader, `sdlpal`), small adapter `.so` libraries (e.g. `menu-buttons.so`, `pal_device.so`, `wavebank.so`, `budget.so`), configs (`.gptk`, `alsoft.conf`, default settings), icons/covers/screenshots, and Store copy. Document licenses in `ASSETS.md` / `NOTICE.md`.
- **Forbidden in Store `.gzl` AND forbidden in `.gzla`:** `.gzla` packs (`download = true`) are **still hosted on Gizlet's R2 storage**. Use `.gzla` only for legally redistributable shared assets or optional DLCs. Never upload original vendor/commercial binaries, APKs, `libGTASA.so`, `assets/`, `CINFO.BIN`, `StardewValley.exe`/`.dll`, Minecraft `.jar`, `*.mkf`, `GodotPVZ-Dream.pck`, or commercial ROMs/BIOSes in either `.gzl` or `.gzla`.
- **Local user-supplied data (`download = false`):** copyrighted game files stay strictly on the user's device via Schema 5 `[[assets]]` with `download = false` and `[[assets.detect]]` (0 bytes uploaded to R2; `pack-assets` produces no `.gzla`; omit `size` and `sha256` from `manifest.json`). See [asset slots](desktop-packages.md#shared-asset-packs) and always verify rules offline with `--test-detect`.
- **No `port.sqfs` on `port` packages:** lay the few small shell files flat inside the `.gzl` zip. Do not wrap a `port` shell in `payload = "port.sqfs"` (and `payload` is only accepted when `runner` is set). Reserve `.sqfs` images for shared runtimes (`runtime.sqfs`) and self-contained `native` apps with huge free assets or a private rootfs (such as `supertux`).

## Type 1: Pure native port

### Core rules

- **AArch64 ELF `entry` required:** the Store rejects `.sh` (non-ELF) `entry` paths when `runner` is omitted. Compile `bin/launch` as a **dynamically linked** AArch64 ELF with `PT_INTERP` against glibc — for example with Zig:

  ```sh
  zig cc -target aarch64-linux-gnu.2.34 -std=c11 -Os -Wall -Wextra -Werror -o bin/launch launch.c
  ```

  (Or `aarch64-linux-gnu-gcc` on ARM64 Linux.) Gizlet OS automatically invokes dynamic AArch64 ELFs through Runtime 1's `gizlet-run`. Package `bin/launch` with mode `0100755` inside the `.gzl`. If the upstream binary already uses `GIZLET_SAVE_DIR` and needs no workspace symlinks or wrapper environment, point `entry` at it directly.
- **Non-empty `mount = "gamedata"`:** native apps mount `download = false` directories via a kernel read-only `mount --bind` inside a private mount namespace (`MS_RDONLY | MS_NOSYMFOLLOW | MS_NOSUID | MS_NODEV`), which works natively on FAT32/exFAT TF2 cards. Read the resolved path from `GIZLET_ASSET_<NAME>_PATH` (slot name uppercased with non-alphanumerics replaced by `_`, e.g. `gamedata` → `GIZLET_ASSET_GAMEDATA_PATH`), falling back to `$GIZLET_APP_DIR/gamedata`.
- **Symlink workspace (no OS OverlayFS):** Gizlet OS does not provide a writable kernel OverlayFS for native ports. In `bin/launch`, create `$GIZLET_SAVE_DIR/work` (`0700`), `chdir` into it, and refresh zero-copy symlinks pointing to read-only files/directories under `$GIZLET_APP_DIR` and the bound `gamedata` path. Never overwrite an existing regular file or directory so user saves/overrides stay intact. Copy only the 1–2 small files the game modifies in place (such as `.ini`, `.cfg`, or `.set`) once on first run using an atomic temp file + `fsync` + `renameat`.
- **TF2 `noexec` trap:** Gizlet OS mounts `/media/tf2` with `nosuid,nodev,noexec,noatime` (`r36-mount-disk`, `sunxi-mount-disk`, `rk3566-mount-disk`), and bind mounts preserve `ST_NOEXEC`.
  - **Unaffected** (read into memory by loaders or runtimes rather than `execve`'d from TF2): Android `.so` libraries loaded by in-memory loaders (e.g. `libGTASA.so`), `.exe`, `.jar`, `.pck`, and Box64 `x86_64` ELFs.
  - **Affected:** rare closed-source native Linux ARM64 ELFs (and `dlopen()`-mapped native Linux ARM64 `.so` files, since `PROT_EXEC` fails with `EACCES` on `noexec`) stored on TF2. Copy only that executable into `$GIZLET_SAVE_DIR/work/` with `chmod 0755` when missing or changed, and keep the remaining large assets symlinked.
- **Dynamic linker and inherited FDs:** when `bin/launch` re-`execv`s the actual target binary, invoke it via `$GIZLET_RUNTIME_1/lib/ld-linux-aarch64.so.1 --library-path "$GIZLET_RUNTIME_1/lib:$GIZLET_APP_DIR" ...` (or `$GIZLET_RUNTIME_1/bin/gizlet-run`, which keeps the caller's `LD_LIBRARY_PATH`), never the host base `/lib/ld-linux-aarch64.so.1`. Never close unknown inherited file descriptors: Gizlet OS holds an app running-lock FD without `O_CLOEXEC`.

### Blueprint `gizlet.toml` (modeled on the hosted gizlet `gizlet.io/idy/gta-sa`)

```toml
id = "io.gizlet.gta-sa"
name = "Grand Theft Auto: San Andreas"
version = "0.2.0"
kind = "app"
category = "game"
platform = "port"
subcategories = ["action", "adventure"]
runtime = 1
# ... description, descriptions, icon, cover, screenshots, about, color, controls ...

[[assets]]
name = "gamedata"
title = "GTA: San Andreas Data"
titles = { zh-CN = "圣安地列斯游戏数据" }
mount = "gamedata"
kind = "dir"
download = false
required = true

[[assets.detect]]
dirs = ["gtasa", "gtasa_zh", "GTA San Andreas"]
files = ["libGTASA.so", "CINFO.BIN", "assets/Fonts/GTALICENSE-REGULAR.TTF"]

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/launch"
assets = ["gamedata"]
```

### Blueprint `launch.c`

Adapt the symlink list, seeded default file, environment variables, and target executable path to your port. A production launcher usually adds log redirection and case-insensitive subdirectory links:

```c
// Build: zig cc -target aarch64-linux-gnu.2.34 -std=c11 -Os -Wall -Wextra -Werror -o bin/launch launch.c
// Dynamic AArch64 ELF so Gizlet OS starts it via Runtime 1's gizlet-run.
// Do NOT close unknown inherited FDs (Gizlet OS holds a running-lock FD without CLOEXEC).
#define _POSIX_C_SOURCE 200809L

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static const char *env_ne(const char *k) {
    const char *v = getenv(k);
    return (v && v[0] != '\0') ? v : NULL;
}

static bool join(char out[PATH_MAX], const char *a, const char *b) {
    int n = snprintf(out, PATH_MAX, "%s/%s", a, b);
    return n > 0 && (size_t)n < PATH_MAX;
}

static bool mkdir_p(const char *path, mode_t mode) {
    char buf[PATH_MAX];
    size_t len = strlen(path);
    if (len == 0 || len >= sizeof(buf)) return false;
    memcpy(buf, path, len + 1);
    for (char *p = buf + 1; *p; p++) {
        if (*p == '/' && p[-1] != '/') {
            *p = '\0';
            struct stat st;
            if (mkdir(buf, mode) != 0 && !(errno == EEXIST && stat(buf, &st) == 0 && S_ISDIR(st.st_mode)))
                return false;
            *p = '/';
        }
    }
    struct stat st;
    return mkdir(buf, mode) == 0 || (errno == EEXIST && stat(buf, &st) == 0 && S_ISDIR(st.st_mode));
}

static bool resolve_rt1(char out[PATH_MAX]) {
    const char *e = env_ne("GIZLET_RUNTIME_1");
    if (e) return (size_t)snprintf(out, PATH_MAX, "%s", e) < PATH_MAX;
    const char *dri = env_ne("LIBGL_DRIVERS_PATH");
    if (dri) {
        size_t len = strlen(dri), slen = strlen("/lib/dri");
        if (len > slen && len < PATH_MAX && strcmp(dri + len - slen, "/lib/dri") == 0) {
            memcpy(out, dri, len - slen);
            out[len - slen] = '\0';
            return true;
        }
    }
    return (size_t)snprintf(out, PATH_MAX, "%s", "/data/device/runtime/1") < PATH_MAX;
}

static bool refresh_link(int dirfd, const char *target, const char *name) {
    struct stat st;
    if (fstatat(dirfd, name, &st, AT_SYMLINK_NOFOLLOW) == 0) {
        if (!S_ISLNK(st.st_mode)) return true; // Keep user-created files/dirs intact.
        char cur[PATH_MAX];
        ssize_t n = readlinkat(dirfd, name, cur, sizeof(cur));
        if (n >= 0 && (size_t)n == strlen(target) && memcmp(cur, target, (size_t)n) == 0) return true;
        if (unlinkat(dirfd, name, 0) != 0 && errno != ENOENT) return false;
    } else if (errno != ENOENT) {
        return false;
    }
    return symlinkat(target, dirfd, name) == 0;
}

static bool seed_once(int dirfd, const char *src_path, const char *dst_name) {
    struct stat st;
    if (fstatat(dirfd, dst_name, &st, AT_SYMLINK_NOFOLLOW) == 0) return true;
    if (errno != ENOENT) return false;
    int src = open(src_path, O_RDONLY | O_CLOEXEC);
    if (src < 0) return errno == ENOENT;
    char tmp[NAME_MAX + 8];
    snprintf(tmp, sizeof(tmp), ".%s.tmp", dst_name);
    int dst = openat(dirfd, tmp, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (dst < 0) { close(src); return false; }
    unsigned char buf[4096];
    ssize_t r;
    bool ok = true;
    while (ok && (r = read(src, buf, sizeof(buf))) != 0) {
        if (r < 0) { if (errno != EINTR) ok = false; continue; }
        for (ssize_t off = 0; off < r; ) {
            ssize_t w = write(dst, buf + off, (size_t)(r - off));
            if (w < 0) { if (errno == EINTR) continue; ok = false; break; }
            off += w;
        }
    }
    close(src);
    if (ok && fsync(dst) != 0 && errno != EINVAL) ok = false;
    if (close(dst) != 0) ok = false;
    if (ok && renameat(dirfd, tmp, dirfd, dst_name) != 0) ok = false;
    if (!ok) unlinkat(dirfd, tmp, 0);
    return ok;
}

int main(void) {
    const char *app = env_ne("GIZLET_APP_DIR");
    const char *save = env_ne("GIZLET_SAVE_DIR");
    if (!app || !save) { fputs("launch: GIZLET_APP_DIR and GIZLET_SAVE_DIR required\n", stderr); return 1; }

    char data[PATH_MAX], rt1[PATH_MAX];
    const char *env_data = env_ne("GIZLET_ASSET_GAMEDATA_PATH");
    if (env_data) { if ((size_t)snprintf(data, sizeof(data), "%s", env_data) >= sizeof(data)) return 1; }
    else if (!join(data, app, "gamedata")) return 1;
    if (!resolve_rt1(rt1)) return 1;

    char work[PATH_MAX], cfg[PATH_MAX], xdata[PATH_MAX], mesa[PATH_MAX];
    if (!join(work, save, "work") || !join(cfg, save, "config") ||
        !join(xdata, save, "data") || !join(mesa, save, "mesa")) return 1;
    if (!mkdir_p(work, 0700) || !mkdir_p(cfg, 0700) || !mkdir_p(xdata, 0700) || !mkdir_p(mesa, 0700)) return 1;

    char src_assets[PATH_MAX], src_cfg[PATH_MAX], src_def[PATH_MAX];
    if (!join(src_assets, data, "assets") || !join(src_cfg, app, "alsoft.conf") ||
        !join(src_def, app, "default.set")) return 1;
    if (access(src_assets, R_OK) != 0) {
        fprintf(stderr, "launch: missing game data under %s\n", data);
        return 1;
    }

    int wfd = open(work, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (wfd < 0 || fchdir(wfd) != 0) return 1;
    bool ok = refresh_link(wfd, src_assets, "assets") &&
              refresh_link(wfd, src_cfg, "alsoft.conf") &&
              seed_once(wfd, src_def, "game.set");
    close(wfd);
    if (!ok) return 1;

    char ld[PATH_MAX], target[PATH_MAX], libpath[PATH_MAX * 2 + 8];
    if (!join(ld, rt1, "lib/ld-linux-aarch64.so.1") || !join(target, app, "gtasa") ||
        snprintf(libpath, sizeof(libpath), "%s/lib:%s", rt1, app) >= (int)sizeof(libpath)) return 1;

    setenv("XDG_CONFIG_HOME", cfg, 1);
    setenv("XDG_DATA_HOME", xdata, 1);
    setenv("MESA_SHADER_CACHE_DIR", mesa, 1);
    setenv("SDL_VIDEODRIVER", "kmsdrm", 1);
    setenv("SDL_AUDIODRIVER", "alsa", 1);
    setenv("LD_LIBRARY_PATH", libpath, 1);

    char *argv[] = {ld, (char *)"--library-path", libpath, target, NULL};
    execv(ld, argv);
    perror(ld);
    return 127;
}
```

## Type 2: Pure single-engine direct runner

For single-engine content packages, drop all PortMaster `*.sh`, `control.txt`, and `mount *.squashfs` commands, omit `payload`, and point `runner` directly at the matching official runtime.

### Direct-runner engine table

The engine runtimes follow the unified runner CLI contract (`bin/launch run --dir=... --entry=... --save=... [-- <args...>]`) and keep their existing `mount_names` for backwards compatibility with legacy `runtime-pm` packages. (For JavaScript/TypeScript apps, `github.com/gizlet/runtime-bunjs` is also a direct runner with `entry = "bin/gizlet-bun"`; see [runtimes.md](runtimes.md).)

| Runner (`runner`) | Package ID | Expected `entry` | Supported `args` | Transitive / optional `runtimes` | Behavior |
| --- | --- | --- | --- | --- | --- |
| `github.com/gizlet/runtime-godot4` | `io.gizlet.runtime-godot4` | `.pck` (Godot 4.2/4.3/4.4) | `--gptk=<relpath>`, `--no-weston` | Pulls `github.com/gizlet/runtime-westonpack` transitively | Launches `godot_4.4 --main-pack` via `westonwrap.sh` by default (pass `--no-weston` to skip Weston); redirects `XDG_*` to `--save`. |
| `github.com/gizlet/runtime-frt` | `io.gizlet.runtime-frt` | `.pck` (Godot 3.x) | `--gptk=<relpath>` | None | Direct KMSDRM/GLES2 via `frt_3.5.2 --main-pack`; redirects `HOME`/`XDG_*` to `--save`. |
| `github.com/gizlet/runtime-love` | `io.gizlet.runtime-love` | `.love` or game directory | `--gptk=<relpath>` | None | LÖVE 11.5 (GLES + Runtime 1 OpenAL Soft). |
| `github.com/gizlet/runtime-gmloader` | `io.gizlet.runtime-gmloader` | [Compatible archive](https://github.com/gizlet/runtime-gmloader#readme) (`.apk`, `.port` or `.zip`) containing `libyoyo.so`, or a `.json` configuration pointing to one | `--gptk=<relpath>` | None | Sets `GMLOADER_SAVEDIR` to `<save>/savedata/` (honored by patched `gmloader-next`, overriding relative `save_dir` in `-c` JSON configs). |
| `github.com/gizlet/runtime-python` | `io.gizlet.runtime-python` | `.py` (e.g. `main.py`) | `--gptk=<relpath>` | None | Runs `bin/python3 <entry>`; isolates `HOME` and `PYTHONPYCACHEPREFIX` under `--save`. |
| `github.com/gizlet/runtime-mono` | `io.gizlet.runtime-mono` | `.exe` (.NET/Mono/FNA) | `--gptk=<relpath>`, `--desktop-gl` | Optional `github.com/gizlet/runtime-westonpack` | With `--desktop-gl` and `runtime-westonpack` in `runtimes`, wraps via `westonwrap.sh` + `SdlDesktop.exe`. Use Type 3 for complex patched games. |
| `github.com/gizlet/runtime-box64` | `io.gizlet.runtime-box64` | `x86_64` ELF | `--gptk=<relpath>`, `--weston` | Optional `github.com/gizlet/runtime-westonpack` | Runs `bin/box64 <entry>`; with `--weston` and `runtime-westonpack` in `runtimes`, wraps via Weston. |

- **Keyboard/mouse mapping (`--gptk=<relpath>`):** omit `--gptk` for games with native gamepad support. When set, the runner launches `$GIZLET_RUNTIME_1/bin/gptokeyb2` (connected automatically to `GIZLET_UINPUT_SOCK`) and terminates it on exit.

### Blueprint `gizlet.toml` (Godot 4 `.pck` with local slot)

```toml
id = "dev.example.pvz-godot"
name = "Plants vs. Zombies (Godot)"
version = "0.1.0"
kind = "app"
category = "game"
platform = "port"
subcategories = ["strategy"]
runtime = 1
# ... description, descriptions, icon, cover, screenshots, about, color, controls ...

[[assets]]
name = "game"
title = "Game Pack (.pck)"
titles = { zh-CN = "游戏数据包（.pck）" }
kind = "file"
mount = "data/GodotPVZ-Dream.pck"
download = false
required = true

[[assets.detect]]
extensions = [".pck"]
checks = [{ offset = 0, equals = "GDPC" }]

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-godot4"
entry = "data/GodotPVZ-Dream.pck"
args = ["--gptk=pvz.gptk"]
assets = ["game"]
```

Only `pvz.gptk`, `manifest.json`, `CHECKSUMS`, and Store metadata ship in the `.gzl` — no script, no `port.sqfs`, and no `.pck`.

## Type 3: Multi-runtime composition

Use a native `entry = "bin/launch"` (no `runner`) together with `runtimes = [...]` (up to 16 unique lowercase source keys) whenever a port combines multiple runtimes, injects custom `LD_PRELOAD` adapters, runs a pre-launch asset patcher (writing output into `$GIZLET_SAVE_DIR`), or shows a splash/launcher menu.

### Blueprint `gizlet.toml`

```toml
id = "dev.example.stardew-shell"
name = "Stardew Valley"
version = "0.1.0"
kind = "app"
category = "game"
platform = "port"
subcategories = ["rpg", "simulation"]
runtime = 1
# ... description, descriptions, icon, cover, screenshots, about, color, controls ...

[[assets]]
name = "gamedata"
title = "Stardew Valley Game Data"
titles = { zh-CN = "星露谷物语游戏数据" }
kind = "dir"
mount = "gamedata"
download = false
required = true

[[assets.detect]]
steam_app_id = 413150
dirs = ["Stardew Valley", "stardewvalley"]
files = ["StardewValley.exe"]

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/launch"
runtimes = [
  "github.com/gizlet/runtime-mono",
  "github.com/gizlet/runtime-westonpack",
]
assets = ["gamedata"]
```

(For example, a Minecraft Java launcher shell declares `runtimes = ["github.com/gizlet/runtime-love", "github.com/gizlet/runtime-java", "github.com/gizlet/runtime-java8", "github.com/gizlet/runtime-westonpack"]`.)

### Runtime paths, `gizlet-run`, and Weston

- **Locate mounted runtimes:** Gizlet OS mounts every declared runtime and its transitive dependencies read-only at `/run/gizlet/mnt/<runtime_package_id>` (e.g. `/run/gizlet/mnt/io.gizlet.runtime-mono`) and exports them in `GIZLET_RUNTIMES_JSON` (`[{"id":"...","mount_names":["..."],"path":"/run/gizlet/mnt/..."}]`). Prefer reading `GIZLET_RUNTIMES_JSON` (or `/run/gizlet/mnt/<runtime_id>`); never read legacy `/run/pm/runtimes/*.squashfs`.
- **Locate Runtime 1 and local assets:** read `GIZLET_RUNTIME_1` (containing `bin/gizlet-run`, `lib/ld-linux-aarch64.so.1`, `bin/gptokeyb2`, and `lib/libinterpose.aarch64.so`) and `GIZLET_ASSET_<NAME>_PATH` (e.g. `GIZLET_ASSET_GAMEDATA_PATH`).
- **`gizlet-run` contract:** `$GIZLET_RUNTIME_1/bin/gizlet-run`:
  - Preserves caller `LD_LIBRARY_PATH` by invoking `ld-linux-aarch64.so.1 --library-path <rt1>/lib:<LD_LIBRARY_PATH>` (keeping `<rt1>/lib` first so system libraries are not shadowed).
  - When `<rt1>/lib/locale` exists, sets `LOCPATH=<rt1>/lib/locale` and defaults `LANG=C.UTF-8` if `LANG` is unset or empty (so Java reports `sun.jnu.encoding=UTF-8` and UTF-8 paths work).
- **Wayland / desktop OpenGL via `runtime-westonpack`:**

  ```sh
  <weston>/westonwrap.sh drm gl kiosk system <rt1>/bin/gizlet-run <target> [args...]
  ```

  (Pair with `SdlDesktop.exe` for Mono desktop-GL games.)
- **Audio:** play through ALSA's `default` device with `Runtime 1`'s libraries, which routes to the system PipeWire graph; a launcher that starts the game in its own namespace follows the [runner audio contract](runtimes.md#audio).
- **`gptokeyb2` lifecycle:** when a Type 3 port needs virtual keyboard/mouse input, `fork`/`exec` `$GIZLET_RUNTIME_1/bin/gptokeyb2` from `bin/launch` with `GIZLET_UINPUT_SOCK` inherited (add `$GIZLET_RUNTIME_1/lib/libinterpose.aarch64.so` to `LD_PRELOAD` only when the target process requires interposition). Forward `SIGTERM`/`SIGINT` to the game, wait for the game to exit, and send `SIGTERM` (then `SIGKILL` after a short timeout) and `waitpid` `gptokeyb2` before `bin/launch` exits.

## PortMaster → Gizlet OS mapping

| PortMaster idiom | Gizlet OS replacement |
| --- | --- |
| `$controlfolder` | Delete. Read `GIZLET_RUNTIME_1`, `GIZLET_APP_DIR`, `GIZLET_SAVE_DIR`, `GIZLET_ASSET_<NAME>_PATH`, and `GIZLET_RUNTIMES_JSON`. |
| `source $controlfolder/control.txt` / `mod_*.txt` | Delete. Gizlet OS (`v0.37.0+`, `os#409`) exposes a canonical Linux `xpad` Xbox 360 virtual gamepad (`045e:028e`, `Microsoft X-Box 360 pad`) via `gizlet-inputd` (`BTN_SOUTH` = South/Xbox A, `BTN_EAST` = East/Xbox B, `BTN_NORTH`/`BTN_X` = West/Xbox X, `BTN_WEST`/`BTN_Y` = North/Xbox Y) and sets `GIZLET_RUNTIME_1`, `GIZLET_SWAP_AB`, and Runtime 1 paths directly. |
| `GPTOKEYB` / `gptokeyb2` | Type 2: pass `args = ["--gptk=<relpath>"]`. Type 1/3: spawn `$GIZLET_RUNTIME_1/bin/gptokeyb2` (with optional `$GIZLET_RUNTIME_1/lib/libinterpose.aarch64.so`), inheriting `GIZLET_UINPUT_SOCK` (never open `/dev/uinput`). |
| `SDL_GAMECONTROLLERCONFIG` | Delete. Gizlet OS (`v0.37.0+`) does not inject `SDL_GAMECONTROLLERCONFIG`: `gizlet-inputd` presents a canonical Linux `xpad` Xbox 360 controller (`045e:028e`, `Microsoft X-Box 360 pad`, `v0x0110`), which SDL2/SDL3 recognizes natively out of the box. Do not inject a legacy `r36s_Gamepad` mapping or overwrite `SDL_GAMECONTROLLERCONFIG`. |
| `get_controls` / `pm_platform_helper` | Delete. Rely on SDL's native Xbox 360 mapping (where `EAST`/`SOUTH`/`NORTH`/`WEST` already decode `xpad` face buttons) and swap only confirm/back (`EAST`/`SOUTH`) when `GIZLET_SWAP_AB=1` — or link `gizlet-device-input >= v2.4.0` (`capi,evdev`) so `xpad` and `GIZLET_SWAP_AB` are handled once ([input guide](desktop-input.md#gizlet-os-xpad-and-gizlet_swap_ab)). For custom tweaks or non-SDL binaries, ship a small `LD_PRELOAD` adapter (e.g. `menu-buttons.so`). |
| `bind_directories` / `CONFDIR` | Point `HOME`, `XDG_CONFIG_HOME`, `XDG_DATA_HOME`, and `XDG_CACHE_HOME` under `$GIZLET_SAVE_DIR`, and build a symlink workspace in `$GIZLET_SAVE_DIR/work` (copying only 1–2 writable config files on first run). |
| `mount $controlfolder/libs/*.squashfs` | Type 2: set `runner = "github.com/gizlet/runtime-*"`. Type 3: declare `runtimes = [...]` and read `GIZLET_RUNTIMES_JSON` (or `/run/gizlet/mnt/<runtime_id>`). |
| `pm_finish` | In `bin/launch`, forward termination signals, `SIGTERM`/`SIGKILL` and reap `gptokeyb2` and any child processes before exiting, and do not leave `GIZLET_UINPUT_SOCK` held open. |
| `C.UTF-8` locale | Provided by `$GIZLET_RUNTIME_1/lib/locale/C.utf8`; `gizlet-run` sets `LOCPATH=<rt1>/lib/locale` and defaults `LANG=C.UTF-8` automatically. |
| `libgl_default.txt` / `gl4es` | Prefer Runtime 1 Mesa Panfrost (GLES3, or desktop GL via `runtime-westonpack`). Bundle a single-file `libGL.so.1` only for legacy GL 1.x fixed-function binaries. |
| First-run `unzip` / `patch` / `xdelta3` in place | Apply build-time patches during packaging. Never modify the read-only app directory or bound `gamedata`; write derived/patched files into `$GIZLET_SAVE_DIR`. |

## Non-portable / hard red lines

Stop and verify these before investing time in a port:

1. **32-bit `armhf` binaries (including Box86):** Runtime 1 is `aarch64`-only with no multilib. Recompile from source for `aarch64` or switch to a 64-bit replacement engine.
2. **`root`, `CAP_SYS_ADMIN`, `/dev/uinput`, `mount`, `chroot`, or `/sys` writes:** apps run under a dedicated per-app UID (`20000–59999`) with `NoNewPrivileges` (`PR_SET_NO_NEW_PRIVS=1`), and `/dev/uinput` is locked `0600 root:root`. Use `GIZLET_UINPUT_SOCK` (via `gptokeyb2`) for virtual input; strip or intercept GPIO/CPU-scaling calls and exclusive `EVIOCGRAB` that blocks the system Fn key via a small `LD_PRELOAD` adapter.
3. **Raw shell `entry` without `runner`:** rejected by the Store. Use a compiled AArch64 ELF (`bin/launch`) or a direct `runner`.
4. **Duplicate system libraries:** never bundle ARM64 `libc6`, `ld-linux-aarch64.so.1`, Mesa (`libEGL*`, `libGLES*`, `libgbm*`, `libdrm*`, `dri/*`), ALSA (`libasound*`), or `libSDL2*`. Run `readelf -d` on every prebuilt ARM64 binary against `gizlet/os/runtime/packages.json` and bundle only non-Runtime-1 libraries alongside `--library-path` / `LD_LIBRARY_PATH`.
5. **Copyrighted data in `.gzl` or `.gzla`:** both are hosted by Gizlet (`.gzla` is on R2). All third-party/commercial binaries, APKs, assets, ROMs, and BIOSes must remain local via `download = false` + `[[assets.detect]]`.
6. **`port.sqfs` on `port` shells:** store small shell files flat in `.gzl`; do not set `payload = "port.sqfs"`.
7. **Background orphans or holding `GIZLET_UINPUT_SOCK`:** terminate and reap all child processes (including `gptokeyb2`) before exiting, and never close unknown inherited file descriptors (such as Gizlet OS's running-lock FD).

## Verification checklist

1. Run `python3 scripts/check-project.py PROJECT_DIR` (Python 3.11+) and resolve all errors. (Native `port` apps without `runner` still emit the standard missing-web-package warning.)
2. Run `python3 scripts/check-project.py --test-detect /path/to/tf2-or-sample` (or `gizlet-publish.py test-detect`) against real local game data.
3. For Type 1/3, confirm `bin/launch` is a dynamic AArch64 ELF (`PT_INTERP` set), packed at mode `0100755`, and `readelf -d` pulls system libs from Runtime 1 only.
4. Inspect the built `.gzl` (and confirm no `.gzla` was emitted for `download = false` slots): zero copyrighted files, zero `port.sqfs`, and `manifest.json` matches `gizlet.toml` (`platform = "port"`, `schema = 5`, no `runner` for Type 1/3, no `size`/`sha256` on `download = false` slots).
5. On a real handheld with a FAT32/exFAT TF2 card, verify asset detection/binding, launch, controls (physical X = top, Y = left, and `GIZLET_SWAP_AB=0` / `1` trading only A and B), save/config persistence across restart, clean exit back to Launcher via Fn/home, and no leftover `gptokeyb2` process.
