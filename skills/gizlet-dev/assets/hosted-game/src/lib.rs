pub mod headless;

use wasmtime::{
    Config, Engine, Instance, Memory, Module, Store, StoreLimits, StoreLimitsBuilder, TypedFunc,
};

pub const WIDTH: usize = 320;
pub const HEIGHT: usize = 240;
pub const MAX_MODULE_BYTES: usize = 4 * 1024 * 1024;
const FRAME_BYTES: usize = WIDTH * HEIGHT * 4;
const FUEL: u64 = 20_000_000;

/// Runtime options parsed from `GIZLET_*` environment variables.
#[derive(Clone, Debug, PartialEq)]
pub struct RunConfig {
    /// Keep the window unfocused, ordered behind foreground apps, and accept
    /// input without window focus (`GIZLET_BACKGROUND_MODE=1`, or implied by
    /// `GIZLET_VIRTUAL_INPUT` / `GIZLET_HEADLESS=1`).
    pub background_mode: bool,
    /// Skip window creation and stream `GZFR` v1 RGBA8 frames directly
    /// (`GIZLET_HEADLESS=1`).
    pub headless: bool,
    /// Destination path for `GZFR` v1 frames (`GIZLET_FRAME_OUT`; `None` or
    /// `"-"` writes to stdout).
    pub frame_out: Option<String>,
    /// Multiplier applied to `dt` (`GIZLET_TIME_SCALE`, clamped to `0.01..=10.0`).
    pub time_scale: f32,
    /// Target frames per second (`GIZLET_TARGET_FPS`, clamped to `1..=240`, default `60`).
    pub target_fps: u32,
    /// Advance one frame per `GIZLET_VIRTUAL_INPUT` sequence update (`GIZLET_STEP_MODE=1`).
    pub step_mode: bool,
    /// Optional frame cap in headless mode (`GIZLET_MAX_FRAMES`), useful for CI.
    pub max_frames: Option<u64>,
}

impl Default for RunConfig {
    fn default() -> Self {
        Self {
            background_mode: false,
            headless: false,
            frame_out: None,
            time_scale: 1.0,
            target_fps: 60,
            step_mode: false,
            max_frames: None,
        }
    }
}

impl RunConfig {
    pub fn from_env() -> Self {
        Self::from_lookup(|key| std::env::var(key).ok())
    }

    pub fn from_lookup(get: impl Fn(&str) -> Option<String>) -> Self {
        let is_one = |key: &str| get(key).is_some_and(|v| v.trim() == "1");
        let headless = is_one("GIZLET_HEADLESS");
        let has_virtual = get("GIZLET_VIRTUAL_INPUT").is_some_and(|v| !v.is_empty());
        let background_mode = headless || has_virtual || is_one("GIZLET_BACKGROUND_MODE");
        let frame_out = get("GIZLET_FRAME_OUT").filter(|v| !v.is_empty());
        let time_scale = get("GIZLET_TIME_SCALE")
            .and_then(|v| v.trim().parse::<f32>().ok())
            .filter(|v| v.is_finite() && *v > 0.0)
            .map_or(1.0, |v| v.clamp(0.01, 10.0));
        let target_fps = get("GIZLET_TARGET_FPS")
            .and_then(|v| v.trim().parse::<u32>().ok())
            .filter(|&v| v > 0)
            .map_or(60, |v| v.clamp(1, 240));
        let step_mode = is_one("GIZLET_STEP_MODE");
        let max_frames = get("GIZLET_MAX_FRAMES")
            .and_then(|v| v.trim().parse::<u64>().ok())
            .filter(|&v| v > 0);
        Self {
            background_mode,
            headless,
            frame_out,
            time_scale,
            target_fps,
            step_mode,
            max_frames,
        }
    }
}

type Frame = TypedFunc<(i32, f32, f32, f32, f32, f32, f32, f32), i32>;

pub fn button_mask(buttons: &[bool; 16]) -> u16 {
    buttons
        .iter()
        .enumerate()
        .fold(0, |mask, (index, &held)| mask | ((held as u16) << index))
}

pub struct Game {
    store: Store<StoreLimits>,
    memory: Memory,
    frame: Frame,
}

impl Game {
    pub fn load(bytes: &[u8]) -> wasmtime::Result<Self> {
        wasmtime::ensure!(bytes.len() <= MAX_MODULE_BYTES, "game exceeds 4 MiB");
        let mut config = Config::new();
        #[cfg(target_os = "macos")]
        config.target("pulley64")?;
        config.consume_fuel(true).wasm_multi_memory(false);
        let engine = Engine::new(&config)?;
        let module = Module::from_binary(&engine, bytes)?;
        wasmtime::ensure!(
            module.imports().next().is_none(),
            "game imports are forbidden"
        );
        let limits = StoreLimitsBuilder::new()
            .instances(1)
            .memories(1)
            .memory_size(16 * 1024 * 1024)
            .tables(1)
            .table_elements(4096)
            .build();
        let mut store = Store::new(&engine, limits);
        store.limiter(|limits| limits);
        store.set_fuel(FUEL)?;
        let instance = Instance::new(&mut store, &module, &[])?;
        let frame = instance.get_typed_func(&mut store, "gizlet_frame_v1")?;
        let memory = instance
            .get_memory(&mut store, "memory")
            .ok_or_else(|| wasmtime::format_err!("game must export memory"))?;
        Ok(Self {
            store,
            memory,
            frame,
        })
    }

    pub fn frame(
        &mut self,
        buttons: u16,
        sticks: [(f32, f32); 2],
        triggers: [f32; 2],
        dt: f32,
    ) -> wasmtime::Result<&[u8]> {
        self.store.set_fuel(FUEL)?;
        let [(left_x, left_y), (right_x, right_y)] = sticks;
        let [left_trigger, right_trigger] = triggers;
        let offset = self.frame.call(
            &mut self.store,
            (
                buttons.into(),
                left_x,
                left_y,
                right_x,
                right_y,
                left_trigger,
                right_trigger,
                dt,
            ),
        )? as u32 as usize;
        self.memory
            .data(&self.store)
            .get(offset..)
            .and_then(|data| data.get(..FRAME_BYTES))
            .ok_or_else(|| wasmtime::format_err!("framebuffer is outside guest memory"))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cartridge(body: &str) -> Vec<u8> {
        wat::parse_str(format!(r#"(module (memory (export "memory") 5)
            (func (export "gizlet_frame_v1") (param i32 f32 f32 f32 f32 f32 f32 f32) (result i32) {body}))"#)).unwrap()
    }

    #[test]
    fn delivers_only_logical_buttons() {
        let mut game =
            Game::load(&cartridge("i32.const 0 local.get 0 i32.store i32.const 0")).unwrap();
        for buttons in [1 << 4, 1 << 5, 0] {
            let pixels = game.frame(buttons, [(0., 0.); 2], [0.; 2], 0.016).unwrap();
            assert_eq!(u16::from_le_bytes([pixels[0], pixels[1]]), buttons);
        }
    }

    #[test]
    fn refuses_input_and_wasi_imports() {
        for (namespace, name) in [
            ("gizlet", "raw_keyboard"),
            ("wasi_snapshot_preview1", "fd_read"),
        ] {
            let bytes = wat::parse_str(format!(
                r#"(module (import "{namespace}" "{name}" (func)))"#
            ))
            .unwrap();
            assert!(
                Game::load(&bytes)
                    .err()
                    .unwrap()
                    .to_string()
                    .contains("imports are forbidden")
            );
        }
    }

    #[test]
    fn rejects_native_files_and_incomplete_frames() {
        assert!(Game::load(b"MZ").is_err());
        let mut game = Game::load(&cartridge("i32.const -1")).unwrap();
        assert!(game.frame(0, [(0., 0.); 2], [0.; 2], 0.).is_err());
    }

    #[test]
    fn bounds_frame_execution() {
        let mut game = Game::load(&cartridge("(loop br 0) i32.const 0")).unwrap();
        assert!(game.frame(0, [(0., 0.); 2], [0.; 2], 0.).is_err());
    }

    #[test]
    fn parses_run_config_from_env_vars() {
        let defaults = RunConfig::from_lookup(|_| None);
        assert_eq!(defaults, RunConfig::default());

        let parsed = RunConfig::from_lookup(|k| match k {
            "GIZLET_HEADLESS" => Some("1".into()),
            "GIZLET_FRAME_OUT" => Some("-".into()),
            "GIZLET_TIME_SCALE" => Some("0.25".into()),
            "GIZLET_TARGET_FPS" => Some("120".into()),
            "GIZLET_STEP_MODE" => Some("1".into()),
            "GIZLET_MAX_FRAMES" => Some("5".into()),
            _ => None,
        });
        assert!(parsed.background_mode);
        assert!(parsed.headless);
        assert_eq!(parsed.frame_out.as_deref(), Some("-"));
        assert!((parsed.time_scale - 0.25).abs() < 1e-6);
        assert_eq!(parsed.target_fps, 120);
        assert!(parsed.step_mode);
        assert_eq!(parsed.max_frames, Some(5));

        let clamped = RunConfig::from_lookup(|k| match k {
            "GIZLET_VIRTUAL_INPUT" => Some("/tmp/vpad.bin".into()),
            "GIZLET_TIME_SCALE" => Some("999".into()),
            "GIZLET_TARGET_FPS" => Some("999".into()),
            _ => None,
        });
        assert!(clamped.background_mode);
        assert!(!clamped.headless);
        assert_eq!(clamped.time_scale, 10.0);
        assert_eq!(clamped.target_fps, 240);
    }
}
