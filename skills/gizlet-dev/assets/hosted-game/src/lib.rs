use wasmtime::{
    Config, Engine, Instance, Memory, Module, Store, StoreLimits, StoreLimitsBuilder, TypedFunc,
};

pub const WIDTH: usize = 320;
pub const HEIGHT: usize = 240;
pub const MAX_MODULE_BYTES: usize = 4 * 1024 * 1024;
const FRAME_BYTES: usize = WIDTH * HEIGHT * 4;
const FUEL: u64 = 20_000_000;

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
}
