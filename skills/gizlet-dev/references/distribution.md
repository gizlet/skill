# Browser play and standalone downloads

For new games, agree on the player entry points when choosing the stack. For an existing project, keep its game, save format, and CI checks. Offer browser play for games that can run on the web, and standalone installers when players want to play without installing a Launcher. Desktop `.gzl` packages serve the Launchers separately.

## Play on Pages

Implement `./scripts/dev.sh web` to build the game into `dist/web/index.html`. Include its assets and licenses, resolve paths relative to the project site, and yield each frame to the browser. Support keyboard and touch for the main flow. For a native game, share its rules and assets with the browser target. `./scripts/dev.sh test-web` should serve the output under a repository subpath and exercise a playable round in a browser.

Copy [pages.yml](../assets/pages.yml) into `.github/workflows/`, adding the game's pinned build and browser prerequisites before the commands. Once publication is authorized, select **Settings → Pages → Source → GitHub Actions**. The Pages API also accepts `build_type: workflow`. Verify the deployed address from the job output on `main`. Open it directly and embedded, check asset loads and play a round. For a public GitHub project site offering embedded play on the Gizlet Store, set the top-level `web_play = true` in the release's `gizlet.toml`. The player runs at `https://OWNER.github.io/REPO/` in a sandboxed frame. Keep it usable there without sign-in or privileged browser APIs.

## Download from Releases

Start from the [Store CI](../assets/store-ci.yml) and [desktop guide](desktop-packages.md). Copy [desktop-downloads.yml](../assets/desktop-downloads.yml) into `.github/workflows/`. Add this job to the existing Store CI.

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

[Overeaten](https://github.com/idy/overeaten) implements these commands for a Rust and raylib game. Its browser playtest drives the menus and runs a replay in the actual WebAssembly build.
