# Check, fix, or upgrade an existing repository

Use this guide to check a Gizlet repository against the current conventions, fix what does not follow them, or upgrade it to a newer revision of this skill.

Invocation examples

> Use https://github.com/gizlet/skill to check this repository and fix everything that does not follow the Gizlet conventions.
>
> Update this repository to the latest Gizlet skill conventions and make merges to main run CI and publish to the Gizlet Store.

## Check

1. Resolve the skill revision as the entry point describes and use its guides, templates, and scripts from that revision. Inspect the checkout, `gizlet.toml`, tagged releases, the Store listing and its latest release, build commands, branch protection, and CI before changing anything.
2. Run the [project check](../scripts/check-project.py) on the project directory with Python 3.11 or newer, for example `python3 scripts/check-project.py PROJECT_DIR` from the skill directory. If `python3` is older, use another 3.11 or newer interpreter, such as `uv run --python 3.12 scripts/check-project.py PROJECT_DIR`. Each finding names its rule and the guide that defines it. Errors break a convention or the Store format. Warnings need a fix or a stated reason.
3. Review what the script cannot judge:
   - `README.md` and `AGENTS.md` describe the actual purpose, commands, controls, structure, and stack rules, as the [project setup guide](project-setup.md) lists.
   - The Store listing meets the [Store listing guide](store-listing.md): `[[controls]]` match the app's real bindings, and the description, translations, icon, cover, screenshots, and about pages are current and good-looking at every size the guide lists.
   - The Store icon fills its label window. If the listing declares a `pattern`, check its format, seams, and legibility on the card and listing header using the [Store card art guide](design.md#store-card-art). A plain shell is valid.
   - The app meets the [device rules](development.md#playable-or-usable-on-device): the 640×480 screen, controller and keyboard paths, `GIZLET_SWAP_AB`, `GIZLET_LANG`, and state under `GIZLET_SAVE_DIR`.
   - An app with Windows or macOS packages reads the keyboard and controllers through [gizlet-device-input](desktop-input.md), with no key table or copied input code of its own, and the README's control table naming the default keys.
   - Copied code keeps its license notices, and redistributed assets and runtime components are recorded with their licenses.
   - Pull requests build and test the package. A changed version on `main` publishes once through the shared Store release workflow, and a matching `v<version>` tag can retry. The Store's latest release is `ready`, and any warnings are explained.
4. Report the findings grouped into fixes you will make, decisions for the owner such as the license, and checks that need CI, a release, or a handheld.

## Fix

Work within the repository's own structure and build logic.

For browser play or independent Mac and Windows downloads, adapt the [distribution workflows](distribution.md) and verify the released player entry points.

- Add or complete `README.md`, `AGENTS.md`, and `LICENSE` as the [project setup guide](project-setup.md) describes. Ask the owner before choosing a license unless they have already chosen one. Update existing files rather than replacing them.
- Add `scripts/dev.sh` as a thin adapter over the existing build, following the [development guide](development.md), and pin the toolchain inputs the project needs.
- Reconcile `gizlet.toml` and the generated `manifest.json` with the format specification. Keep the app ID, existing target and tier pairs, the save location, and version and tag history. Document any change that target compatibility requires.
- Add the missing Windows and macOS packages, their `scripts/dev.sh package TARGET` builds, and their CI jobs as the [platform guide](desktop-packages.md) describes. When the app cannot run on a platform, state why in the README instead. Build and run each desktop package you can on the current host.
- Replace an app's own key and gamepad tables, and any copy of `input_config.rs`, with [gizlet-device-input](desktop-input.md) (for a rayui app, rayui 0.3 or later), listing any change of key in the README and the pull request. Run the checks in [Checking an app](desktop-input.md#checking-an-app).
- Keep an existing release workflow that meets the CI rules, including its pull-request check commands and required check names. Otherwise update it or adapt the [Store CI template](../assets/store-ci.yml) into `.github/workflows/store-ci.yml`, keeping one publishing path. Coordinate a check-name change with a repository administrator. Have CI run the `scripts/dev.sh` commands so CI and local runs share them.
- Complete the Store listing as the [Store listing guide](store-listing.md) describes. Re-export an icon that the check reports as pre-rounded or padded from its source, for example by removing the corner radius of an SVG's background rectangle. Make a missing cover and screenshots from the running app or the project's own art.
- Report gaps that need real evidence or the user's art, such as handheld captures or device checks, instead of filling them with placeholders.

Run the project check again until it reports no errors. Then run the `scripts/dev.sh` commands the host supports and compare CI's build inputs with the tested versions. Deliver the change through the repository's normal process, such as a pull request with its required checks. The Store reads `gizlet.toml` at the release tag, so metadata fixes reach the Store with the next release. Change the version only for an agreed release. When publication is in scope, follow the [release guide](release.md) through the Store check.

## Test a changed workflow before merging

Gizlet's comment-triggered pull-request checks (`/ci`) run the workflow file from `main`, not from the pull request, so they never exercise new or changed jobs. When a change touches `.github/workflows/`, push the branch and dispatch the workflow on it, for example `gh workflow run ci.yml --ref BRANCH -f pull_request_number=NUMBER -f head_sha=SHA` for a workflow with those inputs. Runs for the same pull request share a concurrency group and cancel each other, so dispatch after the automatic `/ci` run for the pushed head has started. Wait for every job, including new platform jobs, and inspect their artifacts before merging. Report which jobs ran on the branch and which will first run after the merge.

Report the skill revision, the findings fixed, remaining warnings with their reasons, local commands and outcomes, GitHub Actions status, and the exact release and visibility if published.
