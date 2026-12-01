# Design: Align macOS Documentation with Native Terminal Model B Workflow

- Replace the legacy guest-side path note in `README.md` (`### macOS (Apple Silicon Podman Machine)`) with the Model B workflow shared across all zero-build toolchain kits (`go-toolchain`, `jvm-toolchain`, `python-toolchain`, `rust-toolchain`, `rocky9-systemd-toolchain`).
- Operators run `./build.sh` and the printed sandbox wrapper registration commands directly from a native macOS terminal (`~/kits/node-toolchain`, `~/.config/node-toolchain`), relying on `sandbox-ref-47+` (managed macOS command) and `sandbox-ref-48+` (SELinux-compatible toolchain extraction and shared host paths).
- No changes to recipes, mirror profile, `build.sh`, `build.ps1`, or session smoke tests.
