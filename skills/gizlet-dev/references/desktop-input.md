# Keyboard and controller input

Read when an app reads the keyboard or a controller on Gizlet OS, the desktop or the web, or when changing the controller settings of a Gizlet Launcher or gizlet.io.

Every app reads its controls through [gizlet/device-input](https://github.com/gizlet/device-input). It decides which key or controller button is which Gizlet button, from the player's mapping, the defaults and Gizlet OS's A/B setting, and hands the app the sixteen Gizlet buttons, two sticks and two triggers. The app decides what each Gizlet button does, such as A to jump in a game and to choose in a menu. Never write a key table of the app's own, and never copy device-input's code into the app: one change of mapping, or one fix, then reaches every app.

The rules, the default keys, the reserved keys and the configuration file are in [device-input's README](https://github.com/gizlet/device-input#readme), and its `spec/` holds them as data with the cases every implementation passes. In short:

| Gizlet control | Default keys | Controller position |
| --- | --- | --- |
| D-pad | Arrows, W A S D | D-pad |
| A | Space, Enter, K | `east` |
| B | Backspace, J | `south` |
| X / Y | I / U | `north` / `west` |
| L1 / R1 | Q / E | Shoulders |
| L2 / R2 | Z / C | Triggers |
| Select / Start | O / P | `back` / `start` |
| Right stick up / down | R / F | Right stick |

Escape, Tab, F1–F12 and the modifier keys are reserved for the browser and the system: no Gizlet button uses them, and keys pressed with Control, Alt or Command are left alone.

## Where the mapping comes from

| Where the app runs | Mapping |
| --- | --- |
| Gizlet OS | The defaults, with `GIZLET_SWAP_AB=1` trading the controllers' A and B. `gizlet-inputd` exposes canonical Linux `xpad` Xbox 360 virtual gamepads (`gizlet-vpad/*`, `045e:028e`), read from evdev by `gizlet-device-input` |
| Gizlet for macOS and Windows | The profile's **Settings → Controllers**, passed in `GIZLET_INPUT_CONFIG`; the Launchers pass `GIZLET_SWAP_AB=0` |
| The gizlet.io player | The player's settings at gizlet.io/controllers, kept in their account. The player page reads the controls and sends the game their state |
| Elsewhere | The defaults |

## Gizlet OS xpad and GIZLET_SWAP_AB

Since Gizlet OS `v0.37.0` (`gizlet/os#409`), `gizlet-inputd` exposes up to four canonical Linux `xpad` Xbox 360 virtual gamepads (`gizlet-vpad/slot0..3`, USB `045e:028e`, `Microsoft X-Box 360 pad`, `v0x0110`) using the standard Linux `xpad` evdev wire contract for physical face-button positions:

| Physical face position | Handheld / Gizlet label | Linux `xpad` evdev wire code | SDL2 / SDL3 native button |
| --- | --- | --- | --- |
| South (bottom) | B (Xbox A) | `BTN_SOUTH` (`0x130` / `BTN_A`) | `SDL_CONTROLLER_BUTTON_A` (`SOUTH`) |
| East (right) | A (Xbox B) | `BTN_EAST` (`0x131` / `BTN_B`) | `SDL_CONTROLLER_BUTTON_B` (`EAST`) |
| West (left) | Y (Xbox X) | `BTN_NORTH` (`0x133` / `BTN_X`) | `SDL_CONTROLLER_BUTTON_X` (`WEST`) |
| North (top) | X (Xbox Y) | `BTN_WEST` (`0x134` / `BTN_Y`) | `SDL_CONTROLLER_BUTTON_Y` (`NORTH`) |

- **No `SDL_GAMECONTROLLERCONFIG` injection:** Gizlet OS (`v0.37.0+`) no longer injects `SDL_GAMECONTROLLERCONFIG`. SDL2 and SDL3 recognize `045e:028e` natively out of the box. Never inject legacy `r36s_Gamepad` strings, never expect or overwrite `SDL_GAMECONTROLLERCONFIG`, and never read raw evdev `BTN_NORTH`/`BTN_WEST` codes assuming non-`xpad` wiring.
- **The single correct A/B/X/Y and `GIZLET_SWAP_AB` contract:**
  - Gizlet OS never swaps physical buttons on the evdev/`gizlet-vpad` wire; it exports `GIZLET_SWAP_AB=1` (when Swap A/B is enabled in Settings) or `0` in the process environment.
  - Logical Gizlet buttons always follow physical Nintendo diamond positions (`A` = `east`, `B` = `south`, `X` = `north`, `Y` = `west`).
  - `gizlet-device-input` (`>= v2.3.0`; pin `>= v2.4.0`) prefers `gizlet-vpad/*`, automatically decodes Linux `xpad` `BTN_NORTH`/`BTN_WEST` back to physical `west`/`north` (`Y`/`X`), and reads `GIZLET_SWAP_AB=1` inside `InputConfig::load()` / `Input::default()` / `gizlet_input_new()` to trade **only** controller `A` (`east`) and `B` (`south`) (leaving `X`/`Y` and keyboard keys untouched, and deferring to `GIZLET_INPUT_CONFIG` when set).
  - **Never swap `GIZLET_SWAP_AB` a second time** in an app that already reads controls through `gizlet-device-input`, `rayui`, `game-kit-host`, or `flutter_gizlet` — double-swapping breaks the setting.
  - **Native SDL2/SDL3 ports without `gizlet-device-input`:** rely on SDL's native Xbox 360 mapping (which already decodes `xpad` X/Y correctly). On Gizlet OS, treat `EAST` (`SDL_CONTROLLER_BUTTON_B`) as default confirm (`A`) and `SOUTH` (`SDL_CONTROLLER_BUTTON_A`) as default back (`B`), trading only `EAST` and `SOUTH` when `GIZLET_SWAP_AB=1` (leaving `NORTH`/`X` and `WEST`/`Y` unchanged).

## Minimum pinned versions

Always pin at least these versions so Gizlet OS `v0.37.0+` (`xpad`) X/Y decoding, `GIZLET_SWAP_AB`, and `GIZLET_VIRTUAL_INPUT` work accurately:

| Stack | Minimum pin | Notes |
| --- | --- | --- |
| Rust (direct) | `gizlet-device-input >= v2.4.0` (`tag = "v2.4.0"`) | `v2.3.0` added Linux `xpad` `BTN_NORTH`/`BTN_WEST` decoding (`< v2.3.0` inverts X/Y on Gizlet OS `v0.37.0+`); `v2.4.0` adds `GIZLET_VIRTUAL_INPUT`. |
| Rust UI (`rayui`) | `rayui >= v0.13.0` (`tag = "v0.13.0"`) | Bundles `gizlet-device-input v2.4.0`, `GIZLET_BACKGROUND_MODE=1`, and calibrated focus contrast (`< v0.11.1` inverts X/Y on `v0.37.0+`). |
| Rust custom renderer (`game-kit`) | `game-kit` / `game-kit-host >= v0.4.0` (`tag = "v0.4.0"`) | Bundles `gizlet-device-input v2.4.0` and `GIZLET_BACKGROUND_MODE=1` (`< v0.3.2` inverts X/Y on `v0.37.0+`). |
| C / C++ | `gizlet-device-input >= v2.4.0` (`--features capi,evdev`) | Same `xpad` decoding, `GIZLET_SWAP_AB`, and `GIZLET_VIRTUAL_INPUT` via `gizlet_device_input.h`. |
| Flutter | `flutter_gizlet >= v0.4.2` (`^0.4.2`) + `gizlet_device_input` `ref: v2.4.0` (`path: dart`) | `flutter_gizlet v0.4.2` upgrades the embedded ARM64 `flutter-pi` runner to `gizlet-device-input v2.3.0` (`< v0.4.2` ships `v2.0.0` and inverts X/Y on `v0.37.0+`). |

## Rust

```toml
[dependencies]
gizlet-device-input = { git = "https://github.com/gizlet/device-input", tag = "v2.4.0", features = ["raylib"] }

[features]
gizlet-os = ["raylib-sys/nobuild", "gizlet-device-input/evdev"]
```

Apps on [rayui](https://github.com/gizlet/rayui) (`>= v0.13.0`, enabling `rayui/gizlet-os`) or [game-kit](https://github.com/gizlet/game-kit)'s `game-kit-host` (`>= v0.4.0`, enabling `game-kit-host/evdev`) already read their controls this way: rayui depends on `gizlet-device-input v2.4.0`, turns Gizlet buttons into actions, and only collects desktop text while `!frame.keyboard_is_gamepad`. Other apps create one `gizlet_device_input::Input` (via `Input::default()`, which loads `GIZLET_INPUT_CONFIG` and `GIZLET_SWAP_AB`) and call `read(time)` each frame. `Frame::mapped` holds the buttons, sticks and triggers, `Frame::active(button)` also counts a tap released between two frames, and `Frame::keyboard_is_gamepad` tells whether the keyboard is currently acting as a virtual gamepad (desktop/web with no controller connected) or pure text input (Gizlet OS, or when a controller is connected). [Overeaten](https://github.com/gizlet/overeaten)'s `src/input.rs` is a complete example.

The same code runs in a browser build (`wasm32-unknown-emscripten`), where `Input::read` takes the state from the page. Link the crate's `web/src/emscripten.js` with `-C link-arg=--js-library` (find it with `cargo metadata`, as Overeaten's `scripts/web.sh` does), and follow [browser play](distribution.md#play-in-the-gizletio-player) for the page.

`Input` also drives feedback where the hardware has it: `capabilities()`, `rumble(strong, weak, duration_ms)`, `stop_rumble()`, and `set_led` / `set_led_zone` / `clear_leds` for gamepad LEDs.

## Virtual gamepad and background mode

For automated testing, CI playback, and background AI drivers (such as `GizletBridge` on macOS):

- **`GIZLET_VIRTUAL_INPUT=<path>`**: handled automatically inside `gizlet-device-input` (`v2.4.0+`) for Rust (`Input::read`, `Input::read_filtered`) and C ABI (`gizlet_input_read`, `gizlet_input_resolve`). Supplies logical Gizlet buttons, sticks, triggers, and sub-frame presses directly from a 136-byte `GZVI` v1 seqlock file — bypassing `GIZLET_INPUT_CONFIG`, `GIZLET_SWAP_AB`, and dead zones, setting `keyboard_is_gamepad = false`, and populating `frame.controllers` so physical keyboards and controllers never leak crosstalk.
- **`GIZLET_BACKGROUND_MODE=1`**: apps using `rayui` (`v0.12.0+`, pin `>= v0.13.0`), `game-kit` (`>= v0.4.0`), or `gizlet-game-host` (`hosted-input-v0.3.0+`) open unfocused without stealing macOS foreground activation, order their window behind foreground apps, prevent App Nap throttling, and keep stepping while occluded. Custom raw-raylib desktop apps that gate input on `IsWindowFocused()` should also check `input.is_virtual()` or `GIZLET_BACKGROUND_MODE=1` and apply `FLAG_WINDOW_UNFOCUSED | FLAG_WINDOW_ALWAYS_RUN`.

## Other stacks

Implement nothing yourself.

- **C / C++:** link `gizlet-device-input >= v2.4.0` with `--features capi,evdev` and include `gizlet_device_input.h`; `gizlet_input_new()` loads `GIZLET_INPUT_CONFIG` and `GIZLET_SWAP_AB` once automatically.
- **Flutter:** pin `flutter_gizlet: ^0.4.2` (`>= v0.4.2`) and the Dart `gizlet_device_input` package at `ref: v2.4.0` (`url: https://github.com/gizlet/device-input`, `path: dart`), and wrap the UI in `GizletInputScope`. `flutter_gizlet`'s embedded ARM64 runner already decodes Linux `xpad` and applies `GIZLET_SWAP_AB` before emitting on `gizlet/input`, so never swap A/B again in Dart.
- **Browser / custom engines:** a browser game uses the web module through `guest()`; an engine with its own input driver configures it from the mapping at start.

Each stack is shown in [device-input's README](https://github.com/gizlet/device-input#readme). Ask in gizlet/device-input before adding support for another stack, so it lands there for every app.

## Checking an app

1. Run the app with no `GIZLET_INPUT_CONFIG`: the default keys above work, and Escape and Tab press nothing.
2. With a file that moves `KeyK` from A to B, for example `{"version": 1, "keyboard": {"a": ["Space", "Enter"], "b": ["Backspace", "KeyJ", "KeyK"]}}`: K acts as B and Enter as A.
3. With a left dead zone of 0.5: a light push of the left stick does nothing and a full push still moves at full speed.
4. On Gizlet OS (`v0.37.0+`), confirm physical top = X, physical left = Y, and toggle **Swap A/B** in Settings: with `GIZLET_SWAP_AB=0` physical right = A and bottom = B; with `GIZLET_SWAP_AB=1` only A and B trade places while X and Y stay unchanged.

Update the README's control table with the default keys.

## Launchers and gizlet.io

Their settings pages follow device-input's `spec/`: they store the mapping as `input.json` version 1 with every target listed, refuse to bind reserved keys, drop reserved keys from older files, show the Gizlet buttons held through the same rules, and run `spec/cases.json` in their tests.
