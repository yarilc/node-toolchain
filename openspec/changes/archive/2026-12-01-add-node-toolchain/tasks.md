# Tasks

## 1. Repository Scaffolding, Dual-Architecture Recipes, and Mirror Profile

- [x] 1.1 Create `.gitignore` and `.gitattributes` enforcing LF line endings for repository text, shell, JSON, Python, Markdown, and PowerShell files; verify `.gitattributes` rules and `git status` reflect only intended files.
- [x] 1.2 Author `recipes/node24.x86_64.json` (`node-v24.22.3-linux-x64.tar.xz`, SHA-256 `4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb`), `recipes/node24.aarch64.json` (`node-v24.22.3-linux-arm64.tar.xz`, SHA-256 `6e51a2ada00f0011cc266f65d98922b403d7ad88f809ca2aa615a5fe1ce6e86c`, both schema 2, `strip_components: 1`, `npm_config_cache=/tmp/npm-cache`, `registries: ["npm"]`, `default: false`, standalone mirror note `<= 300` chars), and `mirrors/npm.json` (schema 1, `id: "registry"`, `https://registry.npmjs.org/`, `probe_path: "ms"`, `default: false`); verify all three validate cleanly against `sandbox-container/setup/toolchains.py`, `setup/mirrors.py`, and `network/mirror_settings.py`.

## 2. Unix Installer (`build.sh`) and Unit Tests

- [x] 2.1 Implement executable `build.sh` supporting `--arch` (auto-detected, normalizing `amd64`/`x64` to `x86_64` and `arm64` to `aarch64`, installing either reviewed recipe), `--recipe-dir`, `--mirror-name`, `--mirror-default`, `--no-register-hint`, and `-h`/`--help`, with root refusal, `trusted()` ancestor validation, `0700` directory creation, atomic `0644` writes, exact-byte default copies, and separate `--container-toolchain add` and optional `--container-mirror add`/`verify` hints (entering `tests/` when the kit's parent contains the output directory); verify syntax with `bash -n build.sh`.
- [x] 2.2 Implement `tests/test_build_sh.py` covering default `x86_64` and `aarch64`/`arm64` installs (`0700`, exact copies of matching `node24` recipe and `npm-mirror-1.json`, no temp files), `--arch` normalization and unsupported-architecture (`riscv64`) refusal, custom `--mirror-name` and `--mirror-default` preserving `probe_path: "ms"`, invalid mirror names, atomic reinstall, inside-kit and unsafe-ancestor refusals, home-directory `tests/` hint switching, `--no-register-hint`, and real cross-validation against `sandbox-container/setup/toolchains.py`, `setup/mirrors.py`, and `network/mirror_settings.py`; verify all tests pass with zero skips in Python 3.12 (`localhost/docgen:1.0.0`) and Rocky Linux 9 Python 3.9 (`c7307cfbcff9`) on a private `0700` tmpfs.

## 3. Windows Installer (`build.ps1`) and PowerShell Test Suite

- [x] 3.1 Implement Windows PowerShell 5.1 and 7 compatible `build.ps1` (`Set-StrictMode -Version 3`, approved PSScriptAnalyzer singular verbs/nouns, dual-arch `x86_64`/`aarch64` selection, drive-letter validation, exact-byte default copy, LF UTF-8 without BOM atomic writes preserving `probe_path` on customization, and separate `Set-Location -LiteralPath` hints) together with `tests/build_ps1_tests.ps1` covering `x86_64`, `aarch64`/`arm64`, customization, atomic reinstall, and negative refusals; verify LF/no-BOM encoding and static PS 5.1 + PSScriptAnalyzer compliance audit.

## 4. Session Smoke Tests and Operator Documentation

- [x] 4.1 Implement executable LF-encoded `tests/smoke-node.sh` (unshadowed runtime `node` check, `/toolchains/node24/env.sh` diagnostic, `v24.22.3` version check, `npm_config_cache=/tmp/npm-cache`, `npm --version`, offline script execution, cleanup trap) and `tests/smoke-npm-mirror.sh` (`npm_config_registry` and `npm_config_audit=false` checks, optional `[package-spec]` default `ms`, isolated-cache `npm install` and `node_modules` resolution check, cleanup trap); verify with `bash -n` and targeted offline/negative shell tests in `tests/test_build_sh.py`.
- [x] 4.2 Write `README.md` covering native Linux (`x86_64` and `aarch64`), standalone WSL2, Windows Podman Machine, and macOS Apple Silicon Podman Machine, prerequisites, `build.sh` and `build.ps1` options, separate optional npm mirror registration (never from `~`), opt-in `/toolchains/node24/env.sh` keeping runtime Node.js 22 unshadowed, explicit mirror activation (`--mirror-default` or `.sandbox-mirrors.json`), npm lockfile/audit/write-rejection semantics, host CA trust for HTTPS archive download, removal commands, and both smoke tests; verify all documented details via `ReadmeTests` in `tests/test_build_sh.py`.

## 5. Cross-Integration and Repository Hygiene Verification

- [x] 5.1 Run end-to-end verification across the kit: confirm LF line endings and absence of UTF-8 BOM on all files, `0755` permissions on `build.sh`, `tests/smoke-node.sh`, and `tests/smoke-npm-mirror.sh`, clean `git diff --check`, clean `python3 -m py_compile tests/test_build_sh.py`, passing `tests/test_build_sh.py` on both Python 3.12 and Rocky Linux 9 Python 3.9, and `openspec validate add-node-toolchain --strict` passing with 0 errors and 0 warnings.

## Workflow follow-up

- On a Windows host (PowerShell 5.1 and PowerShell 7), run `.\tests\build_ps1_tests.ps1` and `sandbox-container/tools/powershell.sh ../node-toolchain`.
- On a real sandbox host (`sandbox-ref-38+`, `x86_64` and/or Apple Silicon `aarch64`), register `node24` and `npm-mirror-1.json` and run `bash tests/smoke-node.sh` (offline session) and `bash tests/smoke-npm-mirror.sh` (mirror session).
- Archive the change with `/openspec-archive-change` after implementation and review complete.
