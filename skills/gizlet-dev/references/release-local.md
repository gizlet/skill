# Publish from this computer

A hosted gizlet, `gizlet.io/<owner>/<slug>`, needs only a Gizlet account. You build its packages on this computer and upload them with [gizlet-publish.py](../scripts/gizlet-publish.py). `<owner>` is the handle of the account that creates it and `<slug>` the name chosen then; neither ever changes, and the key stays `gizlet.io/…` even on a mirror. Its page and share link is `https://gizlet.io/<owner>/<slug>`. The same script also works for GitHub-linked gizlets (`--repo github.com/<owner>/<repo>` or detected from `git remote get-url origin`). The [hosted publish API](https://github.com/gizlet/gizlet/blob/main/docs/hosted-publish.md) has the details.

## gizlet-publish.py

Run it from the project directory, the one with `gizlet.toml`, calling the script by its resolved path in this skill, or pass `--project DIR` (and optionally `--repo <gizlet.io|github.com>/<owner>/<repo>`). It needs Python 3.11 or newer and nothing else. If `python3` is older, use another 3.11 or newer interpreter, such as `uv run --python 3.12 scripts/gizlet-publish.py COMMAND`.

| Command | What it does |
| --- | --- |
| `login` | Starts the browser authorization, prints its URL and code, opens the browser, and waits until the user clicks Allow. Stores a token that can only publish in `~/.config/gizlet/publish.json` (mode 0600), or `%APPDATA%\Gizlet\publish.json` on Windows. |
| `create SLUG` | Creates `gizlet.io/<handle>/SLUG` from `gizlet.toml`'s `id`, `name` and `version`, and writes `hosted = "gizlet.io/<handle>/SLUG"` into `gizlet.toml` as a top-level key. |
| `pack-assets` | Build downloadable `.gzla` packs in `dist/`. Use `--source NAME=DIR` for a custom directory or root mount and `--json` for [packaging scripts](desktop-packages.md#shared-asset-packs). |
| `test-detect SCAN_PATH` | Test local asset rules offline against a directory, file or ZIP. Use `--slot NAME` to narrow the check. Every tested slot must match at least once. |
| `upload [--dist DIR] [--reuse-art] [--reuse-assets]` | Validate local Store art (including `[device]` handheld PNGs), submit the packages and wait for Store checks. The reuse flags take artwork or downloadable packs from the latest ready release. Missing files may also be reused, so check that changed assets are present before uploading. |
| `stable [--tag TAG \| --build N]` | Select a ready release. Without a selector, the tool looks for a ready `latest` build, then the first promotable ready build. That can be the previous stable release. |
| `status` | Shows `stable_tag`, `previous_stable_tag`, `dev`, `next_build`, the bound repository (for hosted gizlets) and every build, with the error of a failed one. Outside a project (without `--repo`), lists the account's hosted gizlets. |
| `logout` | Forgets the token. |

Run each command with `--help` for the full options. Failures exit nonzero and include the server's error code. For CI, set `GIZLET_API_KEY` to a key with publish permission from Account → Security → API keys. Keep it out of the repository and logs.

## Sign in

Run `login` at the first publication, and whenever a command reports `Not signed in` or a rejected credential. Run it in the background or with a timeout of at least 15 minutes, since it waits for the user. Relay the code it prints, in the user's language: "I opened gizlet.io's authorization page in your browser. Check that it shows the code WDJB-MJHT, then click Allow." If the user has no account yet, have them sign up at gizlet.io first, and give them [gizlet.io/create#account](https://gizlet.io/create#account): it shows signing up, confirming the email and choosing the handle, in the user's language. Creating a hosted gizlet needs a verified email or a linked GitHub, X or Discord sign-in. If `login` is interrupted, run it again: it resumes the same code while that is valid. Never ask for the user's password; it is entered only on gizlet.io.

The token can upload builds and switch the stable pointer of the account's gizlets, and nothing else. It expires after 90 days without use, and the user can revoke it in the account's device list.

## Create the hosted gizlet

Agree on the slug with the user, for example the repository's name. It follows GitHub's repository-name rules and is stored in lower case. Complete `id`, `name` and `version` first: the Store's `id` is unique and permanent, and `create` fails with `id_taken` if any gizlet already has it. Run `create SLUG` once, then commit `gizlet.toml` with its new `hosted` line. The default account limit is 20 hosted gizlets.

If the project also lives in a GitHub repository and `gh` can edit it, point that repository's Website URL (`homepage`) at the hosted share page, `https://gizlet.io/<owner>/<slug>` (always `gizlet.io`, not a mirror): pass `--homepage https://gizlet.io/<owner>/<slug>` to `gh repo create`, or check `gh repo view OWNER/REPO --json homepageUrl --jq .homepageUrl` and run `gh repo edit OWNER/REPO --homepage https://gizlet.io/<owner>/<slug>` when it is empty or points to an outdated `gizlet.io` path (confirm with the owner before replacing a different non-`gizlet.io` URL).

## Versions and the stable pointer

Set `version` in `gizlet.toml` to a plain `X.Y.Z`. Each upload gets the next build number `N`. The client writes `X.Y.Z-dev.N` to the package and updates `CHECKSUMS` before upload. The release tag is `vX.Y.Z-dev.N`.

`stable` points the stable channel at an existing ready build without repackaging it. The Store records the previous tag in `previous_stable_tag`.

Before rolling back, run `status` and check that the previous build is still available. Promoting a build with changed `.gzla` packs can retire the old packs and clear `previous_stable_tag`.

## Build and upload

1. [Prepare the packages](release.md#prepare-the-packages). A hosted project needs no Store CI workflow. For a desktop target you cannot build here, copy its package from a compatible host into `dist/`.
2. Run `upload` with every declared `.gzl` and the downloadable `.gzla` packs. If the hosted packs are unchanged, skip rebuilding them and use `upload --reuse-assets`. The tool stamps the resolved asset metadata and version in the packages before sending them. Report the build number, tag, platforms and links.
3. When the user requests a stable release, confirm the tested build in `status` and select it with `stable --tag TAG` or `stable --build N`.

## Verify and recover

`upload` waits for Store checks. After an interruption, run `status` to find the tag and any error. [Verify the release](release.md#verify-a-release) on `dev` after upload or on `stable` after switching or rolling back.

Share the link from the tool. For a hosted gizlet, the page is `https://gizlet.io/OWNER/SLUG`. Include a play link only when the web build is playable.

If a build fails, report the stage and error. Fix the source, rebuild and run `upload` again. The Store reuses uploaded data. Each attempt counts toward the limit of 50 builds per gizlet per day.

## Mirrors

`gizlet-publish.py` uses `GIZLET_SITE` when it is set, such as `https://gizlet.cc`. Otherwise it uses the site it remembered in `publish.json`; on the first run it tries gizlet.io for 5 seconds and, when that fails, reads the `sites.gizlet.io` TXT record over DNS-over-HTTPS and picks the mirror listed for the user's region, or any listed mirror. It remembers the chosen site and chooses again if that site stops answering. The browser authorization, uploads and printed links use that site, such as `https://gizlet.cc/idy/rocket-snail`, while the key stays `gizlet.io/idy/rocket-snail`. A token works on gizlet.io and every mirror.

## Bind a GitHub repository

When the user also wants pushes to GitHub to upload builds, the user binds the repository in the publish console: the gizlet's page under [gizlet.io/account#gizlets](https://gizlet.io/account#gizlets), or **Developer → My Gizlets** in the desktop Launchers. Agents cannot bind it, since the publish token gets `browser_required`. The user's linked GitHub sign-in needs admin or maintain permission on the repository, a private repository needs the Gizlet GitHub App, and a repository that already publishes a GitHub gizlet cannot be bound.

Once it is bound, add the [hosted CI template](../assets/hosted-ci.yml) as `.github/workflows/hosted-ci.yml`, matching the package jobs to the repository as the [platform guide](desktop-packages.md) describes. Every push to the default branch then uploads a development build through the shared `hosted-build.yml`, which needs `id-token: write`; pull requests only build and test. Switching the stable pointer still happens from this computer (`gizlet-publish.py stable`) or the publish console. Anyone with write access to the repository can change the workflow and so upload builds. Do not add `store-ci.yml` or `store-channels.yml`: a gizlet takes one route. If the bound GitHub repository's Website URL is not yet set to `https://gizlet.io/<owner>/<slug>`, update it with `gh repo edit OWNER/REPO --homepage https://gizlet.io/<owner>/<slug>` (confirm before replacing a different non-`gizlet.io` URL).
