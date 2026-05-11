# Releasing

This is the runbook for cutting a new `cursor-chat-export` release.
The release pipeline is fully tag-driven: pushing a `vX.Y.Z` tag to
GitHub builds the wheel, sdist, and `.deb` and attaches them to a
GitHub Release. There are no manual upload steps.

If you only want the short version, jump to
[Release checklist](#release-checklist).

## Versioning policy

We follow [Semantic Versioning 2.0.0](https://semver.org/), with one
project-specific addendum about the `0.x` series.

`MAJOR.MINOR.PATCH` means:

| Bump   | When                                                                 | Examples                                                      |
| ------ | -------------------------------------------------------------------- | ------------------------------------------------------------- |
| MAJOR  | Backwards-incompatible change to a public surface.                   | Removing a CLI flag, renaming an env var, breaking the TOML config schema, dropping a Python version, changing the on-disk output layout in a way that would invalidate an existing archive. |
| MINOR  | Backwards-compatible new feature or behaviour change.                | New CLI flag, new config key, new output file, new source type, new install method. |
| PATCH  | Backwards-compatible bug fix or internal-only change.                | Crash fix, Markdown rendering tweak, packaging fix, dependency bump that doesn't change behaviour, doc-only change that ships in a release. |

### `0.x` rule

While we are pre-1.0 (`0.MINOR.PATCH`), the public surface is allowed
to shift more freely:

- **A breaking change bumps MINOR**, not MAJOR. So `0.1.x → 0.2.0` is
  the right move when you remove a flag during the pre-1.0 period.
- PATCH still means "no behaviour change for existing users".
- Cutting `1.0.0` is the moment we promise stability on the CLI flags,
  the config schema, and the on-disk output layout. Don't tag `1.0.0`
  on a whim; it's a one-way door.

### Tag naming

- Release tags **must** start with a lowercase `v`: `v0.2.0`, `v1.0.0`.
  The release workflow only fires on `v*.*.*`.
- Pre-releases use SemVer pre-release identifiers separated by a dash:
  `v0.2.0-rc.1`, `v0.2.0-beta.1`, `v0.2.0-alpha.1`.
  GitHub will mark them as "Pre-release" automatically based on the
  `-` segment.
- Never reuse or move a tag once it's pushed. If a release is broken,
  cut a new PATCH (`v0.2.1`) — see [Hotfixes](#hotfixes).

### What does **not** get a version bump

- Edits to `README.md`, `RELEASING.md`, `examples/`, or any other file
  that doesn't end up in the wheel or `.deb`. Land those on `main`
  whenever you like; they ride along on the next real release.
- CI-only tweaks (`.github/workflows/`, `.pre-commit-config.yaml`).

## The three version locations

This is the part most likely to bite you. The version string lives in
**three** places, and the release workflow's first step verifies they
all describe the pushed tag:

| File                                       | What to change                                                                  |
| ------------------------------------------ | ------------------------------------------------------------------------------- |
| `pyproject.toml`                           | `[project] version = "X.Y.Z"`                                                   |
| `src/cursor_chat_export/__init__.py`       | `__version__ = "X.Y.Z"`                                                         |
| `debian/changelog`                         | A new top entry: `cursor-chat-export (X.Y.Z-1) unstable; urgency=medium`        |

Notes:

- The `-1` suffix in `debian/changelog` is the **Debian revision** of
  the upstream version. Keep it at `-1` for normal releases. Only bump
  it (e.g. `-2`) if you re-build the same upstream `X.Y.Z` purely to
  fix a packaging issue, which we currently never do — we'd cut a new
  PATCH instead.
- `debian/changelog` entries are reverse-chronological (newest at the
  top). Use `dch -v X.Y.Z-1 "..."` if you have `devscripts` installed,
  or just edit the file by hand. The trailer line must follow the
  exact format `-- Name <email>  Day, DD Mon YYYY HH:MM:SS +ZZZZ`.

For final releases these strings are identical (`0.2.0` everywhere).
For pre-releases, use each ecosystem's native spelling; the workflow
normalizes those forms before comparing them. If any of the three
disagrees with the tag, the release workflow's "Verify tag matches
package version" step fails before any artifact is built.

## Pre-flight: one-time setup

Before the very first release ever:

1. Add the GitHub remote and push `main`:
   ```bash
   git remote add origin git@github.com:<owner>/cursor-chat-export.git
   git push -u origin main
   ```
2. Confirm the `Source` and `Issues` URLs in `pyproject.toml` and the
   `Homepage` in `debian/control` point at the real GitHub URL (they
   currently say `yourname/`).
3. (Optional, recommended) In GitHub → Settings → Actions → General,
   set "Workflow permissions" to "Read and write" so
   `softprops/action-gh-release` can create the Release.

## Release checklist

Run this from a clean checkout of `main`.

1. **Pick the new version** using [the policy above](#versioning-policy).
   Call it `X.Y.Z` for the rest of this checklist.

2. **Make sure `main` is green** locally and on CI:
   ```bash
   make ci          # lint + typecheck + smoke test
   git pull --ff-only origin main
   ```

3. **Bump the three version files** in a single commit:
   - `pyproject.toml` → `version = "X.Y.Z"`
   - `src/cursor_chat_export/__init__.py` → `__version__ = "X.Y.Z"`
   - `debian/changelog` → prepend a new entry, e.g.
     ```
     cursor-chat-export (X.Y.Z-1) unstable; urgency=medium

       * Short bullet list of user-visible changes.

      -- Your Name <you@example.com>  Mon, 11 May 2026 16:00:00 +0800
     ```
   ```bash
   git add pyproject.toml src/cursor_chat_export/__init__.py debian/changelog
   git commit -m "chore(release): X.Y.Z"
   ```

4. **Tag and push**:
   ```bash
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin main
   git push origin vX.Y.Z
   ```

5. **Watch the release workflow** under the "Actions" tab. It will:
   - verify the three version files match the tag,
   - build the wheel + sdist with `python -m build`,
   - validate them with `twine check`,
   - build the `.deb` with `dpkg-buildpackage -us -uc -b`,
   - fail if any expected artifact is missing,
   - create a GitHub Release named after the tag with auto-generated
     release notes and the wheel / sdist / `.deb` / `.changes` /
     `.buildinfo` files attached.

6. **Verify the published artifacts**:
   - The Release page shows `cursor_chat_export-X.Y.Z-py3-none-any.whl`,
     `cursor_chat_export-X.Y.Z.tar.gz`, and
     `cursor-chat-export_X.Y.Z-1_all.deb`.
   - Smoke-test the wheel in a fresh venv:
     ```bash
     python -m venv /tmp/cce-verify && source /tmp/cce-verify/bin/activate
     pip install https://github.com/<owner>/cursor-chat-export/releases/download/vX.Y.Z/cursor_chat_export-X.Y.Z-py3-none-any.whl
     cursor-chat-export --version   # must print X.Y.Z
     ```

That's the whole loop.

## Pre-releases

Use a pre-release when you want to share a candidate without
promising it works:

```bash
# Source files carry the full pre-release version, including the
# pre-release suffix in each packaging format.
# pyproject.toml          -> version = "0.2.0rc1"  (PEP 440 form)
# __init__.py             -> __version__ = "0.2.0rc1"
# debian/changelog        -> cursor-chat-export (0.2.0~rc1-1) unstable; ...
git tag -a v0.2.0-rc.1 -m "v0.2.0-rc.1"
git push origin v0.2.0-rc.1
```

Two wrinkles to be aware of:

- **PEP 440 vs SemVer.** Python packaging (`pyproject.toml`) uses PEP
  440, where pre-releases are written `0.2.0rc1` (no dash). SemVer (the
  git tag) uses `0.2.0-rc.1`. Debian uses `~` so that `0.2.0~rc1` sorts
  *before* `0.2.0`. The release workflow normalizes these equivalent
  forms before comparing them.
- GitHub auto-detects `-rc.`/`-beta.`/`-alpha.` tags and marks the
  Release as "Pre-release". Set `prerelease: true` explicitly in
  `release.yml` if you want to override that.

## Hotfixes

A hotfix is a PATCH release that ships from a tag, not from the tip of
`main`, because `main` already contains work you don't want to ship
yet.

1. Branch from the broken tag:
   ```bash
   git checkout -b hotfix/X.Y.Z+1 vX.Y.Z
   ```
2. Cherry-pick or write the fix. Keep the diff minimal.
3. Bump the three version files to `X.Y.(Z+1)` in a `chore(release):`
   commit.
4. Tag `vX.Y.(Z+1)` and push the tag. The release workflow does the
   rest.
5. Open a PR to merge the hotfix branch back into `main` so the fix
   isn't lost.

## Rolling back a bad release

You **cannot** safely re-tag `vX.Y.Z` once it's been published — pip
caches, distro mirrors, and downstream pinning all assume tags are
immutable. Instead:

1. On the GitHub Release page, click "Edit" → check "Set as a
   pre-release" (or delete the Release entirely if it just went out
   minutes ago and nobody could have installed it yet).
2. Cut a fresh PATCH (`vX.Y.(Z+1)`) following the
   [hotfix flow](#hotfixes) with the fix.
3. Add a one-line note to the new Release explaining that it
   supersedes `vX.Y.Z`.

## Release notes

The release workflow uses `softprops/action-gh-release` with
`generate_release_notes: true`, so GitHub auto-fills the body from
merged PRs and commits since the previous tag. To shape that output:

- Write commit subjects in the imperative ("Add `--max-text` flag",
  not "added flag"). The Conventional Commits prefixes (`feat:`,
  `fix:`, `chore:`, `ci:`, `docs:`) are not required, but if you use
  them GitHub will group the notes by type.
- Squash-merge PRs so each user-visible change becomes exactly one
  bullet in the release notes.

If you ever want curated, hand-written release notes, add a
`CHANGELOG.md` and pass its rendered body through the
`body_path:` input of `action-gh-release`. We don't maintain one
today on purpose — auto-generated notes have been good enough for a
project this size.

## Appendix: what the release workflow actually does

`.github/workflows/release.yml` has two jobs:

- **`build`** — runs on `push` to a `v*.*.*` tag (or manual
  `workflow_dispatch`). It checks the tag against the three version
  files, builds wheel + sdist + `.deb`, validates them, verifies every
  expected file exists, and uploads everything as a `release-artifacts`
  artifact.
- **`publish`** — runs only when triggered by a tag. It downloads the
  `release-artifacts` bundle and creates / updates the GitHub Release
  with auto-generated notes and every file attached.

If you ever need to dry-run the build half without publishing, use the
"Run workflow" button on the Actions page (`workflow_dispatch`) — it
skips the tag check and the publish job.
