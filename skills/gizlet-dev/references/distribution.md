# Browser play and standalone downloads

For new games, agree on the player entry points when choosing the stack. For an existing project, keep its game, save format, and CI checks. Ship a web package for every app that can run in a browser, so anyone can try it at gizlet.io with **Play online** before installing anything; skip it only when the app cannot run there, such as one that needs the handheld's hardware, and say why in the README. Offer optional Windows and macOS `.gzl` packages when players want native installation through the desktop Launchers ([platform guide](desktop-packages.md)), and standalone installers when players want to play without installing a Launcher.

## Play in the gizlet.io player

Implement `./scripts/dev.sh web` to build the game into `dist/web/index.html`. Include its assets and licenses, resolve paths relative to the page, and yield each frame to the browser. For a native game, share its rules and assets with the browser target.

Pack `dist/web` as a web package, with the same packing script and `manifest.json` as the others, and list it in `gizlet.toml`:

```toml
[[packages]]
target = "wasm32-unknown-emscripten"
tier = "full"
entry = "index.html"
```

Add the [Store CI](../assets/store-ci.yml)'s `package-web` job. When a release has a web package, the Store's **Play online** opens the gizlet.io player, `gizlet.io/play/github.com/<owner>/<repo>`: a handheld case around the game, which runs in a sandboxed frame from the same host, under `/play/github.com/<owner>/<repo>/<tag>/`. Refer to the package's own files with relative paths; the one root path a page uses is `/sdk/input/1.js`. The player keeps the focus and reads the keyboard, controllers and its on-screen buttons with the player's mapping. Inside it the game has:

- **No storage of its own.** The frame has no cookies, `localStorage` or IndexedDB. Keep saves through gizlet-input's `guest().storage`, after `guest().ready` resolves; on a page of its own the same calls use `localStorage`.
- **No focus.** Read the controls only through gizlet-input ([keyboard and controller input](desktop-input.md)), never with key events, and pause in the background on `guest().active()`, not on the frame's own focus.
- **Only its own files.** The page may load its package's files, `data:` and `blob:` URLs, and gizlet-input from `/sdk/input/1.js` on the same host. Nothing from elsewhere.

Start from the [handheld shell](../assets/handheld.html), its [styles](../assets/handheld.css) and [script](../assets/handheld.js). The page imports gizlet-input as `gizlet-input`, waits for `ready` and then loads `game.js`. Inside the player it shows only the screen (`html.hosted`). On a page of its own it shows its own case: the Store requests a 560×700 portrait window for it, where the landscape display above the controls measures 512×288 CSS pixels (1024×576 framebuffer pixels at 2× density), and the key labels come from the mapping. Fill the display with the game canvas, read `window.gizletViewport` at startup and respond to `gizlet:resize`.

`./scripts/dev.sh test-web` should serve `dist/web` with gizlet-input at `/sdk/input/` and play a round in a browser twice: on the page of its own, and in a frame sandboxed without `allow-same-origin`, under a path prefix and the player's CSP `sandbox`, with a host page that reads the keys through `connectFrame` and keeps the saves. Overeaten's `web/playtest.mjs` and `web/playtest-hosted.mjs` do both.

A game may also publish the page on GitHub Pages with [pages.yml](../assets/pages.yml). Pages has no `/sdk/`, so build it with the import map pointing at `https://gizlet.io/sdk/input/1.js`. A release without a web package can still set `web_play = true` to make **Play online** open the Pages game.

When adapting an already published game into a reference fork, keep one discoverable cartridge. Publish the player from the original repository and use `publish = false` on the example fork when it also needs release packages. This keeps the original game's installs, votes and links together.

## Download from Releases

Standalone installers are optional and build from the optional macOS and Windows `.gzl` packages. Add those desktop package jobs from the [platform guide](desktop-packages.md#ci) to the [Store CI](../assets/store-ci.yml), copy [desktop-downloads.yml](../assets/desktop-downloads.yml) into `.github/workflows/`, and add this job to Store CI.

```yaml
  downloads:
    needs: packages
    permissions:
      contents: read
    uses: ./.github/workflows/desktop-downloads.yml
```

Change the existing `release` job to `needs: downloads`, retain its release conditions and permissions, and pass these inputs to the shared Store workflow.

```yaml
    with:
      artifact-name: gizlet-distribution
      desktop-installers: true
```

Implement `./scripts/dev.sh installer macos|windows` to build from that run's `dist/*.gzl`. A Mac `.dmg` contains a launchable `.app` for the advertised architectures. A Windows installer installs the executable, resources and uninstall entry. The app must locate bundled resources and store saves in a user-writable folder when launched from Finder or the Start menu. Use production signing and notarization when the publisher has configured them. State the actual signing status in the release instructions.

`./scripts/dev.sh test-installer macos|windows` should install in a clean temporary location, start the installed game, and check an observable startup result. Verify the published release assets by downloading them again. From the Store, check the same version's install response for each target, install through the Launcher and start the game. Report which operating systems and physical devices were tested.

For comment-triggered PR builds, pass the authorized PR head as `downloads.with.revision` so the packaging scripts match the packages. A hosted Mac runner can lack the OpenGL context a native game needs. On those runners, exercise the installed executable with its packaged assets and a deterministic gameplay replay. On a Mac with a display, verify the downloaded release renders a game scene. On Windows, software OpenGL can exercise the graphical path on a hosted runner.

[Overeaten](https://github.com/gizlet/overeaten) implements these commands for a Rust and raylib game, with a web package. Its browser playtests drive the menus and run a replay in the actual WebAssembly build, on its own page and inside a sandboxed player frame.
