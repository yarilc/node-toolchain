# Validation record

## Kit documentation update (2026-12-21)

Maintenance update on branch `refresh-kit-docs` (edit commit `8beed62`).
Updated `README.md` and `CHANGELOG.md` to name Hull `v1.2.0` as the published
minimum Hull version providing `/hull-cache` and `/hull-scratch`
(`toolchain-kit-storage`), and replaced stale "Node.js 22" runtime wording with
"the runtime image's own Node.js" across `README.md`, `recipes/node24.*.json`,
`openspec/specs/node-toolchain/spec.md`, `tests/smoke-node.sh`, and
`tests/test_build_sh.py` after Hull `v1.2.0` moved the shared runtime base to
Node.js 24. No upstream pin changed.

### Environment

- Hull session on Linux `aarch64` (Debian 12 runtime image), Python 3.11.2,
  OpenSpec 2.3.0.
- PowerShell checks ran offline in `localhost/powershell:1.0.0` (PowerShell
  7.6.11 LTS, PSScriptAnalyzer 1.25.0).
- ShellCheck 0.12.0 ran offline via `hull-core/tools/shellcheck.sh`
  (`docker.io/koalaman/shellcheck@sha256:f619045892a01fc24fca1f0e496db18fc4f8db6f71bd691d3042ad33bfac6514`,
  `linux/amd64` under emulation).

### Pin status

From "Kit update check (2026-12-21)" at `2026-12-21T16:19Z` in `hull-core`
`docs/validation.md`:

- **Node.js 24 (`v24.24.0`):** kept. `v24.24.0` remains the latest 24.x release
  on `nodejs.org/dist/index.json`.

### Main spec lines updated in place

`openspec/specs/node-toolchain/spec.md`:

- Line 18: "leaves the runtime image's Node.js 22 first on default `PATH`" ->
  "leaves the runtime image's Node.js first on default `PATH`".

### Verification

Unit tests ran in a `Gemini Hydrogen` subagent from a prepared script with its
own scratch directory and log; the report was verified directly against the
log.

| Check | Result |
| --- | --- |
| `python3 -B -m unittest discover -v -s tests -p 'test_*.py'` | Pass: 28 tests, OK |
| `hull-core/setup/toolchains.py validate_recipe` on `recipes/node24.{x86_64,aarch64}.json` | Pass |
| `hull-core/tools/shellcheck.sh` (ShellCheck 0.12.0, warning level) | Pass: 0 findings |
| PSScriptAnalyzer 1.25.0 (warning/error) on `build.ps1` and `tests/build_ps1_tests.ps1` | Pass: 0 findings |
| `tests/build_ps1_tests.ps1` (PowerShell 7.6.11 on Linux) | Pass: 11 passed, 0 failed |
| `openspec validate --all` | Pass: 1 passed, 0 failed (only pre-existing >500-char requirement warnings unchanged from `main`) |
| Reproducible packaging dry-run (`package_kit.py` twice + `sha256sum -c` + `cmp SHA256SUMS`), `--check-version`, `--check-tag` | Pass |
| `legacy-names.py`, CRLF check, `git diff --cached --check`, `privacy.py identity`, `privacy.py staged` | Pass |

### Unavailable in this session

- **Windows PowerShell 5.1 and host `--hull-toolchain add` / offline & mirror smokes:**
  no Windows host or host wrapper CLI in the session.

### Follow-up

- Merged locally into `main`, awaiting push by the user and confirmation of
  hosted CI `verify` on the pushed commit.
- Candidate `v1.1.0` packaging and operator smokes on `x86_64` and `aarch64`
  (covering `move-kit-caches-to-hull-cache` under Hull `v1.2.0`) when the user
  starts the next kit release.

## Release v1.1.0 candidate (2026-12-21)

Release candidate preparation on branch `prepare-v1.1.0` (edit commit
`ddae595`). The previous documentation update on `main` (`9f6d9e7e2d64`)
passed hosted GitHub Actions `ci.yml` (`verify`, run `50848621610`, attempt 1).

### Changes

- Bumped `VERSION` from `1.0.0` to `1.1.0`, promoted `## [Unreleased]` in
  `CHANGELOG.md` to `## [1.1.0] - 2026-12-21` with pinned components, and
  updated `README.md` and `tests/build_ps1_tests.ps1` to `1.1.0`.
- Left `release-smoke.json` unchanged pending operator smoke runs on `x86_64`
  and `aarch64` against the merged candidate commit.

### Verification

Unit tests and metadata/packaging checks ran in a `Gemini Hydrogen` subagent
from a prepared script with its own scratch directory and log; every result
was verified directly against the log.

| Check | Result |
| --- | --- |
| `package_kit.py --check-version`, `--check-tag v1.1.0`, `--extract-notes 1.1.0`, `--report-smoke` | Pass (`node-toolchain 1.1.0`, `v1.1.0`; `--report-smoke` notes `release-smoke.json` does not yet record `1.1.0`) |
| Reproducible packaging dry-run (`v1.1.0` x2 + `sha256sum -c` + `cmp SHA256SUMS`, 9 files) | Pass |
| Host unit tests (`test_build_sh.py` 25, `test_reference_copy.py` 2, `test_release.py` 1) | Pass: 28 tests, OK |
| PSScriptAnalyzer 1.25.0 (0 findings) and `tests/build_ps1_tests.ps1` (PowerShell 7.6.11 on Linux) | Pass: 11 passed, 0 failed |
| `openspec validate --all`, `legacy-names.py`, CRLF check, `git diff --check`, `privacy.py` | Pass |

### Follow-up

- Merged locally into `main`, awaiting push and hosted CI `verify` on the
  candidate commit.
- Operator smoke runs on `x86_64` and `aarch64` (`tests/smoke-node.sh` under
  Hull `v1.2.0`), then record only `release-smoke.json`, push, verify CI, and
  tag `v1.1.0`.
