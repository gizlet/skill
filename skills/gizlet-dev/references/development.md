# Build and test a Gizlet

Check the [OS runtime](https://github.com/gizlet/os/blob/main/runtime/README.md) and [package specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) against the target before choosing the build.

| Project | Starting stack | Evidence to use |
| --- | --- | --- |
| 2D game, lightweight 3D game, or controller-first UI on R36S | Rust + raylib | [Overeaten](https://github.com/gizlet/overeaten) for 2D, evdev, build, and release. [The Little Prince](https://github.com/gizlet/little-prince) for 3D and quality settings. |
| Desktop UI with Go | [MyGo](https://github.com/egoist/mygo) if it fits the requirements | Its native desktop dependencies need validation on the chosen Linux target. Prove full-screen rendering, controller input, audio when relevant, and return to Launcher before using it for an R36S release. |
| Music, Feishu, or another handheld companion | A controller-first frontend with a supported local or network data adapter | Use the validated Rust + raylib path for the R36S UI unless the project has a working alternative. Try a local playback or read-only API flow before promising an integration. |

If the user names a library or variant you cannot identify, resolve the exact package or ask when it affects compatibility. The verified Rust path uses `raylib-sys` and Gizlet runtime 1, whose raylib build targets DRM.

## Project entry points

Use `scripts/dev.sh` as the common entry point and keep native build details behind it. An existing project with equivalent scripts can add a thin adapter. Document toolchain installation and how to run these commands on each supported development host.

| Command | Behavior |
| --- | --- |
| `./scripts/dev.sh run` | Run the desktop prototype with keyboard input and an available controller. |
| `./scripts/dev.sh build` | Build the local executable using committed lockfiles where supported. |
| `./scripts/dev.sh test` | Run automated tests without needing the physical handheld. |
| `./scripts/dev.sh package` | Build the declared target packages and write current `.gzl` files to `dist/`. Fail when a declared package cannot be built. |

For a new Rust project, copy [the Rust command adapter](../assets/rust-dev.sh) to `scripts/dev.sh`, make it executable, and commit `Cargo.lock`. It calls the app's own `scripts/package.sh` for device builds. For that device path, inspect a single revision of [Overeaten's build and packaging integration](https://github.com/gizlet/overeaten/tree/603e0e8ce458f6ea0c94e88cf462a44e881e647b). Adapt its `Cargo.toml` feature, `build.rs`, `scripts/zig-cc`, `scripts/package.sh`, and `scripts/pack.py` to the new app. Copy only integration code covered by its license and retain any notices. Use the project's own binary, metadata, assets, and licenses. The example packer assumes some optional metadata and a particular icon path, so adapt those fields to the project.

The R36S example declares `aarch64-unknown-linux-gnu` and `lite`. Build against the Gizlet OS raylib from `bazel build --config=r36s //runtime:raylib`, with `GIZLET_RAYLIB_LIB` pointing at the resulting library directory. Use the [Store CI template](../assets/store-ci.yml) for the same dev commands in CI. The raylib setup in the template is specific to the Rust + raylib profile.

## Playable or usable on device

If the handheld needs a Gizlet OS system card, first use `$gizlet-flash` to prepare TF1. [Gizlet Flash instructions](https://github.com/gizlet/skill/tree/main/skills/gizlet-flash)

Implement the brief's shortest complete flow first. For R36S, check a 640×480 view, visible controller focus, an appropriate back/pause path, and keyboard equivalents for desktop. Follow `GIZLET_SWAP_AB` for confirm and back, `GIZLET_LANG` where localized text is provided, and `GIZLET_SAVE_DIR` for saves or application state. Prefer local assets and test an offline launch if supported.

Test game rules or core app behavior separately from rendering. For randomized games, test generation invariants across seeds and exercise one repeatable full run. Run the desktop app when possible. If the user has an available handheld, install the package with `gizlet install /path/to/game.gzl`, then check launch, physical controls, screen legibility, audio and resume/save where applicable, and return to Launcher. Record separately which checks completed on the desktop and the physical device.
