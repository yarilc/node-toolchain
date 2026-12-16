#!/usr/bin/env bash
# Mirror-mode smoke test for npm dependency installation inside a sandbox
# session configured with mirror or provider networking.
#
# Usage (inside a sandbox session):
#   bash tests/smoke-npm-mirror.sh [package-spec]
#
# Default package:
#   ms
set -Eeuo pipefail

fail() {
    printf 'node-toolchain mirror smoke test: %s\n' "$*" >&2
    exit 1
}

pkg_spec=${1:-ms}
if [[ -z "$pkg_spec" || "$pkg_spec" == -* || "$pkg_spec" =~ [[:space:]] ]]; then
    fail "Invalid package specification: $pkg_spec"
fi

work=''
cleanup() {
    local status=$?
    if [[ -n "$work" && -e "$work" ]]; then
        chmod -R u+w -- "$work" 2>/dev/null || true
        rm -rf -- "$work"
    fi
    if (( status == 0 )); then
        printf 'npm mirror smoke test passed (%s).\n' "$pkg_spec"
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# The recipe keeps the npm cache in /hull-cache, which Hull sessions provide, with
# /hull-scratch, from the release that added them.
if [[ "${HULL_CACHE_DIR:-}" != /hull-cache || "${HULL_SCRATCH_DIR:-}" != /hull-scratch ]]; then
    fail 'requires a Hull release whose sessions set HULL_CACHE_DIR=/hull-cache and HULL_SCRATCH_DIR=/hull-scratch; see the README prerequisites'
fi

toolchains_root=${HULL_TOOLCHAINS_MOUNT:-/toolchains}
node_env=$toolchains_root/node24/env.sh

if [[ ! -r "$node_env" ]]; then
    fail "node24 toolchain is unavailable ($node_env not found). Register node24-<version>.json on the host (see README.md)."
fi

# shellcheck source=/dev/null
. "$node_env"

command -v node >/dev/null 2>&1 || fail "node is not on PATH after sourcing $node_env."
command -v npm >/dev/null 2>&1 || fail "npm is not on PATH after sourcing $node_env."

case "${npm_config_registry:-}" in
    http://127.0.0.1:18081/mirror/*/) ;;
    *)
        fail "npm_config_registry does not target the local sandbox npm mirror (got: ${npm_config_registry:-<unset>}). Start a mirror or provider session with an active npm mirror profile via --mirror-default or .hull-mirrors.json (see README.md)."
        ;;
esac

[[ "${npm_config_audit:-}" == 'false' ]] \
    || fail "Expected npm_config_audit=false in mirror mode, got: ${npm_config_audit:-<unset>}"

# A fresh npm cache (--cache below), so that packages already in the persistent
# /hull-cache cache cannot satisfy the install without the mirror.
work=$(mktemp -d "$PWD/.npm-mirror-smoke.XXXXXX") || fail "Could not create a temporary directory in $PWD."

if ! (cd -- "$work" && npm init -y >/dev/null 2>&1 \
        && npm install --cache "$work/cache" --no-audit --no-fund -- "$pkg_spec"); then
    fail "npm install failed for $pkg_spec through $npm_config_registry."
fi

(cd -- "$work" && node -e '
const fs = require("fs");
const path = require("path");
const spec = process.argv[1];
const pkgName = spec.startsWith("@")
  ? "@" + spec.slice(1).split("@")[0]
  : spec.split("@")[0];
if (!pkgName || pkgName === "@") {
  console.error("Cannot parse package name from " + spec);
  process.exit(1);
}
const manifestPath = path.join(process.cwd(), "node_modules", ...pkgName.split("/"), "package.json");
const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
if (manifest.name !== pkgName) {
  console.error("Installed manifest name mismatch: " + manifest.name);
  process.exit(1);
}
console.log("installed " + manifest.name + "@" + manifest.version);
' "$pkg_spec") || fail "Installed package resolution check failed for $pkg_spec."
