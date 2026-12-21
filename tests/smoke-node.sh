#!/usr/bin/env bash
# Offline smoke test for the Node.js 24 sandbox toolchain inside a sandbox
# session.
#
# Run inside an offline sandbox session from a writable workspace directory, in a
# Hull release whose sessions provide /hull-cache and /hull-scratch (without
# sourcing /toolchains/node24/env.sh beforehand):
#   bash tests/smoke-node.sh
set -Eeuo pipefail

fail() {
    printf 'node-toolchain smoke test: %s\n' "$*" >&2
    exit 1
}

work=''
cleanup() {
    local status=$?
    if [[ -n "$work" && -e "$work" ]]; then
        chmod -R u+w -- "$work" 2>/dev/null || true
        rm -rf -- "$work"
    fi
    if (( status == 0 )); then
        printf 'Node.js offline smoke test passed (node24 %s).\n' \
            "${expected_version:-unknown}"
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

project_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
# The recipe keeps the npm cache in /hull-cache, which Hull sessions provide, with
# /hull-scratch, from the release that added them.
if [[ "${HULL_CACHE_DIR:-}" != /hull-cache || "${HULL_SCRATCH_DIR:-}" != /hull-scratch ]]; then
    fail 'requires a Hull release whose sessions set HULL_CACHE_DIR=/hull-cache and HULL_SCRATCH_DIR=/hull-scratch; see the README prerequisites'
fi

toolchains_root=${HULL_TOOLCHAINS_MOUNT:-/toolchains}
node_env=$toolchains_root/node24/env.sh

# Confirm the runtime image's own Node.js is not shadowed before sourcing env.sh.
if runtime_node=$(command -v node 2>/dev/null); then
    case "$runtime_node" in
        "$toolchains_root/node24/"*)
            fail "Runtime node is shadowed by node24 ($runtime_node); node24 must remain non-default (run tests/smoke-node.sh in a fresh shell without sourcing env.sh first)."
            ;;
    esac
fi

if [[ ! -r "$node_env" ]]; then
    fail "node24 toolchain is unavailable ($node_env not found). Register node24-<version>.json with --hull-toolchain add on the host (see README.md)."
fi

arch_raw=$(uname -m)
case "$arch_raw" in
    x86_64|amd64) arch='x86_64' ;;
    aarch64|arm64) arch='aarch64' ;;
    *) arch='x86_64' ;;
esac

recipe=$project_root/recipes/node24.$arch.json
[[ -f "$recipe" ]] || recipe=$project_root/recipes/node24.x86_64.json
[[ -f "$recipe" ]] || fail "Could not find kit recipe file under $project_root/recipes."

expected_version=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1], encoding="utf-8"))["version"])' "$recipe") \
    || fail "Could not read expected Node.js version from $recipe."

# shellcheck source=/dev/null
. "$node_env"

node_bin=$(command -v node 2>/dev/null || true)
npm_bin=$(command -v npm 2>/dev/null || true)
[[ -n "$node_bin" ]] || fail "node is not on PATH after sourcing $node_env."
[[ -n "$npm_bin" ]] || fail "npm is not on PATH after sourcing $node_env."
[[ "$node_bin" == "$toolchains_root/node24/bin/node" ]] \
    || fail "Expected node at $toolchains_root/node24/bin/node, got: $node_bin"
[[ "$npm_bin" == "$toolchains_root/node24/bin/npm" ]] \
    || fail "Expected npm at $toolchains_root/node24/bin/npm, got: $npm_bin"

[[ "${npm_config_cache:-}" == '/hull-cache/npm' ]] \
    || fail "Expected npm_config_cache=/hull-cache/npm, got: ${npm_config_cache:-<unset>}"

node_out=$(node --version 2>&1) || fail "node --version failed."
[[ "$node_out" == "v$expected_version" ]] \
    || fail "Expected Node.js v$expected_version from $recipe, got: $node_out"

npm --version >/dev/null 2>&1 || fail "npm --version failed offline."

work=$(mktemp -d "$PWD/.node-smoke.XXXXXX") || fail "Could not create a temporary directory in $PWD."
cat > "$work/smoke.js" <<'EOF'
console.log('node-smoke-ok:' + process.versions.node);
EOF

run_out=$(node "$work/smoke.js") || fail "Offline node script execution failed."
[[ "$run_out" == "node-smoke-ok:$expected_version" ]] \
    || fail "Unexpected Node.js script output: $run_out"
