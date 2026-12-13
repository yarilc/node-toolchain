# Tasks

## 1. Documentation & Tests
- [x] 1.1 Update `README.md` `macOS (Apple Silicon Podman Machine)` section to the Model B native macOS terminal workflow (`sandbox-ref-47+`, `sandbox-ref-48+`, no manual `podman machine ssh`, `$HOME` shared paths, host CA trust, Podman Machine recreation).
- [x] 1.2 Update `tests/test_build_sh.py` (`ReadmeTests`) to assert the Model B macOS guidance.

## 2. Verification
- [x] 2.1 Validate OpenSpec change strictly (`openspec validate align-macos-model-b-docs --strict`).
- [x] 2.2 Run `tests/test_build_sh.py` in `localhost/docgen:1.0.0` with `SANDBOX_CONTAINER_DIR=/sandbox`, run ShellCheck 0.11.0 on `build.sh`, `tests/smoke-node.sh`, and `tests/smoke-npm-mirror.sh`, and run `git diff --check`.
- [x] 2.3 Follow-up after closure: run `tests/smoke-node.sh` and `tests/smoke-npm-mirror.sh` on a real Apple Silicon macOS Podman Machine. (closed 2026-12-13: superseded by the v1.0.0 release smoke runs on macOS Apple Silicon and Windows 11 x86_64)
