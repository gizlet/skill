//! Home screen music etiquette. Gizlet OS's system UI tells each app connected to
//! `/run/gizlet/app.sock` when another app or service plays (`other-audio on`, `other-audio off`);
//! a launcher with music of its own lowers or stops it meanwhile, so it never plays over what the
//! person sent to the background. Connecting alone starts no media session.

use std::io::{BufRead, BufReader};
use std::os::unix::net::UnixStream;
use std::path::PathBuf;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

/// Whether something else plays now, as the system UI last said.
#[derive(Clone, Default)]
pub struct OtherAudio(Arc<AtomicBool>);

impl OtherAudio {
    /// Listens on `app.sock` (`GIZLET_APP_SOCKET` overrides it) in the background; without the
    /// system UI, as on a computer, it stays false.
    pub fn start() -> OtherAudio {
        let other = OtherAudio::default();
        let flag = other.0.clone();
        let path = std::env::var_os("GIZLET_APP_SOCKET").filter(|p| !p.is_empty()).map_or_else(|| PathBuf::from("/run/gizlet/app.sock"), PathBuf::from);
        std::thread::spawn(move || {
            let Ok(stream) = UnixStream::connect(path) else { return };
            for line in BufReader::new(stream).lines() {
                match line.as_deref() {
                    Ok("other-audio on") => flag.store(true, Ordering::Relaxed),
                    Ok("other-audio off") => flag.store(false, Ordering::Relaxed),
                    Ok(_) => {}
                    Err(_) => break,
                }
            }
        });
        other
    }

    pub fn playing(&self) -> bool {
        self.0.load(Ordering::Relaxed)
    }
}
