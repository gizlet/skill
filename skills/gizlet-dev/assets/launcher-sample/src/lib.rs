//! What a custom launcher needs besides its own drawing: the host proxy, the system UI's audio
//! signal, and the Store's public API. See `references/custom-launchers.md`.

pub mod audio;
pub mod host;
pub mod store;
