# Releasing dhad

Releases are published by `.github/workflows/release.yml` with PyPI Trusted
Publishing: GitHub proves its identity to PyPI, so no password or API token is
stored anywhere. Nothing is published unless a version tag is pushed, and the
final PyPI step waits for the maintainer's approval.

## One-time setup (maintainer)

1. **Accounts.** Create accounts on <https://pypi.org> and <https://test.pypi.org>
   (they are separate) and turn on two-factor authentication on both.
2. **Pending publishers.** On each site, go to *Your account → Publishing → Add a
   new pending publisher → GitHub* and enter:

   | Field | PyPI | TestPyPI |
   |---|---|---|
   | PyPI project name | `dhad` | `dhad` |
   | Owner | `dhad-ai` | `dhad-ai` |
   | Repository name | `dhad` | `dhad` |
   | Workflow name | `release.yml` | `release.yml` |
   | Environment name | `pypi` | `testpypi` |

3. **GitHub environments.** In the repo, *Settings → Environments*:
   - create `testpypi` (no rules needed);
   - create `pypi` and add **Required reviewers: yourself**, so every real
     release waits for your click. Optionally restrict it to tags `v*`.

## Each release

1. Update `src/dhad/_version.py`, move the `CHANGELOG.md` entry from
   "unreleased" to today's date (and add its compare link), and update the
   version in the README's Alpha banner. Commit.
2. Run the runtime license check locally (a new release of an extra's
   dependency can fail it):
   `uv build && uv run --no-project python scripts/check_runtime_licenses.py dist/*.whl --extras pdf,tokens,ocr`.
   Make sure CI is green on the commit.
3. Tag and push, with the version from step 1: `git tag vX.Y.Z && git push origin vX.Y.Z`.
4. The workflow builds, checks the tag matches the version, runs the tests and
   the license check, publishes to **TestPyPI**, installs from TestPyPI on Linux, Windows
   and macOS and runs the README quickstart.
5. If all of that is green, GitHub asks you to approve the `pypi` environment.
   Approve, and the same files are published to **PyPI**.
6. Create a GitHub release from the tag with the CHANGELOG entry as notes.

A version number can be published to PyPI only once. If something is wrong
after publishing, release a new version.
