# Migrate an existing Gizlet repository

Invocation example

> Update this repository to the latest Gizlet skill conventions and make merges to main run CI and publish to the Gizlet Store.

1. Resolve the current default-branch commit of `https://github.com/gizlet/skill`. Read the skill and use its templates from that same commit. Inspect the current checkout, metadata, tagged releases, target binaries, build commands, branch protections, and CI before deciding what to change.
2. Reconcile the root `gizlet.toml` and generated `manifest.json` with the [current Store specification](https://github.com/gizlet/gizlet/blob/main/docs/gizlet-toml.md). Preserve the app ID, existing target/tier pairs, and the save location. Keep version and tag history intact. Document any change required by target compatibility.
3. Add a missing `README.md`, `AGENTS.md`, or `LICENSE` as the [project setup guide](project-setup.md) describes. Ask the owner before choosing a license, and update existing files rather than replacing them.
4. Standardize the local `run`, `build`, `test`, and `package` commands using the [development guide](development.md). Reuse the repository's build logic and pin the toolchain inputs the project needs.
5. Update the existing release workflow or adapt the [template](../assets/store-ci.yml) into `.github/workflows/store-ci.yml`. Use one publishing path. PRs run tests and package checks. Pushes to `main` after a merge run CI and publish a new `gizlet.toml` version. The same workflow supports a push or manual retry on a matching `v<version>` tag. Reuse a suitable ARM64 runner or adapt the build for a cross-compiler. Preserve existing required checks or coordinate any check-name change with a repository administrator.
6. Run the local commands and compare CI's build inputs with the tested versions. Treat a workflow change that publishes automatically as part of the release plan. If an initial publish is requested and the version is already released, prepare the next agreed version in the same change. When publication is in scope, follow the [release guide](release.md) through the Store check.

Report the skill revision, key changes, local commands and outcomes, GitHub Actions status, and the exact release and visibility if already published.
