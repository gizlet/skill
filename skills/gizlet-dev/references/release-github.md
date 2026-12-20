# Publish to the Gizlet Store

## GitHub access

Run `bash scripts/github-ready.sh` from the skill directory, or call that same script by its resolved path from the project directory. For missing GitHub CLI, offer `bash scripts/github-ready.sh --install` on supported hosts or use the [official installation instructions](https://github.com/cli/cli#installation). The script uses Homebrew, an available system package manager, or WinGet, depending on the host. System installs may require administrator access. The check also requires the `workflow` scope, without which Git refuses to push the Store CI file under `.github/workflows/`. `--login` adds it through the same browser authorization.

If the user needs an account, open [GitHub sign-up](https://github.com/signup) in their browser and have them finish registration and verify their email. If they are signed out, have them run `bash scripts/github-ready.sh --login` in a visible terminal so they can see the device code and authorize in their browser. On Windows without Git Bash, use `winget install --id GitHub.cli --exact` and `gh auth login --hostname github.com --web` in PowerShell. Keep passwords, verification codes, and tokens in GitHub's browser flow or credential store. Run the readiness check again after the user completes the step. If Git still cannot push over HTTPS, check whether `gh auth setup-git --hostname github.com` is needed.

## GitHub repository setup

Follow the skill entry point's project repository check first. Reuse the existing GitHub remote if it belongs to the selected project. If there is no matching remote, confirm the GitHub owner, repository name, and visibility from the user's request or ask for anything still missing. The active `gh` account must be the owner or able to create repositories in the owner organization. When the owner is another account already signed in to `gh`, ask before running `gh auth switch --hostname github.com --user OWNER`, then run the readiness check again. Use `gh repo create OWNER/REPO --public --homepage https://gizlet.io/github.com/<owner>/<repo>` or `gh repo create OWNER/REPO --private --homepage https://gizlet.io/github.com/<owner>/<repo>` (using lower-case `<owner>/<repo>` in the URL) according to that choice, then add its GitHub URL as the remote in the project repository. Check `git remote -v` before adding or pushing to a remote. If the GitHub repository already exists, verify that it is the intended destination before connecting it.

Point the GitHub repository's Website URL (`homepage`) at its canonical `gizlet.io` share page, `https://gizlet.io/github.com/<owner>/<repo>` in lower case (always `gizlet.io`, not a mirror). When reusing or connecting an existing repository, check `gh repo view OWNER/REPO --json homepageUrl --jq .homepageUrl`; if it is empty or points to an outdated `gizlet.io` path, update it with `gh repo edit OWNER/REPO --homepage https://gizlet.io/github.com/<owner>/<repo>`. Confirm with the owner before replacing a different non-`gizlet.io` URL.

For a private repo, the owner needs to grant the [gizlet-bot GitHub App](https://github.com/apps/gizlet-bot) access to that specific repository. The Store will serve its published package, including for private source repos.

## Build and release

1. [Prepare the packages](release.md#prepare-the-packages). Include the full CI version in each `<id>-<version>-<target>-<tier>.gzl` filename and its manifest.
2. Adapt the [Store CI template](../assets/store-ci.yml) or [update the existing workflow](migration.md#move-to-release-channels). Keep its `concurrency` and leave `push` unfiltered by path. Run `gizlet/.github/.github/actions/version@latest` after checkout in each packaging job. It writes the run version to the runner's `gizlet.toml`. Use its `version`, `tag` and `channel` outputs in later steps. Leave the tracked file unchanged.
3. Collect `dist/*.gzl` and any hosted `dist/*.gzla` packs in `gizlet-packages`. The shared [store-channels.yml](https://github.com/gizlet/.github/blob/latest/.github/workflows/store-channels.yml) checks the artifact, creates the GitHub Release and indexes it with Store OIDC. Give the release job `contents: write` and `id-token: write`.
4. Push through the project's workflow when the user authorizes publication. Every push to `main` publishes, including documentation changes.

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

Wait for the Store verification job in GitHub Actions. Match its commit and tag to the requested release, then [verify the release](release.md#verify-a-release). Share `https://gizlet.io/github.com/OWNER/REPO`.

If CI or the Store fails, report the stage and error. Retry the latest run on `main` or dispatch the workflow for the stable tag, for example `gh workflow run store-ci.yml --ref v0.2.1`. Rerunning an older development run cannot replace a newer one. For incorrect release files, fix the source and publish a new build. A stable fix needs a new version and tag.
