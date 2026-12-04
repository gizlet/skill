# Hosted game input pilot

This standalone desktop host runs a core WebAssembly game in a window it owns. Build with Cargo, CMake and libclang. Run `cargo run --release -- path/to/game.wasm`. Set `GIZLET_INPUT_CONFIG` to a Launcher profile's `input.json` to use its bindings; the host reads them through [gizlet-device-input](https://github.com/gizlet/device-input). Closing the window exits. The trusted host reads keys and controllers while the window has focus.

Guests export `memory` and `gizlet_frame_v1(buttons: i32, left_x: f32, left_y: f32, right_x: f32, right_y: f32, left_trigger: f32, right_trigger: f32, dt: f32) -> i32`. Each call returns a guest-memory offset for a 320 × 240 RGBA8 framebuffer. The low 16 button bits follow gizlet-device-input's button order (`up` = 0 to `r3` = 15). Sticks include the profile's dead zone, triggers range from zero to one and frame time is in seconds. Guests can assign actions to those logical controls.

The host accepts binary modules up to 4 MiB, with zero imports. Wasmtime bounds linear memory at 16 MiB and meters both initialization and each frame. A trap ends the session. The prototype interface covers video and controls. Audio, persistent saves and host-managed text entry would require additional interfaces. Desktop Launcher and Store packages currently use their existing native format.

Run `cargo test --locked --lib` for the module boundary and `cargo run --locked --example check-input` for physical keyboard and controller remapping through a real guest. The Overeaten repository's `scripts/dev.sh test-hosted` builds a compatible playable sample.
