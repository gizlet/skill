# Hosted game input pilot

This standalone desktop host runs a core WebAssembly game in a window it owns. Build with Cargo, CMake and libclang. Run `cargo run --release -- path/to/game.wasm`. Set `GIZLET_INPUT_CONFIG` to a Launcher profile's `input.json` to use its bindings; the host reads them through [gizlet-device-input](https://github.com/gizlet/device-input). Closing the window exits. The trusted host reads keys and controllers while the window has focus.

Guests export `memory` and `gizlet_frame_v1(buttons: i32, left_x: f32, left_y: f32, right_x: f32, right_y: f32, left_trigger: f32, right_trigger: f32, dt: f32) -> i32`. Each call returns a guest-memory offset for a 320 × 240 RGBA8 framebuffer. The low 16 button bits follow gizlet-device-input's button order (`up` = 0 to `r3` = 15). Sticks include the profile's dead zone, triggers range from zero to one and frame time is in seconds. Guests can assign actions to those logical controls.

The host accepts binary modules up to 4 MiB, with zero imports. Wasmtime bounds linear memory at 16 MiB and meters both initialization and each frame. A trap ends the session. The prototype interface covers video and controls. Audio, persistent saves and host-managed text entry would require additional interfaces. Desktop Launcher and Store packages currently use their existing native format.

Run `cargo test --locked --lib` for the module boundary and `cargo run --locked --example check-input` for physical keyboard and controller remapping through a real guest. The Overeaten repository's `scripts/dev.sh test-hosted` builds a compatible playable sample.

## Background, headless, and automation environment variables

| Variable | Effect |
| --- | --- |
| `GIZLET_VIRTUAL_INPUT=<path>` | Reads logical controls from a 136-byte `GZVI` v1 seqlock state file (`gizlet-device-input v2.4.0`), bypassing `GIZLET_INPUT_CONFIG`, `GIZLET_SWAP_AB`, and dead zones; implies background mode. |
| `GIZLET_BACKGROUND_MODE=1` | Opens the window unfocused (`FLAG_WINDOW_UNFOCUSED \| FLAG_WINDOW_ALWAYS_RUN`), keeps macOS activation policy unchanged (`GLFW_COCOA_MENUBAR=0`), orders the window behind active windows, prevents App Nap throttling, and removes the `IsWindowFocused()` input gate. |
| `GIZLET_HEADLESS=1` | Skips window creation and writes continuous `GZFR` v1 frames (32-byte LE header: `"GZFR"`, version `1`, `seq: u64`, `timestamp_ms: u64`, `width: u32`, `height: u32`, followed by `320 * 240 * 4` RGBA8 bytes) to `GIZLET_FRAME_OUT` (`-` or unset = stdout, Unix socket path, or file). |
| `GIZLET_TIME_SCALE=<f32>` | Scales frame `dt` (`0.01..=10.0`, default `1.0`) for slow-motion AI thinking or fast-forward regression runs. |
| `GIZLET_TARGET_FPS=<u32>` | Target frame rate (`1..=240`, default `60`). |
| `GIZLET_STEP_MODE=1` | In headless mode with `GIZLET_VIRTUAL_INPUT`, advances one deterministic frame each time the virtual input `seq` increments. |
| `GIZLET_MAX_FRAMES=<u64>` | Optional frame count cap in headless mode for deterministic CI runs. |
