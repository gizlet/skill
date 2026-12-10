# Publish from this computer

A hosted gizlet, `gizlet.io/<owner>/<slug>`, needs only a Gizlet account. You build its packages on this computer and upload them with [gizlet-publish.py](../scripts/gizlet-publish.py); gizlet.io keeps its version numbers. `<owner>` is the handle of the account that creates it and `<slug>` the name chosen then; neither ever changes, and the key stays `gizlet.io/…` even on a mirror. Its page and share link is `https://gizlet.io/<owner>/<slug>`. The [hosted publish API](https://github.com/gizlet/gizlet/blob/main/docs/hosted-publish.md) has the details.

## gizlet-publish.py

Run it from the project directory, the one with `gizlet.toml`, calling the script by its resolved path in this skill, or pass `--project DIR`. It needs Python 3.11 or newer and nothing else. If `python3` is older, use another 3.11 or newer interpreter, such as `uv run --python 3.12 scripts/gizlet-publish.py COMMAND`.

| Command | What it does |
| --- | --- |
| `login` | Starts the browser authorization, prints its URL and code, opens the browser, and waits until the user clicks Allow. Stores a token that can only publish in `~/.config/gizlet/publish.json` (mode 0600), or `%APPDATA%\Gizlet\publish.json` on Windows. |
| `create SLUG` | Creates `gizlet.io/<handle>/SLUG` from `gizlet.toml`'s `id`, `name` and `version`, and writes `hosted = "gizlet.io/<handle>/SLUG"` into `gizlet.toml` as a top-level key. |
| `upload [--dist DIR]` | Takes the newest `.gzl` in `dist/` for each `[[packages]]` entry, read by the `target` and `tier` in its `manifest.json`, so file names do not matter. Opens a build, uploads only what gizlet.io does not have yet, submits it and waits up to 10 minutes for its checks. Prints the tag, the share page and the short link. |
| `stable [--build N]` | Publishes a kept development build as the stable release, the latest one by default, and waits for it. |
| `version X.Y.Z` | Raises the next version. |
| `status` | Shows the next version, the stable and development releases, the bound repository and every kept build, with the error of a failed one. Outside a hosted project, lists the account's hosted gizlets. |
| `logout` | Forgets the token. |

Each command that learns the server's next version writes it into `gizlet.toml`'s `version`; commit that change with the next commit. A failure prints one line with the server's error code and what to do, and exits non-zero. `GIZLET_API_KEY`, a `gzk_` key the user created with the publish permission under Account → Security → API keys, replaces the token for CI and other scripts; keep it out of the repository. Every request sends `X-Gizlet-Client: script`, so the publish console shows where each build came from.

## Sign in

Run `login` at the first publication, and whenever a command reports `Not signed in` or a rejected credential. Run it in the background or with a timeout of at least 15 minutes, since it waits for the user. Relay the code it prints, in the user's language: "I opened gizlet.io's authorization page in your browser. Check that it shows the code WDJB-MJHT, then click Allow." If the user has no account yet, have them sign up at gizlet.io first, and give them [gizlet.io/create#account](https://gizlet.io/create#account): it shows signing up, confirming the email and choosing the handle, in the user's language. Creating a hosted gizlet needs a verified email or a linked GitHub, X or Discord sign-in. If `login` is interrupted, run it again: it resumes the same code while that is valid. Never ask for the user's password; it is entered only on gizlet.io.

The token can upload builds, publish stable releases and change versions of the account's hosted gizlets, and nothing else. It expires after 90 days without use, and the user can revoke it in the account's device list.

## Create the hosted gizlet

Agree on the slug with the user, for example the repository's name. It follows GitHub's repository-name rules and is stored in lower case. Complete `id`, `name` and `version` first: the Store's `id` is unique and permanent, and `create` fails with `id_taken` if any gizlet already has it. Run `create SLUG` once, then commit `gizlet.toml` with its new `hosted` line. An account has at most 20 hosted gizlets.

## Versions

gizlet.io keeps the next version, `X.Y.Z`, and a build counter. The `version` in uploaded files is ignored and rewritten.

| Action | Result |
| --- | --- |
| `upload` | Build N, tagged `v<next>-dev.N`, on the dev channel once its checks pass. The next version stays. |
| `stable` | A kept development build of the next version becomes `v<next>`, unchanged except for its version. Once it is ready, the next version becomes `X.Y.(Z+1)`. |
| `version X.Y.Z` | The next version jumps up, never down: `0.3.0` for a minor release, `1.0.0` for a major one. |

A hosted gizlet keeps its newest 2 stable and 2 development releases. The dev channel installs only the newest development build; the older one stays as a spare that can still become stable. Do not edit `version` in `gizlet.toml` by hand: run `version` when the user wants a new minor or major version.

## Build and upload

1. Review tracked files for secrets and confirm rights to shipped assets. Complete and review the Store listing as the [Store listing guide](store-listing.md) describes, and fix every error the [project check](../scripts/check-project.py) reports. A hosted project needs no Store CI workflow.
2. Build a package per declared target and tier, as in the [GitHub route](release-github.md#build-and-release): Gizlet OS (required), the [web package](distribution.md#play-in-the-gizletio-player) for apps unless the README explains why not, and optional Windows or macOS packages if the project declares them, following the [platform guide](desktop-packages.md). `./scripts/dev.sh package TARGET...` writes them to `dist/`. If you include a desktop target this computer cannot build, build it on a host that can and copy its package into `dist/`.
3. Run `upload`. It needs every package that `[[packages]]` declares. Report the build number, tag, platforms and links it prints.

To publish a stable release when the user asks for one, run `stable`, or `stable --build N` to publish the spare build when the latest one has a problem. A build that is not a kept, ready development build of the next version fails with `not_promotable`; after `version` raised the next version, upload a new build first.

## Verify and recover

`upload` and `stable` wait for the checks and fail with the server's error. To check again, or after an interrupted run, use `status` or the release's status URL, substituting the actual values. Development releases are installed from the dev channel, stable ones without a channel.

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

When the user also wants pushes to GitHub to upload builds, the user binds the repository in the publish console: the GitHub repository page at [gizlet.io/publish](https://gizlet.io/publish), or the Launcher's Publish page. Agents cannot bind it, since the publish token gets `browser_required`. The user's linked GitHub sign-in needs admin or maintain permission on the repository, a private repository needs the Gizlet GitHub App, and a repository that already publishes a GitHub gizlet cannot be bound.

Once it is bound, add the [hosted CI template](../assets/hosted-ci.yml) as `.github/workflows/hosted-ci.yml`, matching the package jobs to the repository as the [platform guide](desktop-packages.md) describes. Every push to the default branch then uploads a development build through the shared `hosted-build.yml`, which needs `id-token: write`; pull requests only build and test. Stable releases and new versions still come from this computer or the publish console. Anyone with write access to the repository can change the workflow and so upload builds. Do not add `store-ci.yml` or `store-channels.yml`: a gizlet takes one route.
