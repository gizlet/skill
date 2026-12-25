# Publish to the Gizlet Store

A gizlet reaches the Store by one of two routes. Both share the Store's channels, checks, downloads, mirrors, web player and install links. They differ in where releases come from and who numbers them.

## Find the route

Before the first publication, look at the project:

| The project has | Route | Guide |
| --- | --- | --- |
| A top-level `hosted = "gizlet.io/<owner>/<slug>"` in `gizlet.toml` | From this computer, as a hosted gizlet | [release-local.md](release-local.md) |
| A workflow under `.github/workflows/` that calls `gizlet/.github/.github/workflows/store-channels.yml` | With GitHub | [release-github.md](release-github.md) |
| Neither | Not chosen yet | [Ask the user](#ask-the-user) |

When the project has both, the [project check](../scripts/check-project.py) reports an error. Ask the user which route the gizlet already publishes on and remove the other. A workflow that calls `hosted-build.yml` belongs to the local route.

## Ask the user

When the project has no route, ask the user once before the first publication, in their language, with these two options:

- **Publish from this computer:** only a Gizlet account is needed. I package the app here and upload it; each upload is a development build, and when you say "publish stable", I publish it as the stable release. If you later want pushes to GitHub to make builds too, you can bind the repository in the publish console.
- **Publish with GitHub:** the code lives on GitHub; every push to `main` publishes a development release automatically, and a tag publishes the stable release. It needs a GitHub account.

Recommend publishing from this computer when the user has no GitHub account or `bash scripts/github-ready.sh` does not pass. Tell the user the gizlet keeps the route they choose: the Store registers its `id` on that route, so it cannot move to the other one later.

Record the choice and do not ask again. On the local route, `gizlet-publish.py create` records it by writing `hosted` into `gizlet.toml`; on the GitHub route, the Store CI workflow records it. Until the project has either, keep the choice with the confirmed goal in `README.md` or `AGENTS.md`, so later sessions do not ask again. Then follow [release-local.md](release-local.md) or [release-github.md](release-github.md).

## Prepare the packages

1. Check tracked files for secrets and confirm the project can redistribute the assets it ships. Review the [Store listing](store-listing.md) and [card art](design.md#store-card-art), and run [prepare-art.py](../scripts/prepare-art.py) whenever `icon`, `cover`, or `screenshots` change so `[device]` holds exact-size handheld PNGs.
2. For [asset slots](desktop-packages.md#shared-asset-packs), test any detection rules against representative files with `gizlet-publish.py test-detect SCAN_PATH`. Run `gizlet-publish.py pack-assets` once for downloadable packs unless the upload will reuse them. Local-only slots stay on the player's device.
3. Build each [declared target and tier](desktop-packages.md) with `./scripts/dev.sh package`. Check the packages in `dist/` against `gizlet.toml` with [check-project.py](../scripts/check-project.py) and fix any errors before publishing.

## Verify a release

Use the Store key (`gizlet.io/OWNER/SLUG` or `github.com/OWNER/REPO`) and the exact tag from the upload or workflow. Choose `dev` or `stable` explicitly. A stable release can point to a tag ending in `-dev.N`.

```sh
key='gizlet.io/OWNER/SLUG'
tag='v0.1.0-dev.1'
channel=dev  # dev or stable
base="https://gizlet.io/api/v1/gizlets/$key"
curl -fsS "$base/releases/$tag"
curl -fsS "$base/install?target=aarch64-unknown-linux-gnu&tier=lite&split=2&channel=$channel"
```

1. Check that the release reports `status` as `ready`.
2. Repeat the install query for each target and tier you shipped. Compare `tag` with the expected [channel release](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md#channels). The `dev` channel selects the highest ready version. A target missing from a release can still resolve to an older build.
3. Report visibility (`listed`, `published`, `unpublished` or `blocked`) separately from the install result.

`split=2` requests support for [shared packs and asset slots](desktop-packages.md#shared-asset-packs). Omitting it can cause `409 launcher_upgrade_required` even when the release is ready.
