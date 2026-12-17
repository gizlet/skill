# Launcher sample

A minimal Gizlet OS home screen in Rust and raylib: the profile's apps as a grid, the battery, network and volume above them, and a few of the Store's apps below. It shows the four things every custom launcher does, each in its own module:

| Module | Does |
| --- | --- |
| [`src/host.rs`](src/host.rs) | Talks to the host proxy in `GIZLET_HOST_SOCK`: `hello`, requests by `id`, events |
| [`src/main.rs`](src/main.rs) | Asks for `apps.list` and `status.get`, follows `status.changed`, and for a game or a system page asks `apps.launch` or `system.open` and quits. It draws the apps' names in Gizlet Sans from `GIZLET_FONT_DIR`, so they show in every language |
| [`src/audio.rs`](src/audio.rs) | Listens on `/run/gizlet/app.sock` for `other-audio on/off`, to keep home screen music under what the person sent to the background |
| [`src/store.rs`](src/store.rs) | Reads the Store's public catalog at the origin `gizlet network site` prints, which needs no permission, with the base system's `curl`, so the app carries no TLS of its own |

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

The mock prints what each request would do on a handheld. `--mode preview` shows what trying it out allows, `--kids` kids mode, `--decline` a person who cancels every confirmation, `--lock-out` an app locked out of them for a wrong answer, and `--apps FILE` your own list of apps (JSON, as `apps.list` returns them).

Build with Cargo, CMake and libclang; `cargo test --locked --lib` runs the protocol and catalog tests. Without `GIZLET_FONT_DIR` raylib's own font draws ASCII only; set it to a Gizlet runtime's `share/fonts` to see names in every language.

## On the handheld

`scripts/package.sh` builds `dist/dev.example.launcher-sample-0.1.0-aarch64-unknown-linux-gnu-lite.gzl` on a Mac or Linux host with zig, the Rust target `aarch64-unknown-linux-gnu` and Python 3.11 or newer (`PYTHON`). It links Gizlet runtime 1's raylib: copy a handheld's `/data/device/runtime/1/lib/libraylib.so.600` into a folder as `libraylib.so`, and name the folder in `GIZLET_RAYLIB_LIB`.

```sh
GIZLET_RAYLIB_LIB=$PWD/raylib ./scripts/package.sh
```

[`scripts/pack.py`](scripts/pack.py) writes the package's `manifest.json` from `gizlet.toml`, `permissions` included, which the Store and Gizlet OS both check, and its `CHECKSUMS`. Copy the package to the handheld and run `gizlet install`, or publish it as the [release guide](../../references/release.md) describes.

Open its details (Y), choose **Set as home launcher**, and go back to the home screen. Check on the device:

1. It starts without the system home showing first, and at every boot.
2. A game started from it gets the whole screen and sound, and quitting the game comes back to it with the focus on that game.
3. FN → Quit leaves the system home on screen; the dock's first button opens the launcher again.
4. **Go Home and Keep Playing** from a music app comes back to it, and `other-audio on` arrives.
5. Started three times in a row with a crash right away, the system home stays with **Retry** and **Use system home**.
