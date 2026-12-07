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

1. Bump `version` in `pyproject.toml` (upkeep branch, PR).
2. Tag the merged commit: `git tag vX.Y.Z && git push origin vX.Y.Z`.
3. The **Release** workflow on `windows-latest`:
   - installs `.[ui]` + PyInstaller;
   - builds `dist/GitKeeper/` from `packaging/gitkeeper.spec`;
   - zips it as `GitKeeper-Windows.zip` and writes `SHA256SUMS.txt`;
   - smoke-launches the exe offscreen with a temporary config and GitHub token;
   - uploads the artifact and creates the GitHub Release on tags.
4. Download the zip from the release, verify the SHA-256, unzip, and run
   `GitKeeper.exe`.
5. Uninstall by deleting the unzipped folder; delete `%LOCALAPPDATA%\GitKeeper` to
   remove the config and local database.

The build is unsigned. Windows SmartScreen will warn on first launch; publish the
checksum and, when signing is available, sign the executable before the zip step.

## First run and updates

The first launch opens the setup screen and writes `%LOCALAPPDATA%\GitKeeper\config.toml`.
Restart after saving; Settings -> Connections shows GitHub CLI / OpenCode status and the
terminal sign-in action. The packaged build has no `.git`, so Settings -> Updates checks
GitHub Releases and opens the release page; source checkouts keep the fast-forward flow.
Neither update path restarts the app automatically.
