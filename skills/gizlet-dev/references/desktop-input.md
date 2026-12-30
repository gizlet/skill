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
| Gizlet OS | The defaults, with `GIZLET_SWAP_AB=1` trading the controllers' A and B. The handheld's own buttons are read from evdev |
| Gizlet for macOS and Windows | The profile's **Settings → Controllers**, passed in `GIZLET_INPUT_CONFIG`; the Launchers pass `GIZLET_SWAP_AB=0` |
| The gizlet.io player | The player's settings at gizlet.io/controllers, kept in their account. The player page reads the controls and sends the game their state |
| Elsewhere | The defaults |

## Rust

```toml
[dependencies]
gizlet-device-input = { git = "https://github.com/gizlet/device-input", tag = "v2.4.0", features = ["raylib"] }

[features]
gizlet-os = ["raylib-sys/nobuild", "gizlet-device-input/evdev"]
```

Apps on [rayui](https://github.com/gizlet/rayui) or [game-kit](https://github.com/gizlet/game-kit)'s `game-kit-host` already read their controls this way: rayui depends on the crate, turns Gizlet buttons into actions, and only collects desktop text while `!frame.keyboard_is_gamepad`. Other apps create one `gizlet_device_input::Input` and call `read(time)` each frame. `Frame::mapped` holds the buttons, sticks and triggers, `Frame::active(button)` also counts a tap released between two frames, and `Frame::keyboard_is_gamepad` tells whether the keyboard is currently acting as a virtual gamepad (desktop/web with no controller connected) or pure text input (Gizlet OS, or when a controller is connected). [Overeaten](https://github.com/gizlet/overeaten)'s `src/input.rs` is a complete example.

The same code runs in a browser build (`wasm32-unknown-emscripten`), where `Input::read` takes the state from the page. Link the crate's `web/src/emscripten.js` with `-C link-arg=--js-library` (find it with `cargo metadata`, as Overeaten's `scripts/web.sh` does), and follow [browser play](distribution.md#play-in-the-gizletio-player) for the page.

`Input` also drives feedback where the hardware has it: `capabilities()`, `rumble(strong, weak, duration_ms)`, `stop_rumble()`, and `set_led` / `set_led_zone` / `clear_leds` for gamepad LEDs.

## Virtual gamepad and background mode

For automated testing, CI playback, and background AI drivers (such as `GizletBridge` on macOS):

- **`GIZLET_VIRTUAL_INPUT=<path>`**: handled automatically inside `gizlet-device-input` (`v2.4.0+`) for Rust (`Input::read`, `Input::read_filtered`) and C ABI (`gizlet_input_read`, `gizlet_input_resolve`). Supplies logical Gizlet buttons, sticks, triggers, and sub-frame presses directly from a 136-byte `GZVI` v1 seqlock file — bypassing `GIZLET_INPUT_CONFIG`, `GIZLET_SWAP_AB`, and dead zones, setting `keyboard_is_gamepad = false`, and populating `frame.controllers` so physical keyboards and controllers never leak crosstalk.
- **`GIZLET_BACKGROUND_MODE=1`**: apps using `rayui` (`v0.12.0+`), `game-kit` (`v0.4.0+`), or `gizlet-game-host` (`hosted-input-v0.3.0+`) open unfocused without stealing macOS foreground activation, order their window behind foreground apps, prevent App Nap throttling, and keep stepping while occluded. Custom raw-raylib desktop apps that gate input on `IsWindowFocused()` should also check `input.is_virtual()` or `GIZLET_BACKGROUND_MODE=1` and apply `FLAG_WINDOW_UNFOCUSED | FLAG_WINDOW_ALWAYS_RUN`.

## Other stacks

Implement nothing yourself. A C or C++ program links the crate with its `capi` feature and includes `gizlet_device_input.h`; a Flutter app wraps its UI in `GizletInputScope` from the `gizlet_device_input` package, fed by flutter_gizlet's runner; a browser game uses the web module through `guest()`; an engine with its own input driver configures it from the mapping at start. Each is shown in [device-input's README](https://github.com/gizlet/device-input#readme). Ask in gizlet/device-input before adding support for another stack, so it lands there for every app.

## Checking an app

1. Run the app with no `GIZLET_INPUT_CONFIG`: the default keys above work, and Escape and Tab press nothing.
2. With a file that moves `KeyK` from A to B, for example `{"version": 1, "keyboard": {"a": ["Space", "Enter"], "b": ["Backspace", "KeyJ", "KeyK"]}}`: K acts as B and Enter as A.
3. With a left dead zone of 0.5: a light push of the left stick does nothing and a full push still moves at full speed.
4. On Gizlet OS, with A/B swapped in Settings: the handheld's A and B trade places.

Update the README's control table with the default keys.

## Launchers and gizlet.io

Their settings pages follow device-input's `spec/`: they store the mapping as `input.json` version 1 with every target listed, refuse to bind reserved keys, drop reserved keys from older files, show the Gizlet buttons held through the same rules, and run `spec/cases.json` in their tests.
