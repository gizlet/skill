# Build and test a Gizlet

Check the [OS runtime](https://github.com/gizlet/os/blob/main/runtime/README.md) and [package specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) against the target before choosing the build.

| Project | Starting stack | Evidence to use |
| --- | --- | --- |
| 2D game, lightweight 3D game, or controller-first UI | Rust + raylib | [Overeaten](https://github.com/gizlet/overeaten) for 2D, evdev, build, and release. [The Little Prince](https://github.com/li3g/little-prince) for 3D and quality settings. |
| Menus, settings, or a whole app UI in Rust | [rayui](https://github.com/gizlet/rayui) on raylib | Launcher-style components, focus, layout for every screen size, and input through gizlet-device-input. |
| A game with its own renderer (SDL2, GL, Vulkan) in pure Rust | [game-kit](https://github.com/gizlet/game-kit) (`game-kit-host`, `game-kit-pack`) | A platform host, input, fonts and audio plus offline asset packing, including `.gzla`; not an engine. |
| Controller-first app, media player, or an existing Flutter app | Flutter + [`flutter_gizlet`](https://github.com/gizlet/flutter_gizlet) | See [Flutter](#flutter). |
| JavaScript / TypeScript utility or app | Bun via [`runtime-bunjs`](runtimes.md#official-shared-runtimes) as `runner` | Gizlet OS has no system `bun`. |
| Port an existing game or migrate from PortMaster | Native AArch64 launcher or a direct engine runner | [Porting guide](porting.md). |
| Desktop UI with Go | [MyGo](https://github.com/egoist/mygo) if it fits the requirements | Its native desktop dependencies need validation on the chosen Linux target. Prove full-screen rendering, controller input, audio when relevant, and return to Launcher before using it for a Gizlet OS release. |
| Music, Feishu, or another handheld companion | A controller-first frontend with a supported local or network data adapter | Use a validated path, Rust + raylib or Flutter, unless the project has a working alternative. Try a local playback or read-only API flow before promising an integration. |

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

The Gizlet OS package declares `aarch64-unknown-linux-gnu` and `lite`. Build against the Gizlet OS raylib from a [gizlet/os](https://github.com/gizlet/os/blob/main/runtime/README.md) release tag: `bazel build --config=rk3326 //runtime:raylib` (raylib 6.0, `GIZLET_RAYLIB_LIB=<os>/bazel-bin/runtime`) or `//runtime:raylib62` (raylib 6.2, `GIZLET_RAYLIB_LIB=<os>/bazel-bin/runtime/raylib62`). Runtime 1 ships both, and the same package runs on every supported handheld. Use the [Store CI template](../assets/store-ci.yml) for the same dev commands in CI. The raylib setup in the template is specific to the Rust + raylib profile.

## Shared Fonts for Raylib

Recent Gizlet OS Runtime images ship `GizletSans-Regular.ttf` and `GizletSans-Bold.ttf`. Each static TTF combines Atkinson Hyperlegible Next for Latin text, numbers and punctuation, Noto Sans CJK SC for Chinese, Japanese, and Korean, and Phosphor Icons. Shared Han codepoints use Simplified Chinese forms.

1. Resolve the desired `.ttf` under `std::env::var_os("GIZLET_FONT_DIR")` with `PathBuf`. Gizlet OS sets it to the active Runtime generation at launch. Check for the file at runtime. On desktop builds and older Runtime images, use a licensed bundled fallback or show a clear Runtime update requirement.
2. Gather and deduplicate the Unicode codepoints used by the visible text. In Rust, collect them from `text.chars().map(|character| character as i32)`. Include `?` for raylib's missing-glyph behavior and add the icons you intend to draw. The same directory contains `phosphor-icons.json`, which maps names such as `gear` to integer codepoints shared by both weights.
3. After initializing raylib, pass the font path, pixel size, and codepoint list to `raylib_sys::LoadFontEx(path.as_ptr(), pixel_size, codepoints.as_ptr(), codepoints.len() as i32)` with a C-compatible NUL-terminated path. Draw with `DrawTextEx`, measure with `MeasureTextEx`, and free each loaded `Font` with `UnloadFont`. An existing glyph atlas can read the TTF bytes once and call `LoadFontData` for newly encountered characters.
4. Cache fonts or atlases by weight and pixel size. Include newly displayed characters when rebuilding an atlas. Loading a small working set keeps the texture manageable, especially for large text. A null codepoint list with the default count only loads the default ASCII range.

Verify Latin, CJK, and an icon together at menu and title sizes. Test both the system font and the missing-font path before removing duplicate fonts from a Gizlet OS package. The Runtime contract and the game integration are documented in [Gizlet OS](https://github.com/gizlet/os/blob/main/runtime/README.md#shared-fonts) and [Overeaten](https://github.com/gizlet/overeaten/blob/main/src/gfx.rs).

### Flutter

Follow the [`flutter_gizlet` README](https://github.com/gizlet/flutter_gizlet#readme): pin a release and the exact Flutter version it requires, and commit `pubspec.lock`. Behind `scripts/dev.sh`, map `run` to `flutter run` on a desktop device, `build` to a desktop `flutter build`, `test` to `flutter analyze` and `flutter test`, and `package` to `flutter_gizlet build --arch=arm64 --cpu=generic --release`, copying the `.gzl` into `dist/`. Declare one `aarch64-unknown-linux-gnu` `lite` package with `entry = "flutter-pi"`, the runner the package includes. Keep `version` in `gizlet.toml` at three numbers, such as `0.1.0`; the app's `pubspec.yaml` version is separate.

The runner is [gizlet/flutter-pi](https://github.com/gizlet/flutter-pi): DRM/KMS, GStreamer audio and video (`video_player` works), and the controls through gizlet-device-input. Wrap the app in `GizletInputScope` from the `gizlet_device_input` package (see the [input guide](desktop-input.md)) so the Gizlet buttons drive focus and actions on the handheld and in the browser. For a player that keeps playing after the player goes home, use `background = ["audio"]` and `GizletMediaSession`, as [background audio](background-audio.md#flutter--flutter_gizlet) describes. Other native plugins need support in the runner, so check each on a handheld before relying on it. Lay out from the window's size as [Screen size](#screen-size) describes; `--logical-size=640x480` renders at a fixed size and lets the display controller scale it, and the app must still lay out correctly in any desktop window. Bundle the UI fonts and their licenses. [Gizlet Live](https://github.com/gizlet/live) is a complete example.

For CI, keep the Store CI template's concurrency, version action, artifact and release job, and replace its Rust and raylib steps with the pinned Flutter SDK, `./scripts/dev.sh test`, and `./scripts/dev.sh package`.

### Services

A service (`kind = "service"`) runs in the background without a screen, so it ships a settings program as well: its own full-screen, controller-first interface for signing in and changing its configuration. Name it in each `[[packages]]` entry as `settings = "bin/NAME-settings"`, a path inside the package like `entry`. Gizlet OS refuses to install a service without one, and the launcher has no other way to configure a service. Write the program like an app, laid out for the [screen it gets](#screen-size), with the D-pad, A and B, following `GIZLET_SWAP_AB` and `GIZLET_LANG`; Rust + raylib suits it. The launcher opens it from the service's page and passes `GIZLET_SERVICE_ID`, `GIZLET_SERVICE_DIR`, `GIZLET_STATE_DIR` (also `HOME`), where it keeps the configuration, and `GIZLET_RUNTIME_DIR`, where the running service keeps its sockets. The [launcher's settings contract](https://github.com/gizlet/os/blob/main/launcher/README.md#settings) has the details. [Gizlet Tailscale](https://github.com/gizlet/tailscale) is an example: its Rust + raylib program in `settings/` loads the runtime's raylib, draws an on-screen keyboard and QR codes, and asks the service's helper for the page and its changes.

### Shared runtimes and runner-based apps and games

An app that runs on a shared engine, emulator or language runtime (Bun, Godot, LÖVE, RetroArch, ...) names it as `runner` instead of shipping its own executable; a project can also build a `kind = "runtime"` package. The [shared runtimes guide](runtimes.md) lists the official runtimes and covers the manifests, the runner contract and the sandbox; the [porting guide](porting.md) covers existing games and PortMaster packages.

### Background audio

A music, radio or podcast app can keep playing after the player goes home on Gizlet OS. Declare `background = ["audio"]` in `gizlet.toml`, copy it into each package's `manifest.json`, and report what plays through a media session, as the [background audio guide](background-audio.md) describes.

### Custom launchers

An app can be a profile's home screen or a handheld Store installer on Gizlet OS, or ask the system for its apps, status, files, saves, packages, asset scans, or Store installs. Declare `permissions` in `gizlet.toml`, copy them into each package's `manifest.json`, and talk to the host proxy in `GIZLET_HOST_SOCK`, as the [custom launchers guide](custom-launchers.md) describes; the [launcher sample](../assets/launcher-sample/) is a minimal one in Rust and raylib.

## Playable or usable on device

If the handheld needs a Gizlet OS system card, first use `$gizlet-flash` to prepare TF1. [Gizlet Flash instructions](https://github.com/gizlet/skill/tree/main/skills/gizlet-flash)

Implement the brief's shortest complete flow first. Check that the layout fits every [screen size](#screen-size), with visible controller focus, an appropriate back/pause path, and keyboard equivalents for desktop. Follow `GIZLET_LANG` where localized text is provided, and `GIZLET_SAVE_DIR` for saves or application state. For public resources across profiles, use [`GIZLET_SHARED_DIR` and background downloads](shared-downloads.md). Read the keyboard and controllers through [gizlet-device-input](desktop-input.md), which applies `GIZLET_INPUT_CONFIG` from the desktop Launchers, `GIZLET_SWAP_AB` on Gizlet OS and the default keys elsewhere, rather than a key table of the app's own. Prefer local assets and test an offline launch if supported.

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

One package runs on screens of different sizes and shapes: Gizlet OS handhelds with RK3326, RK3566, H700 and A133 chips (640×480, 1024×768, square 720×720, 720×480 and more; the list is at [gizlet.io/install](https://gizlet.io/install)), a desktop window at whatever size the player drags it to, and the web player's frame. Lay out from the size the app has, not from fixed numbers:

- Open the display at its own size on Gizlet OS (with raylib, `InitWindow(0, 0, ...)`), and make the window resizable and high-DPI on desktop.
- Read the current size every frame (with raylib, `GetScreenWidth` and `GetScreenHeight`; in Flutter, `LayoutBuilder` or `MediaQuery`) and place, scale and wrap the UI from it. Keep text and focus legible at the smallest size and let larger screens show more or show it larger, not stretch it.
- A game that needs a fixed playfield may render it at a fixed internal resolution and scale it to fit, letterboxed where the shape differs, while menus and text still lay out at the real size.
- Check at least 640×480, 1024×768 and a screen that is not 4:3, such as 720×720, plus a resized desktop window, before every release.

[Overeaten](https://github.com/gizlet/overeaten/blob/main/src/main.rs) and the Gizlet OS launcher lay out this way.
