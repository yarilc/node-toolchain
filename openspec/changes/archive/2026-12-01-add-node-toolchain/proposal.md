# Proposal

## Why

The `node24` toolchain recipes (`x86_64` and `aarch64`) and the companion `npm` dependency mirror profile are currently bundled inside `sandbox-container`, coupling Node.js release pins and npm mirror guidance to the core sandbox repository. Extracting them into this standalone `node-toolchain` kit aligns Node.js with the other standalone toolchain repositories, enables independent Node.js updates across both `x86_64` and `aarch64` (including Apple Silicon macOS), and keeps toolchain installation separate from network-egress mirror approval.

## What Changes

- Publish reviewed schema 2 Node.js 24 recipes for both supported Linux architectures: `recipes/node24.x86_64.json` (`node-v24.22.3-linux-x64.tar.xz`, SHA-256 `4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb`) and `recipes/node24.aarch64.json` (`node-v24.22.3-linux-arm64.tar.xz`, SHA-256 `6e51a2ada00f0011cc266f65d98922b403d7ad88f809ca2aa615a5fe1ce6e86c`). Both set `"default": false` so the runtime image's Node.js 22 stays first on `PATH`, set `npm_config_cache=/tmp/npm-cache`, declare `registries: ["npm"]`, and update their mirror note for standalone file-path registration.
- Publish the companion schema 1 npm dependency mirror profile at `mirrors/npm.json` (`name: "npm"`, `revision: "1"`, `default: false`, `id: "registry"`, `ecosystem: "npm"`, `base_url: "https://registry.npmjs.org/"`, `probe_path: "ms"`), with no LAN exceptions or credentials.
- Add zero-build host installer scripts `build.sh` (Linux, standalone WSL2, macOS including Apple Silicon `arm64 -> aarch64`) and `build.ps1` (Windows PowerShell 5.1 and 7) that install the architecture-matched `node24` recipe and companion npm mirror profile atomically outside the kit (`0700` + `trusted()` ancestor checks on Unix, local drive-letter checks on Windows) and print two separate registration blocks: `--container-toolchain add` and optional `--container-mirror add` plus `--container-mirror verify`.
- Add `README.md` covering native Linux (`x86_64` and `aarch64`), standalone WSL2, Windows Podman Machine, and macOS Apple Silicon Podman Machine, including opt-in `/toolchains/node24/env.sh` usage keeping runtime Node.js 22 unshadowed, explicit mirror selection (`--mirror-default` or `.sandbox-mirrors.json`) required because `node24` is non-default, lockfile/write-rejection semantics, and both smoke tests.
- Add offline session smoke test (`tests/smoke-node.sh`), npm mirror session smoke test (`tests/smoke-npm-mirror.sh`), host installer test suites (`tests/test_build_sh.py` and `tests/build_ps1_tests.ps1`), and repository configuration (`.gitignore`, `.gitattributes`).

## Capabilities

### New Capabilities
- `node-toolchain`: Standalone dual-architecture (`x86_64` and `aarch64`) Node.js 24 sandbox toolchain recipes, companion npm dependency mirror profile, cross-platform zero-build host installers, operator documentation, and offline/mirror verification suites.

### Modified Capabilities

## Impact

- New files are scoped exclusively to the `node-toolchain` repository; `sandbox-container` and sibling wrappers are not modified by this change (removal of the bundled catalog entries from `sandbox-container` is tracked as a separate later phase).
- Works with all shared sandbox wrappers (`sandbox-container`, `claude-container`, `codex-container`, `opencode-container`, `pi-container`, `antigravity-container`) supporting toolchain schema 2 and dependency mirror schema 1 via file-path `--container-toolchain add` and `--container-mirror add`, on both `x86_64` and `aarch64` Linux targets.
- Neither `build.sh` nor `build.ps1` requires Podman or network access; `--container-toolchain add` downloads and SHA-256-verifies the pinned `nodejs.org` HTTPS archive on demand during registration.
