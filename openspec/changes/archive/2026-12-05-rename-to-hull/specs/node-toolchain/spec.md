# Spec Delta

## MODIFIED Requirements

### Requirement: Publish pinned dual-architecture Node.js 24 recipes
The project SHALL publish schema 2 recipes `recipes/node24.x86_64.json` and `recipes/node24.aarch64.json`. Each SHALL pin the matching official `nodejs.org` `24.22.3` Linux `.tar.xz` archive by SHA-256 with `strip_components: 1`, set `path: ["bin"]`, `npm_config_cache=/tmp/npm-cache`, `registries: ["npm"]`, `check: ["node", "--version"]`, and `default: false`, with notes under 300 characters referencing `--hull-mirror add <file>`.

#### Scenario: Both architecture recipes pin Node.js 24.22.3 by SHA-256
- **WHEN** an operator or test inspects `recipes/node24.x86_64.json` and `recipes/node24.aarch64.json`
- **THEN** both conform to sandbox toolchain schema 2, pin `https://nodejs.org/dist/v24.22.3/node-v24.22.3-linux-x64.tar.xz` (SHA-256 `4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb`) and `https://nodejs.org/dist/v24.22.3/node-v24.22.3-linux-arm64.tar.xz` (SHA-256 `6e51a2ada00f0011cc266f65d98922b403d7ad88f809ca2aa615a5fe1ce6e86c`), set `default: false` and `registries: ["npm"]`, and validate under sandbox toolchain policy

#### Scenario: Register the Node.js 24 toolchain
- **WHEN** an operator runs the printed `--hull-toolchain add` command for `node24` with any shared wrapper on `x86_64` or `aarch64`
- **THEN** `/toolchains/node24` is installed, verified offline against the runtime image, listed in `/toolchains/toolchains.md` as non-default, and leaves the runtime image's Node.js 22 first on default `PATH`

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
`README.md` SHALL cover native Linux (`x86_64` and `aarch64`), standalone WSL2, Windows Podman Machine, and macOS Apple Silicon Podman Machine (Model B native terminal workflow, `hull-ref-1+` / `hull-ref-1+`). It SHALL document prerequisites, `build.sh` and `build.ps1`, separate optional npm mirror registration (never from `~`), opt-in `/toolchains/node24/env.sh`, explicit mirror activation, npm lockfile/audit rules, and both smoke tests.

#### Scenario: Operator follows README on Linux, WSL2, Windows, or macOS Apple Silicon
- **WHEN** an operator follows `README.md` for their host platform
- **THEN** they have verified prerequisites, exact `build.sh`/`build.ps1` usage for both `x86_64` and `aarch64`, native macOS terminal registration guidance (`hull-ref-1+` / `hull-ref-1+`, without manual `podman machine ssh`, `$HOME` shared paths, host CA trust, and Podman Machine recreation), separate toolchain and mirror registration commands that pass wrapper location checks, opt-in `env.sh` and explicit mirror activation guidance, removal commands, and session smoke tests
