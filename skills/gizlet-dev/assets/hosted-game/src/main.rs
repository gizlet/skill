mod platform;

use gizlet_device_input::{Input, Mapped};
use gizlet_game_host::{Game, HEIGHT, MAX_MODULE_BYTES, RunConfig, WIDTH, headless};
use raylib_sys::{self as graphics, ConfigFlags};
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
    let mut input = Input::default();
    let config = RunConfig::from_env();

    if config.headless {
        let mut sink = headless::open_sink(config.frame_out.as_deref())?;
        return headless::run_to_writer(&mut game, &mut input, &config, &mut *sink);
    }

    let background = config.background_mode || input.is_virtual();
    let _bg_guard = background.then(platform::prepare_background);

    let initial = game
        .frame(0, [(0., 0.); 2], [0.; 2], 0.)
        .map_err(|error| error.to_string())?;
    unsafe {
        if background {
            graphics::SetConfigFlags(
                ConfigFlags::FLAG_WINDOW_UNFOCUSED as u32
                    | ConfigFlags::FLAG_WINDOW_ALWAYS_RUN as u32,
            );
        }
        graphics::InitWindow((WIDTH * 2) as i32, (HEIGHT * 2) as i32, c"Gizlet".as_ptr());
        if !graphics::IsWindowReady() {
            return Err("could not create game window".into());
        }
        if background {
            platform::order_window_back(graphics::GetWindowHandle());
        }
        graphics::SetExitKey(0);
        graphics::SetTargetFPS(config.target_fps as i32);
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
                let state = if background || graphics::IsWindowFocused() {
                    input.read(graphics::GetTime()).mapped
                } else {
                    Mapped::default()
                };
                let buttons = gizlet_game_host::button_mask(&state.buttons);
                let dt =
                    (graphics::GetFrameTime().clamp(0., 0.1) * config.time_scale).clamp(0., 0.1);
                let pixels = game
                    .frame(buttons, state.sticks, state.triggers, dt)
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
