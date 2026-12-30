use crate::{Game, HEIGHT, RunConfig, WIDTH, button_mask};
use gizlet_device_input::Input;
use std::fs::File;
use std::io::{self, BufWriter, Write};
use std::time::{Duration, Instant};

/// Four-byte frame header magic (`"GZFR"`).
pub const FRAME_MAGIC: [u8; 4] = *b"GZFR";

/// Frame stream wire version.
pub const FRAME_VERSION: u32 = 1;

/// Exact byte length of one `GZFR` v1 frame header.
pub const FRAME_HEADER_SIZE: usize = 32;

/// Encodes one 32-byte little-endian `GZFR` v1 frame header.
pub fn encode_frame_header(
    seq: u64,
    timestamp_ms: u64,
    width: u32,
    height: u32,
) -> [u8; FRAME_HEADER_SIZE] {
    let mut header = [0u8; FRAME_HEADER_SIZE];
    header[0..4].copy_from_slice(&FRAME_MAGIC);
    header[4..8].copy_from_slice(&FRAME_VERSION.to_le_bytes());
    header[8..16].copy_from_slice(&seq.to_le_bytes());
    header[16..24].copy_from_slice(&timestamp_ms.to_le_bytes());
    header[24..28].copy_from_slice(&width.to_le_bytes());
    header[28..32].copy_from_slice(&height.to_le_bytes());
    header
}

/// Opens the headless RGBA8 frame stream sink described by `GIZLET_FRAME_OUT`.
///
/// `None` or `Some("-")` writes to `stdout`; on Unix, an existing Unix domain
/// socket path is connected via `UnixStream::connect`; any other path creates
/// or opens a file/FIFO for writing.
pub fn open_sink(frame_out: Option<&str>) -> io::Result<Box<dyn Write>> {
    match frame_out {
        None | Some("-") => Ok(Box::new(BufWriter::new(io::stdout()))),
        Some(path) => {
            #[cfg(unix)]
            {
                use std::os::unix::fs::FileTypeExt;
                use std::os::unix::net::UnixStream;
                if std::fs::symlink_metadata(path).is_ok_and(|meta| meta.file_type().is_socket()) {
                    let stream = UnixStream::connect(path)?;
                    return Ok(Box::new(BufWriter::new(stream)));
                }
            }
            let file = File::create(path)?;
            Ok(Box::new(BufWriter::new(file)))
        }
    }
}

/// Runs `game` without opening any window, writing `GZFR` v1 headers followed
/// by raw `WIDTH * HEIGHT * 4` RGBA8 pixel buffers to `out`.
///
/// Exits cleanly (`Ok(())`) when `out` reaches `BrokenPipe` or `config.max_frames`
/// frames have been emitted.
pub fn run_to_writer(
    game: &mut Game,
    input: &mut Input,
    config: &RunConfig,
    out: &mut dyn Write,
) -> Result<(), Box<dyn std::error::Error>> {
    let fps = config.target_fps.max(1);
    let frame_period = Duration::from_secs_f64(1.0 / f64::from(fps));
    let dt = ((1.0 / fps as f32) * config.time_scale).clamp(0.0, 0.1);
    let start = Instant::now();
    let mut seq: u64 = 0;
    let mut last_virtual_seq = if config.step_mode {
        input.virtual_seq()
    } else {
        None
    };

    loop {
        if config.max_frames.is_some_and(|limit| seq >= limit) {
            break;
        }
        let frame_start = Instant::now();

        if config.step_mode && input.is_virtual() {
            loop {
                let current = input.virtual_seq();
                if current.is_some() && current != last_virtual_seq {
                    last_virtual_seq = current;
                    break;
                }
                std::thread::sleep(Duration::from_millis(1));
            }
        }

        let elapsed = start.elapsed();
        let frame = input.read(elapsed.as_secs_f64());
        let state = frame.mapped;
        let buttons = button_mask(&state.buttons);
        let pixels = game
            .frame(buttons, state.sticks, state.triggers, dt)
            .map_err(|error| error.to_string())?;

        let timestamp_ms = elapsed.as_millis().min(u64::MAX as u128) as u64;
        let header = encode_frame_header(seq, timestamp_ms, WIDTH as u32, HEIGHT as u32);

        if let Err(err) = out
            .write_all(&header)
            .and_then(|()| out.write_all(pixels))
            .and_then(|()| out.flush())
        {
            if err.kind() == io::ErrorKind::BrokenPipe {
                return Ok(());
            }
            return Err(err.into());
        }

        seq = seq.wrapping_add(1);

        if !config.step_mode {
            let spent = frame_start.elapsed();
            if let Some(remaining) = frame_period.checked_sub(spent) {
                std::thread::sleep(remaining);
            }
        }
    }

    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use gizlet_device_input::virtual_input::VirtualPadWriter;
    use gizlet_device_input::{Button, InputConfig};
    use std::sync::atomic::{AtomicU64, Ordering};

    fn cartridge(body: &str) -> Vec<u8> {
        wat::parse_str(format!(
            r#"(module (memory (export "memory") 5)
            (func (export "gizlet_frame_v1") (param i32 f32 f32 f32 f32 f32 f32 f32) (result i32) {body}))"#
        ))
        .unwrap()
    }

    fn temp_vpad_path(name: &str) -> std::path::PathBuf {
        static NEXT: AtomicU64 = AtomicU64::new(0);
        let id = NEXT.fetch_add(1, Ordering::Relaxed);
        std::env::temp_dir().join(format!(
            "gizlet-host-test-{name}-{}-{id}.bin",
            std::process::id()
        ))
    }

    #[test]
    fn encodes_32_byte_gzfr_v1_header() {
        let header = encode_frame_header(9, 1234, 320, 240);
        assert_eq!(&header[0..4], b"GZFR");
        assert_eq!(u32::from_le_bytes(header[4..8].try_into().unwrap()), 1);
        assert_eq!(u64::from_le_bytes(header[8..16].try_into().unwrap()), 9);
        assert_eq!(u64::from_le_bytes(header[16..24].try_into().unwrap()), 1234);
        assert_eq!(u32::from_le_bytes(header[24..28].try_into().unwrap()), 320);
        assert_eq!(u32::from_le_bytes(header[28..32].try_into().unwrap()), 240);
    }

    #[test]
    fn headless_streams_rgba_frames_with_virtual_input_and_time_scale() {
        // Store buttons at offset 0 (u32) and dt (f32) at offset 4.
        let mut game = Game::load(&cartridge(
            "i32.const 0 local.get 0 i32.store i32.const 4 local.get 7 f32.store i32.const 0",
        ))
        .unwrap();
        let path = temp_vpad_path("headless");
        let mut writer = VirtualPadWriter::create(&path).unwrap();
        writer
            .publish(
                Button::A.bit() | Button::Right.bit(),
                0,
                [(0.0, 0.0); 2],
                [0.0; 2],
                0,
            )
            .unwrap();

        let mut config_input = InputConfig::default();
        config_input.swap_ab(true);
        let mut input = Input::with_virtual_input(config_input, Some(path.clone()));
        let run_cfg = RunConfig {
            background_mode: true,
            headless: true,
            frame_out: None,
            time_scale: 0.5,
            target_fps: 240,
            step_mode: false,
            max_frames: Some(2),
        };

        let mut out = Vec::new();
        run_to_writer(&mut game, &mut input, &run_cfg, &mut out).unwrap();

        let stride = FRAME_HEADER_SIZE + WIDTH * HEIGHT * 4;
        assert_eq!(out.len(), stride * 2);

        for idx in 0..2 {
            let chunk = &out[idx * stride..(idx + 1) * stride];
            assert_eq!(&chunk[0..4], b"GZFR");
            assert_eq!(
                u64::from_le_bytes(chunk[8..16].try_into().unwrap()),
                idx as u64
            );
            let pixels = &chunk[FRAME_HEADER_SIZE..];
            let buttons = u16::from_le_bytes([pixels[0], pixels[1]]);
            assert_eq!(buttons, (Button::A.bit() | Button::Right.bit()) as u16);
            let dt = f32::from_le_bytes(pixels[4..8].try_into().unwrap());
            let expected_dt = (1.0 / 240.0) * 0.5;
            assert!(
                (dt - expected_dt).abs() < 1e-5,
                "dt={dt}, expected={expected_dt}"
            );
        }

        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn step_mode_advances_once_per_virtual_seq() {
        let mut game =
            Game::load(&cartridge("i32.const 0 local.get 0 i32.store i32.const 0")).unwrap();
        let path = temp_vpad_path("step");
        let mut writer = VirtualPadWriter::create(&path).unwrap();
        let mut input = Input::with_virtual_input(InputConfig::default(), Some(path.clone()));
        let run_cfg = RunConfig {
            background_mode: true,
            headless: true,
            frame_out: None,
            time_scale: 1.0,
            target_fps: 60,
            step_mode: true,
            max_frames: Some(2),
        };

        let producer = std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(10));
            writer
                .publish(Button::Up.bit(), 0, [(0.0, 0.0); 2], [0.0; 2], 0)
                .unwrap();
            std::thread::sleep(Duration::from_millis(15));
            writer
                .publish(Button::Down.bit(), 0, [(0.0, 0.0); 2], [0.0; 2], 0)
                .unwrap();
        });

        let mut out = Vec::new();
        run_to_writer(&mut game, &mut input, &run_cfg, &mut out).unwrap();
        producer.join().unwrap();

        let stride = FRAME_HEADER_SIZE + WIDTH * HEIGHT * 4;
        assert_eq!(out.len(), stride * 2);
        let b0 = u16::from_le_bytes([out[FRAME_HEADER_SIZE], out[FRAME_HEADER_SIZE + 1]]);
        let b1 = u16::from_le_bytes([
            out[stride + FRAME_HEADER_SIZE],
            out[stride + FRAME_HEADER_SIZE + 1],
        ]);
        assert_eq!(b0, Button::Up.bit() as u16);
        assert_eq!(b1, Button::Down.bit() as u16);

        let _ = std::fs::remove_file(&path);
    }
}
