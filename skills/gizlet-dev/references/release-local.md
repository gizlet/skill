# Publish from this computer

A hosted gizlet, `gizlet.io/<owner>/<slug>`, needs only a Gizlet account. You build its packages on this computer and upload them with [gizlet-publish.py](../scripts/gizlet-publish.py). `<owner>` is the handle of the account that creates it and `<slug>` the name chosen then; neither ever changes, and the key stays `gizlet.io/…` even on a mirror. Its page and share link is `https://gizlet.io/<owner>/<slug>`. The same script also works for GitHub-linked gizlets (`--repo github.com/<owner>/<repo>` or detected from `git remote get-url origin`). The [hosted publish API](https://github.com/gizlet/gizlet/blob/main/docs/hosted-publish.md) has the details.

## gizlet-publish.py

Run it from the project directory, the one with `gizlet.toml`, calling the script by its resolved path in this skill, or pass `--project DIR` (and optionally `--repo <gizlet.io|github.com>/<owner>/<repo>`). It needs Python 3.11 or newer and nothing else. If `python3` is older, use another 3.11 or newer interpreter, such as `uv run --python 3.12 scripts/gizlet-publish.py COMMAND`.

| Command | What it does |
| --- | --- |
| `login` | Starts the browser authorization, prints its URL and code, opens the browser, and waits until the user clicks Allow. Stores a token that can only publish in `~/.config/gizlet/publish.json` (mode 0600), or `%APPDATA%\Gizlet\publish.json` on Windows. |
| `create SLUG` | Creates `gizlet.io/<handle>/SLUG` from `gizlet.toml`'s `id`, `name` and `version`, and writes `hosted = "gizlet.io/<handle>/SLUG"` into `gizlet.toml` as a top-level key. |
| `pack-assets [--out-dir DIR] [--source NAME=DIR ...] [--source-dir DIR] [--name NAME ...] [--json]` | Builds deterministic `<id>-assets-<name>.gzla` shared asset packs for every `download = true` slot in `[[assets]]` (both required packs and `required = false` optional DLCs; fixed timestamps, normalized permissions, sorted `CHECKSUMS`, Schema 1 `asset.json` with no `version`/`target`/`tier`). Automatically skips local-only `download = false` slots with a message on stderr (they are never packed or uploaded). By default packs `<project>/<mount>` into `dist/`; use `--source NAME=DIR` (alias `--map`) or `--source-dir DIR` (alias `--src`) for custom staging directories or root mounts (`mount = ""`). Pass `--json` to emit `[{ name, mount, file, size, sha256 }]` for packaging scripts. |
| `test-detect SCAN_PATH [--slot NAME ...] [--max-depth N] [--json]` | Tests `[[assets.detect]]` rules in `gizlet.toml` offline (no sign-in required) against a local directory, single file, or `.zip` archive (including transparent single-ROM `.zip` inspection with case-insensitive extension matching and the 64 MiB uncompressed zip-bomb guard). Exits `0` when every tested slot matches at least once and `1` otherwise. Equivalent to `check-project.py --test-detect SCAN_PATH [PROJECT_DIR]`. |
| `upload [--dist DIR] [--reuse-art] [--reuse-assets]` | Takes the newest `.gzl` in `dist/` for each `[[packages]]` entry (read by `target` and `tier` in `manifest.json`) and any matching `.gzla` packs for `download = true` `[[assets]]` slots (read by `name` and `mount` in `asset.json`; ignores any stray `.gzla` for `download = false` slots). Reserves build `#N` with `POST …/builds` (sending only `download = true` slots in `assets[]`), stamps `<version>-dev.N` plus `schema: 4` or `schema: 5` and all `resolved_assets[]` metadata (including `kind`, `download`, `required`, `title`, `titles`, `detect`, omitting `size`/`sha256` on `download = false` slots) into each `.gzl` locally in a single zero-copy pass without unpacking large payloads, uploads missing art, `.gzla`, and `.gzl` blobs in 16 MiB chunks (3 concurrent workers, per-build `upload_token`), submits, and waits up to 10 minutes for read-only server checks. Store art files or downloadable `.gzla` packs missing locally — or whenever `--reuse-art` / `--reuse-assets` is passed — reuse the latest ready release's blobs with 0 B uploaded. |
| `stable [--tag TAG \| --build N]` | Synchronously points the `stable` channel (`gizlets.stable_tag`) at any ready release — the latest ready dev build by default, or any earlier build/tag to roll back — with zero server re-packaging and instant `200 OK`. |
| `status` | Shows `stable_tag`, `previous_stable_tag`, `dev`, `next_build`, the bound repository (for hosted gizlets) and every build, with the error of a failed one. Outside a project (without `--repo`), lists the account's hosted gizlets. |
| `logout` | Forgets the token. |

`gizlet-publish.py` never rewrites `version` in `gizlet.toml` — the developer owns `version = "X.Y.Z"` in `gizlet.toml` directly. A failure prints one line with the server's error code and what to do, and exits non-zero. `GIZLET_API_KEY`, a `gzk_` key the user created with the publish permission under Account → Security → API keys, replaces the token for CI and other scripts; keep it out of the repository. Every request sends `X-Gizlet-Client: script`, so the publish console shows where each build came from.

## Sign in

Run `login` at the first publication, and whenever a command reports `Not signed in` or a rejected credential. Run it in the background or with a timeout of at least 15 minutes, since it waits for the user. Relay the code it prints, in the user's language: "I opened gizlet.io's authorization page in your browser. Check that it shows the code WDJB-MJHT, then click Allow." If the user has no account yet, have them sign up at gizlet.io first, and give them [gizlet.io/create#account](https://gizlet.io/create#account): it shows signing up, confirming the email and choosing the handle, in the user's language. Creating a hosted gizlet needs a verified email or a linked GitHub, X or Discord sign-in. If `login` is interrupted, run it again: it resumes the same code while that is valid. Never ask for the user's password; it is entered only on gizlet.io.

The token can upload builds and switch the stable pointer of the account's gizlets, and nothing else. It expires after 90 days without use, and the user can revoke it in the account's device list.

## Create the hosted gizlet

Agree on the slug with the user, for example the repository's name. It follows GitHub's repository-name rules and is stored in lower case. Complete `id`, `name` and `version` first: the Store's `id` is unique and permanent, and `create` fails with `id_taken` if any gizlet already has it. Run `create SLUG` once, then commit `gizlet.toml` with its new `hosted` line. An account has at most 20 hosted gizlets.

If the project also lives in a GitHub repository and `gh` can edit it, point that repository's Website URL (`homepage`) at the hosted share page, `https://gizlet.io/<owner>/<slug>` (always `gizlet.io`, not a mirror): pass `--homepage https://gizlet.io/<owner>/<slug>` to `gh repo create`, or check `gh repo view OWNER/REPO --json homepageUrl --jq .homepageUrl` and run `gh repo edit OWNER/REPO --homepage https://gizlet.io/<owner>/<slug>` when it is empty or points to an outdated `gizlet.io` path (confirm with the owner before replacing a different non-`gizlet.io` URL).

## Versions and the stable pointer

`gizlet.toml` holds the base release version (`version = "X.Y.Z"`, plain semver with no `-` or `+` suffix). Edit `version` in `gizlet.toml` directly whenever you want to bump it. gizlet.io maintains only a monotonic build counter (`next_build`) and an explicit database pointer (`stable_tag` / `previous_stable_tag`):

| Action | Result |
| --- | --- |
| `upload` | Reserves build `#N` with `version = "<X.Y.Z>-dev.N"`, `tag = "v<X.Y.Z>-dev.N"`. `gizlet-publish.py` patches `manifest.json` + `CHECKSUMS` locally (zero-copy) and uploads the final `.gzl` directly to R2. Once checks pass, it is live on the `dev` channel; the server never alters uploaded bytes. |
| `stable` | Synchronously moves `stable_tag` to any `ready` release (and records the prior tag in `previous_stable_tag`), with zero copying or re-checking. Pass `--tag vX.Y.Z-dev.N` or `--build N` to switch to a specific build or roll back instantly to `previous_stable_tag`. |

A gizlet keeps its newest 2 unpinned dev builds plus both `stable_tag` and `previous_stable_tag` permanently protected from cleanup. For gizlets with [asset slots](desktop-packages.md#shared-asset-packs), `download = false` slots upload 0 B and consume 0 R2 storage; for hosted `download = true` `.gzla` packs (including optional `required = false` DLCs, which have no separate version or channel and belong to the installed app version's manifest hashes), R2 maintains a single-version steady state for asset blobs: 1 copy at rest, temporarily 2 copies while a `dev` build updates assets before promotion (keeping `stable` and `/play/` intact), and immediate GC back to 1 copy when that build is promoted to `stable` (which also clears an outdated `previous_stable_tag` if it depended on the reclaimed assets; code-only updates share the same `.gzla` and keep `previous_stable_tag` rollback intact; if an older installed app tries to fetch a reclaimed optional DLC, the Launcher prompts the user to update the base app first).

## Build and upload

1. Review tracked files for secrets and confirm rights to shipped assets. Complete and review the Store listing as the [Store listing guide](store-listing.md) describes, and fix every error the [project check](../scripts/check-project.py) reports. If the project declares `[[assets.detect]]` rules, verify them locally against real sample directories, files, or `.zip` ROMs with `gizlet-publish.py test-detect <SCAN_PATH>` (or `check-project.py --test-detect <SCAN_PATH>`) before publishing. A hosted project needs no Store CI workflow.
2. If the project declares any downloadable (`download = true`) `[[assets]]` slots ([asset slots](desktop-packages.md#shared-asset-packs), including optional `required = false` DLCs), build each `.gzla` once with `gizlet-publish.py pack-assets` (`download = false` slots are automatically skipped; pass `--json` if your packaging script stamps `assets[]` into each `.gzl`'s `manifest.json`). Projects whose `[[assets]]` are all `download = false` skip `pack-assets` completely and upload 0 B of `.gzla`. On code-only updates where hosted `.gzla` packs did not change, skip `pack-assets` and pass `--reuse-assets` to `upload` — `upload` stamps the server's `resolved_assets` and `schema: 4` or `schema: 5` into each `.gzl` automatically in its zero-copy pass and uploads 0 B of assets.
3. Build a package per declared target and tier, as in the [GitHub route](release-github.md#build-and-release): Gizlet OS (required), the [web package](distribution.md#play-in-the-gizletio-player) for apps unless the README explains why not, and optional Windows or macOS packages if the project declares them, following the [platform guide](desktop-packages.md). `./scripts/dev.sh package TARGET...` writes them to `dist/`. If you include a desktop target this computer cannot build, build it on a host that can and copy its package into `dist/`.
4. Run `upload` (or `upload --reuse-assets` for code-only updates). It needs every `.gzl` that `[[packages]]` declares, plus each `download = true` `.gzla` unless reused from the latest ready release (never `.gzla` for `download = false` slots). Report the build number, tag, platforms and links it prints.

To switch the stable channel when the user asks for one, run `stable` (or `stable --tag TAG` / `stable --build N` to pick a specific ready release or roll back to `previous_stable_tag`). The switch takes effect immediately with `200 OK`.

## Verify and recover

`upload` waits for the checks and fails with the server's error; `stable` updates the channel pointer synchronously. To check again, or after an interrupted run, use `status` or the release's status URL, substituting the actual values. Development releases are installed from the dev channel, stable ones without a channel.

```sh
curl -fsS 'https://gizlet.io/api/v1/gizlets/gizlet.io/OWNER/SLUG/releases/v0.1.0-dev.1'
curl -fsS 'https://gizlet.io/api/v1/gizlets/gizlet.io/OWNER/SLUG/install?target=aarch64-unknown-linux-gnu&tier=lite&channel=dev'
curl -fsS 'https://gizlet.io/api/v1/gizlets/gizlet.io/OWNER/SLUG/install?target=aarch64-unknown-linux-gnu&tier=lite'
```

Require `ready` for the requested tag and check that the install response for its channel points to that tag. Give the user the share page, `https://gizlet.io/OWNER/SLUG`, or the short link: handhelds and the macOS and Windows Launchers install from it once they run a release that supports hosted gizlets, and an app with a web package plays at `https://gizlet.io/play/gizlet.io/OWNER/SLUG`. Report the visibility `status` shows separately from installability.

A failed build stays listed until a newer one is ready: fix the source, rebuild and upload again. Running `upload` again is safe, since it sends only what gizlet.io does not have yet. Each run opens a new build, at most 50 a day. Report the stage and exact error if blocked.

## Mirrors

`gizlet-publish.py` uses `GIZLET_SITE` when it is set, such as `https://gizlet.cc`. Otherwise it uses the site it remembered in `publish.json`; on the first run it tries gizlet.io for 5 seconds and, when that fails, reads the `sites.gizlet.io` TXT record over DNS-over-HTTPS and picks the mirror listed for the user's region, or any listed mirror. It remembers the chosen site and chooses again if that site stops answering. The browser authorization, uploads and printed links use that site, such as `https://gizlet.cc/idy/rocket-snail`, while the key stays `gizlet.io/idy/rocket-snail`. A token works on gizlet.io and every mirror.

## Bind a GitHub repository

When the user also wants pushes to GitHub to upload builds, the user binds the repository in the publish console: the gizlet's page under [gizlet.io/account#gizlets](https://gizlet.io/account#gizlets), or **Developer → My Gizlets** in the desktop Launchers. Agents cannot bind it, since the publish token gets `browser_required`. The user's linked GitHub sign-in needs admin or maintain permission on the repository, a private repository needs the Gizlet GitHub App, and a repository that already publishes a GitHub gizlet cannot be bound.

Once it is bound, add the [hosted CI template](../assets/hosted-ci.yml) as `.github/workflows/hosted-ci.yml`, matching the package jobs to the repository as the [platform guide](desktop-packages.md) describes. Every push to the default branch then uploads a development build through the shared `hosted-build.yml`, which needs `id-token: write`; pull requests only build and test. Switching the stable pointer still happens from this computer (`gizlet-publish.py stable`) or the publish console. Anyone with write access to the repository can change the workflow and so upload builds. Do not add `store-ci.yml` or `store-channels.yml`: a gizlet takes one route. If the bound GitHub repository's Website URL is not yet set to `https://gizlet.io/<owner>/<slug>`, update it with `gh repo edit OWNER/REPO --homepage https://gizlet.io/<owner>/<slug>` (confirm before replacing a different non-`gizlet.io` URL).
