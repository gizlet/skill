# Check, fix, or upgrade an existing repository

Use this guide to check a Gizlet repository against the current conventions, fix what does not follow them, or upgrade it to a newer revision of this skill.

Invocation examples

> Use https://github.com/gizlet/skill to check this repository and fix everything that does not follow the Gizlet conventions.
>
> Update this repository to the latest Gizlet skill conventions and make merges to main run CI and publish to the Gizlet Store.

## Check

1. Resolve the skill revision as the entry point describes and use its guides, templates, and scripts from that revision. Inspect the checkout, `gizlet.toml`, tagged releases, the Store listing and its latest release, build commands, the GitHub repository's Website URL, branch protection, and CI before changing anything.
2. Run the [project check](../scripts/check-project.py) on the project directory with Python 3.11 or newer, for example `python3 scripts/check-project.py PROJECT_DIR` from the skill directory. If `python3` is older, use another 3.11 or newer interpreter, such as `uv run --python 3.12 scripts/check-project.py PROJECT_DIR`. Each finding names its rule and the guide that defines it. Errors break a convention or the Store format. Warnings need a fix or a stated reason. When a project declares Schema 5 `[[assets.detect]]` rules, also verify them locally against real sample directories, files, or `.zip` ROMs with `python3 scripts/check-project.py --test-detect SCAN_PATH PROJECT_DIR` (or `gizlet-publish.py test-detect SCAN_PATH`).
3. Review what the script cannot judge:
   - `README.md` and `AGENTS.md` describe the actual purpose, commands, controls, structure, and stack rules, as the [project setup guide](project-setup.md) lists.
   - The Store listing meets the [Store listing guide](store-listing.md): `[[controls]]` match the app's real bindings, and the description, translations, icon, cover, screenshots, and about pages are current and good-looking at every size the guide lists.
   - The Store icon fills its label window. If the listing declares a `pattern`, check its format, seams, and legibility on the card and listing header using the [Store card art guide](design.md#store-card-art). A plain shell is valid.
   - The app meets the [device rules](development.md#playable-or-usable-on-device): a layout that adapts to every [screen size](development.md#screen-size) from 640×480 up, controller and keyboard paths, `GIZLET_SWAP_AB`, `GIZLET_LANG`, and state under `GIZLET_SAVE_DIR`.
   - The app reads the keyboard and controllers through [gizlet-device-input](desktop-input.md) at the current minimum pins (`gizlet-device-input >= v2.4.0`, `rayui >= v0.13.0`, `game-kit >= v0.4.0`, or `flutter_gizlet >= v0.4.2` + `gizlet_device_input` `ref: v2.4.0`), with no key table or copied input code of its own, no legacy `SDL_GAMECONTROLLERCONFIG` / `r36s_Gamepad` overrides, no duplicate `GIZLET_SWAP_AB` swap, and the README's control table naming the default keys.
   - Copied code keeps its license notices, redistributed assets and runtime components are recorded with their licenses (and `kind = "runtime"` packages attach `*-NOTICE.md` and `*-source.tar` for GPL/LGPL/Debian components), and no copyrighted commercial ROMs, BIOSes, or unlicensed game assets are committed ([shared runtimes guide](runtimes.md#copyright-and-dmca-compliance)).
   - Pull requests build and test the package. Every push to `main` publishes one development release through the shared `store-channels.yml`, and a `v<version>` tag on `main` publishes the stable release, as the [release guide](release-github.md#release-channels) describes. A hosted gizlet, with a top-level `hosted` in `gizlet.toml`, publishes from gizlet.io instead, as the [local release guide](release-local.md) describes, and needs no Store CI. The Store's latest release in each channel is `ready`, and any warnings are explained.
   - When the project has a GitHub repository and `gh` is available, its Website URL (`gh repo view OWNER/REPO --json homepageUrl --jq .homepageUrl`) points to its canonical `gizlet.io` share page: `https://gizlet.io/github.com/<owner>/<repo>` (lower case) on the GitHub route, or `https://gizlet.io/<owner>/<slug>` when `gizlet.toml` sets `hosted = "gizlet.io/<owner>/<slug>"`.
4. Report the findings grouped into fixes you will make, decisions for the owner such as the license, and checks that need CI, a release, or a handheld.

## Fix

Work within the repository's own structure and build logic.

For browser play or independent Mac and Windows downloads, adapt the [distribution workflows](distribution.md) and verify the released player entry points.

- Add or complete `README.md`, `AGENTS.md`, and `LICENSE` as the [project setup guide](project-setup.md) describes. Ask the owner before choosing a license unless they have already chosen one. Update existing files rather than replacing them.
- Add `scripts/dev.sh` as a thin adapter over the existing build, following the [development guide](development.md), and pin the toolchain inputs the project needs.
- Reconcile `gizlet.toml` and the generated `manifest.json` with the format specification (including Schema 3 fields for `kind = "runtime"` or runner-based apps in [shared runtimes guide](runtimes.md), and Schema 4/5 `[[assets]]` slots in [asset slots](desktop-packages.md#shared-asset-packs)). Keep the app ID, existing target and tier pairs, the save location, and version and tag history. Document any change that target compatibility requires.
- For an app without a web package (`wasm32-unknown-emscripten`), add [browser play](distribution.md#play-in-the-gizletio-player) and its `package-web` CI job, or state in the README why the app cannot run in a browser. Windows and macOS packages are optional ([platform guide](desktop-packages.md)): keep and maintain any the repository already ships, and add them only when the owner asks for native desktop packages. Build and run each desktop package the repository ships when the current host can build it.
- Replace an app's own key and gamepad tables, any copy of `input_config.rs`, any stale `SDL_GAMECONTROLLERCONFIG` / `r36s_Gamepad` mapping, and any manual second `GIZLET_SWAP_AB` swap with [gizlet-device-input](desktop-input.md) pinned to `>= v2.4.0` (or `rayui >= v0.13.0`, `game-kit >= v0.4.0`, or `flutter_gizlet >= v0.4.2` + `gizlet_device_input` `ref: v2.4.0` for Flutter), listing any change of key in the README and the pull request. Run the checks in [Checking an app](desktop-input.md#checking-an-app).
- On the GitHub route, keep an existing release workflow that meets the CI rules, including its pull-request check commands and required check names. Otherwise update it or adapt the [Store CI template](../assets/store-ci.yml) into `.github/workflows/store-ci.yml`, keeping one publishing path. A repository that still publishes through `store-release.yml` or its own Releases moves to release channels in the same pull request, following [Move to release channels](#move-to-release-channels). Coordinate a check-name change with a repository administrator. Have CI run the `scripts/dev.sh` commands so CI and local runs share them.
- When the project is on GitHub and `gh` can edit the repository, set its Website URL (`gh repo edit OWNER/REPO --homepage <url>`) to `https://gizlet.io/github.com/<owner>/<repo>` (lower case) on the GitHub route or `https://gizlet.io/<owner>/<slug>` for a hosted gizlet. Confirm with the owner before replacing a different non-`gizlet.io` URL.
- Complete the Store listing as the [Store listing guide](store-listing.md) describes. Re-export an icon that the check reports as pre-rounded or padded from its source, for example by removing the corner radius of an SVG's background rectangle. Make a missing cover and screenshots from the running app or the project's own art.
- Report gaps that need real evidence or the user's art, such as handheld captures or device checks, instead of filling them with placeholders.

Run the project check again until it reports no errors. Then run the `scripts/dev.sh` commands the host supports and compare CI's build inputs with the tested versions. Deliver the change through the repository's normal process, such as a pull request with its required checks. The Store reads `gizlet.toml` at the release tag, so metadata fixes reach the dev channel with the next merge and the stable channel with the next stable release. Change the version only for an agreed release or when moving to release channels. When publication is in scope, follow the [release guide](release.md) through the Store check.

## Move to release channels

A repository is on release channels when one workflow builds its packages and calls `gizlet/.github/.github/workflows/store-channels.yml@latest`, and nothing else creates its tags or Releases. Repositories that call `store-release.yml`, publish when `version` changes, or create Releases themselves move in one pull request:

1. **One publishing path.** Find every workflow that calls `gizlet/.github/.github/workflows/store-release.yml`, or creates tags or Releases itself (`gh release create`, `git push` of a tag, `softprops/action-gh-release`, the releases API). The publishing workflow is the one that builds the packages on a push to `main`: the template's `store-ci.yml`, a comment-gated `ci.yml`, or a separate release workflow. When another workflow already builds the same packages on a push to `main`, as a gated `ci.yml` usually does, move the release job into it and delete the separate release workflow, so `main` builds once. Delete steps and jobs that create tags or Releases outside `store-channels.yml`.
2. **Triggers.** The publishing workflow runs on `push` to `main` and on tags `v*`, and on `workflow_dispatch`. Remove `paths` and `paths-ignore` from `push`, and remove conditions that build or publish only when `version` changed. A workflow with a `pull_request` trigger keeps it; a gated workflow keeps its `issue_comment` trigger and dispatch inputs.
3. **Concurrency.** Add the template's workflow-level `concurrency`, so a newer push cancels the whole older run on the same ref. In a gated workflow, comment runs and pull-request dispatches report `github.ref` as `main`, so give each of them its own group, or every pull-request comment would cancel the release in progress on `main`:

   ```yaml
   concurrency:
     group: store-ci-${{ (github.event_name == 'issue_comment' || inputs.pull_request_number != '') && github.run_id || github.ref }}
     cancel-in-progress: true
   ```

   Keep the gated jobs' own per-pull-request `concurrency`.
4. **Version action.** In every job that builds packages or installers, including jobs in local reusable workflows such as `package.yml` and `desktop-downloads.yml`, add `- uses: gizlet/.github/.github/actions/version@latest` right after the checkout of the repository and before any step that runs `scripts/dev.sh` or reads `gizlet.toml`. Give it an `id` where later steps use its outputs.
5. **Release job.** Call `gizlet/.github/.github/workflows/store-channels.yml@latest` with the same `with:` inputs as before (`artifact-name`, `desktop-installers`) and the permissions `contents: write` and `id-token: write`. It runs for pushes, and for dispatches on a tag or on `main`, never for pull-request builds. A gated workflow keeps its result checks and leaves out pull-request dispatches:

   ```yaml
       if: >-
         !cancelled() && needs.packages.result == 'success' && (
           github.event_name == 'push'
           || (github.event_name == 'workflow_dispatch' && inputs.pull_request_number == ''
               && (github.ref_type == 'tag' || github.ref == 'refs/heads/main')))
   ```

6. **Version.** Raise the last number of `version` in `gizlet.toml` by one, for example `0.2.6` to `0.2.7` or `1.20.4.5` to `1.20.4.6`, and drop any `-` or `+` suffix, so the first development releases sort above the last stable release. Do not tag it: the owner tags `v<version>` for the next stable release.
7. **Version readers.** A step in the publishing workflow that reads `version` from `gizlet.toml` to name a tag, a Release or a file uses the outputs instead: `steps.<id>.outputs.version`, `tag` or `channel` of the version action in the same job, or `needs.release.outputs.tag` (also `version` and `channel`) after the release job, which are empty when nothing was released. Another workflow that looks up a published release, such as a manual check of downloads, takes the tag as an input or uses the latest release, `gh release view --json tagName --jq .tagName`.
8. **Repository-specific parts.** Keep the artifact name, standalone desktop installers (both channels' Releases carry them), and any other jobs. A job that attaches source archives or notices to the Release runs after it instead of creating a draft first: `needs: [release]`, `if: ${{ !cancelled() && needs.release.result == 'success' && needs.release.outputs.tag != '' }}`, uploading with `gh release upload "$TAG" FILES --clobber` where `TAG` is `needs.release.outputs.tag`.
9. **Documentation.** Document the [GitHub release triggers](release-github.md#release-channels) once in the project README. Link to that section from `AGENTS.md`.

Run numbers count per workflow file, so a moved or renamed publishing workflow starts its numbers again; the version raise in the same pull request keeps development versions increasing. Check the result with the [project check](../scripts/check-project.py), which reports a remaining `store-release.yml` call, a missing version action, `paths` filters and a suffixed `version`, then [test the changed workflow](#test-a-changed-workflow-before-merging): branch runs publish nothing, and their packages are named `<id>-<version>-dev.<run number>-<target>-<tier>.gzl`. After the merge, [verify both channels](release.md#verify-a-release). Expect the new build on `dev` and the previous stable release on `stable`, if one exists.

## Test a changed workflow before merging

Gizlet's comment-triggered pull-request checks (`/ci`) run the workflow file from `main`, not from the pull request, so they never exercise new or changed jobs. When a change touches `.github/workflows/`, push the branch and dispatch the workflow on it, for example `gh workflow run ci.yml --ref BRANCH -f pull_request_number=NUMBER -f head_sha=SHA` for a workflow with those inputs. Runs for the same pull request share a concurrency group and cancel each other, so dispatch after the automatic `/ci` run for the pushed head has started. Wait for every job, including new platform jobs, and inspect their artifacts before merging. Report which jobs ran on the branch and which will first run after the merge.

Report the skill revision, the findings fixed, remaining warnings with their reasons, local commands and outcomes, GitHub Actions status, and the exact release and visibility if published.
