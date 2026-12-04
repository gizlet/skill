# Build and test a Gizlet

Check the [OS runtime](https://github.com/gizlet/os/blob/main/runtime/README.md) and [package specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) against the target before choosing the build.

| Project | Starting stack | Evidence to use |
| --- | --- | --- |
| 2D game, lightweight 3D game, or controller-first UI on R36S | Rust + raylib | [Overeaten](https://github.com/gizlet/overeaten) for 2D, evdev, build, and release. [The Little Prince](https://github.com/li3g/little-prince) for 3D and quality settings. |
| Controller-first app, media player, or an existing Flutter app on R36S | Flutter + [`flutter_gizlet`](https://github.com/gizlet/flutter_gizlet) | [Gizlet Live](https://github.com/gizlet/live/tree/311888a5700a5481663f8777f9c729a032a04a8e) for focus navigation, gamepad input, bundled fonts, audio and video playback, CI, and release. |
| Desktop UI with Go | [MyGo](https://github.com/egoist/mygo) if it fits the requirements | Its native desktop dependencies need validation on the chosen Linux target. Prove full-screen rendering, controller input, audio when relevant, and return to Launcher before using it for an R36S release. |
| Music, Feishu, or another handheld companion | A controller-first frontend with a supported local or network data adapter | Use a validated R36S path, Rust + raylib or Flutter, unless the project has a working alternative. Try a local playback or read-only API flow before promising an integration. |

If the user names a library or variant you cannot identify, resolve the exact package or ask when it affects compatibility. The verified Rust path uses `raylib-sys` and Gizlet runtime 1, whose raylib build targets DRM.

## Project entry points

Use `scripts/dev.sh` as the common entry point and keep native build details behind it. An existing project with equivalent scripts can add a thin adapter. Document toolchain installation and how to run these commands on each supported development host. When the stack cannot support a command, such as a desktop run for an app that only runs on Gizlet OS, make that command exit with an error that names the alternative, and document it.

| Command | Behavior |
| --- | --- |
| `./scripts/dev.sh run` | Run the desktop prototype with keyboard input and an available controller. |
| `./scripts/dev.sh build` | Build the local executable using committed lockfiles where supported. |
| `./scripts/dev.sh test` | Run automated tests without needing the physical handheld. |
| `./scripts/dev.sh package [TARGET...]` | Build the Gizlet OS package, or the named desktop targets, and write current `.gzl` files to `dist/`. Fail when a requested package cannot be built on this host. |

Ship Windows and macOS packages alongside the Gizlet OS package unless the app cannot run there, as the [platform guide](desktop-packages.md) describes.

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

Pin a `flutter_gizlet` release and use the exact Flutter version it requires, 3.47.0 for 0.1.0; its build refuses any other version. Commit `pubspec.lock`. Behind `scripts/dev.sh`, map `run` to `flutter run` on a desktop device, `build` to a desktop `flutter build`, and `test` to `flutter analyze` and `flutter test`. For `package`, activate the pinned release with `flutter pub global activate flutter_gizlet 0.1.0`, then run `flutter pub global run flutter_gizlet build --arch=arm64 --cpu=generic --release --output dist --runtime RUNTIME_ZIP` from the app directory, with the runner built as described below. Declare one `aarch64-unknown-linux-gnu` `lite` package with `entry = "flutter-pi"`, the runner the package includes.

The runner draws through DRM/KMS. It maps the D-pad to arrow keys, A to Enter, and B to Escape, with the Launcher's A/B swap already applied, so do not swap them again from `GIZLET_SWAP_AB`. The runner published with `flutter_gizlet` 0.1.0 never delivers these gamepad events to Flutter, so an app packaged with it opens on the handheld but ignores the buttons. Until a `flutter_gizlet` release fixes this, do what Live's `tool/ci.sh` does: apply Live's `tool/gamepad-input.patch` to a checkout of the pinned `flutter_gizlet` release, build the runner with its `tool/build-runtime.sh`, and pass the resulting ZIP to `--runtime`. Building the runner needs ARM64 Ubuntu 24.04 or Debian 13 with `sudo`, so package on an ARM64 Linux CI runner. Before a release, confirm that the D-pad, A, and B reach the app on a handheld, or with simulated R36S evdev input under QEMU. Bind those keys with `Shortcuts` and focus traversal so a desktop keyboard behaves the same. Lay out a 640×480 canvas and scale it to the desktop window. Bundle the UI fonts and their licenses unless the app explicitly registers and tests external fonts with Flutter. Gizlet Sans is available as a Runtime asset on supported images.

The published runtime builds flutter-pi without its GStreamer audio and video players, and other native plugins need support in that runner, so check each plugin on the device before relying on it. For playback, Live also applies `tool/media-runtime.patch` to enable both GStreamer players and plays through `video_player`. Playback needs Gizlet OS 0.4.12 or newer. Live is MIT-licensed: copy integration code such as `tool/ci.sh` and its runtime patches with the license notice. Its bundled fonts keep their own licenses, and the app's own UI, channels, and art stay in Live.

For CI, keep the Store CI template's artifact and release job and replace its Rust and raylib steps with the pinned Flutter SDK, `./scripts/dev.sh test`, and `./scripts/dev.sh package`. Live's `tool/ci.sh` and `store-release.yml` build on an ARM64 Linux runner.

### Services

A service (`kind = "service"`) runs in the background without a screen, so it ships a settings program as well: its own full-screen, controller-first interface for signing in and changing its configuration. Name it in each `[[packages]]` entry as `settings = "bin/NAME-settings"`, a path inside the package like `entry`. Gizlet OS v0.4.30 and newer refuse to install a service without one and show an installed one as needing an update, and the launcher has no other way to configure a service. Write the program like an app, at 640×480 with the D-pad, A and B, following `GIZLET_SWAP_AB` and `GIZLET_LANG`; Rust + raylib suits it. The launcher opens it from the service's page and passes `GIZLET_SERVICE_ID`, `GIZLET_SERVICE_DIR`, `GIZLET_STATE_DIR` (also `HOME`), where it keeps the configuration, and `GIZLET_RUNTIME_DIR`, where the running service keeps its sockets. The [launcher's settings contract](https://github.com/gizlet/os/blob/main/launcher/README.md#settings) has the details. [Gizlet Tailscale](https://github.com/gizlet/tailscale) is an example: its Rust + raylib program in `settings/` loads the runtime's raylib, draws an on-screen keyboard and QR codes, and asks the service's helper for the page and its changes.

## Playable or usable on device

If the handheld needs a Gizlet OS system card, first use `$gizlet-flash` to prepare TF1. [Gizlet Flash instructions](https://github.com/gizlet/skill/tree/main/skills/gizlet-flash)

Implement the brief's shortest complete flow first. For R36S, check a 640×480 view, visible controller focus, an appropriate back/pause path, and keyboard equivalents for desktop. Follow `GIZLET_SWAP_AB` for confirm and back, `GIZLET_LANG` where localized text is provided, and `GIZLET_SAVE_DIR` for saves or application state. Read the keyboard and controllers through the [desktop input mapping](desktop-input.md), which applies `GIZLET_INPUT_CONFIG` from the desktop Launchers and its default keys elsewhere, rather than a key table of the app's own. Prefer local assets and test an offline launch if supported.

### Long playback and screen off

Gizlet OS dims and then suspends the handheld after its idle time without input, five minutes on battery by default, which stops a video or audio. An app that plays without input holds the device through gizlet-power's socket, `/run/gizlet/power.sock`, which Gizlet OS gains with [gizlet/os#91](https://github.com/gizlet/os/pull/91). Connect once and send one request per line; each holds until the next request or until the connection closes, so a crash gives the device back to its timer. Keep the connection open for as long as the request should hold.

| Send | When |
| --- | --- |
| `awake` | Video or audio plays with the screen on. The power key still sleeps the device. |
| `screen off` | Audio plays with the screen locked. The backlight turns off without sleeping, buttons still reach the app, and the power key sends the line `power` to the app instead of sleeping. |
| `screen on` | The locked screen lights up, for example to show how to unlock. The power key still comes to the app. |
| `release` | Playback stops or pauses. The idle timer runs again. |
| `sleep` | A bedtime timer ends. The device sleeps now. |

Read the connection for `power` and `battery-low` lines. On `battery-low` every request has ended, so stop holding the device. When the socket is missing, keep working with the screen on and expect the idle sleep. Release whatever the app no longer needs, so the handheld can sleep. The full rules are in [Gizlet OS's launcher README](https://github.com/gizlet/os/blob/main/launcher/README.md#apps).

Test game rules or core app behavior separately from rendering. For randomized games, test generation invariants across seeds and exercise one repeatable full run. Run the desktop app when possible. If the user has an available handheld, install the package with `gizlet install /path/to/game.gzl`, then check launch, physical controls, screen legibility, audio and resume/save where applicable, and return to Launcher. Record separately which checks completed on the desktop and the physical device.
