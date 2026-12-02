#[allow(dead_code)]
#[path = "../../desktop-input/input_config.rs"]
mod input_config;

use gizlet_game_host::{Game, HEIGHT, MAX_MODULE_BYTES, WIDTH};
use input_config::{InputConfig, Mapped, read_raylib};
use raylib_sys as graphics;
use std::io::Read;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let path = std::env::args_os()
        .nth(1)
        .ok_or("usage: gizlet-game-host GAME.wasm")?;
    let mut bytes = Vec::new();
    std::fs::File::open(path)?
        .take(MAX_MODULE_BYTES as u64 + 1)
        .read_to_end(&mut bytes)?;
    let mut game = Game::load(&bytes).map_err(|error| error.to_string())?;
    let mapping = InputConfig::load();
    let initial = game
        .frame(0, [(0., 0.); 2], [0.; 2], 0.)
        .map_err(|error| error.to_string())?;
    unsafe {
        graphics::InitWindow((WIDTH * 2) as i32, (HEIGHT * 2) as i32, c"Gizlet".as_ptr());
        if !graphics::IsWindowReady() {
            return Err("could not create game window".into());
        }
        graphics::SetExitKey(0);
        graphics::SetTargetFPS(60);
        let image = graphics::Image {
            data: initial.as_ptr().cast_mut().cast(),
            width: WIDTH as i32,
            height: HEIGHT as i32,
            mipmaps: 1,
            format: graphics::PixelFormat::PIXELFORMAT_UNCOMPRESSED_R8G8B8A8 as i32,
        };
        let texture = graphics::LoadTextureFromImage(image);
        let result = (|| {
            while !graphics::WindowShouldClose() {
                let state = if graphics::IsWindowFocused() {
                    mapping.resolve(&read_raylib(true))
                } else {
                    Mapped::default()
                };
                let buttons = gizlet_game_host::button_mask(&state.buttons);
                let pixels = game
                    .frame(
                        buttons,
                        state.sticks,
                        state.triggers,
                        graphics::GetFrameTime().clamp(0., 0.1),
                    )
                    .map_err(|error| error.to_string())?;
                graphics::UpdateTexture(texture, pixels.as_ptr().cast());
                graphics::BeginDrawing();
                let white = graphics::Color {
                    r: 255,
                    g: 255,
                    b: 255,
                    a: 255,
                };
                graphics::DrawTextureEx(texture, graphics::Vector2 { x: 0., y: 0. }, 0., 2., white);
                graphics::EndDrawing();
            }
            Ok(())
        })();
        graphics::UnloadTexture(texture);
        graphics::CloseWindow();
        result
    }
}
