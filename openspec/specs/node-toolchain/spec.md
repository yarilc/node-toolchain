# node-toolchain Specification

## Purpose

Provides standalone, reproducible dual-architecture (`x86_64` and `aarch64`) Node.js 24 toolchain recipes and a companion npm dependency mirror profile for the shared sandbox toolchain and mirror libraries.

## Requirements

### Requirement: Publish pinned dual-architecture Node.js 24 recipes
The project SHALL publish schema 2 recipes `recipes/node24.x86_64.json` and `recipes/node24.aarch64.json`. Each SHALL pin the matching official `nodejs.org` `24.24.0` Linux `.tar.xz` archive by SHA-256 with `strip_components: 1`, set `path: ["bin"]`, `npm_config_cache=/hull-cache/npm`, `registries: ["npm"]`, `check: ["node", "--version"]`, and `default: false`, with notes under 300 characters referencing `--hull-mirror add <file>`.

#### Scenario: Both architecture recipes pin Node.js 24.24.0 by SHA-256
- **WHEN** an operator or test inspects `recipes/node24.x86_64.json` and `recipes/node24.aarch64.json`
- **THEN** both conform to sandbox toolchain schema 2, pin `https://nodejs.org/dist/v24.24.0/node-v24.24.0-linux-x64.tar.xz` (SHA-256 `e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17`) and `https://nodejs.org/dist/v24.24.0/node-v24.24.0-linux-arm64.tar.xz` (SHA-256 `1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31`), set `default: false` and `registries: ["npm"]`, and validate under sandbox toolchain policy

#### Scenario: Register the Node.js 24 toolchain
- **WHEN** an operator runs the printed `--hull-toolchain add` command for `node24` with any shared wrapper on `x86_64` or `aarch64`
- **THEN** `/toolchains/node24` is installed, verified offline against the runtime image, listed in `/toolchains/toolchains.md` as non-default, and leaves the runtime image's Node.js 22 first on default `PATH`

### Requirement: Publish a companion npm mirror profile
The project SHALL ship `mirrors/npm.json` conforming to sandbox mirror schema 1 with `name: "npm"`, `revision: "1"`, `default: false`, and one npm upstream (`id: "registry"`, `ecosystem: "npm"`, `base_url: "https://registry.npmjs.org/"`, `probe_path: "ms"`). The profile SHALL declare no LAN `addresses` or credentials.

#### Scenario: Inspect the bundled npm mirror profile
- **WHEN** an operator or test loads `mirrors/npm.json`
- **THEN** it validates under sandbox mirror policy with `default: false`, `base_url: "https://registry.npmjs.org/"`, and `probe_path: "ms"`

### Requirement: Install architecture-matched recipe and mirror profile outside the kit
`build.sh` (Linux, standalone WSL2, macOS) and `build.ps1` (Windows PowerShell 5.1 and 7) SHALL install the architecture-matched `node24` recipe (`x86_64` or `aarch64`) and npm mirror profile without calling Podman or building images. Each SHALL support `--arch`/`-Arch` (auto-detected, normalizing `amd64`/`x64` and `arm64`), `--recipe-dir`/`-RecipeDir`, optional `--mirror-name`/`-MirrorName` and `--mirror-default`/`-MirrorDefault`, and `0700` directory permissions on Unix.

#### Scenario: Default install on Linux or WSL2 x86_64
- **WHEN** a non-root operator runs `./build.sh` on `x86_64` with `XDG_CONFIG_HOME` unset
- **THEN** `~/.config/node-toolchain` exists with mode `0700`, holds exact byte copies of `recipes/node24.x86_64.json` as `node24-24.24.0.json` and `mirrors/npm.json` as `npm-mirror-1.json`, and leaves no temporary files behind

#### Scenario: ARM64 install on macOS Apple Silicon or ARM64 Linux
- **WHEN** a non-root operator runs `./build.sh --arch arm64` (or auto-detected on `arm64`/`aarch64`)
- **THEN** `node24-24.24.0.json` holds exact bytes of `recipes/node24.aarch64.json` alongside `npm-mirror-1.json`

#### Scenario: Default install on Windows
- **WHEN** an operator runs `.\build.ps1` on `x86_64` or `aarch64` from Windows PowerShell 5.1 or PowerShell 7 with the kit on a local drive
- **THEN** `%LOCALAPPDATA%\node-toolchain` holds the architecture-matched `node24-24.24.0.json` and `npm-mirror-1.json` (LF, UTF-8 without BOM) without using the Podman machine

#### Scenario: Custom mirror name and default flag
- **WHEN** an operator passes `--mirror-name corporate-npm --mirror-default` (or PowerShell equivalents)
- **THEN** `corporate-npm-mirror-1.json` is written atomically with `"name": "corporate-npm"`, `"default": true`, and preserved `"probe_path": "ms"`, while invalid mirror names fail before writing any file

#### Scenario: Atomic reinstall of the same versions
- **WHEN** the installed files already exist and the operator reruns `build.sh` or `build.ps1`
- **THEN** both files are replaced atomically so readers never observe a partial file

#### Scenario: Unsupported architecture or unsafe path refused
- **WHEN** an unsupported architecture is requested (for example `--arch riscv64`), `--recipe-dir`/`-RecipeDir` is inside the kit, `build.sh` runs as root or under a group/world-writable ancestor, or `build.ps1` uses a non-drive-letter path
- **THEN** the script exits nonzero before creating or modifying any file and reports an actionable diagnostic

### Requirement: Print separate toolchain and mirror registration commands
Unless `--no-register-hint`/`-NoRegisterHint` is given, each script SHALL print both installed file paths and shell-quoted registration commands from the kit directory (or `tests/` when the kit's parent contains the output directory): first `--hull-toolchain add` for `node24`, and separately optional `--hull-mirror add` and `verify` commands for the npm mirror profile. Neither script SHALL mutate sandbox libraries.

#### Scenario: Printed commands on Linux, WSL2, or macOS
- **WHEN** `./build.sh` succeeds with the kit at `~/kits/node-toolchain`
- **THEN** stdout prints `cd <kit> && hull-core --hull-toolchain add <node24>`, followed separately by `cd <kit> && hull-core --hull-mirror add <mirror-profile>` and `hull-core --hull-mirror verify npm`

#### Scenario: Kit cloned directly in the home directory
- **WHEN** the kit's parent directory contains the output directory (for example `~/node-toolchain` or `C:\Users\me\node-toolchain` with the default recipe directory)
- **THEN** every printed registration command enters the kit's `tests` directory so both `--hull-toolchain add` and `--hull-mirror add` pass the wrappers' writable-mount check even with worktree scope enabled

#### Scenario: Printed commands on Windows
- **WHEN** `.\build.ps1` succeeds
- **THEN** stdout prints PowerShell commands using `Set-Location -LiteralPath '...'` and single-quoted Windows paths (with apostrophes doubled) for `node24`, and separately for optional `--hull-mirror add` and `verify`

#### Scenario: Registration hint suppressed or script failed
- **WHEN** `--no-register-hint`/`-NoRegisterHint` is passed or either script exits nonzero
- **THEN** no registration command is printed

### Requirement: Document operator workflows across host platforms
`README.md` SHALL cover native Linux (`x86_64` and `aarch64`), standalone WSL2, Windows Podman Machine, and macOS Apple Silicon Podman Machine (Model B native terminal workflow). It SHALL document prerequisites, including the Hull release it needs (sessions that set `HULL_CACHE_DIR=/hull-cache` and `HULL_SCRATCH_DIR=/hull-scratch`, without naming a `hull-ref-N` tag) and where npm keeps its cache, `build.sh` and `build.ps1`, separate optional npm mirror registration (never from `~`), opt-in `/toolchains/node24/env.sh`, explicit mirror activation, npm lockfile/audit rules, and both smoke tests.

#### Scenario: Operator follows README on Linux, WSL2, Windows, or macOS Apple Silicon
- **WHEN** an operator follows `README.md` for their host platform
- **THEN** they have verified prerequisites, exact `build.sh`/`build.ps1` usage for both `x86_64` and `aarch64`, native macOS terminal registration guidance (without manual `podman machine ssh`, `$HOME` shared paths, host CA trust, and Podman Machine recreation), separate toolchain and mirror registration commands that pass wrapper location checks, opt-in `env.sh` and explicit mirror activation guidance, removal commands, and session smoke tests

### Requirement: Verify Node.js offline and npm mirror in a session
The project SHALL provide LF-encoded `tests/smoke-node.sh` and `tests/smoke-npm-mirror.sh`. Both SHALL first require `HULL_CACHE_DIR=/hull-cache` and `HULL_SCRATCH_DIR=/hull-scratch`. `tests/smoke-node.sh` SHALL verify unshadowed runtime `node`, `/toolchains/node24/env.sh`, pinned version, `npm_config_cache`, `npm --version`, and offline script execution, cleaning up on exit. `tests/smoke-npm-mirror.sh` SHALL verify `npm_config_registry`, `npm_config_audit=false`, and `npm install` through the local mirror using an isolated cache.

#### Scenario: Offline Node.js smoke test passes
- **WHEN** a developer runs `bash tests/smoke-node.sh` inside an offline sandbox session with `node24` registered
- **THEN** it verifies `node` is not under `/toolchains/node24` before sourcing `env.sh`, sources `/toolchains/node24/env.sh`, verifies `v24.24.0`, `npm_config_cache=/hull-cache/npm`, `npm --version`, runs a temporary JavaScript file offline, exits `0`, and removes its temporary directory

#### Scenario: Offline smoke test reports missing toolchain
- **WHEN** `bash tests/smoke-node.sh` runs in a session where `/toolchains/node24/env.sh` is absent
- **THEN** it exits nonzero naming `node24` with a diagnostic pointing to `README.md` and leaves no temporary directory behind

#### Scenario: Smoke test in a session of an older Hull
- **WHEN** `bash tests/smoke-node.sh` or `bash tests/smoke-npm-mirror.sh` runs in a session without `HULL_CACHE_DIR=/hull-cache` or `HULL_SCRATCH_DIR=/hull-scratch`
- **THEN** it exits nonzero before using the toolchain, with a message naming both variables and the README prerequisites, and leaves no file behind

#### Scenario: Mirror smoke test installs an npm package
- **WHEN** a developer runs `bash tests/smoke-npm-mirror.sh [package-spec]` in a `mirror` or `provider` session with an active npm mirror profile
- **THEN** it verifies `npm_config_registry` targets `http://127.0.0.1:18081/mirror/.../` and `npm_config_audit=false`, installs the requested package (default `ms`) into a temporary workspace directory with an isolated cache, verifies the installed package resolves under `node_modules`, exits `0`, and removes its temporary directory
