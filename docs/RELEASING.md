# Releasing GitKeeper

The release workflow builds a portable Windows build and publishes it from a tag.

## Prerequisites

- A tagged commit on `main` (the workflow runs on `v*` tags, or manually with
  `workflow_dispatch`).
- `pyproject.toml` version and the tag should match; bump the version on an `upkeep/`
  branch before tagging because `pyproject.toml` is protected.
- `gh` and `opencode` are still runtime prerequisites for reviews, fixes and auth; the
  portable build does not bundle them.

## Build and publish

1. On an `upkeep/` branch, bump `version` in `pyproject.toml` and run `uv lock`: `uv.lock` holds
   GitKeeper's own version too, and every build fails while the two differ. Update the README badge and
   "What's new", and check the docs against what changed. Merge it into `develop`.
2. Run the **Release** workflow by hand on `develop` as a trial. It builds and starts the app and publishes
   nothing.
3. Open a PR from `develop` to `main` and merge it with a **merge commit**. A squash cuts the link between
   the two branches, and the next release PR conflicts. Only the owner can merge into `main`
   (`owner-merges-only`).
4. Tag the merged commit on `main`: `git tag vX.Y.Z && git push origin vX.Y.Z`.
5. The **Release** workflow on `windows-latest`:
   - installs the app, its UI packages and PyInstaller in the exact versions of `uv.lock`;
   - builds `dist/GitKeeper/` from `packaging/gitkeeper.spec`;
   - zips it as `GitKeeper-Windows.zip` and writes `SHA256SUMS.txt`;
   - smoke-launches the exe offscreen with a temporary config and GitHub token;
   - uploads the artifact and creates the GitHub Release on tags.
6. Download the zip from the release, verify the SHA-256, unzip, and run
   `GitKeeper.exe`. When you replace an installed version, close it and copy `%LOCALAPPDATA%\GitKeeper`
   first: an older version can't open a database that a newer one has upgraded.
7. Uninstall by deleting the unzipped folder; delete `%LOCALAPPDATA%\GitKeeper` to
   remove the config and local database.

The build is unsigned. Windows SmartScreen will warn on first launch; publish the
checksum and, when signing is available, sign the executable before the zip step.

## First run and updates

The first launch opens the setup screen and writes `%LOCALAPPDATA%\GitKeeper\config.toml`.
Restart after saving; Settings -> Models shows GitHub CLI / OpenCode status and the
terminal sign-in action. The packaged build has no `.git`, so Settings -> General checks
GitHub Releases and opens the release page; source checkouts keep the fast-forward flow.
Neither update path restarts the app automatically.
