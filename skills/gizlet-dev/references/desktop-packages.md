# Package for Gizlet OS, Windows, and macOS

Every gizlet ships a Gizlet OS package. Apps also ship Windows and macOS packages by default, so Gizlet for Windows and Gizlet for macOS can install them from the Store, and a [web package](distribution.md#play-in-the-gizletio-player) so anyone can play them in the browser.

| Platform | `target` | `tier` | `entry` | CI runner |
| --- | --- | --- | --- | --- |
| Gizlet OS handhelds, required | `aarch64-unknown-linux-gnu` | `lite` | ARM64 ELF executable | `ubuntu-24.04-arm` |
| Windows x64 | `x86_64-pc-windows-msvc` | `full` | `bin/NAME.exe`, an x64 PE executable | `windows-2025` |
| macOS on Apple silicon | `aarch64-apple-darwin` | `full` | arm64 Mach-O executable | `macos-26` |
| macOS on Intel | `x86_64-apple-darwin` | `full` | x86_64 Mach-O executable, cross-compiled | `macos-26` |

The desktop Launchers run packages of either tier and ask for `full` first, so mark desktop packages `full`. Apple silicon Macs with Rosetta fall back to the Intel package. Each package holds its own executable, the assets it loads, license notices, `manifest.json`, and `CHECKSUMS`, built by the same packing script with the target as an argument. The Launchers start the entry with the package folder as the working directory and set `GIZLET_APP_DIR`, `GIZLET_SAVE_DIR`, `GIZLET_LANG`, `GIZLET_SWAP_AB=0`, and `GIZLET_PROFILE_ID`, as Gizlet OS does, and `GIZLET_INPUT_CONFIG` when the player has changed the keys or controller buttons. Read input through gizlet-device-input, as the [input guide](desktop-input.md) describes. The Store checks that each entry is an executable for its target.

Leave out a desktop platform only when the app cannot work there, for example when it drives the handheld's display or hardware directly or is a `service`. Name the supported platforms in the README and give the reason for any left out. The project check warns about each missing desktop package.

## Commands

`./scripts/dev.sh package` with no target builds the Gizlet OS package as before. `./scripts/dev.sh package TARGET...` builds the named desktop targets on a host that can build them and writes their `.gzl` files to `dist/`. Fail with a clear message for a target the host cannot build. Let the packaging script take a `PYTHON` override, since Windows runners provide `python` rather than `python3`. Write `manifest.json` and `CHECKSUMS` with LF line endings, for example `write_text(..., newline="\n")` in Python, because Python on Windows otherwise writes CRLF and `CHECKSUMS` paths then end in a carriage return.

## Rust + raylib

Desktop builds leave out the `gizlet-os` feature, so `raylib-sys` builds a desktop raylib with CMake. Keep handheld-only code, such as evdev input, behind `cfg(all(target_os = "linux", feature = "gizlet-os"))`, and locate assets next to the executable rather than through absolute paths. Read keys and gamepads through gizlet-device-input, with its `evdev` feature under `gizlet-os`, as the [input guide](desktop-input.md#rust) describes. Build each desktop target with `cargo build --release --locked --target TARGET`.

- **Windows.** Follow [Models Viewer](https://github.com/gizlet/models-viewer/tree/977ae5182b2eb21e9db7a0b59ea3cf5e55646e10), which ships an `x86_64-pc-windows-msvc` `full` package. Its `.cargo/config.toml` links the C runtime statically for that target and points CMake at `scripts/msvc-static-crt.cmake`, so raylib uses the same runtime and the app needs no Visual C++ redistributable. Set that toolchain file only for Windows, as `CMAKE_TOOLCHAIN_FILE_x86_64_pc_windows_msvc` in `[env]`, because a global `CMAKE_TOOLCHAIN_FILE` breaks the Intel macOS cross-build. `bindgen` needs libclang: set `LIBCLANG_PATH` to `C:\Program Files\LLVM\bin` on hosted runners. Windows runners may check out text with CRLF line endings, so add `*.sh text eol=lf` and any extensionless scripts to `.gitattributes`. Building needs Windows with Visual Studio's C++ tools, CMake, and LLVM.
- **macOS.** Build both targets on a Mac, adding them with `rustup target add aarch64-apple-darwin x86_64-apple-darwin`. The linker signs the executables ad hoc and they link only system frameworks, so no Developer ID is needed. Check each with `file bin/NAME` and run the assembled package folder from its own directory with the `GIZLET_*` variables set before releasing. Install the released package with Gizlet for macOS when one is available, since no gizlet has published a macOS package through the Store before.

## Flutter

Desktop packages are not validated for Flutter. A Flutter macOS `.app` contains symbolic links, which a `.gzl` cannot hold, and a Windows build needs its DLLs beside the executable. Ship the Gizlet OS package and state this in the README until a Flutter desktop package has been installed and run through the Launchers.

## CI

The [Store CI template](../assets/store-ci.yml) runs one job per platform. Each uploads its packages as `gizlet-packages-PLATFORM`. A collect job downloads them and uploads one `gizlet-packages` artifact with `overwrite: true`, so rerunning the whole workflow can replace it, and the shared release job publishes them together. A release therefore waits until every platform packages. Remove the jobs for platforms the app leaves out. In a repository whose pull requests are checked from comments, add the same jobs to that workflow and include each one in the check's result. Those checks run the workflow from `main`, so [test the changed workflow on its branch](migration.md#test-a-changed-workflow-before-merging) before merging.
