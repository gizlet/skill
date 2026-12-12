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

## CI

The [Store CI template](../assets/store-ci.yml) and [hosted CI template](../assets/hosted-ci.yml) include the default jobs: `package` for Gizlet OS (`ubuntu-24.04-arm`) and `package-web` for the gizlet.io browser player (`ubuntu-24.04`). Each job uploads its packages as `gizlet-packages-PLATFORM`. A `packages` collect job downloads them and uploads one `gizlet-packages` artifact with `overwrite: true`, so rerunning the whole workflow can replace it, and the shared release or upload job publishes them together. A release therefore waits until every configured platform packages. Remove `package-web` for a service or an app that cannot run in a browser.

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
