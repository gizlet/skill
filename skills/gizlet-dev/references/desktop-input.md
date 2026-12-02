# Desktop keyboard and controller mapping

The [hosted game pilot](../assets/hosted-game/) exercises a desktop host that owns the window and sends only logical controls into an import-free WebAssembly game. Use it to evaluate enforced input isolation. The instructions below describe the released native package format.

Read when an app ships Windows or macOS packages, when it reads the keyboard or a controller on the desktop, or when changing the controller settings of a Gizlet Launcher.

Gizlet for macOS and Gizlet for Windows let each profile choose which keys and controller buttons act as each Gizlet button, and test them, under **Settings → Controllers**. A Launcher passes that choice to the apps it starts in `GIZLET_INPUT_CONFIG`. An app that follows this guide reads its keyboard and controllers through the mapping, so one change in the Launcher applies to every such app. The app still decides what each Gizlet button does, such as A to jump in a game and to choose in a menu.

The mapping is version 1. Its files are in [`assets/desktop-input/`](../assets/desktop-input/): [`default.json`](../assets/desktop-input/default.json), the complete default configuration; [`cases.json`](../assets/desktop-input/cases.json), inputs with the results every implementation must produce; and [`input_config.rs`](../assets/desktop-input/input_config.rs), the implementation for Rust + raylib.

## Gizlet controls

| Control | Names in the configuration | Values |
| --- | --- | --- |
| D-pad | `up`, `down`, `left`, `right` | Pressed or not |
| Face buttons, named by position: A right, B bottom, X top, Y left | `a`, `b`, `x`, `y` | Pressed or not |
| Shoulders | `l1`, `r1` | Pressed or not |
| Triggers | `l2`, `r2` | 0 to 1; pressed from 0.5 |
| Select, Start | `select`, `start` | Pressed or not |
| Stick clicks | `l3`, `r3` | Pressed or not |
| Left and right sticks | `left_stick_up`, `left_stick_down`, `left_stick_left`, `left_stick_right`, and the same for `right_stick_` (keyboard only) | x and y from -1 to 1, right and down positive |

## Defaults

An app uses these when `GIZLET_INPUT_CONFIG` is not set, as when it runs outside a Launcher or on Gizlet OS. On Gizlet OS the handheld's own buttons are read as before; the mapping covers the keyboard and other controllers.

| Gizlet control | Keys | Controller position |
| --- | --- | --- |
| D-pad | Arrows, or W A S D | D-pad |
| A | Space, Enter, K | `east` |
| B | Backspace, J | `south` |
| X | I | `north` |
| Y | U | `west` |
| L1, R1 | Q, E | `left_shoulder`, `right_shoulder` |
| L2, R2 | Z, C | `left_trigger`, `right_trigger` |
| Select | Tab | `back` |
| Start | Escape, P | `start` |
| L3, R3 | — | `left_stick`, `right_stick` |
| Right stick up, down | R, F | Right stick |
| Left stick | — | Left stick |

The default dead zone is 0.2 for the left stick and 0.18 for the right. The controller's `guide` button is not mapped. A controller's bottom face button is B, as on Nintendo controllers and the handheld; a player who wants it to be A swaps them in the Launcher.

## The configuration file

`GIZLET_INPUT_CONFIG` holds the absolute path of a UTF-8 JSON file. An empty value counts as unset. The app reads the file once when it starts.

```json
{
  "version": 1,
  "keyboard": { "a": ["Space", "Enter"], "b": ["Backspace", "KeyJ", "KeyK"] },
  "gamepad": { "a": ["east"], "b": ["south"] },
  "sticks": { "left": { "deadzone": 0.35 }, "right": { "deadzone": 0.18 } }
}
```

- **Version.** A file whose top level is not an object with `"version": 1`, or that cannot be read or parsed, is ignored as a whole, and the defaults apply.
- **`keyboard`** maps each control name in the table above, the stick directions included, to a list of key names. **`gamepad`** maps each Gizlet button, without the stick directions, to a list of controller positions.
- A listed target replaces that target's defaults. A target the file leaves out, or whose value is not a list, keeps its defaults. An empty list leaves the target unbound. Unknown names, targets, and fields are ignored.
- A key or position listed under two targets presses both. The Launchers never write that, but readers accept it.
- **`sticks.left.deadzone`** and **`sticks.right.deadzone`** are numbers, taken as 0 below 0 and as 0.9 above 0.9. A missing or non-numeric value keeps the default.

Keys are named by their W3C `KeyboardEvent.code`, which names a key by its place on a US keyboard whatever the layout, so French and German players find the default keys where an English player does: `KeyA` to `KeyZ`, `Digit0` to `Digit9`, `ArrowUp`, `ArrowDown`, `ArrowLeft`, `ArrowRight`, `Enter`, `Space`, `Escape`, `Backspace`, `Tab`, `Minus`, `Equal`, `BracketLeft`, `BracketRight`, `Backslash`, `Semicolon`, `Quote`, `Backquote`, `Comma`, `Period`, `Slash`, `ShiftLeft`, `ShiftRight`, `ControlLeft`, `ControlRight`, `AltLeft` and `AltRight`.

Controller buttons are named by position, after SDL 3's gamepad buttons, so the same name means the same place on an Xbox, PlayStation or Switch controller: `south`, `east`, `west`, `north`, `back`, `guide`, `start`, `left_stick`, `right_stick`, `left_shoulder`, `right_shoulder`, `dpad_up`, `dpad_down`, `dpad_left`, `dpad_right`, `left_trigger` and `right_trigger`. raylib names the face buttons `RIGHT_FACE_DOWN`, `RIGHT_FACE_RIGHT`, `RIGHT_FACE_LEFT` and `RIGHT_FACE_UP`, the D-pad `LEFT_FACE_*`, the shoulders `LEFT_TRIGGER_1` and `RIGHT_TRIGGER_1`, and Back, Guide and Start `MIDDLE_LEFT`, `MIDDLE` and `MIDDLE_RIGHT`. One mapping applies to every controller. This version has no per-model mapping, because the Launchers and the apps identify controllers through different libraries.

## Reading input through the mapping

Each frame:

1. **Controllers.** Read every connected controller as a standard gamepad: buttons by position, sticks from -1 to 1 with right and down positive, triggers from 0 to 1. Combine them: a button is down when it is down on any controller, and each axis takes the value furthest from zero.
2. **Buttons.** A Gizlet button's value is the largest of 1 for each of its keys held, 1 for each of its controller buttons down, and the trigger's value for each trigger listed. The button is pressed at 0.5 or more. L2 and R2 report that value as their analog value.
3. **Sticks.** When any of a stick's direction keys is held, the stick is x = right − left and y = down − up, each key counting 1, without a dead zone or shortening of diagonals. Otherwise it is the combined controller stick past the dead zone `d`: with `m` the length of (x, y), zero when `m ≤ d`, else (x, y) scaled by min((m − d) / (1 − d), 1) / m.

While the app takes text, such as in a name field, it reads characters from the platform's text input and stops reading keys through the mapping; controllers still apply.

When `GIZLET_INPUT_CONFIG` is set, the mapping already decides which keys and buttons are A and B, so the app does not apply `GIZLET_SWAP_AB`. Without it, the app applies `GIZLET_SWAP_AB=1` as before. The desktop Launchers pass `GIZLET_SWAP_AB=0`.

An app may add input the mapping does not cover, such as the mouse or a pointer, but takes every keyboard key it treats as a Gizlet control from the mapping, so a player's change reaches it.

### Rust + raylib

1. Copy [`input_config.rs`](../assets/desktop-input/input_config.rs) to `src/input_config.rs` and add `mod input_config;`. Copy [`cases.json`](../assets/desktop-input/cases.json) to `tests/desktop-input-cases.json` and [`default.json`](../assets/desktop-input/default.json) to `tests/desktop-input-default.json`, which the module's tests read. It needs `serde_json`.
2. Load the configuration once, for example in a `OnceLock<InputConfig>` with `InputConfig::load`, and take the A/B swap from its `swap_ab()`.
3. Each frame, replace the app's own key and gamepad tables with `config.resolve(&input_config::read_raylib(pads))`. Pass `pads` false when the handheld's evdev devices were read, as raylib sees the same gamepad. Set the app's buttons from `Mapped::buttons`, in `TARGETS` order, merge `Mapped::raw` into its sticks and `Mapped::triggers` into its triggers, then apply the app's own stick response with `config.deadzone`. A response that ramps up from the edge of the dead zone, as `input_config::deadzone` does, matches what the Launcher's test shows. When a stick also moves through menus as a D-pad, ignore deflections inside its dead zone there too, for example by requiring more than the larger of the app's threshold and the dead zone.
4. Clear `Raw::keys` while a text field takes the keyboard.
5. Update the README's control table and `AGENTS.md`, which name the keys and `GIZLET_SWAP_AB`.

[Models Viewer](https://github.com/gizlet/models-viewer) follows these steps in `src/input.rs`.

### Other stacks

Implement the same rules with the stack's keyboard and gamepad APIs, read keys by their physical position rather than the character they type, and run every case in `cases.json` as a test: `config` is `null` for no configuration, a string for a file's raw text, or an object for a file's JSON. Unlisted results are zero. Compare sticks and triggers to within 0.0001.

## Checking an app

Run `./scripts/dev.sh test`, which includes the shared cases. Then run the app from its desktop package folder with the `GIZLET_*` variables, as the [platform guide](desktop-packages.md) describes, three times:

1. Without `GIZLET_INPUT_CONFIG`: every key in the README's table behaves as before.
2. With a file that moves `KeyK` from A to B, for example the one above: K now acts as B and Enter as A.
3. With a left dead zone of 0.5: a light push of the left stick does nothing and a full push still moves at full speed.

On a computer with a Gizlet Launcher, make the same changes under **Settings → Controllers**, check that its test shows them, and start the app from the Launcher.

## Launchers

- Store the mapping in the current profile's Launcher settings as `input.json`, in the format above, listing every target and both dead zones. Write it when the player changes the mapping, and delete it when the mapping equals the defaults, for example after **Restore defaults**.
- When an app starts, set `GIZLET_INPUT_CONFIG` to the file's absolute path if it exists, and leave it unset otherwise. Keep passing `GIZLET_SWAP_AB=0`. A change applies from the next start of an app.
- Binding a key or controller button to a target removes it from the other targets in the same table. Removing the last binding of a target is allowed.
- Read controllers with SDL 3 as standard gamepads, so the positions match what apps read through raylib's GLFW or SDL. Read keys by physical position. Show which Gizlet controls are pressed through the same rules as the apps, each stick before and after its dead zone, and the triggers' values. Test the rules with `cases.json`.
- Say that the mapping applies to apps that follow this guide, and that others keep their own keys.
