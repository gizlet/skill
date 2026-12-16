# Platform packages: Gizlet OS, web, and optional desktop

Every gizlet ships a **Gizlet OS** handheld package (required). Apps are recommended to ship a **[web package](distribution.md#play-in-the-gizletio-player)** (`wasm32-unknown-emscripten`) as well, so anyone can play them in a browser at gizlet.io with **Play online** before installing anything. **Windows and macOS** `.gzl` packages are **optional** — add them when you specifically want native installation in Gizlet for Windows or Gizlet for macOS, rather than by default. Browser play already covers desktop users; on private GitHub repositories, macOS (~10× Linux) and Windows (~1.7× Linux) GitHub-hosted runners draw down included CI allowances much faster than Linux (standard runners on public repositories are free); and on the local release route, native desktop packages require building on each target OS.

| Platform | Status | `target` | `tier` | `entry` | CI runner |
| --- | --- | --- | --- | --- | --- |
| Gizlet OS handhelds | Required | `aarch64-unknown-linux-gnu` | `lite` | ARM64 ELF executable | `ubuntu-24.04-arm` |
| Browser (gizlet.io player) | Recommended for apps | `wasm32-unknown-emscripten` | `full` | `index.html` | `ubuntu-24.04` |
| Windows x64 | Optional | `x86_64-pc-windows-msvc` | `full` | `bin/NAME.exe`, an x64 PE executable | `windows-2025` |
| macOS on Apple silicon | Optional | `aarch64-apple-darwin` | `full` | arm64 Mach-O executable | `macos-26` |
| macOS on Intel | Optional | `x86_64-apple-darwin` | `full` | x86_64 Mach-O executable, cross-compiled | `macos-26` |

The desktop Launchers run packages of either tier and ask for `full` first, so mark optional desktop packages `full`. Apple silicon Macs with Rosetta fall back to the Intel package. Each package holds its own executable, the assets it loads, license notices, `manifest.json`, and `CHECKSUMS`, built by the same packing script with the target as an argument. The Launchers start the entry with the package folder as the working directory and set `GIZLET_APP_DIR`, `GIZLET_SAVE_DIR`, [`GIZLET_SHARED_DIR`](shared-downloads.md) when available, `GIZLET_LANG`, `GIZLET_SWAP_AB=0`, and `GIZLET_PROFILE_ID`, as Gizlet OS does, and `GIZLET_INPUT_CONFIG` when the player has changed the keys or controller buttons. Read input through gizlet-device-input, as the [input guide](desktop-input.md) describes. The Store checks that each entry is an executable for its target.

Windows and macOS packages are optional, so omitting them needs no explanation and the project check does not warn about them. Name the supported platforms in the README. Skip the web package only when an app cannot run in a browser, such as one that needs the handheld's hardware or depends on a Gizlet OS shared `runner` runtime ([shared runtimes guide](runtimes.md)), and give the reason in the README; the project check warns when a native app omits the web package. A `service` or `runtime` ships only its Gizlet OS package.

## Commands

`./scripts/dev.sh package` with no target builds the Gizlet OS package as before. `./scripts/dev.sh package TARGET...` builds the named targets (such as `wasm32-unknown-emscripten`, or optional Windows and macOS targets) on a host that can build them and writes their `.gzl` files to `dist/`. Fail with a clear message for a target the host cannot build. Let the packaging script take a `PYTHON` override, since Windows runners provide `python` rather than `python3`. Write `manifest.json` and `CHECKSUMS` with LF line endings, for example `write_text(..., newline="\n")` in Python, because Python on Windows otherwise writes CRLF and `CHECKSUMS` paths then end in a carriage return.

## Rust + raylib

Desktop builds leave out the `gizlet-os` feature, so `raylib-sys` builds a desktop raylib with CMake. Keep handheld-only code, such as evdev input, behind `cfg(all(target_os = "linux", feature = "gizlet-os"))`, and locate assets next to the executable rather than through absolute paths. Read keys and gamepads through gizlet-device-input, with its `evdev` feature under `gizlet-os`, as the [input guide](desktop-input.md#rust) describes. Build each desktop target with `cargo build --release --locked --target TARGET`.

- **Windows.** Follow [Models Viewer](https://github.com/gizlet/models-viewer/tree/977ae5182b2eb21e9db7a0b59ea3cf5e55646e10), which ships an `x86_64-pc-windows-msvc` `full` package. Its `.cargo/config.toml` links the C runtime statically for that target and points CMake at `scripts/msvc-static-crt.cmake`, so raylib uses the same runtime and the app needs no Visual C++ redistributable. Set that toolchain file only for Windows, as `CMAKE_TOOLCHAIN_FILE_x86_64_pc_windows_msvc` in `[env]`, because a global `CMAKE_TOOLCHAIN_FILE` breaks the Intel macOS cross-build. `bindgen` needs libclang: set `LIBCLANG_PATH` to `C:\Program Files\LLVM\bin` on hosted runners. Windows runners may check out text with CRLF line endings, so add `*.sh text eol=lf` and any extensionless scripts to `.gitattributes`. Building needs Windows with Visual Studio's C++ tools, CMake, and LLVM.
- **macOS.** Build both targets on a Mac, adding them with `rustup target add aarch64-apple-darwin x86_64-apple-darwin`. The linker signs the executables ad hoc and they link only system frameworks, so no Developer ID is needed. Check each with `file bin/NAME` and run the assembled package folder from its own directory with the `GIZLET_*` variables set before releasing. Install the released package with Gizlet for macOS when one is available, since no gizlet has published a macOS package through the Store before.

## Flutter

Desktop packages are not validated for Flutter. A Flutter macOS `.app` contains symbolic links, which a `.gzl` cannot hold, and a Windows build needs its DLLs beside the executable. Ship the Gizlet OS package (and a web package where applicable) until a Flutter desktop package has been installed and run through the Launchers.

## Shared asset packs

When a single app or service ships for multiple platforms (such as Gizlet OS, web, macOS, and Windows) or multiple tiers (`lite` and `full`) with large shared game art, audio, levels, or models, split those shared files into content-addressed `.gzla` asset packs (**Schema 4**) instead of duplicating them inside every platform `.gzl`. Single-package `.gzl` (Schema 1/2/3) remains the default for small or single-platform projects.

| Mechanism | Scope | Format | When to use |
| --- | --- | --- | --- |
| `kind = "runtime"` ([shared runtimes](runtimes.md)) | Shared **across different gizlets** | Single-platform SquashFS `rootfs` (`schema: 3`) | Reusable engines, emulators, language runtimes, and compatibility layers (`runtime-pm`, `runtime-bunjs`, `runtime-godot4`, ...) |
| `[[assets]]` + `.gzla` (this section) | Shared **within one gizlet** across its own targets or tiers | Content-addressed ZIP archive (`schema: 4` `.gzl` + Schema 1 `.gzla`) | One app or service's own art, audio, maps, shaders, or model data shared across Gizlet OS, web, macOS, and Windows (or `lite` / `full`) |

At install time, Gizlet OS, macOS, Windows, `gizlet-card` v0.5.0+, and the browser `/play/` server mount each `.gzla` under its `mount` path inside the app's install directory, producing the exact same on-disk layout as a single-package `.gzl` with zero game code changes. On code-only updates, unchanged `.gzla` packs upload 0 B (via `reuse: true` or SHA-256 deduplication) and reuse local files on devices via hard links or `clonefile`.

### Declaring `[[assets]]` in `gizlet.toml`

Declare up to 8 top-level `[[assets]]` tables (only for `kind = "app"` and `kind = "service"`; forbidden for `kind = "runtime"`) and reference them by name from each `[[packages]]` entry:

```toml
[[assets]]
name = "common"
mount = "assets"

[[assets]]
name = "hd"
mount = "assets/hd"

[[packages]]
target = "aarch64-unknown-linux-gnu"
tier = "lite"
entry = "bin/sky-merchant"
assets = ["common"]

[[packages]]
target = "wasm32-unknown-emscripten"
tier = "full"
entry = "index.html"
assets = ["common"]

[[packages]]
target = "aarch64-apple-darwin"
tier = "full"
entry = "bin/sky-merchant"
assets = ["common", "hd"]
```

- `[[assets]]` accepts only `name` and optional `mount` (unknown keys such as `files` are rejected).
- `name` matches `^[a-z0-9][a-z0-9._-]{0,31}$` and is unique within `gizlet.toml`.
- `mount` defaults to `""` (app root) or is a canonical relative POSIX directory path outside `.gizlet/` (no leading or trailing `/`, no `.` or `..`, no backslashes or control characters). Nested mounts across packs (such as `"assets"` and `"assets/hd"`) are valid as long as no mounted paths collide.
- Every declared `[[assets]]` pack must be referenced by at least one `[[packages]]` entry, and a package's `assets` list cannot contain duplicates.

### Building `.gzla` and Schema 4 `.gzl` packages

Each shared asset pack is named `<id>-assets-<name>.gzla` (version- and target-independent) and contains:

- Root `asset.json` (Schema 1): `{"schema": 1, "id": "<app-id>", "name": "<name>", "mount": "<mount>"}` (`mount` is optional and defaults to `""`). It **must not** contain `version`, `target`, or `tier`, so unchanged assets stay byte-identical across releases and platforms.
- Root `CHECKSUMS`: sorted `<64-hex-sha256>  <path>` lines with LF endings covering `asset.json` and every regular file in the archive.
- Content files only: no `manifest.json` anywhere, no `.gizlet/` directory, no symlinks, no special files, no setuid/setgid bits, no encryption, and no ZIP64.

Build deterministic `.gzla` archives (fixed `1980-01-01 00:00:00` timestamps, normalized `0644` permissions, sorted entries) with [gizlet-publish.py](../scripts/gizlet-publish.py):

```sh
python3 path/to/gizlet-publish.py pack-assets --json
# Custom source directories or root mounts (mount = ""):
python3 path/to/gizlet-publish.py pack-assets --source common=build/common --source hd=build/hd --json
```

`--json` prints `[{"name", "mount", "file", "size", "sha256"}]` so your packaging script can embed the exact `assets` array into each referencing `.gzl`'s `manifest.json` under `"schema": 4` (with explicit `"kind": "app"` or `"service"`):

```json
{
  "schema": 4,
  "kind": "app",
  "id": "io.gizlet.sky-merchant",
  "name": "Sky Merchant",
  "version": "0.1.0",
  "runtime": 1,
  "target": "aarch64-unknown-linux-gnu",
  "tier": "lite",
  "entry": "bin/sky-merchant",
  "assets": [
    {
      "name": "common",
      "mount": "assets",
      "size": 131596288,
      "sha256": "a3f190c42e8b1f0d7a95c0137e4a6d8b41c2e7f9045a11c08d6b2f7e43129e02"
    }
  ]
}
```

Schema 4 is a strict superset of Schema 3 and can combine with `platform`, `runner`, `runtimes`, `args`, `payload`, `rootfs`, `background`, and `capabilities`.

### Limits, placement, and web sharing rules

- **Limits**: a single `.gzla` is at most 2 GiB (512 MiB when referenced by a `wasm32-unknown-emscripten` package); `.gzl` plus its mounted `.gzla` packs must stay within 4 GiB unpacked and 20,000 total entries; a web package plus its mounted `.gzla` packs must stay within 512 MiB compressed and 512 MiB unpacked.
- **Disjoint paths**: every entry in `.gzl` and every mounted `<mount>/<path>` from its `.gzla` packs must be disjoint (case-insensitive / NFC) with no file-versus-directory ancestor collisions.
- **What stays in `.gzl`**: native binary `entry` executables, `rootfs`, `payload` SquashFS images, service `settings` binaries, and web `entry` HTML pages must stay inside `.gzl`. Only a runner-backed app without `payload` may place its script/ROM/data `entry` inside a mounted `.gzla`.
- **Emscripten web target**: to share `common.gzla` with native targets, fetch files at runtime (for example `fetch("assets/...")` or a preloader into MEMFS) instead of linking an Emscripten `--preload-file` `index.data`. If `--preload-file` is unavoidable, declare a separate `[[assets]] name = "web-data"` pack for `wasm32-unknown-emscripten` while native targets still share `common`.
- **Verification**: run [check-project.py](../scripts/check-project.py) after packaging to verify `[[assets]]`, `.gzla` `asset.json`/`CHECKSUMS`, Schema 4 hashes, path disjointness, and combined size/entry limits.

## CI

The [Store CI template](../assets/store-ci.yml) and [hosted CI template](../assets/hosted-ci.yml) include the default jobs: `package` for Gizlet OS (`ubuntu-24.04-arm`) and `package-web` for the gizlet.io browser player (`ubuntu-24.04`). Each job uploads its packages as `gizlet-packages-PLATFORM`. A `packages` collect job downloads them and uploads one `gizlet-packages` artifact (containing both `dist/*.gzl` and any `dist/*.gzla`) with `overwrite: true`, so rerunning the whole workflow can replace it, and the shared release or upload job publishes them together. For projects with `[[assets]]`, pack each shared `.gzla` once — either in a dedicated `package-assets` job before the platform jobs (downloading the `.gzla` or its `--json` metadata into each platform job so every `.gzl` stamps the exact Schema 4 hashes) or inside the primary `package` job — so every target references the identical `.gzla` SHA-256. A release therefore waits until every configured platform packages. Remove `package-web` for a service or an app that cannot run in a browser.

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
