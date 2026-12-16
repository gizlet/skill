//! A minimal custom launcher: the profile's apps as a grid, the device's status above them, and a
//! few of the Store's apps below. It never runs a game itself: it asks the host proxy, then quits,
//! so the game gets the whole device, and Gizlet OS starts it again afterwards.
//!
//! `gizlet-launcher-sample --list` prints what the proxy and the Store answer, without a window.

use gizlet_device_input::{Button, Input};
use gizlet_launcher_sample::audio::OtherAudio;
use gizlet_launcher_sample::host::{self, Host, HostError};
use gizlet_launcher_sample::store::{self, Pick};
use raylib_sys as rl;
use serde_json::{Value, json};
use std::ffi::CString;
use std::sync::mpsc;

const COLUMNS: usize = 4;

/// An app on the grid.
struct Tile {
    id: String,
    name: String,
    color: rl::Color,
    icon: Option<rl::Texture2D>,
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let mut host = match Host::from_env() {
        Some(connected) => connected?,
        None => return Err("no GIZLET_HOST_SOCK: choose this app as a profile's home launcher on Gizlet OS, or run it beside `gizlet host mock` (see README.md)".into()),
    };
    let apps = host.call("apps.list", json!({}))?;
    let apps = apps["apps"].as_array().cloned().unwrap_or_default();
    if std::env::args().nth(1).as_deref() == Some("--list") {
        return list(&mut host, &apps);
    }
    // Back on the app the person left, as `return_context` says.
    let last = host.hello["return_context"]["app_id"].as_str().map(str::to_owned);
    let mut focus = last.and_then(|id| apps.iter().position(|app| app["id"] == id.as_str())).unwrap_or(0);
    let mut status = host.call("status.get", json!({})).unwrap_or(Value::Null);
    let other_audio = OtherAudio::start();
    // The Store answers off the drawing thread.
    let (picks_tx, picks_rx) = mpsc::channel();
    std::thread::spawn(move || {
        let _ = picks_tx.send(store::picks(4));
    });
    let mut picks: Vec<Pick> = Vec::new();
    let mut message = String::new();

    unsafe {
        rl::InitWindow(640, 480, c"Launcher".as_ptr());
        if !rl::IsWindowReady() {
            return Err("could not open the display".into());
        }
        rl::SetExitKey(0);
        rl::SetTargetFPS(30);
    }
    let mut tiles: Vec<Tile> = apps.iter().map(tile).collect();
    let mut input = Input::default();
    'run: loop {
        if unsafe { rl::WindowShouldClose() } {
            break;
        }
        for (event, data) in host.events() {
            match event.as_str() {
                "status.changed" => status = data,
                // The screen goes to another program (`gizlet start`, Remote Connection, the FN
                // menu's Open): save what matters and quit within `grace_ms`.
                "session.handoff" | "closed" => break 'run,
                _ => {}
            }
        }
        if let Ok(Ok(found)) = picks_rx.try_recv() {
            picks = found;
        }
        let frame = input.read(unsafe { rl::GetTime() });
        let pressed = |button: Button| frame.presses[button as usize];
        let count = tiles.len().max(1);
        if pressed(Button::Right) {
            focus = (focus + 1) % count;
        }
        if pressed(Button::Left) {
            focus = (focus + count - 1) % count;
        }
        if pressed(Button::Down) && focus + COLUMNS < tiles.len() {
            focus += COLUMNS;
        }
        if pressed(Button::Up) && focus >= COLUMNS {
            focus -= COLUMNS;
        }
        let focused = tiles.get(focus).map(|tile| tile.id.clone());
        let request = if pressed(Button::A) {
            focused.map(|id| ("apps.launch", json!({ "id": id })))
        } else if pressed(Button::Y) {
            focused.map(|id| ("system.open", json!({ "target": format!("app_detail/{id}") })))
        } else if pressed(Button::X) {
            Some(("system.open", json!({ "target": "store" })))
        } else if pressed(Button::Start) {
            Some(("system.open", json!({ "target": "settings" })))
        } else if pressed(Button::Select) {
            Some(("system.open", json!({ "target": "home" })))
        } else {
            None
        };
        if let Some((method, params)) = request {
            match host.call(method, params) {
                Ok(answer) if host::must_exit(&answer) => break,
                Ok(_) => {}
                Err(HostError { code, .. }) if code == "permission_denied" && host.mode() == "preview" => {
                    message = "Trying it out: it can look, not open anything.".into();
                }
                Err(error) => message = error.to_string(),
            }
        }
        unsafe { draw(&mut tiles, focus, &status, &picks, &message, other_audio.playing()) };
    }
    unsafe {
        for icon in tiles.iter().filter_map(|tile| tile.icon) {
            rl::UnloadTexture(icon);
        }
        // Gives the display back before the next program takes it.
        rl::CloseWindow();
    }
    Ok(())
}

/// What `--list` prints: the proxy's view of this app, the apps, the status and the Store's picks.
fn list(host: &mut Host, apps: &[Value]) -> Result<(), Box<dyn std::error::Error>> {
    println!("mode {} · may {}", host.mode(), host.hello["capabilities"]);
    for app in apps {
        println!("{:<40} {}", app["id"].as_str().unwrap_or_default(), app["localized_name"].as_str().or(app["name"].as_str()).unwrap_or_default());
    }
    match host.call("status.get", json!({})) {
        Ok(status) => println!("status {status}"),
        Err(error) => println!("status: {error}"),
    }
    match store::picks(4) {
        Ok(picks) => println!("from the Store at {}: {}", store::site(), picks.iter().map(|p| p.name.as_str()).collect::<Vec<_>>().join(", ")),
        Err(error) => println!("the Store: {error}"),
    }
    Ok(())
}

fn tile(app: &Value) -> Tile {
    let name = app["localized_name"].as_str().or(app["name"].as_str()).unwrap_or_default().to_string();
    let color = app["color"].as_str().and_then(rgb).unwrap_or(rl::Color { r: 70, g: 80, b: 110, a: 255 });
    // The icons are files every app may read.
    let icon = app["icon_path"].as_str().and_then(|path| CString::new(path).ok()).and_then(|path| {
        let texture = unsafe { rl::LoadTexture(path.as_ptr()) };
        (texture.id != 0).then_some(texture)
    });
    Tile { id: app["id"].as_str().unwrap_or_default().into(), name, color, icon }
}

fn rgb(hex: &str) -> Option<rl::Color> {
    let n = u32::from_str_radix(hex.strip_prefix('#')?, 16).ok().filter(|_| hex.len() == 7)?;
    Some(rl::Color { r: (n >> 16) as u8, g: (n >> 8) as u8, b: n as u8, a: 255 })
}

const INK: rl::Color = rl::Color { r: 240, g: 240, b: 245, a: 255 };
const DIM: rl::Color = rl::Color { r: 150, g: 155, b: 170, a: 255 };

/// raylib's default font draws ASCII only: a real launcher loads Gizlet Sans for every language.
unsafe fn text(s: &str, x: i32, y: i32, size: i32, color: rl::Color) {
    let s = CString::new(s.replace('\0', "")).unwrap_or_default();
    unsafe { rl::DrawText(s.as_ptr(), x, y, size, color) };
}

unsafe fn draw(tiles: &mut [Tile], focus: usize, status: &Value, picks: &[Pick], message: &str, other_audio: bool) {
    unsafe {
        rl::BeginDrawing();
        rl::ClearBackground(rl::Color { r: 18, g: 20, b: 28, a: 255 });
        let battery = status["battery"]["percent"].as_u64().map_or("--".into(), |p| format!("{p}%"));
        let network = status["network"]["kind"].as_str().unwrap_or("offline");
        let volume = status["audio"]["volume"].as_u64().map_or("--".into(), |v| format!("{v}"));
        text(&format!("battery {battery}   {network}   volume {volume}"), 20, 16, 18, DIM);
        if other_audio {
            text("music elsewhere", 470, 16, 18, DIM);
        }
        for (index, tile) in tiles.iter().enumerate() {
            let (column, row) = ((index % COLUMNS) as i32, (index / COLUMNS) as i32);
            let (x, y) = (20 + column * 152, 52 + row * 130);
            let rect = rl::Rectangle { x: x as f32, y: y as f32, width: 140.0, height: 116.0 };
            rl::DrawRectangleRounded(rect, 0.18, 8, tile.color);
            if index == focus {
                rl::DrawRectangleRoundedLinesEx(rect, 0.18, 8, 4.0, INK);
            }
            if let Some(icon) = tile.icon {
                let source = rl::Rectangle { x: 0.0, y: 0.0, width: icon.width as f32, height: icon.height as f32 };
                let dest = rl::Rectangle { x: x as f32 + 38.0, y: y as f32 + 10.0, width: 64.0, height: 64.0 };
                rl::DrawTexturePro(icon, source, dest, rl::Vector2 { x: 0.0, y: 0.0 }, 0.0, rl::Color { r: 255, g: 255, b: 255, a: 255 });
            }
            let name: String = tile.name.chars().take(14).collect();
            text(&name, x + 10, y + 86, 18, INK);
        }
        if !picks.is_empty() {
            let names: Vec<&str> = picks.iter().map(|p| p.name.as_str()).collect();
            text(&format!("From the Store: {}", names.join(" / ")), 20, 404, 16, DIM);
        }
        text(message, 20, 426, 16, rl::Color { r: 255, g: 170, b: 120, a: 255 });
        text("A Play   Y Details   X Store   Start Settings   Select System home", 20, 452, 16, DIM);
        rl::EndDrawing();
    }
}
