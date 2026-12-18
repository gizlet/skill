# Build and test a Gizlet

Check the [OS runtime](https://github.com/gizlet/os/blob/main/runtime/README.md) and [package specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) against the target before choosing the build.

| Project | Starting stack | Evidence to use |
| --- | --- | --- |
| 2D game, lightweight 3D game, or controller-first UI on R36S | Rust + raylib | [Overeaten](https://github.com/gizlet/overeaten) for 2D, evdev, build, and release. [The Little Prince](https://github.com/li3g/little-prince) for 3D and quality settings. |
| Controller-first app, media player, or an existing Flutter app on R36S | Flutter + [`flutter_gizlet`](https://github.com/gizlet/flutter_gizlet) | [Gizlet Live](https://github.com/gizlet/live/tree/311888a5700a5481663f8777f9c729a032a04a8e) for focus navigation, gamepad input, bundled fonts, audio and video playback, CI, and release. |
| JavaScript / TypeScript utility or app on Gizlet OS | Bun via [`github.com/gizlet/runtime-bunjs`](https://github.com/gizlet/runtime-bunjs) (Schema 3 `runner`) | `/usr/bin/bun` is no longer in the base OS image; declare `runner = "github.com/gizlet/runtime-bunjs"` and `entry = "index.js"` (see [shared runtimes guide](runtimes.md)). |
| Port an existing game or migrate from PortMaster | Native AArch64 ELF (`bin/launch`) or direct engine runner (`platform = "port"` when data is supplied via `[[assets]]`) | Do not use the frozen legacy `io.gizlet.runtime-pm` runtime for new ports; follow the [porting guide](porting.md). |
| Desktop UI with Go | [MyGo](https://github.com/egoist/mygo) if it fits the requirements | Its native desktop dependencies need validation on the chosen Linux target. Prove full-screen rendering, controller input, audio when relevant, and return to Launcher before using it for an R36S release. |
| Music, Feishu, or another handheld companion | A controller-first frontend with a supported local or network data adapter | Use a validated R36S path, Rust + raylib or Flutter, unless the project has a working alternative. Try a local playback or read-only API flow before promising an integration. |

If the user names a library or variant you cannot identify, resolve the exact package or ask when it affects compatibility. The verified Rust path uses `raylib-sys` and Gizlet runtime 1, whose raylib build targets DRM.

## Project entry points

Use `scripts/dev.sh` as the common entry point and keep native build details behind it. An existing project with equivalent scripts can add a thin adapter. Document toolchain installation and how to run these commands on each supported development host. When the stack cannot support a command, such as a desktop run for an app that only runs on Gizlet OS, make that command exit with an error that names the alternative, and document it.

| Command | Behavior |
| --- | --- |
| `./scripts/dev.sh run` | Run the desktop prototype with keyboard input and an available controller (`kind = "runtime"` projects omit `run`). |
| `./scripts/dev.sh build` | Build the local executable using committed lockfiles where supported. |
| `./scripts/dev.sh test` | Run automated tests without needing the physical handheld. |
| `./scripts/dev.sh package [TARGET...]` | Build the Gizlet OS package, or the named targets, and write current `.gzl` files to `dist/`. Fail when a requested package cannot be built on this host. Take the version for `manifest.json` and the package names from `version` in `gizlet.toml`. |

Ship the Gizlet OS package (required) and, for an app, the [web package](distribution.md#play-in-the-gizletio-player) unless it cannot run in a browser. Windows and macOS packages are optional; see the [platform guide](desktop-packages.md) when adding them.

In CI, the version action has already written the run's full version, such as `0.2.1-dev.52`, into the runner's `gizlet.toml` before `package` runs, as the [release guide](release-github.md#release-channels) describes. So read it from there, and never compute, hard-code or add a suffix to the version in build scripts. Locally the packages carry the plain version.

For a new Rust project, copy [the Rust command adapter](../assets/rust-dev.sh) to `scripts/dev.sh`, make it executable, and commit `Cargo.lock`. It calls the app's own `scripts/package.sh` for device builds. For that device path, inspect a single revision of [Overeaten's build and packaging integration](https://github.com/gizlet/overeaten/tree/603e0e8ce458f6ea0c94e88cf462a44e881e647b). Adapt its `Cargo.toml` feature, `build.rs`, `scripts/zig-cc`, `scripts/package.sh`, and `scripts/pack.py` to the new app. Copy only integration code covered by its license and retain any notices. Use the project's own binary, metadata, assets, and licenses. The example packer assumes some optional metadata and a particular icon path, so adapt those fields to the project. It reads `gizlet.toml` with `tomllib`, which needs Python 3.11 or newer. macOS ships 3.9, so let `scripts/package.sh` take a `PYTHON` override and document it.

The R36S example declares `aarch64-unknown-linux-gnu` and `lite`. Build against the Gizlet OS raylib from `bazel build --config=r36s //runtime:raylib`, with `GIZLET_RAYLIB_LIB` pointing at the resulting library directory. Use the [Store CI template](../assets/store-ci.yml) for the same dev commands in CI. The raylib setup in the template is specific to the Rust + raylib profile.

## Shared Fonts for Raylib

Recent Gizlet OS Runtime images ship `GizletSans-Regular.ttf` and `GizletSans-Bold.ttf`. Each static TTF combines Atkinson Hyperlegible Next for Latin text, numbers and punctuation, Noto Sans CJK SC for Chinese, Japanese, and Korean, and Phosphor Icons. Shared Han codepoints use Simplified Chinese forms.

1. Resolve the desired `.ttf` under `std::env::var_os("GIZLET_FONT_DIR")` with `PathBuf`. Gizlet OS sets it to the active Runtime generation at launch. Check for the file at runtime. On desktop builds and older Runtime images, use a licensed bundled fallback or show a clear Runtime update requirement.
2. Gather and deduplicate the Unicode codepoints used by the visible text. In Rust, collect them from `text.chars().map(|character| character as i32)`. Include `?` for raylib's missing-glyph behavior and add the icons you intend to draw. The same directory contains `phosphor-icons.json`, which maps names such as `gear` to integer codepoints shared by both weights.
3. After initializing raylib, pass the font path, pixel size, and codepoint list to `raylib_sys::LoadFontEx(path.as_ptr(), pixel_size, codepoints.as_ptr(), codepoints.len() as i32)` with a C-compatible NUL-terminated path. Draw with `DrawTextEx`, measure with `MeasureTextEx`, and free each loaded `Font` with `UnloadFont`. An existing glyph atlas can read the TTF bytes once and call `LoadFontData` for newly encountered characters.
4. Cache fonts or atlases by weight and pixel size. Include newly displayed characters when rebuilding an atlas. Loading a small working set keeps the texture manageable, especially for large text. A null codepoint list with the default count only loads the default ASCII range.

Verify Latin, CJK, and an icon together at menu and title sizes. Test both the system font and the missing-font path before removing duplicate fonts from a Gizlet OS package. The Runtime contract and the game integration are documented in [Gizlet OS](https://github.com/gizlet/os/blob/main/runtime/README.md#shared-fonts) and [Overeaten](https://github.com/gizlet/overeaten/blob/main/src/gfx.rs).

### Flutter

Pin a `flutter_gizlet` release and use the exact Flutter version it requires, 3.47.0 for 0.1.0; its build refuses any other version. Commit `pubspec.lock`. Behind `scripts/dev.sh`, map `run` to `flutter run` on a desktop device, `build` to a desktop `flutter build`, and `test` to `flutter analyze` and `flutter test`. For `package`, activate the pinned release with `flutter pub global activate flutter_gizlet 0.1.0`, then run `flutter pub global run flutter_gizlet build --arch=arm64 --cpu=generic --release --output dist --runtime RUNTIME_ZIP` from the app directory, with the runner built as described below. Declare one `aarch64-unknown-linux-gnu` `lite` package with `entry = "flutter-pi"`, the runner the package includes. Keep `version` in `gizlet.toml` at three numbers, such as `0.1.0`: `flutter_gizlet` requires `X.Y.Z` and accepts the `X.Y.Z-dev.N` CI writes there. The app's `pubspec.yaml` version is separate and does not affect the release.

The runner draws through DRM/KMS. It maps the D-pad to arrow keys, A to Enter, and B to Escape, with the Launcher's A/B swap already applied, so do not swap them again from `GIZLET_SWAP_AB`. The runner published with `flutter_gizlet` 0.1.0 never delivers these gamepad events to Flutter, so an app packaged with it opens on the handheld but ignores the buttons. Until a `flutter_gizlet` release fixes this, do what Live's `tool/ci.sh` does: apply Live's `tool/gamepad-input.patch` to a checkout of the pinned `flutter_gizlet` release, build the runner with its `tool/build-runtime.sh`, and pass the resulting ZIP to `--runtime`. Building the runner needs ARM64 Ubuntu 24.04 or Debian 13 with `sudo`, so package on an ARM64 Linux CI runner. Before a release, confirm that the D-pad, A, and B reach the app on a handheld, or with simulated R36S evdev input under QEMU. Bind those keys with `Shortcuts` and focus traversal so a desktop keyboard behaves the same. Lay out the UI from the window's size as [Screen size](#screen-size) describes, not on a fixed canvas. To save pixels on the handheld, Live packages with `--logical-size=640x480`, which renders at 640×480 and leaves scaling to the screen to the display controller; an app that does the same must still lay out correctly in any desktop window. Bundle the UI fonts and their licenses unless the app explicitly registers and tests external fonts with Flutter. Gizlet Sans is available as a Runtime asset on supported images.

The published runtime builds flutter-pi without its GStreamer audio and video players, and other native plugins need support in that runner, so check each plugin on the device before relying on it. For playback, Live also applies `tool/media-runtime.patch` to enable both GStreamer players and plays through `video_player`. Playback needs Gizlet OS 0.4.12 or newer. Live is MIT-licensed: copy integration code such as `tool/ci.sh` and its runtime patches with the license notice. Its bundled fonts keep their own licenses, and the app's own UI, channels, and art stay in Live.

For CI, keep the Store CI template's concurrency, version action, artifact and release job, and replace its Rust and raylib steps with the pinned Flutter SDK, `./scripts/dev.sh test`, and `./scripts/dev.sh package`. Live's `tool/ci.sh` builds on an ARM64 Linux runner.

### Services

A service (`kind = "service"`) runs in the background without a screen, so it ships a settings program as well: its own full-screen, controller-first interface for signing in and changing its configuration. Name it in each `[[packages]]` entry as `settings = "bin/NAME-settings"`, a path inside the package like `entry`. Gizlet OS v0.4.30 and newer refuse to install a service without one and show an installed one as needing an update, and the launcher has no other way to configure a service. Write the program like an app, laid out for the [screen it gets](#screen-size), with the D-pad, A and B, following `GIZLET_SWAP_AB` and `GIZLET_LANG`; Rust + raylib suits it. The launcher opens it from the service's page and passes `GIZLET_SERVICE_ID`, `GIZLET_SERVICE_DIR`, `GIZLET_STATE_DIR` (also `HOME`), where it keeps the configuration, and `GIZLET_RUNTIME_DIR`, where the running service keeps its sockets. The [launcher's settings contract](https://github.com/gizlet/os/blob/main/launcher/README.md#settings) has the details. [Gizlet Tailscale](https://github.com/gizlet/tailscale) is an example: its Rust + raylib program in `settings/` loads the runtime's raylib, draws an on-screen keyboard and QR codes, and asks the service's helper for the page and its changes.

### Shared runtimes and runner-based apps and games

Apps and games using Gizlet's 15 official shared runtimes — JavaScript/TypeScript via `github.com/gizlet/runtime-bunjs` (replacing the removed base-OS `/usr/bin/bun`), direct engine runners (`runtime-godot4`, `runtime-frt`, `runtime-love`, `runtime-gmloader`, `runtime-python`, `runtime-mono`, `runtime-box64`), support-only runtimes (`runtime-westonpack`, `runtime-java`, `runtime-java8`), emulators (`runtime-retroarch`, `runtime-ppsspp` v2.0, `runtime-flycast` v2.7), and the frozen legacy `runtime-pm` compatibility runner (kept for existing installations only; do not use for new ports) — as well as standalone `kind = "runtime"` packages built with Bazel + `@gizlet_os` against `Runtime 1`, use Schema 3 manifests. See the [shared runtimes guide](runtimes.md) for `gizlet.toml` and `manifest.json` templates, the unified runner CLI and environment contract, non-root UID `20000+` execution and the `GIZLET_UINPUT_SOCK` input broker, refcount GC, TF card support (`gizlet-card` v0.4.0), and copyright/DMCA rules, and see the [porting guide](porting.md) when migrating a PortMaster package or creating a `platform = "port"` app.

### Background audio

A music, radio or podcast app can keep playing after the player goes home on Gizlet OS. Declare `background = ["audio"]` in `gizlet.toml`, copy it into each package's `manifest.json`, and report what plays through a media session, as the [background audio guide](background-audio.md) describes.

### Custom launchers

An app can be a profile's home screen on Gizlet OS, or ask the system for its apps, status, files, saves or packages. Declare `permissions` in `gizlet.toml`, copy them into each package's `manifest.json`, and talk to the host proxy in `GIZLET_HOST_SOCK`, as the [custom launchers guide](custom-launchers.md) describes; the [launcher sample](../assets/launcher-sample/) is a minimal one in Rust and raylib.

## Playable or usable on device

If the handheld needs a Gizlet OS system card, first use `$gizlet-flash` to prepare TF1. [Gizlet Flash instructions](https://github.com/gizlet/skill/tree/main/skills/gizlet-flash)

Implement the brief's shortest complete flow first. Check that the layout fits every [screen size](#screen-size), with visible controller focus, an appropriate back/pause path, and keyboard equivalents for desktop. Follow `GIZLET_LANG` where localized text is provided, and `GIZLET_SAVE_DIR` for saves or application state. For public resources across profiles, use [`GIZLET_SHARED_DIR` and background downloads](shared-downloads.md). Read the keyboard and controllers through [gizlet-device-input](desktop-input.md), which applies `GIZLET_INPUT_CONFIG` from the desktop Launchers, `GIZLET_SWAP_AB` on Gizlet OS and the default keys elsewhere, rather than a key table of the app's own. Prefer local assets and test an offline launch if supported.

Test game rules or core app behavior separately from rendering. For randomized games, test generation invariants across seeds and exercise one repeatable full run. Run the desktop app when possible. If the user has an available handheld, install the package with `gizlet install /path/to/game.gzl`, then check launch, physical controls, screen legibility, audio and resume/save where applicable, and return to Launcher. Record separately which checks completed on the desktop and the physical device.

### Storage layout and directory variables

Always locate packaged files, saves, and shared content through the unchanged environment variables `GIZLET_APP_DIR`, `GIZLET_SAVE_DIR`, and `GIZLET_SHARED_DIR`. Never hard-code `/data` or `/media/tf1`.

On Gizlet OS 4-partition TF1 cards (storage-v2), TF1 separates ext4 system state (`GIZLETVAR` at `/var/lib/gizlet`, with `/data` kept as a compatibility symlink to `/var/lib/gizlet`) from the exFAT user-visible data partition (`GIZLETDATA` at `/media/tf1`):

| Variable | Gizlet OS path | Notes |
| --- | --- | --- |
| `GIZLET_APP_DIR` | `/media/tf1/apps/<id>/` (legacy 3-partition cards: `/var/lib/gizlet/device/packages/apps/<id>/`) | Read-only app directory (native ELFs run from a read-only `payload.sqfs` mount). |
| `GIZLET_SHARED_DIR` | `/media/tf1/shared/<id>/` (legacy 3-partition cards: `/var/lib/gizlet/device/shared/<id>/`) | Cross-profile public downloads on the exFAT user-visible partition. `/media/*` stays read-only globally; the Launcher bind-mounts only the owning app's `/media/tf1/shared/<id>/` read-write inside its mount namespace. |
| `GIZLET_SAVE_DIR` | `/var/lib/gizlet/profiles/<profile>/apps/<id>/` | Per-profile saves, settings, credentials, and SQLite state on ext4 (`0700` per-app UID sandbox). |

Shared runtimes (`/var/lib/gizlet/device/packages/runtimes/`) and background services (`/var/lib/gizlet/device/packages/services/`) stay on the ext4 system state partition. See [shared directories and downloads](shared-downloads.md) for cross-profile downloads and migration rules.

### Screen size

One package runs on screens of different sizes and shapes: the R36S's 640×480, the R36MAX2's 1024×768, a desktop window at whatever size the player drags it to, and the web player's frame. Lay out from the size the app has, not from fixed numbers:

- Open the display at its own size on Gizlet OS (with raylib, `InitWindow(0, 0, ...)`), and make the window resizable and high-DPI on desktop.
- Read the current size every frame (with raylib, `GetScreenWidth` and `GetScreenHeight`; in Flutter, `LayoutBuilder` or `MediaQuery`) and place, scale and wrap the UI from it. Keep text and focus legible at the smallest size and let larger screens show more or show it larger, not stretch it.
- A game that needs a fixed playfield may render it at a fixed internal resolution and scale it to fit, letterboxed where the shape differs, while menus and text still lay out at the real size.
- Check 640×480, the smallest screen, plus 1024×768 and a wide resized desktop window, before every release.

[Overeaten](https://github.com/gizlet/overeaten/blob/main/src/main.rs) and the Gizlet OS launcher lay out this way.
