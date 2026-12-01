# Change Proposal: Align macOS Documentation with Native Terminal Model B Workflow

## Why

`node-toolchain` already ships dual-architecture recipes (`recipes/node24.x86_64.json` and `recipes/node24.aarch64.json`) and arch-aware installers/smoke tests, but its macOS `README.md` section still instructs operators to place the kit and `--recipe-dir` on a private Linux path inside the Podman Machine guest rather than following the native macOS terminal Model B workflow introduced in `sandbox-ref-47+` and `sandbox-ref-48+` (now shared by `go-toolchain`, `jvm-toolchain`, `python-toolchain`, `rust-toolchain`, and `rocky9-systemd-toolchain`).

## What Changes

- Update the `macOS (Apple Silicon Podman Machine)` section of `README.md` to document the Model B native macOS terminal workflow (`sandbox-ref-47+` managed command + `sandbox-ref-48+` SELinux-compatible toolchain extraction, no manual `podman machine ssh`, `$HOME` shared paths, host CA trust behind proxies, and Podman Machine recreation).
- Update `tests/test_build_sh.py` (`ReadmeTests`) to verify the Model B macOS guidance (`sandbox-ref-47+`, `sandbox-ref-48+`, `podman machine ssh`).
- Update `openspec/specs/node-toolchain/spec.md` accordingly.

## Impact

- Documentation and README test alignment only; recipes, mirror profile, installers, and smoke scripts remain unchanged.
