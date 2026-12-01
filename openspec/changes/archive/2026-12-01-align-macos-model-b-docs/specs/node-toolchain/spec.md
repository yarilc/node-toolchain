## MODIFIED Requirements

### Requirement: Document operator workflows across host platforms
`README.md` SHALL cover native Linux (`x86_64` and `aarch64`), standalone WSL2, Windows Podman Machine, and macOS Apple Silicon Podman Machine (Model B native terminal workflow, `sandbox-ref-47+` / `sandbox-ref-48+`). It SHALL document prerequisites, `build.sh` and `build.ps1`, separate optional npm mirror registration (never from `~`), opt-in `/toolchains/node24/env.sh`, explicit mirror activation, npm lockfile/audit rules, and both smoke tests.

#### Scenario: Operator follows README on Linux, WSL2, Windows, or macOS Apple Silicon
- **WHEN** an operator follows `README.md` for their host platform
- **THEN** they have verified prerequisites, exact `build.sh`/`build.ps1` usage for both `x86_64` and `aarch64`, native macOS terminal registration guidance (`sandbox-ref-47+` / `sandbox-ref-48+`, without manual `podman machine ssh`, `$HOME` shared paths, host CA trust, and Podman Machine recreation), separate toolchain and mirror registration commands that pass wrapper location checks, opt-in `env.sh` and explicit mirror activation guidance, removal commands, and session smoke tests
