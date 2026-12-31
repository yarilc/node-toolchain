# node-toolchain

A zero-build Node.js 24 toolchain kit providing dual-architecture (`x86_64` and `aarch64`) Node.js `24.24.0` recipes and the companion npm dependency mirror profile for the sandbox toolchain and mirror libraries of the seven Hull products.

Both recipes pin the official `nodejs.org` Linux `.tar.xz` archives by SHA-256 (`e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17` for `x86_64` and `1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31` for `aarch64`) without building any image on the host. Each sets `"default": false` so the runtime image's own Node.js remains unshadowed on default `PATH`, configures `npm_config_cache=/hull-cache/npm`, and declares `"registries": ["npm"]`.

## Architecture status

| Target Linux architecture | Recipe | Status |
| --- | --- | --- |
| `x86_64` (`amd64`) | `recipes/node24.x86_64.json` | Reviewed and pinned (`24.24.0`) |
| `aarch64` (`arm64`) | `recipes/node24.aarch64.json` | Reviewed and pinned (`24.24.0`) |

`build.sh` and `build.ps1` auto-detect the host architecture (normalizing `amd64`/`x64` to `x86_64` and `arm64` to `aarch64`) and accept `--arch` / `-Arch`. Unsupported architectures (such as `riscv64`) fail cleanly before writing anything and list `aarch64, x86_64` as available.

## Operators

Every sandbox wrapper (`hull-core`, `hull-amber`, `hull-cobalt`, `hull-jade`, `hull-opal`, `hull-quartz`, or `hull-slate`) shares one toolchain library and one mirror library. On native Linux and standalone WSL2, both are on the host, in `~/.local/share/hull-toolchains` and `~/.local/share/hull-mirrors`. Through the Windows or macOS Podman Machine, the extracted toolchains are inside the machine, while mirror profiles and recipe snapshots stay on the host, under `%USERPROFILE%\.config\hull\shared\` on Windows and `~/.config/hull/shared/` on macOS.

`build.sh` (Linux, standalone WSL2, macOS) and `build.ps1` (Windows PowerShell 5.1 and 7) install the architecture-matched `node24-24.24.0.json` and `npm-mirror-1.json` outside every session-writable workspace and never mutate either sandbox library directly. **Toolchain registration and mirror registration are separate operator decisions:**

1. Register `node24-24.24.0.json` with `--hull-toolchain add`.
2. *(Optional)* Register `npm-mirror-1.json` with `--hull-mirror add` if you want `mirror` or `provider` sessions to download packages from the public npm registry (`https://registry.npmjs.org/`).

**Keep this kit and its output directory outside every sandbox workspace, and do not run `add` from your home directory (`~`).** Both `--hull-toolchain add` and `--hull-mirror add` refuse files inside the directory they run from (or inside its parent when setup saved the worktree scope). Always run the commands as printed by `build.sh` or `build.ps1`.

### Releases

Install the kit from its [GitHub Releases](https://github.com/yarilc/node-toolchain/releases), not from a clone: `main` can hold changes that no release has smoke-tested yet. Each release publishes the kit in two formats, `node-toolchain-vX.Y.Z.tar.gz` and `node-toolchain-vX.Y.Z.zip`, with `SHA256SUMS` and a build provenance attestation for each archive. The archive holds everything the operator steps below use; tests, planning files and CI configuration stay in the repository.

The steps below install version `1.1.0`, the version of this README. Before you run the archive's files, verify both:
- **Checksum:** detects a damaged or incomplete download.
- **Attestation:** `gh attestation verify` checks, with the [GitHub CLI](https://cli.github.com/), that the archive was built by this repository's release workflow. If you cannot install the GitHub CLI, the checksum alone still detects a damaged download, but it does not prove where the archive came from.

Each archive extracts into its own versioned directory, such as `node-toolchain-v1.1.0/`. Extract it under a kit directory such as `~/kits/` or `C:\Kits\`, never directly in your home directory: `build.sh` and `build.ps1` stop there and ask you to move the kit into a subdirectory.

### Linux and WSL2

Use this workflow on a native Linux host (`x86_64` or `aarch64`) or inside a standalone WSL2 Linux distribution (for example Ubuntu in WSL2) that runs its own rootless Podman engine and Linux sandbox wrapper. If you run the sandbox from Windows PowerShell with `podman.exe` and its WSL-backed `hull` Podman Machine instead, follow [Windows (Podman Machine)](#windows-podman-machine).

Prerequisites:
- rootless Podman running as your own non-root user:
  ```bash
  podman info --format '{{.Host.Security.Rootless}}'   # must print: true
  ```
- a configured sandbox wrapper (`--hull-setup`);
- **a Hull release at `v1.2.0` or later**, whose sessions set `HULL_CACHE_DIR=/hull-cache` and `HULL_SCRATCH_DIR=/hull-scratch`, where the recipe keeps the npm cache (inside a session, `echo "$HULL_CACHE_DIR $HULL_SCRATCH_DIR"` must print `/hull-cache /hull-scratch`);
- Python 3 (also required by the sandbox wrappers);
- on standalone WSL2, keep the kit and the recipe directory on the native WSL2 Linux filesystem (`~/...`, `~/.config/...`) rather than under `/mnt/c` (`drvfs`);
- HTTPS access to `nodejs.org` during toolchain registration only so `--hull-toolchain add` can fetch and SHA-256-verify the pinned Node.js archive (behind a TLS-intercepting proxy, enable host CA trust in `--hull-setup`);
- for `--hull-mirror add`, every ancestor directory of `--recipe-dir` must belong to your user or `root` and must not be writable by group or others (`chmod 700 ~/.config` if your distribution created `~/.config` with `0775`).

#### Install from a release

Download the release into `~/kits`, verify it and extract it:

```bash
mkdir -p ~/kits && cd ~/kits
curl -fLO https://github.com/yarilc/node-toolchain/releases/download/v1.1.0/node-toolchain-v1.1.0.tar.gz
curl -fLO https://github.com/yarilc/node-toolchain/releases/download/v1.1.0/SHA256SUMS
grep ' node-toolchain-v1.1.0.tar.gz$' SHA256SUMS | sha256sum -c -
gh attestation verify node-toolchain-v1.1.0.tar.gz --repo yarilc/node-toolchain \
  --signer-workflow yarilc/node-toolchain/.github/workflows/release.yml
tar -xzf node-toolchain-v1.1.0.tar.gz
```

Install the Node.js 24 recipe and npm mirror profile:

```bash
cd ~/kits/node-toolchain-v1.1.0
./build.sh
```

Useful options for `build.sh`:
- `--arch x86_64|aarch64`: override architecture auto-detection (`amd64`/`x64` and `arm64` are normalized).
- `--recipe-dir DIR`: write files to another private directory outside the kit (default: `${XDG_CONFIG_HOME:-$HOME/.config}/node-toolchain`, created with mode `0700`).
- `--mirror-name NAME`: override the installed mirror profile name (default: `npm`, matching `"registries": ["npm"]` in `node24`).
- `--mirror-default`: set `"default": true` on the installed mirror profile (default: `false`; recommended if you want npm active in every `mirror`/`provider` session without a per-workspace `.hull-mirrors.json`).
- `--no-register-hint`: omit installed paths and registration commands from stdout.

With the kit in `~/kits/node-toolchain-v1.1.0`, `build.sh` prints separate toolchain and optional mirror commands:

```bash
cd /home/me/kits/node-toolchain-v1.1.0 && hull-core --hull-toolchain add /home/me/.config/node-toolchain/node24-24.24.0.json

# Optional (only if you want npm downloads in mirror or provider mode):
cd /home/me/kits/node-toolchain-v1.1.0 && hull-core --hull-mirror add /home/me/.config/node-toolchain/npm-mirror-1.json
hull-core --hull-mirror verify npm
```

Any wrapper works in place of `hull-core`.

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

Use this workflow from Windows PowerShell when the sandbox runs in the WSL-backed `hull` Podman Machine of `podman.exe`. If you run rootless Podman and a Linux wrapper natively inside a standalone WSL2 distribution instead, follow [Linux and WSL2](#linux-and-wsl2).

Prerequisites:
- `podman.exe` on `PATH` with WSL, and the `hull` Podman Machine that a wrapper's `--hull-install` or `--hull-setup` creates (it may be stopped: the wrappers start and stop it);
- **a Hull release at `v1.2.0` or later**, whose sessions set `HULL_CACHE_DIR=/hull-cache` and `HULL_SCRATCH_DIR=/hull-scratch`, where the recipe keeps the npm cache (inside a session, `echo "$HULL_CACHE_DIR $HULL_SCRATCH_DIR"` must print `/hull-cache /hull-scratch`);
- Windows PowerShell 5.1 or PowerShell 7 allowing local scripts (for example `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`);
- the kit and the recipe directory on a local Windows drive letter (`C:\...`; UNC shares are rejected);
- HTTPS access to `nodejs.org` from the machine during registration (behind a TLS-intercepting proxy, enable host CA trust in `--hull-install` / `--hull-setup`, which imports the Windows CAs into the `hull` machine with Podman 6.0+, or run `podman machine stop hull`, `podman machine set hull --import-native-ca` and `podman machine start hull` once while no sandbox session is running).

#### Install from a release

From PowerShell, download the release into `C:\Kits`, compare the archive with its `SHA256SUMS` line, verify its attestation and extract it:

```powershell
New-Item -ItemType Directory -Force -Path C:\Kits | Out-Null
Set-Location -LiteralPath C:\Kits
Invoke-WebRequest -UseBasicParsing -OutFile node-toolchain-v1.1.0.zip -Uri https://github.com/yarilc/node-toolchain/releases/download/v1.1.0/node-toolchain-v1.1.0.zip
Invoke-WebRequest -UseBasicParsing -OutFile SHA256SUMS -Uri https://github.com/yarilc/node-toolchain/releases/download/v1.1.0/SHA256SUMS
$hash = (Get-FileHash -Algorithm SHA256 -LiteralPath node-toolchain-v1.1.0.zip).Hash.ToLowerInvariant()
if (-not (Get-Content -LiteralPath SHA256SUMS | Where-Object { $_ -eq "$hash  node-toolchain-v1.1.0.zip" })) { throw 'node-toolchain-v1.1.0.zip does not match SHA256SUMS' }
gh attestation verify node-toolchain-v1.1.0.zip --repo yarilc/node-toolchain --signer-workflow yarilc/node-toolchain/.github/workflows/release.yml
Expand-Archive -LiteralPath node-toolchain-v1.1.0.zip -DestinationPath C:\Kits
```

If you downloaded the archive with a browser instead, Windows marks the extracted scripts as downloaded from the internet and `RemoteSigned` refuses to run them. After verifying the archive, unblock them once:

```powershell
Get-ChildItem -LiteralPath C:\Kits\node-toolchain-v1.1.0 -Recurse | Unblock-File
```

Then build from the extracted directory:

```powershell
Set-Location -LiteralPath C:\Kits\node-toolchain-v1.1.0
.\build.ps1
```

`build.ps1` does not call `podman.exe` or the Podman Machine. It writes the architecture-matched `node24-24.24.0.json` and `npm-mirror-1.json` (LF, UTF-8 without BOM) under `%LOCALAPPDATA%\node-toolchain` (override with `-RecipeDir`, on a local drive outside the kit; pass `-Arch`, `-MirrorName`, `-MirrorDefault`, or `-NoRegisterHint` as needed) and prints separate PowerShell registration commands:

```powershell
Set-Location -LiteralPath 'C:\Kits\node-toolchain-v1.1.0'
hull-core --hull-toolchain add 'C:\Users\me\AppData\Local\node-toolchain\node24-24.24.0.json'

# Optional (only if you want npm downloads in mirror or provider mode):
Set-Location -LiteralPath 'C:\Kits\node-toolchain-v1.1.0'
hull-core --hull-mirror add 'C:\Users\me\AppData\Local\node-toolchain\npm-mirror-1.json'
hull-core --hull-mirror verify 'npm'
```

On Windows the build sets the read-only attribute on each toolchain recipe it publishes, because the sandbox sees DrvFS files without it as group- and world-writable and refuses them; run the printed `--hull-toolchain add` command as is, without changing attributes or permissions. A rebuild replaces a read-only recipe and leaves the new one read-only; if the build fails, an existing recipe keeps its attribute.

Run the commands as printed with any sandbox wrapper (`hull-core`, `hull-amber`, `hull-jade`, etc.), never from your home folder (`C:\Users\me`).

If you recreate the Podman Machine, the extracted toolchains inside it are removed, but your mirror profiles stay on the host in `%USERPROFILE%\.config\hull\shared\mirrors\` and your recipe snapshots in `%USERPROFILE%\.config\hull\shared\toolchains\`. Rerun `--hull-setup` and accept its prompt to restore the saved toolchains, or run `hull-core --hull-toolchain restore`; you do not add the recipe or the mirror profile again.

### macOS (Apple Silicon Podman Machine)

Use this workflow from a native macOS terminal (`zsh` or `bash`) on Apple Silicon (`arm64` / `aarch64`) when running Homebrew `podman` and its `hull` Podman Machine with a managed sandbox command.

Prerequisites:
- the `hull` Podman Machine (`podman machine list`) that a wrapper's `--hull-setup` creates (it may be stopped: the wrappers start and stop it);
- **a Hull release at `v1.2.0` or later**, whose sessions set `HULL_CACHE_DIR=/hull-cache` and `HULL_SCRATCH_DIR=/hull-scratch`, where the recipe keeps the npm cache (inside a session, `echo "$HULL_CACHE_DIR $HULL_SCRATCH_DIR"` must print `/hull-cache /hull-scratch`);
- Python 3 on macOS (also required by the sandbox wrapper);
- keep the kit and `--recipe-dir` under a host path shared with the Podman Machine (such as `~/kits/node-toolchain-v1.1.0` and the default `~/.config/node-toolchain`), outside every sandbox workspace;
- HTTPS access to `nodejs.org` from the Podman Machine during toolchain registration (behind a TLS-intercepting proxy, enable host CA trust in `--hull-setup`, which imports the macOS CAs into `hull`).

#### Install from a release

From your Mac terminal, download the release into `~/kits`, verify it and extract it (macOS uses `shasum -a 256` for the checksum):

```bash
mkdir -p ~/kits && cd ~/kits
curl -fLO https://github.com/yarilc/node-toolchain/releases/download/v1.1.0/node-toolchain-v1.1.0.tar.gz
curl -fLO https://github.com/yarilc/node-toolchain/releases/download/v1.1.0/SHA256SUMS
grep ' node-toolchain-v1.1.0.tar.gz$' SHA256SUMS | shasum -a 256 -c -
gh attestation verify node-toolchain-v1.1.0.tar.gz --repo yarilc/node-toolchain \
  --signer-workflow yarilc/node-toolchain/.github/workflows/release.yml
tar -xzf node-toolchain-v1.1.0.tar.gz
```

Then build from the extracted directory:

```bash
cd ~/kits/node-toolchain-v1.1.0
./build.sh
```

`build.sh` automatically normalizes `arm64` to `aarch64`, selects `recipes/node24.aarch64.json` (`node-v24.24.0-linux-arm64.tar.xz`), writes `node24-24.24.0.json` and `npm-mirror-1.json` under `~/.config/node-toolchain` (mode `0700`), and prints the exact commands to run directly from your macOS terminal — no manual `podman machine ssh` is required. Run the printed `--hull-toolchain add` command (and optionally `--hull-mirror add` and `verify`) with any configured sandbox wrapper (`hull-core`, `hull-amber`, `hull-jade`, etc.), never from `~`.

If you recreate the Podman Machine, the extracted toolchains inside it are removed, but your mirror profiles stay on the Mac in `~/.config/hull/shared/mirrors/` and your recipe snapshots in `~/.config/hull/shared/toolchains/`. Rerun `--hull-setup` and accept its prompt to restore the saved toolchains, or run `hull-core --hull-toolchain restore`; you do not add the recipe or the mirror profile again.

## Using Node.js 24 inside a sandbox session

Once registered, `node24` appears in `/toolchains/toolchains.md` as **non-default** (`"default": false`). The runtime image's own Node.js stays first on `PATH` so runtime tooling is never shadowed.

Activate Node.js 24 on demand via `/toolchains/node24/env.sh`:

```bash
. /toolchains/node24/env.sh
node --version   # v24.24.0
npm --version
```

Environment variable configured by `env.sh`:
- `npm_config_cache=/hull-cache/npm`

**Where npm writes its cache:** `/hull-cache` is the session's guest cache: private to the project and state directory, kept across sessions (on Windows and macOS, until the Podman Machine is recreated), and mounted `noexec`. Packages downloaded in one session are found again by later sessions of the same project, instead of filling the session's small `/tmp`. Installed packages still go to the project's `node_modules`. From the host, `--hull-cache list` shows the cache, and `--hull-cache prune --project`, run from the project directory, removes it while no session of the project uses it.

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

## Verifying an installation

After registration, check the toolchain from the host with any wrapper:

```bash
hull-core --hull-toolchain verify node24
```

Inside a new session, `. /toolchains/node24/env.sh && node --version` runs offline.

## Upgrading and rolling back

- **Upgrading:** install the new release next to the current one, as in your platform's section, for example into `~/kits/node-toolchain-vX.Y.Z/` or `C:\Kits\node-toolchain-vX.Y.Z\`. Run its `./build.sh` or `.\build.ps1` and the printed `--hull-toolchain add` command and optionally `--hull-mirror add`. The new version replaces `node24` atomically. Keep the previous directory until you no longer need to roll back, then delete it with its archive.
- **Rolling back:** in the previous version's directory, run `./build.sh` or `.\build.ps1` again with the same options, then its printed `--hull-toolchain add` command. This registers the previous recipe again.

## Maintainers: working from a clone

Kit maintainers work from a clone of `main`, which can hold unreleased changes:

```bash
git clone https://github.com/yarilc/node-toolchain.git ~/kits/node-toolchain
cd ~/kits/node-toolchain
```

Update the clone with `git pull`. Build and register from the clone as an operator does from a release. If the kit is cloned directly inside `~` (`~/node-toolchain`), `build.sh` automatically prints `cd ~/node-toolchain/tests && ...` so `add` passes the writable-mount check even with worktree scope enabled.

### Session smoke tests

Run inside a sandbox session started from the clone (or any writable project directory holding it):

```bash
# Offline session (fresh shell, without sourcing env.sh beforehand):
# verifies HULL_CACHE_DIR and HULL_SCRATCH_DIR, unshadowed runtime node,
# node24 v24.24.0, npm_config_cache,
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

If `/tmp` is world-writable and `$HOME/.cache` is unavailable or group-writable, set `NODE_TOOLCHAIN_TEST_TMPDIR` to a private `0700` directory before running `unittest`. Set `HULL_REFERENCE_DIR` to a `hull` checkout to run the monorepo recipe cross-validation checks (by default the tests look for the sibling `../hull`).

On Windows PowerShell 5.1 or PowerShell 7:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tests\build_ps1_tests.ps1
# Or with PowerShell 7:
pwsh -NoProfile -File tests\build_ps1_tests.ps1
```

On Linux or macOS with PowerShell 7, run `pwsh -NoProfile -File tests/build_ps1_tests.ps1`.

### Releasing

A release bumps `VERSION` and updates this README's release names and download paths to the new version in the same commit: the release packaging refuses a README that names another version.

Before a version is tagged, an operator runs the offline smoke tests
(`tests/smoke-node.sh`) in Hull sessions on x86_64 and on aarch64 and records both runs in
`release-smoke.json`, committing only that file on the tested commit. The
release workflow publishes nothing unless that record confirms the tagged
version on both architectures with no other change since the tested commit.
Mirror smoke tests are manual checks outside this gate. The shared release
files come from hull; see its `docs/propagation.md`, section "Toolchain
kits".
