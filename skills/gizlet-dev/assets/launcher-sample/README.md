# Launcher sample

A minimal Gizlet OS home screen in Rust and raylib: the profile's apps as a grid, the battery, network and volume above them, and a few of the Store's apps below. It shows the four things every custom launcher does, each in its own module:

| Module | Does |
| --- | --- |
| [`src/host.rs`](src/host.rs) | Talks to the host proxy in `GIZLET_HOST_SOCK`: `hello`, requests by `id`, events |
| [`src/main.rs`](src/main.rs) | Asks for `apps.list` and `status.get`, follows `status.changed`, and for a game or a system page asks `apps.launch` or `system.open` and quits |
| [`src/audio.rs`](src/audio.rs) | Listens on `/run/gizlet/app.sock` for `other-audio on/off`, to keep home screen music under what the person sent to the background |
| [`src/store.rs`](src/store.rs) | Reads the Store's public catalog at the origin `gizlet network site` prints, which needs no permission |

The rules it follows are in [custom launchers](../../references/custom-launchers.md): never run a game itself, quit when an answer says `exit_to_*` or `session.handoff` arrives, put the focus back on `return_context.app_id`, and do everything else through the built-in Launcher.

## On a computer

Build `gizlet` from [gizlet/os](https://github.com/gizlet/os) (`cargo build --release --bin gizlet-cli` in `launcher/`) and serve the proxy with made-up apps:

```sh
gizlet host mock --socket /tmp/gizlet-host.sock --mode launcher --grant all
```

Then, in another terminal:

```sh
GIZLET_HOST_SOCK=/tmp/gizlet-host.sock cargo run --release            # the window
GIZLET_HOST_SOCK=/tmp/gizlet-host.sock cargo run --release -- --list  # what it reads, no window
```

The mock prints what each request would do on a handheld. `--mode preview` shows what trying it out allows, `--kids` kids mode, `--decline` a person who cancels every confirmation, and `--apps FILE` your own list of apps (JSON, as `apps.list` returns them).

Build with Cargo, CMake and libclang; `cargo test --locked --lib` runs the protocol and catalog tests.

## On the handheld

Package it as any Rust + raylib app, with the `gizlet-os` feature and runtime 1's raylib: [development](../../references/development.md#project-entry-points) shows the build and packaging integration to copy. Its `gizlet.toml` here declares `permissions` and the `launcher` subcategory; the packer must copy `permissions` into `manifest.json`.

Install it, open its details (Y), choose **Set as home launcher**, and go back to the home screen. Check on the device:

1. It starts without the system home showing first, and at every boot.
2. A game started from it gets the whole screen and sound, and quitting the game comes back to it with the focus on that game.
3. FN → Quit leaves the system home on screen; the dock's first button opens the launcher again.
4. **Go Home and Keep Playing** from a music app comes back to it, and `other-audio on` arrives.
5. Started three times in a row with a crash right away, the system home stays with **Retry** and **Use system home**.
