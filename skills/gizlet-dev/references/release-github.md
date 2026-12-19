# Publish to the Gizlet Store

## GitHub access

Run `bash scripts/github-ready.sh` from the skill directory, or call that same script by its resolved path from the project directory. For missing GitHub CLI, offer `bash scripts/github-ready.sh --install` on supported hosts or use the [official installation instructions](https://github.com/cli/cli#installation). The script uses Homebrew, an available system package manager, or WinGet, depending on the host. System installs may require administrator access. The check also requires the `workflow` scope, without which Git refuses to push the Store CI file under `.github/workflows/`. `--login` adds it through the same browser authorization.

If the user needs an account, open [GitHub sign-up](https://github.com/signup) in their browser and have them finish registration and verify their email. If they are signed out, have them run `bash scripts/github-ready.sh --login` in a visible terminal so they can see the device code and authorize in their browser. On Windows without Git Bash, use `winget install --id GitHub.cli --exact` and `gh auth login --hostname github.com --web` in PowerShell. Keep passwords, verification codes, and tokens in GitHub's browser flow or credential store. Run the readiness check again after the user completes the step. If Git still cannot push over HTTPS, check whether `gh auth setup-git --hostname github.com` is needed.

## GitHub repository setup

Follow the skill entry point's project repository check first. Reuse the existing GitHub remote if it belongs to the selected project. If there is no matching remote, confirm the GitHub owner, repository name, and visibility from the user's request or ask for anything still missing. The active `gh` account must be the owner or able to create repositories in the owner organization. When the owner is another account already signed in to `gh`, ask before running `gh auth switch --hostname github.com --user OWNER`, then run the readiness check again. Use `gh repo create OWNER/REPO --public --homepage https://gizlet.io/github.com/<owner>/<repo>` or `gh repo create OWNER/REPO --private --homepage https://gizlet.io/github.com/<owner>/<repo>` (using lower-case `<owner>/<repo>` in the URL) according to that choice, then add its GitHub URL as the remote in the project repository. Check `git remote -v` before adding or pushing to a remote. If the GitHub repository already exists, verify that it is the intended destination before connecting it.

Point the GitHub repository's Website URL (`homepage`) at its canonical `gizlet.io` share page, `https://gizlet.io/github.com/<owner>/<repo>` in lower case (always `gizlet.io`, not a mirror). When reusing or connecting an existing repository, check `gh repo view OWNER/REPO --json homepageUrl --jq .homepageUrl`; if it is empty or points to an outdated `gizlet.io` path, update it with `gh repo edit OWNER/REPO --homepage https://gizlet.io/github.com/<owner>/<repo>`. Confirm with the owner before replacing a different non-`gizlet.io` URL.

For a private repo, the owner needs to grant the [gizlet-bot GitHub App](https://github.com/apps/gizlet-bot) access to that specific repository. The Store will serve its published package, including for private source repos.

## Build and release

1. Review tracked files for secrets and confirm rights to shipped assets. Complete and review the Store listing as the [Store listing guide](store-listing.md) describes: descriptions and translations, a full-bleed icon, the cover, screenshots, colour, controls, and about pages. If the card uses a `pattern`, preview it on both Store surfaces using the [Store card art guide](design.md#store-card-art). Use the [format specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) for field formats, and fix every error the [project check](../scripts/check-project.py) reports before releasing. If the project declares `[[assets.detect]]` rules, verify them locally against sample directories, files, or `.zip` ROMs with `check-project.py --test-detect <SCAN_PATH> [PROJECT_DIR]` (or `gizlet-publish.py test-detect <SCAN_PATH>`).
2. Build a package per declared target and tier: Gizlet OS (required), the [web package](distribution.md#play-in-the-gizletio-player) for apps unless the README explains why not, and optional Windows or macOS packages if the project declares them, following the [platform guide](desktop-packages.md). Inside each `.gzl`, include the target executable, root `manifest.json`, `CHECKSUMS`, and target-specific files. The release asset name is `<id>-<version>-<target>-<tier>.gzl`, with the full version CI releases, such as `0.2.1-dev.52`. When the project declares `[[assets]]` ([asset slots](desktop-packages.md#shared-asset-packs)):
   - Build each deterministic `<id>-assets-<name>.gzla` once (version- and target-independent, with root `asset.json` Schema 1 and `CHECKSUMS`) **only** for `download = true` slots (both required packs and optional `required = false` DLCs). Never pack or upload a `.gzla` for `download = false` local-only slots.
   - Emit `"schema": 4` when every asset referenced by the package uses Schema 4 defaults (`download = true`, `required = true`, `kind = "dir"`, no `title`/`titles`/`detect`), or `"schema": 5` when any referenced slot uses Schema 5 fields (`download = false`, `required = false`, `kind = "file"`, `title`, `titles`, or `detect`, omitting `size`/`sha256` on `download = false` slots).
   - Verify every manifest, `.gzla`, and Schema 4/5 rule against `gizlet.toml` with [check-project.py](../scripts/check-project.py).
3. Add the [Store CI template](../assets/store-ci.yml) or update the existing workflow, as the [migration rules](migration.md#move-to-release-channels) describe. Match the package step to the repository. Every job that builds packages or installers runs `gizlet/.github/.github/actions/version@latest` right after checkout; it writes this run's version into the runner's `gizlet.toml` without committing it, so `./scripts/dev.sh package` writes it into `manifest.json` and the package names. Steps that need the version use the action's `version`, `tag` and `channel` outputs, or the release job's, never their own reading of `gizlet.toml`. Keep the template's `concurrency` and give the `push` trigger no `paths` or `paths-ignore`. The `packages` job collects `dist/*.gzl` and any hosted `dist/*.gzla` packs into `gizlet-packages` (`download = false`-only shell repos upload `.gzl` only), and the shared [`store-channels.yml`](https://github.com/gizlet/.github/blob/latest/.github/workflows/store-channels.yml) validates `[[assets]]` and Schema 4/5 cross-package consistency, creates the GitHub Release and its tag, uploads each `.gzl` and each hosted `.gzla` once, and indexes the release with GitHub Actions OIDC. The release job needs `contents: write` and `id-token: write`.
4. Commit and push through the user's repository workflow when the request authorizes publishing. Every push to `main` publishes, whether a pull request merge or a direct push, and documentation-only changes too.

## Release channels

`version` in `gizlet.toml` is the plain version the developer maintains, such as `0.2.1`, or an upstream version plus a packaging revision for a port, such as `1.20.4.5`. It never has a `-` or `+` suffix; CI adds one. Raise it only after a stable release or for an agreed release.

| Run | Version | Store channel | What it publishes |
| --- | --- | --- | --- |
| Pull request | `0.2.1-dev.<run number>` | none | Nothing: tests and packages only |
| Push to `main` | `0.2.1-dev.<run number>` | dev | A GitHub pre-release tagged `v0.2.1-dev.<run number>` on that commit, with no new commit on `main`. Once it is `ready`, the other development releases and their tags are deleted. |
| Tag `v0.2.1` on a commit in `main` | `0.2.1` | stable | A GitHub Release. Stable releases are never deleted. |

A newer push to `main` cancels the older run, including a release in progress, and the next run deletes the draft it may leave. A new repository's first push to `main` publishes `0.1.0-dev.N`; the stable channel has nothing to install until `v0.1.0` is tagged.

To publish a stable release when the user asks for one, tag the commit on `main` whose `gizlet.toml` has that version, then open a pull request that raises `version`, normally its last number by one:

```sh
git tag v0.2.1 COMMIT && git push origin v0.2.1
```

A tag that differs from `v<version>`, or a commit outside `main`'s history, fails without a release. Until `version` is raised, merges keep publishing `0.2.1-dev.N`. That sorts below `0.2.1` in semver, so devices do not offer it as an update.

## Verify and recover

Watch the matching GitHub Actions run through its Store verification job. Confirm it refers to the intended commit and tag. Check the exact release and the selected install target, substituting the actual values and using URLs the workflow reports when available. Development releases are installed from the dev channel, stable ones without a channel.

```sh
curl -fsS 'https://gizlet.io/api/v1/gizlets/github.com/OWNER/REPO/releases/v0.1.0-dev.7'
curl -fsS 'https://gizlet.io/api/v1/gizlets/github.com/OWNER/REPO/install?target=aarch64-unknown-linux-gnu&tier=lite&channel=dev'
curl -fsS 'https://gizlet.io/api/v1/gizlets/github.com/OWNER/REPO/install?target=aarch64-unknown-linux-gnu&tier=lite'
```

Require `ready` for the requested tag and check that the install response for its channel points to that tag. Open the share page at `https://gizlet.io/github.com/OWNER/REPO` and report its visibility (`listed`, `published`, `unpublished` or `blocked`) separately from installability. If CI or the Store fails, inspect the failing job or release error. To retry, rerun the latest run on `main`, which reuses its tag when it points to the same commit, or run the publishing workflow on a stable tag, for example `gh workflow run store-ci.yml --ref v<version>`; a rerun of an older run on `main` fails instead of replacing a newer release. When a published release contains incorrect files, fix the source: the next merge publishes a new development release, and a stable fix needs a new `version` and tag. Report the stage and exact error if blocked.
