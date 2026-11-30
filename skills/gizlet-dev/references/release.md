# Publish to the Gizlet Store

## GitHub access

Run `bash scripts/github-ready.sh` from the skill directory, or call that same script by its resolved path from the project directory. For missing GitHub CLI, offer `bash scripts/github-ready.sh --install` on supported hosts or use the [official installation instructions](https://github.com/cli/cli#installation). The script uses Homebrew, an available system package manager, or WinGet, depending on the host. System installs may require administrator access. The check also requires the `workflow` scope, without which Git refuses to push the Store CI file under `.github/workflows/`. `--login` adds it through the same browser authorization.

If the user needs an account, open [GitHub sign-up](https://github.com/signup) in their browser and have them finish registration and verify their email. If they are signed out, have them run `bash scripts/github-ready.sh --login` in a visible terminal so they can see the device code and authorize in their browser. On Windows without Git Bash, use `winget install --id GitHub.cli --exact` and `gh auth login --hostname github.com --web` in PowerShell. Keep passwords, verification codes, and tokens in GitHub's browser flow or credential store. Run the readiness check again after the user completes the step. If Git still cannot push over HTTPS, check whether `gh auth setup-git --hostname github.com` is needed.

## GitHub repository setup

Follow the skill entry point's project repository check first. Reuse the existing GitHub remote if it belongs to the selected project. If there is no matching remote, confirm the GitHub owner, repository name, and visibility from the user's request or ask for anything still missing. The active `gh` account must be the owner or able to create repositories in the owner organization. When the owner is another account already signed in to `gh`, ask before running `gh auth switch --hostname github.com --user OWNER`, then run the readiness check again. Use `gh repo create OWNER/REPO --public` or `gh repo create OWNER/REPO --private` according to that choice, then add its GitHub URL as the remote in the project repository. Check `git remote -v` before adding or pushing to a remote. If the GitHub repository already exists, verify that it is the intended destination before connecting it.

For a private repo, the owner needs to grant the [gizlet-bot GitHub App](https://github.com/apps/gizlet-bot) access to that specific repository. The Store will serve its published package, including for private source repos.

## Build and release

1. Review tracked files for secrets and confirm rights to shipped assets. Provide a description, icon, and accurate controls. Capture screenshots from the running app if used. Use the [format specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md) for current metadata and art requirements. Draw the icon as a full-bleed square of at least 256×256, opaque to its edges, with no rounded corners, padding, or shadow. Gizlet OS and the Store crop icons to rounded corners themselves, so keep important detail away from the corners. Keep the icon's source, such as an SVG, beside the exported image. If the card uses a `pattern`, preview it on both Store surfaces using the [Store card art guide](design.md#store-card-art).
2. Build a package per declared target and tier: Gizlet OS, and Windows and macOS unless the README explains why not, following the [platform guide](desktop-packages.md). Inside, include the target executable, root `manifest.json`, `CHECKSUMS`, and runtime assets. The release asset name is `<id>-<version>-<target>-<tier>.gzl`. Verify the manifest against the tag's `gizlet.toml`.
3. Add the [Store CI template](../assets/store-ci.yml) or update the existing workflow. Match the package step to the repository. The shared [`store-release.yml`](https://github.com/gizlet/.github/blob/latest/.github/workflows/store-release.yml) consumes `gizlet-packages` from the same run, creates the matching `v<version>` release, uploads the assets, and indexes it with GitHub Actions OIDC. The release job needs `contents: write` and `id-token: write`. If using the template to retry from an existing tag, run `gh workflow run store-ci.yml --ref <tag>`.
4. Commit and push through the user's repository workflow when the request authorizes publishing. For a new repository with `main` as its default branch, the first push can publish the initial version. On an existing repository, prepare a version change for the requested release and land it on `main` through the repository's normal merge process. A merge with an unchanged version runs CI and skips creating a new release.

## Verify and recover

Watch the matching GitHub Actions run through its Store verification job. Confirm it refers to the intended commit and tag. Check the exact release and the selected install target, substituting the actual values and using URLs the workflow reports when available.

```sh
curl -fsS 'https://gizlet.io/api/v1/gizlets/github.com/OWNER/REPO/releases/v0.1.0'
curl -fsS 'https://gizlet.io/api/v1/gizlets/github.com/OWNER/REPO/install?target=aarch64-unknown-linux-gnu&tier=lite'
```

Require `ready` for the requested tag and check that the install response points to that tag. Open the share page at `https://gizlet.io/github.com/OWNER/REPO` and report `listed` or `unlisted` separately from installability. If CI or the Store fails, inspect the failing job or release error. Rerun a transient failure, or fix the source and issue a new version when a published tag contains incorrect files. Report the stage and exact error if blocked.
