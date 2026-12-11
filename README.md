# node-toolchain

A zero-build Node.js 24 toolchain kit providing dual-architecture (`x86_64` and `aarch64`) Node.js `24.24.0` recipes and the companion npm dependency mirror profile for the sandbox toolchain and mirror libraries (`hull-core` and its sibling wrappers).

Both recipes pin the official `nodejs.org` Linux `.tar.xz` archives by SHA-256 (`e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17` for `x86_64` and `1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31` for `aarch64`) without building any image on the host. Each sets `"default": false` so the runtime image's own Node.js 22 remains unshadowed on default `PATH`, configures `npm_config_cache=/tmp/npm-cache`, and declares `"registries": ["npm"]`.

## Architecture status

| Target Linux architecture | Recipe | Status |
| --- | --- | --- |
| `x86_64` (`amd64`) | `recipes/node24.x86_64.json` | Reviewed and pinned (`24.24.0`) |
| `aarch64` (`arm64`) | `recipes/node24.aarch64.json` | Reviewed and pinned (`24.24.0`) |

`build.sh` and `build.ps1` auto-detect the host architecture (normalizing `amd64`/`x64` to `x86_64` and `arm64` to `aarch64`) and accept `--arch` / `-Arch`. Unsupported architectures (such as `riscv64`) fail cleanly before writing anything and list `aarch64, x86_64` as available.

## Operators

Every sandbox wrapper (`hull-core`, `hull-amber`, `hull-jade`, `hull-slate`, `hull-quartz`, or `hull-cobalt`) shares one host toolchain library (`~/.local/share/hull-toolchains`) and one host mirror library (`~/.local/share/hull-mirrors`).

`build.sh` (Linux, standalone WSL2, macOS) and `build.ps1` (Windows PowerShell 5.1 and 7) install the architecture-matched `node24-24.24.0.json` and `npm-mirror-1.json` outside every session-writable workspace and never mutate either sandbox library directly. **Toolchain registration and mirror registration are separate operator decisions:**

1. Register `node24-24.24.0.json` with `--hull-toolchain add`.
2. *(Optional)* Register `npm-mirror-1.json` with `--hull-mirror add` if you want `mirror` or `provider` sessions to download packages from the public npm registry (`https://registry.npmjs.org/`).

**Keep this kit and its output directory outside every sandbox workspace, and do not run `add` from your home directory (`~`).** Both `--hull-toolchain add` and `--hull-mirror add` refuse files inside the directory they run from (or inside its parent when setup saved the worktree scope). Always run the commands as printed by `build.sh` or `build.ps1`.

### Linux and WSL2

Use this workflow on a native Linux host (`x86_64` or `aarch64`) or inside a standalone WSL2 Linux distribution (for example Ubuntu in WSL2) that runs its own rootless Podman engine and Linux sandbox wrapper. If you run the sandbox from Windows PowerShell with Podman Desktop's WSL-backed Podman Machine instead, follow [Windows (Podman Machine)](#windows-podman-machine).

Prerequisites:
- rootless Podman running as your own non-root user:
  ```bash
  podman info --format '{{.Host.Security.Rootless}}'   # must print: true
  ```
- a configured sandbox wrapper (`--hull-setup`; `hull-ref-1+`, `hull-ref-1+` recommended for dependency mirrors);
- Python 3 (also required by the sandbox wrappers);
- on standalone WSL2, keep this checkout and the recipe directory on the native WSL2 Linux filesystem (`~/...`, `~/.config/...`) rather than under `/mnt/c` (`drvfs`);
- HTTPS access to `nodejs.org` during toolchain registration only so `--hull-toolchain add` can fetch and SHA-256-verify the pinned Node.js archive (behind a TLS-intercepting proxy, enable host CA trust in `--hull-setup`);
- for `--hull-mirror add`, every ancestor directory of `--recipe-dir` must belong to your user or `root` and must not be writable by group or others (`chmod 700 ~/.config` if your distribution created `~/.config` with `0775`).

Install the Node.js 24 recipe and npm mirror profile:

```bash
git clone https://github.com/yarilc/node-toolchain.git ~/kits/node-toolchain
cd ~/kits/node-toolchain
./build.sh
```

Useful options for `build.sh`:
- `--arch x86_64|aarch64`: override architecture auto-detection (`amd64`/`x64` and `arm64` are normalized).
- `--recipe-dir DIR`: write files to another private directory outside the kit (default: `${XDG_CONFIG_HOME:-$HOME/.config}/node-toolchain`, created with mode `0700`).
- `--mirror-name NAME`: override the installed mirror profile name (default: `npm`, matching `"registries": ["npm"]` in `node24`).
- `--mirror-default`: set `"default": true` on the installed mirror profile (default: `false`; recommended if you want npm active in every `mirror`/`provider` session without a per-workspace `.hull-mirrors.json`).
- `--no-register-hint`: omit installed paths and registration commands from stdout.

With the clone in `~/kits/node-toolchain`, `build.sh` prints separate toolchain and optional mirror commands:

```bash
cd /home/me/kits/node-toolchain && hull-core --hull-toolchain add /home/me/.config/node-toolchain/node24-24.24.0.json

# Optional (only if you want npm downloads in mirror or provider mode):
cd /home/me/kits/node-toolchain && hull-core --hull-mirror add /home/me/.config/node-toolchain/npm-mirror-1.json
hull-core --hull-mirror verify npm
```

Any wrapper works in place of `hull-core`. If the kit is cloned directly inside `~` (`~/node-toolchain`), `build.sh` automatically prints `cd ~/node-toolchain/tests && ...` so `add` passes the writable-mount check even with worktree scope enabled.

Managing the installed toolchain and mirror profile:

```bash
hull-core --hull-toolchain list
hull-core --hull-toolchain verify node24
hull-core --hull-toolchain remove node24

hull-core --hull-mirror list
hull-core --hull-mirror verify npm
hull-core --hull-mirror remove npm
```

### Windows (Podman Machine)

Use this workflow from Windows PowerShell when the sandbox runs in Podman Desktop's WSL-backed Podman Machine. If you run rootless Podman and a Linux wrapper natively inside a standalone WSL2 distribution instead, follow [Linux and WSL2](#linux-and-wsl2).

Prerequisites:
- a running rootless Podman Machine with the WSL provider and a configured sandbox wrapper (`--hull-install` / `--hull-setup`; `hull-ref-1+` recommended);
- Windows PowerShell 5.1 or PowerShell 7 allowing local scripts (for example `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`);
- this checkout and the recipe directory on a local Windows drive letter (`C:\...`; UNC shares are rejected);
- HTTPS access to `nodejs.org` from the machine during registration (behind a TLS-intercepting proxy, enable host CA trust in `--hull-setup` and run `podman machine stop`, `podman machine set --import-native-ca`, `podman machine start` once).

From PowerShell in this checkout on a local drive:

```powershell
git clone https://github.com/yarilc/node-toolchain.git C:\Kits\node-toolchain
cd C:\Kits\node-toolchain
.\build.ps1
```

`build.ps1` does not call `podman.exe` or the Podman Machine. It writes the architecture-matched `node24-24.24.0.json` and `npm-mirror-1.json` (LF, UTF-8 without BOM) under `%LOCALAPPDATA%\node-toolchain` (override with `-RecipeDir`, on a local drive outside the kit; pass `-Arch`, `-MirrorName`, `-MirrorDefault`, or `-NoRegisterHint` as needed) and prints separate PowerShell registration commands:

```powershell
Set-Location -LiteralPath 'C:\Kits\node-toolchain'
hull-core --hull-toolchain add 'C:\Users\me\AppData\Local\node-toolchain\node24-24.24.0.json'

# Optional (only if you want npm downloads in mirror or provider mode):
Set-Location -LiteralPath 'C:\Kits\node-toolchain'
hull-core --hull-mirror add 'C:\Users\me\AppData\Local\node-toolchain\npm-mirror-1.json'
hull-core --hull-mirror verify 'npm'
```

On Windows the build sets the read-only attribute on each toolchain recipe it publishes, because the sandbox sees DrvFS files without it as group- and world-writable and refuses them; run the printed `--hull-toolchain add` command as is, without changing attributes or permissions. A rebuild replaces a read-only recipe and leaves the new one read-only; if the build fails, an existing recipe keeps its attribute.

Run the commands as printed with any sandbox wrapper (`hull-core`, `hull-amber`, `hull-jade`, etc.), never from your home folder (`C:\Users\me`).

If you recreate the Podman Machine, its toolchain and mirror libraries are removed: rerun `--hull-install` / `--hull-setup`, then register `node24` and (optionally) `npm` again.

### macOS (Apple Silicon Podman Machine)

Use this workflow from a native macOS terminal (`zsh` or `bash`) on Apple Silicon (`arm64` / `aarch64`) when running Podman Desktop's Linux Podman Machine with a `hull-ref-1+` managed sandbox command (`hull-ref-1+` required for SELinux-enforcing Podman Machine Linux guests).

Prerequisites:
- a running rootless Podman Machine (`podman machine list`) and a configured macOS sandbox wrapper (`--hull-install` / `--hull-setup`, `hull-ref-1+` recommended);
- Python 3 on macOS (also required by the sandbox wrapper);
- keep this checkout and `--recipe-dir` under a host path shared with the Podman Machine (such as `~/kits/node-toolchain` and the default `~/.config/node-toolchain`), outside every sandbox workspace;
- HTTPS access to `nodejs.org` from the Podman Machine during toolchain registration (behind a TLS-intercepting proxy, enable host CA trust in `--hull-setup` and import your CA into the Podman Machine).

From a native macOS terminal:

```bash
git clone https://github.com/yarilc/node-toolchain.git ~/kits/node-toolchain
cd ~/kits/node-toolchain
./build.sh
```

`build.sh` automatically normalizes `arm64` to `aarch64`, selects `recipes/node24.aarch64.json` (`node-v24.24.0-linux-arm64.tar.xz`), writes `node24-24.24.0.json` and `npm-mirror-1.json` under `~/.config/node-toolchain` (mode `0700`), and prints the exact commands to run directly from your macOS terminal — no manual `podman machine ssh` is required. Run the printed `--hull-toolchain add` command (and optionally `--hull-mirror add` and `verify`) with any configured sandbox wrapper (`hull-core`, `hull-amber`, `hull-jade`, etc.), never from `~`.

If you recreate the Podman Machine, its toolchain and mirror libraries are removed: rerun `--hull-install` / `--hull-setup`, then register `node24` and (optionally) `npm` again.

## Using Node.js 24 inside a sandbox session

Once registered, `node24` appears in `/toolchains/toolchains.md` as **non-default** (`"default": false`). The runtime image's own Node.js 22 stays first on `PATH` so runtime tooling is never shadowed.

Activate Node.js 24 on demand via `/toolchains/node24/env.sh`:

```bash
. /toolchains/node24/env.sh
node --version   # v24.24.0
npm --version
```

Environment variable configured by `env.sh`:
- `npm_config_cache=/tmp/npm-cache`

**Dependency downloads in `mirror` or `provider` mode:**
- Because `node24` has `"default": false`, registering `npm-mirror-1.json` with its default `"default": false` does **not** automatically enable the npm mirror in new sessions. Activate it in one of two ways:
  1. Per workspace: add `.hull-mirrors.json` to the project root:
     ```json
     {"profiles": ["npm"]}
     ```
  2. Globally across `mirror`/`provider` sessions: reinstall the mirror profile with `./build.sh --mirror-default` (or `.\build.ps1 -MirrorDefault`) and re-register it with `--hull-mirror add`.
- When active, the sandbox launcher sets `npm_config_registry=http://127.0.0.1:18081/mirror/<name>/registry/` and `npm_config_audit=false`.
- `mirrors/npm.json` sets `"probe_path": "ms"` so `--hull-mirror verify` probes a tiny package document instead of the multi-megabyte `npm` metadata document.
- **Lockfiles and read-only policy:** The mirror rejects registry write requests (such as `POST` audit or publish calls) with HTTP `403`, and only rewrites tarballs under approved prefixes. Use a `package-lock.json` generated with the active mirror settings, or one whose resolved URLs already point inside approved routes.
- For private or LAN npm registries (Artifactory, Nexus, Verdaccio), adapt [mirrors/npm.json](mirrors/npm.json) with your registry HTTPS `base_url`, any separate tarball `artifact_bases`, a small `probe_path`, and optional LAN `addresses`.

## Verification and smoke tests

### Session smoke tests

Run inside a sandbox session started from this checkout (or any writable project directory):

```bash
# Offline session (fresh shell, without sourcing env.sh beforehand):
# verifies unshadowed runtime node, node24 v24.24.0, npm_config_cache,
# npm --version, and offline JavaScript execution
bash tests/smoke-node.sh

# Mirror or provider session (with npm mirror profile active via
# --mirror-default or .hull-mirrors.json):
bash tests/smoke-npm-mirror.sh
# Or with another npm package specification:
bash tests/smoke-npm-mirror.sh ms@2.1.3
```

### Host unit tests

On native Linux or standalone WSL2:

```bash
python3 -m unittest discover -s tests -v
```

If `/tmp` is world-writable and `$HOME/.cache` is unavailable or group-writable, set `NODE_TOOLCHAIN_TEST_TMPDIR` to a private `0700` directory before running `unittest`.

On Windows PowerShell 5.1 or PowerShell 7:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tests\build_ps1_tests.ps1
# Or with PowerShell 7:
pwsh -NoProfile -File tests/build_ps1_tests.ps1
```

## Upgrading and rolling back

- **Upgrading:** update this repository (`git pull`), rerun `./build.sh` or `.\build.ps1`, and run the printed `--hull-toolchain add` command and optionally `--hull-mirror add`.
- **Rolling back:** register the previous `node24-<old-version>.json` file again with `--hull-toolchain add`.

## Releases

Each kit version is published as a GitHub Release of
[`yarilc/node-toolchain`](https://github.com/yarilc/node-toolchain/releases) with a source
archive in two formats (`node-toolchain-vX.Y.Z.tar.gz` and `.zip`), `SHA256SUMS` and
a build provenance attestation for each file. Download the archive and
`SHA256SUMS`, then verify them before use:

```bash
sha256sum -c --ignore-missing SHA256SUMS
gh attestation verify node-toolchain-vX.Y.Z.tar.gz --repo yarilc/node-toolchain
```

The archive holds the files an operator needs to build and register the
toolchain; tests, planning files and CI configuration stay in the repository.

Before a version is tagged, an operator runs the offline smoke tests
(`tests/smoke-node.sh`) in Hull sessions on x86_64 and on aarch64 and records both runs in
`release-smoke.json`, committing only that file on the tested commit. The
release workflow publishes nothing unless that record confirms the tagged
version on both architectures with no other change since the tested commit.
Mirror smoke tests are manual checks outside this gate. The shared release
files come from hull-core; see its `docs/propagation.md`, section "Toolchain
kits".
