# Design

## Context

See `proposal.md` for motivation and scope. This repository is a greenfield standalone toolchain kit (`LICENSE` and `openspec/` only) aligned with `go-toolchain`, `jvm-toolchain`, and `python-toolchain` for compatibility with `sandbox-container` (`sandbox-ref-38+`) and all sibling agent wrappers.

Four sandbox invariants shape the design:
1. **First-class dual-architecture support (`x86_64` and `aarch64`)**: Unlike kits that currently pin only `x86_64`, Node.js 24 ships reviewed, SHA-256-pinned Linux archives for both `x86_64` (`linux-x64`) and `aarch64` (`linux-arm64`). Both `build.sh` and `build.ps1` auto-detect the host architecture (normalizing `amd64`/`x64` to `x86_64` and `arm64` to `aarch64`) and support explicit `--arch` / `-Arch` selection, making Apple Silicon macOS Podman Machine and ARM64 Linux immediately functional.
2. **Non-default toolchain (`"default": false`)**: The sandbox runtime image ships Node.js 22 for agent tooling. `node24` stays off the default `PATH` and is activated on demand via `. /toolchains/node24/env.sh`. Because `sandbox-container` only auto-selects `registries` for `"default": true` toolchains, activating the `npm` mirror profile requires either `--mirror-default` (`"default": true`) or `.sandbox-mirrors.json` (`{"profiles": ["npm"]}`) in the workspace.
3. **Fast npm mirror probe (`"probe_path": "ms"`)**: Without `probe_path`, `sandbox-container` probes the huge `npm` package metadata document during `--container-mirror verify`. Keeping `"probe_path": "ms"` in `mirrors/npm.json` (and preserving it when `--mirror-name` or `--mirror-default` customizes the profile) keeps `verify` fast and reliable across Python 3.9–3.12.
4. **Strict `trusted()` check on `--container-mirror add`**: On Linux/WSL2/macOS, `sandbox-container/setup/mirrors.py` rejects profile paths whose file or any ancestor directory is group/world-writable (`mode & 0o022 != 0`) or not owned by the caller or root. Both installers validate paths before writing and never mutate sandbox libraries.

## Goals / Non-Goals

**Goals:**
- Ship reviewed, immutable JSON definitions (`recipes/node24.x86_64.json`, `recipes/node24.aarch64.json`, `mirrors/npm.json`) matching sandbox toolchain schema 2 and mirror schema 1.
- Provide zero-build installers `build.sh` (Linux, standalone WSL2, macOS Bash 3.2+ and Python 3.9+) and `build.ps1` (Windows PowerShell 5.1 and 7) with identical flag semantics, dual-arch selection, pre-write validation, atomic writes, LF + UTF-8 no-BOM output, preserved `probe_path` on customization, and separate toolchain/mirror registration hints.
- Provide session smoke tests (`tests/smoke-node.sh`, `tests/smoke-npm-mirror.sh`) and host test suites (`tests/test_build_sh.py`, `tests/build_ps1_tests.ps1`), including cross-validation against `sandbox-container/setup/toolchains.py`, `setup/mirrors.py`, and `network/mirror_settings.py`.

**Non-Goals:**
- Building container images or bundling Node.js tarballs inside this repository.
- Modifying `sandbox-container` or sibling wrappers (Phase 2 handles bundled catalog removal).
- Auto-registering toolchains or mirror profiles from `build.sh` or `build.ps1`.

## Decisions

### 1. Dual-architecture recipes (`node24.x86_64.json` and `node24.aarch64.json`)
- **Choice**: Publish both `recipes/node24.x86_64.json` (`node-v24.22.3-linux-x64.tar.xz`, SHA-256 `4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb`) and `recipes/node24.aarch64.json` (`node-v24.22.3-linux-arm64.tar.xz`, SHA-256 `6e51a2ada00f0011cc266f65d98922b403d7ad88f809ca2aa615a5fe1ce6e86c`). Both install to `<recipe-dir>/node24-24.22.3.json`, set `npm_config_cache=/tmp/npm-cache`, `registries: ["npm"]`, `check: ["node", "--version"]`, `default: false`, and update note 2 to reference `--container-mirror add <file>` (266 chars, under the 300-char limit in `setup/toolchains.py`).
- **Alternatives considered**: Encoding the architecture in the installed filename (`node24-24.22.3-aarch64.json`) — rejected to keep the installed `<tool>-<version>.json` naming consistent across all standalone kits (atomic overwrite handles switching `--arch` cleanly).

### 2. Companion npm mirror profile preserving `probe_path`
- **Choice**: Ship `mirrors/npm.json` with `id: "registry"`, `ecosystem: "npm"`, `base_url: "https://registry.npmjs.org/"`, and `probe_path: "ms"`. When `--mirror-name` and `--mirror-default` remain at defaults, both installers write exact byte copies of `mirrors/npm.json`. When customized, both `build.sh` and `build.ps1` (`Format-MirrorProfileJson`) preserve `probe_path` (and optional `artifact_bases` if an operator adapts the file) with 2-space LF JSON and enforce the 64 KiB `MAX_PROFILE` limit.
- **Alternatives considered**: Omitting `probe_path` when customizing in `build.ps1` (rejected because `--container-mirror verify` would fall back to the multi-megabyte `npm` metadata endpoint).

### 3. Cross-platform `build.sh` and `build.ps1`
- **Choice**: Follow the proven architecture of `python-toolchain`:
  - `build.sh` parses CLI flags in Bash 3.2+, refuses root, and delegates architecture discovery/selection, `trusted()` ancestor validation, JSON validation, `0700` dir creation, `mkstemp` + `0644` + `os.replace` atomic writes, and separate hint printing to `python3 -I`.
  - `build.ps1` maintains PowerShell 5.1 and 7 compatibility (`Set-StrictMode -Version 3`, `@(...)` around JSON arrays, no `??`/ternary/>2-arg `Join-Path`, explicit UTF-8 no-BOM LF writes via `[IO.File]::WriteAllBytes`, atomic `File.Replace`/`File.Move`, PSScriptAnalyzer-clean approved singular verbs/nouns, and `Format-MirrorProfileJson` preserving `probe_path`).
  - Both scripts print a non-default activation reminder when `--mirror-default` / `-MirrorDefault` is not set, and switch registration `cd`/`Set-Location` to `<kit>/tests` whenever the kit's parent contains the output directory.
- **Alternatives considered**: Detecting macOS vs Linux differently in `build.sh` (unnecessary: `os.uname().machine` returns `arm64` on Apple Silicon macOS and `aarch64` on Linux ARM64, both mapping directly to `aarch64`).

### 4. Session smoke tests (`smoke-node.sh` and `smoke-npm-mirror.sh`)
- **Choice**:
  - `tests/smoke-node.sh` verifies before sourcing `env.sh` that `command -v node` (when present) is not under `/toolchains/node24/`, checks `/toolchains/node24/env.sh`, reads the expected version from `recipes/node24.<arch>.json`, sources `env.sh`, verifies `/toolchains/node24/bin/node`, `/toolchains/node24/bin/npm`, `npm_config_cache=/tmp/npm-cache`, `v24.22.3`, `npm --version`, executes a temporary script offline in the workspace, and cleans up on `EXIT`/`INT`/`TERM`.
  - `tests/smoke-npm-mirror.sh` accepts an optional `[package-spec]` (default `ms`), verifies `/toolchains/node24/env.sh`, `npm_config_registry` matching `http://127.0.0.1:18081/mirror/*/`, and `npm_config_audit=false`, creates a temporary workspace dir, runs `npm init -y` and `npm install --cache "$work/cache" --no-audit --no-fund -- "$pkg_spec"`, verifies the installed package resolves under `node_modules` (handling both unscoped `ms@2.1.3` and scoped `@scope/pkg@1.0.0` specs), and cleans up on exit.
- **Alternatives considered**: Running `npm install` without `--cache "$work/cache"` (rejected so the smoke test always performs a clean-cache fetch through the mirror rather than reusing `/tmp/npm-cache`).

## Risks / Trade-offs

- **[macOS Apple Silicon Podman Machine file visibility]** → When running `./build.sh` on macOS host vs inside the `libkrun` Linux guest, `--container-mirror add` requires protected guest paths with `0700` ownership/mode. Mitigation: document clearly in `README.md` how Apple Silicon operators run `./build.sh` cleanly on macOS / guest paths outside the effective workspace.
- **[Non-default toolchain mirror activation confusion]** → Because `node24` has `"default": false`, registering `npm-mirror-1.json` does not auto-enable `npm_config_registry` in mirror sessions. Mitigation: highlight `.sandbox-mirrors.json` and `--mirror-default` / `-MirrorDefault` in `README.md`, installer hints, and `tests/smoke-npm-mirror.sh` error messages.
- **[Lockfiles referencing unapproved URLs or audit POSTs]** → npm mirror mode rejects write requests (HTTP 403) and rewrites tarballs only from approved prefixes. Mitigation: document lockfile regeneration and `npm_config_audit=false` in `README.md`.
- **[Windows PowerShell 5.1/7 execution unavailable in this Linux container]** → Mitigation: keep `build.ps1` and `tests/build_ps1_tests.ps1` strictly aligned with PS 5.1 syntax and PSScriptAnalyzer rules, verify with static audit, and track real Windows host execution in `tasks.md` follow-up.
