#[allow(dead_code)]
#[path = "../../desktop-input/input_config.rs"]
mod input_config;

use gizlet_game_host::Game;
use input_config::{InputConfig, Pad, Raw, key_index, position_index};

fn main() -> wasmtime::Result<()> {
    let module = wat::parse_str(
        r#"(module (memory (export "memory") 5)
        (func (export "gizlet_frame_v1") (param i32 f32 f32 f32 f32 f32 f32 f32) (result i32)
        i32.const 0 local.get 0 i32.store i32.const 0))"#,
    )
    .unwrap();
    let mut game = Game::load(&module)?;
    let mut pad = Pad::default();
    pad.buttons[position_index("east").unwrap()] = true;
    let keyboard = Raw {
        keys: 1 << key_index("Space").unwrap(),
        ..Default::default()
    };
    let controller = Raw {
        pads: vec![pad],
        ..Default::default()
    };
    for (config, expected) in [
        (InputConfig::default(), 1 << 4),
        (InputConfig::parse(r#"{"version":1,"keyboard":{"a":[],"b":["Space"]},"gamepad":{"a":[],"b":["east"]}}"#).unwrap(), 1 << 5),
        (InputConfig::parse(r#"{"version":1,"keyboard":{"a":[]},"gamepad":{"a":[]}}"#).unwrap(), 0),
    ] {
        for raw in [&keyboard, &controller] {
            let state = config.resolve(raw);
            let frame = game.frame(gizlet_game_host::button_mask(&state.buttons), state.sticks, state.triggers, 0.016)?;
            assert_eq!(u16::from_le_bytes([frame[0], frame[1]]), expected);
        }
    }
    Ok(())
}
