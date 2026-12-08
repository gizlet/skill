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
