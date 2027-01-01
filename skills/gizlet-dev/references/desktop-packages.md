# Platform packages: Gizlet OS, web, and optional desktop

Every gizlet ships a **Gizlet OS** handheld package (required). Apps are recommended to ship a **[web package](distribution.md#play-in-the-gizletio-player)** (`wasm32-unknown-emscripten`) as well, so anyone can play them in a browser at gizlet.io with **Play online** before installing anything. **Windows and macOS** `.gzl` packages are **optional** — add them when you specifically want native installation in Gizlet for Windows or Gizlet for macOS, rather than by default. Browser play already covers desktop users; on private GitHub repositories, macOS (~10× Linux) and Windows (~1.7× Linux) GitHub-hosted runners draw down included CI allowances much faster than Linux (standard runners on public repositories are free); and on the local release route, native desktop packages require building on each target OS.

| Platform | Status | `target` | `tier` | `entry` | CI runner |
| --- | --- | --- | --- | --- | --- |
| Gizlet OS handhelds | Required | `aarch64-unknown-linux-gnu` | `lite` | ARM64 ELF executable | `ubuntu-24.04-arm` |
| Browser (gizlet.io player) | Recommended for apps | `wasm32-unknown-emscripten` | `full` | `index.html` | `ubuntu-24.04` |
| Windows x64 | Optional | `x86_64-pc-windows-msvc` | `full` | `bin/NAME.exe`, an x64 PE executable | `windows-2025` |
| macOS on Apple silicon | Optional | `aarch64-apple-darwin` | `full` | arm64 Mach-O executable | `macos-26` |
| macOS on Intel | Optional | `x86_64-apple-darwin` | `full` | x86_64 Mach-O executable, cross-compiled | `macos-26` |

The desktop Launchers run packages of either tier and ask for `full` first, so mark optional desktop packages `full`. Apple silicon Macs with Rosetta fall back to the Intel package. Each package holds its own executable, the assets it loads, license notices, `manifest.json`, and `CHECKSUMS`, built by the same packing script with the target as an argument. The Launchers start the entry with the package folder as the working directory and set `GIZLET_APP_DIR`, `GIZLET_SAVE_DIR`, [`GIZLET_SHARED_DIR`](shared-downloads.md) when available, `GIZLET_LANG`, `GIZLET_SWAP_AB=0`, and `GIZLET_PROFILE_ID`, as Gizlet OS does, and `GIZLET_INPUT_CONFIG` when the player has changed the keys or controller buttons. Read input through `gizlet-device-input >= v2.4.0` (or `rayui >= v0.13.0`, `game-kit >= v0.4.0`, or `flutter_gizlet >= v0.4.2` for Flutter), as the [input guide](desktop-input.md) describes. The Store checks that each entry is an executable for its target.

Windows and macOS packages are optional, so omitting them needs no explanation and the project check does not warn about them. Name the supported platforms in the README. Skip the web package only when an app cannot run in a browser, such as one that needs the handheld's hardware, is a handheld Store installer (`subcategories = ["installer"]`), or depends on a Gizlet OS shared `runner` runtime ([shared runtimes guide](runtimes.md)), and give the reason in the README; the project check warns when a native app omits the web package (except runner-based apps and Store installers). A `service` or `runtime` ships only its Gizlet OS package.

## Commands

`./scripts/dev.sh package` with no target builds the Gizlet OS package as before. `./scripts/dev.sh package TARGET...` builds the named targets (such as `wasm32-unknown-emscripten`, or optional Windows and macOS targets) on a host that can build them and writes their `.gzl` files to `dist/`. Fail with a clear message for a target the host cannot build. Let the packaging script take a `PYTHON` override, since Windows runners provide `python` rather than `python3`. Write `manifest.json` and `CHECKSUMS` with LF line endings, for example `write_text(..., newline="\n")` in Python, because Python on Windows otherwise writes CRLF and `CHECKSUMS` paths then end in a carriage return.

## Rust + raylib

Desktop builds leave out the `gizlet-os` feature, so `raylib-sys` builds a desktop raylib with CMake. Keep handheld-only code, such as evdev input, behind `cfg(all(target_os = "linux", feature = "gizlet-os"))`, and locate assets next to the executable rather than through absolute paths. Read keys and gamepads through `gizlet-device-input >= v2.4.0` (or `rayui >= v0.13.0` / `game-kit >= v0.4.0`), with its `evdev` feature under `gizlet-os`, as the [input guide](desktop-input.md#rust) describes. Build each desktop target with `cargo build --release --locked --target TARGET`.

- **Windows.** Follow [Models Viewer](https://github.com/gizlet/models-viewer/tree/977ae5182b2eb21e9db7a0b59ea3cf5e55646e10), which ships an `x86_64-pc-windows-msvc` `full` package. Its `.cargo/config.toml` links the C runtime statically for that target and points CMake at `scripts/msvc-static-crt.cmake`, so raylib uses the same runtime and the app needs no Visual C++ redistributable. Set that toolchain file only for Windows, as `CMAKE_TOOLCHAIN_FILE_x86_64_pc_windows_msvc` in `[env]`, because a global `CMAKE_TOOLCHAIN_FILE` breaks the Intel macOS cross-build. `bindgen` needs libclang: set `LIBCLANG_PATH` to `C:\Program Files\LLVM\bin` on hosted runners. Windows runners may check out text with CRLF line endings, so add `*.sh text eol=lf` and any extensionless scripts to `.gitattributes`. Building needs Windows with Visual Studio's C++ tools, CMake, and LLVM.
- **macOS.** Build both targets on a Mac, adding them with `rustup target add aarch64-apple-darwin x86_64-apple-darwin`. The linker signs the executables ad hoc and they link only system frameworks, so no Developer ID is needed. Check each with `file bin/NAME` and run the assembled package folder from its own directory with the `GIZLET_*` variables set before releasing, then install the released package with Gizlet for macOS.

## Flutter

Desktop packages are not validated for Flutter. A Flutter macOS `.app` contains symbolic links, which a `.gzl` cannot hold, and a Windows build needs its DLLs beside the executable. Ship the Gizlet OS package (and a web package where applicable) until a Flutter desktop package has been installed and run through the Launchers.

## Shared asset packs

`[[assets]]` declares up to **8 asset slots** per app or service (forbidden for `kind = "runtime"`). The [package specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md#shared-asset-packs) defines the fields; this section is the working guide. Slots cover three uses:

1. **Multi-platform shared packs (Schema 4 / 5)** — split large art, audio, levels, or models into content-addressed `.gzla` archives (`download = true`, `required = true`) instead of duplicating them inside every platform `.gzl`.
2. **Optional hosted DLCs (Schema 5)** — mark a hosted `.gzla` slot `required = false` (with `title` / `titles`) so the base app installs fast and players download or uninstall HD textures, voice packs, or localization packs on demand in the Launcher.
3. **Local unhosted assets (Schema 5)** — mark a slot `download = false` (directory `kind = "dir"` or single file `kind = "file"`, with declarative `[[assets.detect]]` rules) for PortMaster shells and single-file ROM shells where zero copyrighted game files are packed or uploaded (`0 B` R2 storage) and players supply their own data read-only from a TF2 card, Steam library, or local directory.

A project that needs none of these ships plain `.gzl` packages.

| Mechanism | Scope | Format | When to use |
| --- | --- | --- | --- |
| `kind = "runtime"` ([shared runtimes](runtimes.md)) | Shared **across different gizlets** | Single-platform SquashFS `rootfs` (`schema: 3`) | Reusable engines, emulators, language runtimes, and compatibility layers (`runtime-godot4`, `runtime-love`, `runtime-bunjs`, ...) |
| `[[assets]]` (Schema 4) | Shared **within one gizlet** across its own targets or tiers | Hosted required directories (`schema: 4` `.gzl` + Schema 1 `.gzla`, `packages.split = 1`) | Multi-platform art, audio, levels, or models using all Schema 4 defaults (`download = true`, `required = true`, `kind = "dir"`, no `title`/`titles`/`detect`) |
| `[[assets]]` (Schema 5) | Per-gizlet asset slots (up to 8 total) | Hosted optional DLCs + local unhosted dirs/files (`schema: 5` `.gzl` + optional `.gzla`, `packages.split = 2`) | Optional DLCs (`required = false`), PortMaster/ROM shells (`download = false`), single-file/ZIP ROM slots (`kind = "file"`), slot `title`/`titles`, or local `[[assets.detect]]` reuse |

**Schema selection:** a package whose slots all use the Schema 4 defaults writes `schema: 4`; a package referencing any slot with `kind = "file"`, `download = false`, `required = false`, `title`, `titles` or `detect` writes `schema: 5`. Clients that cannot read it are told to update the Launcher.

On code-only updates, unchanged hosted `.gzla` packs upload 0 B (via `reuse: true` or SHA-256 deduplication) and reuse local files on devices via hard links or `clonefile`. Optional hosted DLCs have no separate version or `dev`/`stable` channel — they are locked to the installed app version's `manifest.json` hashes, and uninstalling one removes only files recorded in `.gizlet/assets/<name>.CHECKSUMS`.

### Declaring `[[assets]]` in `gizlet.toml`

Declare up to **8** top-level `[[assets]]` tables (only for `kind = "app"` and `kind = "service"`; forbidden for `kind = "runtime"`) and reference them by name from each `[[packages]]` entry:

| Field | Type & default | Rules & semantics |
| --- | --- | --- |
| `name` | string · required | `^[a-z0-9][a-z0-9._-]{0,31}$`, unique within `gizlet.toml`. |
| `mount` | string · default `""` | Canonical relative POSIX path outside `.gizlet/` (no leading/trailing `/`, no `.` or `..`, no `\`, `:`, or control chars). **Must be non-empty when `kind = "file"`.** Within one package, locally mountable slots (`download = false` or declaring `detect`) cannot have identical or ancestor/descendant `mount` paths. |
| `kind` | `"dir"` \| `"file"` · default `"dir"` | `"dir"` mounts an unpacked directory (shared `.gzla`, PortMaster/PC game data, DLC folder). `"file"` mounts a single local file (single-file ROMs, with transparent `.zip` ROM scanning) and **strictly requires `download = false`** (hosted `.gzla` Schema 1 packs are directory archives mounted under `<mount>/<entry>`; to host a single file online, use `kind = "dir"` with its parent directory as `mount`). |
| `download` | bool · default `true` | `true`: hosted as versionless `<id>-assets-<name>.gzla` in R2 (still supports optional `[[assets.detect]]` to reuse an existing local copy with 0 B download). `false`: never packed, never uploaded, `0 B` R2 storage; provided locally by manual scan, path picker, or local archive import. |
| `required` | bool · default `true` | `true`: required to launch (hosted packs download automatically unless matched locally; local-only slots prompt the player to scan or pick a path). `false`: optional DLC (not downloaded on base install; toggled on demand in Launcher app details). |
| `title` / `titles` | string / lang map · optional | Display label shown in Launcher asset/DLC lists (at most 80 characters each; `titles` keyed by BCP 47 language tags such as `zh-CN`, `ja`). Falls back to `name`. |
| `[[assets.detect]]` | table[] · optional | Up to **4** declarative, read-only O(1) local detection rules (logical OR: matching any rule binds the slot). Allowed on both `download = false` and `download = true` slots. |

#### Example 1 — Multi-platform shared base pack + optional hosted DLC

```toml
[[assets]]
name = "common"
mount = "assets"

[[assets]]
name = "hd"
title = "HD Texture Pack"
titles = { zh-CN = "高清材质包" }
mount = "assets/hd"
download = true
required = false

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/sky-merchant"
assets = ["common"]              # stays schema: 4

[[packages]]
target = "aarch64-apple-darwin"
tier = "full"
entry = "bin/sky-merchant"
assets = ["common", "hd"]        # upgrades to schema: 5
```

#### Example 2 — Native port shell (`download = false` local data + optional hosted DLC)

```toml
[[assets]]
name = "gamedata"
title = "Game Data"
titles = { zh-CN = "游戏数据" }
mount = "gamedata"
kind = "dir"
download = false
required = true

[[assets.detect]]
dirs = ["gtasa", "gtasa_zh", "GTA San Andreas"]
files = ["libGTASA.so", "CINFO.BIN", "assets/Fonts/GTALICENSE-REGULAR.TTF"]

[[assets]]
name = "zh-patch"
title = "Simplified Chinese UI Pack"
titles = { zh-CN = "简体中文界面扩展包" }
mount = "patches/zh"
download = true
required = false

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/launch"
assets = ["gamedata", "zh-patch"]
```

#### Example 3 — Single-file ROM shell (`kind = "file"`, transparent `.zip` ROM scanning)

```toml
[[assets]]
name = "rom"
title = "GBA ROM"
titles = { zh-CN = "GBA 游戏 ROM" }
mount = "rom/castlevania-aria-of-sorrow.gba"
kind = "file"
download = false
required = true

[[assets.detect]]
extensions = [".gba"]
checks = [
  { offset = 160, equals = "CASTLEVANIA2" },
  { offset = 172, equals = ["A2CE", "A2CJ", "A2CP"] },
]

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
runner = "github.com/gizlet/runtime-rag"
entry = "rom/castlevania-aria-of-sorrow.gba"
args = ["--core", "mgba"]
assets = ["rom"]
```

Every declared `[[assets]]` slot must be referenced by at least one `[[packages]]` entry, and a package's `assets` list cannot contain duplicates.

### Declarative `[[assets.detect]]` rules

Detection rules are pure declarative data — no executable code, no regular expressions, and strictly bounded read-only disk I/O implemented identically across Gizlet OS, macOS, and Windows:

| Field | Applies to | Limits & behavior |
| --- | --- | --- |
| `steam_app_id` | `dir` (desktop) | Optional positive integer. macOS and Windows look up Steam `libraryfolders.vdf` / `appmanifest_<id>.acf` directly and verify with the rule's `files` / `checks`. Ignored on Gizlet OS. |
| `dirs` | `dir` | Optional list of ≤ 8 single-segment directory names (spaces allowed, e.g. `"GTA San Andreas"`). Locator hint probed case-insensitively at scan root and under `ports/`, `games/`, `roms/`. |
| `files` | `dir` (required) | 1–16 unique canonical relative POSIX paths. Matched case-insensitively; **all** must exist as non-empty regular files (symlinks rejected). |
| `exclude` | `dir` | Optional list of ≤ 8 canonical relative paths. Presence of any path excludes the directory (e.g. distinguish demos or remasters). |
| `root` | `dir` | Optional canonical relative subpath (default `""`). Mounts `<matched_dir>/<root>` onto `mount` instead of the outer directory. |
| `extensions` | `file` (required) | 1–8 unique lowercase dot-prefixed extensions (e.g. `[".gba"]`, `[".iso", ".cso", ".chd"]`). Matched case-insensitively (e.g. `.PBP` matches `.pbp`; unrelated `.srm` / `gamelist.xml` files are ignored). |
| `sha256` | `file` | Optional list of ≤ 16 lowercase 64-hex SHA-256 digests. Applies only to bare files or `.zip` ROM entries ≤ 64 MiB uncompressed (ideal for headerless/small NES ROMs). |
| `checks` | `dir` & `file` | Optional list of ≤ 4 O(1) checks (logical AND). In `dir` mode each check must name a `file` listed in `files`; in `file` mode `file` is forbidden. |

Each `checks` table specifies at least one of the 5 constant-cost read-only primitives:

- `min_bytes` / `max_bytes`: file (or `.zip` entry uncompressed) byte size bounds (`min_bytes <= max_bytes`).
- `offset` (`0..=1 MiB`) + `equals` (a non-empty string or 1–16 unique strings, each ≤ 64 UTF-8 bytes): exact byte match at a fixed offset (e.g. GBA title at `160` / Game Code at `172`, GB header at `308`, SNES LoROM/HiROM header).
- `contains` (≤ 64 UTF-8 bytes) + optional `head_bytes` (`1..=65536`, default `4096`): literal byte search within the first ≤ 64 KiB (e.g. PSP/PS1 Disc ID such as `ULJM-05066` in a 720 MiB ISO in < 1 ms).
- `zip_entries` (1–8 unique canonical relative paths): inspects only the trailing ZIP central directory without decompressing (works on `.love`, `.pk3`, and self-extracting executables like `Balatro.exe`; disallowed inside nested `.zip` archives).
- `head_sha256` (1–16 lowercase 64-hex digests): SHA-256 of the first 64 KiB (or the full file when smaller).

**Transparent `.zip` single-ROM inspection:** when scanning for `kind = "file"` rules with non-`.zip` extensions, encountering a `.zip` reads only its central directory. If it contains **exactly one** regular, non-encrypted, non-symlink entry matching `extensions` (rejecting nested `.zip` archives, multi-ROM archives, and uncompressed sizes > 64 MiB as zip-bomb protection), the scanner streams only the needed prefix bytes to evaluate `checks` / `sha256` and records `(path, zip_entry)` without ever modifying the TF2 card.

**Manual-only scanning and read-only runtime mounting:**

- **Rules stay on the device:** each client builds its own `device/store/asset-rules.json` from the `detect` rules in the `manifest.json` of the Schema 5 apps installed on it, offline. The Store serves no aggregated rule list. Handheld Store installers granted `assets.scan` can also evaluate a read-only rules file inside their own app directory (up to 2 MiB) statelessly in memory against the L1 volume index without writing to `asset-rules.json`, `asset-index.json`, or `asset-bindings.json` (see [Store installers](custom-launchers.md#store-installers)).
- **Scanning only on request:** inserting a TF2 card, starting the Launcher or installing an app never walks the disk; installing a `schema: 5` app only consults the existing per-volume index. A scan runs when the player starts one (on Gizlet OS, **Settings → Asset Scan**). Re-scanning never overwrites `manual` or `unpacked` bindings, and unbinding never deletes the player's files.
- **Read-only kernel isolation:** on Gizlet OS, native/emulator apps mount bound local dirs/files read-only inside a private `CLONE_NEWNS` (`MS_RDONLY | MS_NOSYMFOLLOW | MS_NOSUID | MS_NODEV`; `.zip` ROM entries stream once to an internal read-only `rom-cache`), and legacy `runtime-pm` mounts `download = false` directories as read-only OverlayFS lowerdirs (`GIZLET_LOCAL_ASSETS_JSON`) so writes land in `GIZLET_SAVE_DIR`. On macOS, same-volume APFS uses copy-on-write `clonefile`; cross-volume macOS and Windows use symlinks/Junctions. Devices manage local bindings independently and never copy local hard-drive assets across machines when writing cards or installing over LAN.

### Testing `[[assets.detect]]` locally before publishing

Always test every `[[assets.detect]]` rule offline against real local samples (a directory, a TF2 card mount, a bare ROM file, or a stock-card `.zip`) before packaging or publishing:

```sh
# Via gizlet-publish.py (offline, no login required):
python3 path/to/gizlet-publish.py test-detect /path/to/tf2-or-sample [--slot NAME] [--json]

# Or via check-project.py:
python3 path/to/check-project.py --test-detect /path/to/tf2-or-sample [--slot NAME] [--json] [PROJECT_DIR]
```

Both commands share the exact Schema 5 validator and O(1) evaluator (case-insensitive `files`, `dirs`, `exclude`, `root`, `extensions`, `sha256`, all 5 `checks` primitives, SFX `zip_entries`, symlink refusal, and 64 MiB zip-bomb-safe single-ROM `.zip` inspection) and exit `0` only when every tested slot matches at least once.

### Building `.gzla` and Schema 4/5 `.gzl` packages

Only **`download = true`** slots (both required packs and optional `required = false` DLCs) are built into `<id>-assets-<name>.gzla` archives. **`download = false` slots never produce a `.gzla` file.** Each `.gzla` is version- and target-independent and contains:

- Root `asset.json` (Schema 1): `{"schema": 1, "id": "<app-id>", "name": "<name>", "mount": "<mount>"}` (`mount` is optional and defaults to `""`). It **must not** contain `version`, `target`, or `tier`, so unchanged assets stay byte-identical across releases and platforms.
- Root `CHECKSUMS`: sorted `<64-hex-sha256>  <path>` lines with LF endings covering `asset.json` and every regular file in the archive.
- Content files only: no `manifest.json` anywhere, no `.gizlet/` directory, no symlinks, no special files, no setuid/setgid bits, no encryption, and no ZIP64.

Build deterministic `.gzla` archives (fixed `1980-01-01 00:00:00` timestamps, normalized `0644` permissions, sorted entries) with [gizlet-publish.py](../scripts/gizlet-publish.py):

```sh
python3 path/to/gizlet-publish.py pack-assets --json
# Custom source directories or root mounts (mount = ""):
python3 path/to/gizlet-publish.py pack-assets --source common=build/common --source hd=build/hd --json
```

`pack-assets` automatically skips `download = false` slots (logging them to stderr) and packs all `download = true` slots (required and optional DLCs). `--json` prints `[{"name", "mount", "file", "size", "sha256"}]` for the packed `.gzla` files (or `[]` when all slots have `download = false`).

In each referencing `.gzl`'s `manifest.json`:

- Emit `"schema": 4` (with `"kind": "app"` or `"service"`) when all slots referenced by that package use Schema 4 defaults, listing `{"name", "mount", "size", "sha256"}`.
- Emit `"schema": 5` (with `"kind": "app"` or `"service"`) when any slot referenced by that package uses Schema 5 fields. Include `kind`, `mount`, `download`, `required`, and any `title`, `titles`, `detect`; include `size` and `sha256` **only** when `download` is `true` (must be omitted when `download` is `false`):

```json
{
  "schema": 5,
  "kind": "app",
  "platform": "port",
  "id": "io.gizlet.gta-sa",
  "name": "Grand Theft Auto: San Andreas",
  "version": "0.2.0",
  "runtime": 1,
  "target": "aarch64-unknown-linux-gnu",
  "tier": "lite",
  "entry": "bin/launch",
  "assets": [
    {
      "name": "gamedata",
      "title": "GTA: San Andreas Data",
      "titles": { "zh-CN": "圣安地列斯游戏数据" },
      "kind": "dir",
      "mount": "gamedata",
      "download": false,
      "required": true,
      "detect": [
        {
          "dirs": ["gtasa", "gtasa_zh", "GTA San Andreas"],
          "files": ["libGTASA.so", "CINFO.BIN", "assets/Fonts/GTALICENSE-REGULAR.TTF"]
        }
      ]
    },
    {
      "name": "zh-patch",
      "title": "Simplified Chinese UI Pack",
      "titles": { "zh-CN": "简体中文界面扩展包" },
      "kind": "dir",
      "mount": "patches/zh",
      "download": true,
      "required": false,
      "size": 12582912,
      "sha256": "9c4e18b0a12d7e5c3b1a8f042c9d6e10a4b7c2d3e5f6a7b8c9d0e1f2a3b47f02"
    }
  ]
}
```

Schema 4 and Schema 5 are strict supersets of Schema 3 and combine freely with `platform`, `runner`, `runtimes`, `args`, `payload`, `rootfs`, `background`, `permissions`, and `capabilities`.

### Limits, placement, and web sharing rules

- **Limits**: at most 8 `[[assets]]` slots per gizlet; a single hosted `.gzla` is at most 2 GiB (512 MiB when referenced by a `wasm32-unknown-emscripten` package); `.gzl` plus its mounted hosted `.gzla` packs must stay within 4 GiB unpacked and 20,000 total entries; a web package plus its mounted `.gzla` packs must stay within 512 MiB compressed and 512 MiB unpacked.
- **Disjoint paths & non-overlapping local mounts**: every entry in `.gzl`, every mounted `<mount>/<path>` from hosted `.gzla` packs, and every non-empty `mount` of a `download = false` slot must be disjoint (case-insensitive / NFC) with no file-versus-directory ancestor collisions (`mount = ""` on a `download = false` `dir` slot overlays cleanly at the app root as a read-only lowerdir). Within a single package, locally mountable slots (`download = false` or declaring `detect`) cannot share identical or ancestor/descendant `mount` paths.
- **What stays in `.gzl`**: native binary `entry` executables, `rootfs`, `payload` SquashFS images, service `settings` binaries, and web `entry` HTML pages must stay inside `.gzl`. Only a runner-backed app without `payload` may place its script/ROM/data `entry` inside a mounted `.gzla` or at/under a `download = false` local slot's `mount` (such as `entry = "rom/castlevania-aria-of-sorrow.gba"` matching `mount = "rom/castlevania-aria-of-sorrow.gba"`).
- **Web player & Store page**: apps with any `required = true` + `download = false` slot show a "Local game data required" badge on their Store page and disable `/play/`. For web-playable apps sharing `download = true` assets with native targets, fetch files at runtime (for example `fetch("assets/...")` or a preloader into MEMFS) instead of linking an Emscripten `--preload-file` `index.data` (or declare a separate `web-data` pack for `wasm32-unknown-emscripten`).
- **Verification**: run [check-project.py](../scripts/check-project.py) after packaging to verify `[[assets]]` (Schema 4/5 rules, `detect` constraints, non-overlapping local mounts), `.gzla` `asset.json`/`CHECKSUMS` (and that no `.gzla` exists for `download = false` slots), manifest hashes/metadata, path disjointness, and combined size/entry limits; run `--test-detect` (or `gizlet-publish.py test-detect`) against real local samples to verify rule matching.

## CI

The [Store CI template](../assets/store-ci.yml) and [hosted CI template](../assets/hosted-ci.yml) include the default jobs: `package` for Gizlet OS (`ubuntu-24.04-arm`) and `package-web` for the gizlet.io browser player (`ubuntu-24.04`). Each job uploads its packages as `gizlet-packages-PLATFORM`. A `packages` collect job downloads them and uploads one `gizlet-packages` artifact (containing `dist/*.gzl` and any hosted `dist/*.gzla`) with `overwrite: true`, so rerunning the whole workflow can replace it, and the shared release or upload job publishes them together. For projects with downloadable (`download = true`) `[[assets]]` slots, pack each hosted `.gzla` once — either in a dedicated `package-assets` job before the platform jobs (downloading the `.gzla` or its `--json` metadata into each platform job so every `.gzl` stamps the exact Schema 4/5 hashes) or inside the primary `package` job — so every target references the identical `.gzla` SHA-256. Projects whose `[[assets]]` are all `download = false` upload only `dist/*.gzl` (no `.gzla`). A release therefore waits until every configured platform packages. Remove `package-web` for a service or an app that cannot run in a browser.

When an app opts in to Windows or macOS `.gzl` packages, add the optional job(s) below to `.github/workflows/store-ci.yml` (or `hosted-ci.yml`, omitting the `version@latest` step there) and list them in `packages.needs`. In a repository whose pull requests are checked from comments, add the same jobs to that workflow and include each one in the check's result. Those checks run the workflow from `main`, so [test the changed workflow on its branch](migration.md#test-a-changed-workflow-before-merging) before merging.

```yaml
  package-windows:
    name: Test and package (Windows x64)
    runs-on: windows-2025
    timeout-minutes: 60
    permissions:
      contents: read
    defaults:
      run:
        shell: bash
    env:
      LIBCLANG_PATH: C:\Program Files\LLVM\bin
      PYTHON: python
    steps:
      - uses: actions/checkout@fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09
        with:
          lfs: true
          persist-credentials: false
      # Writes this run's version, such as 0.2.1-dev.52, into the runner's gizlet.toml.
      # Omit this step in hosted-ci.yml, where gizlet.io assigns the version.
      - uses: gizlet/.github/.github/actions/version@latest
      - run: rustup target add x86_64-pc-windows-msvc
      - run: ./scripts/dev.sh test
      - run: ./scripts/dev.sh package x86_64-pc-windows-msvc
      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02
        with:
          name: gizlet-packages-windows
          path: dist/*.gzl
          if-no-files-found: error
          overwrite: true

  package-macos:
    name: Test and package (macOS)
    runs-on: macos-26
    timeout-minutes: 45
    permissions:
      contents: read
    steps:
      - uses: actions/checkout@fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09
        with:
          lfs: true
          persist-credentials: false
      # Writes this run's version, such as 0.2.1-dev.52, into the runner's gizlet.toml.
      # Omit this step in hosted-ci.yml, where gizlet.io assigns the version.
      - uses: gizlet/.github/.github/actions/version@latest
      - run: rustup target add aarch64-apple-darwin x86_64-apple-darwin
      - run: ./scripts/dev.sh test
      - run: ./scripts/dev.sh package aarch64-apple-darwin x86_64-apple-darwin
      - uses: actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02
        with:
          name: gizlet-packages-macos
          path: dist/*.gzl
          if-no-files-found: error
          overwrite: true
```
