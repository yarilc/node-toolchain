"""Host unit tests for node-toolchain recipes, mirror profile, and build.sh."""

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUILD_SH = ROOT / 'build.sh'
NODE_X64_RECIPE = ROOT / 'recipes/node24.x86_64.json'
NODE_ARM64_RECIPE = ROOT / 'recipes/node24.aarch64.json'
MIRROR_PROFILE = ROOT / 'mirrors/npm.json'


def path_is_trusted(path):
    """Return True when path and every existing ancestor satisfy sandbox trusted()."""
    uid = os.getuid()
    resolved = path.resolve(strict=False)
    for candidate in (path, *path.parents, resolved, *resolved.parents):
        if not os.path.lexists(candidate):
            continue
        info = os.stat(candidate)
        if info.st_uid not in (0, uid) or (info.st_mode & 0o022):
            return False
    return True


def trusted_temp_root():
    """Find a writable directory with trusted ancestors, or return None."""
    candidates = []
    for var in ('NODE_TOOLCHAIN_TEST_TMPDIR', 'SANDBOX_TEST_TMPDIR'):
        value = os.environ.get(var, '').strip()
        if value:
            candidates.append(Path(value))
    home = Path.home()
    candidates.extend([home / '.cache', home, Path(tempfile.gettempdir())])
    for candidate in candidates:
        try:
            candidate.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError:
            continue
        if candidate.is_dir() and os.access(candidate, os.W_OK | os.X_OK) and path_is_trusted(candidate):
            return candidate
    return None


def find_sandbox_container():
    """Locate sibling sandbox-container checkout for real cross-validation, if present."""
    override = os.environ.get('SANDBOX_CONTAINER_DIR', '').strip()
    candidates = [Path(override)] if override else []
    candidates.append(ROOT.parent / 'sandbox-container')
    for candidate in candidates:
        if (candidate / 'setup/toolchains.py').is_file() and (candidate / 'setup/mirrors.py').is_file():
            return candidate
    return None


class RecipeAndMirrorTests(unittest.TestCase):
    def test_dual_arch_node24_recipes_are_pinned_schema_2(self):
        expected = {
            NODE_X64_RECIPE: (
                'https://nodejs.org/dist/v24.22.3/node-v24.22.3-linux-x64.tar.xz',
                '4f2b175a6d53a5c617a80dba2676238a0688cef28c6da4eba35c7d844e66fcfb',
            ),
            NODE_ARM64_RECIPE: (
                'https://nodejs.org/dist/v24.22.3/node-v24.22.3-linux-arm64.tar.xz',
                '6e51a2ada00f0011cc266f65d98922b403d7ad88f809ca2aa615a5fe1ce6e86c',
            ),
        }
        for path, (url, sha256) in expected.items():
            with self.subTest(recipe=path.name):
                recipe = json.loads(path.read_text(encoding='utf-8'))
                self.assertEqual(recipe['schema'], 2)
                self.assertEqual(recipe['name'], 'node24')
                self.assertEqual(recipe['version'], '24.22.3')
                self.assertIs(recipe['default'], False)
                self.assertEqual(recipe['path'], ['bin'])
                self.assertEqual(recipe['env'], {'npm_config_cache': {'value': '/tmp/npm-cache'}})
                self.assertEqual(recipe['registries'], ['npm'])
                self.assertEqual(recipe['check'], ['node', '--version'])
                self.assertEqual(recipe['sources'], [{
                    'url': url,
                    'sha256': sha256,
                    'strip_components': 1,
                }])
                self.assertTrue(all(0 < len(note) <= 300 for note in recipe['notes']))
                self.assertTrue(any('Node.js 22' in note and 'env.sh' in note for note in recipe['notes']))
                self.assertTrue(any('--container-mirror add <file>' in note for note in recipe['notes']))

    def test_npm_mirror_profile_is_reviewed_public_schema_1(self):
        profile = json.loads(MIRROR_PROFILE.read_text(encoding='utf-8'))
        self.assertEqual(profile, {
            'schema': 1,
            'name': 'npm',
            'revision': '1',
            'default': False,
            'upstreams': [{
                'id': 'registry',
                'ecosystem': 'npm',
                'base_url': 'https://registry.npmjs.org/',
                'probe_path': 'ms',
            }],
        })

    def test_repo_text_files_use_lf_and_no_bom(self):
        patterns = ('.gitignore', '.gitattributes', 'build.sh', 'build.ps1', 'README.md',
                    'recipes/*.json', 'mirrors/*.json', 'tests/*.py', 'tests/*.sh', 'tests/*.ps1')
        checked = 0
        for pattern in patterns:
            for path in sorted(ROOT.glob(pattern)):
                if not path.is_file():
                    continue
                checked += 1
                raw = path.read_bytes()
                self.assertNotIn(b'\r', raw, f'CRLF found in {path.relative_to(ROOT)}')
                self.assertFalse(raw.startswith(b'\xef\xbb\xbf'), f'UTF-8 BOM found in {path.relative_to(ROOT)}')
        self.assertGreaterEqual(checked, 6)


class BuildShTests(unittest.TestCase):
    def setUp(self):
        self.trusted_root = trusted_temp_root()
        if self.trusted_root is not None:
            self.tmp = tempfile.TemporaryDirectory(prefix='node-tc-test-', dir=str(self.trusted_root))
            self.addCleanup(self.tmp.cleanup)
            self.work = Path(self.tmp.name)
            os.chmod(self.work, 0o700)
        else:
            self.work = None

    def require_trusted_work(self):
        if self.work is None:
            self.skipTest('No private trusted temp root found; set NODE_TOOLCHAIN_TEST_TMPDIR to a 0700 directory')
        return self.work

    def run_build(self, *args, script=BUILD_SH, env=None, cwd=None):
        run_env = dict(os.environ) if env is None else dict(env)
        return subprocess.run(
            ['bash', str(script), *args],
            cwd=str(cwd or script.parent),
            env=run_env,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def base_env(self, home):
        return {
            'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
            'HOME': str(home),
        }

    def test_help_exits_zero(self):
        result = self.run_build('--help')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('--arch', result.stdout)
        self.assertIn('--mirror-name', result.stdout)
        self.assertIn('--mirror-default', result.stdout)

    def test_default_install_x86_64_creates_0700_dir_and_separate_hints(self):
        work = self.require_trusted_work()
        home = work / 'home'
        home.mkdir(mode=0o700)
        result = self.run_build('--arch', 'x86_64', env=self.base_env(home))
        self.assertEqual(result.returncode, 0, result.stderr)

        out_dir = home / '.config/node-toolchain'
        recipe_out = out_dir / 'node24-24.22.3.json'
        mirror_out = out_dir / 'npm-mirror-1.json'
        self.assertTrue(out_dir.is_dir())
        self.assertEqual(stat.S_IMODE(out_dir.stat().st_mode), 0o700)
        self.assertEqual(recipe_out.read_bytes(), NODE_X64_RECIPE.read_bytes())
        self.assertEqual(mirror_out.read_bytes(), MIRROR_PROFILE.read_bytes())
        self.assertEqual(
            sorted(p.name for p in out_dir.iterdir()),
            ['node24-24.22.3.json', 'npm-mirror-1.json'],
        )
        tc_idx = result.stdout.find('--container-toolchain add ' + str(recipe_out))
        mirror_idx = result.stdout.find('--container-mirror add ' + str(mirror_out))
        self.assertGreater(tc_idx, -1)
        self.assertGreater(mirror_idx, tc_idx)
        self.assertIn('sandbox-container --container-mirror verify npm', result.stdout)
        self.assertIn('.sandbox-mirrors.json', result.stdout)

    def test_arm64_and_aarch64_install_reviewed_arm64_recipe(self):
        work = self.require_trusted_work()
        for arch_flag in ('arm64', 'aarch64'):
            with self.subTest(arch=arch_flag):
                out_dir = work / f'out-{arch_flag}'
                result = self.run_build('--arch', arch_flag, '--recipe-dir', str(out_dir), env=self.base_env(work))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((out_dir / 'node24-24.22.3.json').read_bytes(), NODE_ARM64_RECIPE.read_bytes())
                self.assertEqual((out_dir / 'npm-mirror-1.json').read_bytes(), MIRROR_PROFILE.read_bytes())
                self.assertIn('aarch64', result.stdout)

    def test_xdg_config_home_arch_normalization_and_special_chars(self):
        work = self.require_trusted_work()
        home = work / 'home'
        xdg = work / 'xdg'
        home.mkdir(mode=0o700)
        xdg.mkdir(mode=0o700)
        env = self.base_env(home)
        env['XDG_CONFIG_HOME'] = str(xdg)
        result = self.run_build('--arch', 'amd64', env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((xdg / 'node-toolchain/node24-24.22.3.json').read_bytes(), NODE_X64_RECIPE.read_bytes())
        self.assertEqual((xdg / 'node-toolchain/npm-mirror-1.json').read_bytes(), MIRROR_PROFILE.read_bytes())

        spaced = work / "operator's node dir"
        result = self.run_build('--arch', 'x64', '--recipe-dir', str(spaced), env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("operator'\"'\"'s node dir/node24-24.22.3.json", result.stdout)
        self.assertIn("operator'\"'\"'s node dir/npm-mirror-1.json", result.stdout)

    def test_atomic_reinstall_replaces_both_files(self):
        work = self.require_trusted_work()
        out_dir = work / 'out'
        out_dir.mkdir(mode=0o700)
        for name in ('node24-24.22.3.json', 'npm-mirror-1.json'):
            (out_dir / name).write_text('{"stale": true}\n', encoding='utf-8')
        result = self.run_build('--arch', 'x86_64', '--recipe-dir', str(out_dir), env=self.base_env(work))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((out_dir / 'node24-24.22.3.json').read_bytes(), NODE_X64_RECIPE.read_bytes())
        self.assertEqual((out_dir / 'npm-mirror-1.json').read_bytes(), MIRROR_PROFILE.read_bytes())
        self.assertEqual(len(list(out_dir.iterdir())), 2)

    def test_unsupported_architecture_fails_without_writing(self):
        work = self.require_trusted_work()
        out_dir = work / 'arch-out'
        for bad_arch in ('riscv64', 's390x'):
            with self.subTest(arch=bad_arch):
                result = self.run_build('--arch', bad_arch, '--recipe-dir', str(out_dir), env=self.base_env(work))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('aarch64', result.stderr)
                self.assertIn('x86_64', result.stderr)
                self.assertFalse(out_dir.exists())

    def test_refuses_root_user(self):
        work = self.require_trusted_work()
        fake_bin = work / 'fake-bin'
        fake_bin.mkdir(mode=0o700)
        fake_id = fake_bin / 'id'
        fake_id.write_text('#!/bin/sh\necho 0\n', encoding='utf-8')
        os.chmod(fake_id, 0o755)
        out_dir = work / 'root-out'
        env = self.base_env(work)
        env['PATH'] = f"{fake_bin}:{env['PATH']}"
        result = self.run_build('--arch', 'x86_64', '--recipe-dir', str(out_dir), env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('root', result.stderr.lower())
        self.assertFalse(out_dir.exists())

    def test_refuses_recipe_dir_inside_kit(self):
        for target in (ROOT, ROOT / 'nested-recipes'):
            with self.subTest(target=target):
                result = self.run_build('--arch', 'x86_64', '--recipe-dir', str(target))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('inside the kit', result.stderr)

    def test_refuses_untrusted_ancestor_and_symlink_recipe_dir(self):
        result = self.run_build('--arch', 'x86_64', '--recipe-dir', '/tmp/node-toolchain-untrusted-test')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('unsafe directory permissions', result.stderr)

        work = self.require_trusted_work()
        gw = work / 'gw-parent'
        gw.mkdir(mode=0o700)
        os.chmod(gw, 0o775)
        target = gw / 'out'
        result = self.run_build('--arch', 'x86_64', '--recipe-dir', str(target), env=self.base_env(work))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('chmod 700', result.stderr)
        self.assertFalse(target.exists())

        real_dir = work / 'real-out'
        real_dir.mkdir(mode=0o700)
        link_dir = work / 'link-out'
        link_dir.symlink_to(real_dir)
        result = self.run_build('--arch', 'x86_64', '--recipe-dir', str(link_dir), env=self.base_env(work))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('symlink', result.stderr)

    def test_kit_cloned_in_home_uses_tests_as_register_dir(self):
        work = self.require_trusted_work()
        home = work / 'home'
        home.mkdir(mode=0o700)
        kit_copy = home / 'node-toolchain'
        (kit_copy / 'recipes').mkdir(parents=True)
        (kit_copy / 'mirrors').mkdir(parents=True)
        (kit_copy / 'tests').mkdir(parents=True)
        shutil.copy2(BUILD_SH, kit_copy / 'build.sh')
        shutil.copy2(NODE_X64_RECIPE, kit_copy / 'recipes/node24.x86_64.json')
        shutil.copy2(NODE_ARM64_RECIPE, kit_copy / 'recipes/node24.aarch64.json')
        shutil.copy2(MIRROR_PROFILE, kit_copy / 'mirrors/npm.json')
        result = self.run_build('--arch', 'x86_64', script=kit_copy / 'build.sh', env=self.base_env(home))
        self.assertEqual(result.returncode, 0, result.stderr)
        expected_cd = f'cd {kit_copy / "tests"} && '
        self.assertIn(expected_cd + 'sandbox-container --container-toolchain add', result.stdout)
        self.assertIn(expected_cd + 'sandbox-container --container-mirror add', result.stdout)

    def test_custom_mirror_name_default_preserves_probe_path_and_no_register_hint(self):
        work = self.require_trusted_work()
        out_dir = work / 'custom-mirror'
        result = self.run_build(
            '--arch', 'x86_64',
            '--recipe-dir', str(out_dir),
            '--mirror-name', 'corporate-npm',
            '--mirror-default',
            '--no-register-hint',
            env=self.base_env(work),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        mirror_out = out_dir / 'corporate-npm-mirror-1.json'
        raw = mirror_out.read_bytes()
        self.assertNotIn(b'\r', raw)
        self.assertFalse(raw.startswith(b'\xef\xbb\xbf'))
        data = json.loads(raw.decode('utf-8'))
        self.assertEqual(data['name'], 'corporate-npm')
        self.assertIs(data['default'], True)
        self.assertEqual(data['upstreams'], [{
            'id': 'registry',
            'ecosystem': 'npm',
            'base_url': 'https://registry.npmjs.org/',
            'probe_path': 'ms',
        }])
        self.assertNotIn('--container-toolchain add', result.stdout)
        self.assertNotIn('--container-mirror add', result.stdout)

    def test_rejects_invalid_mirror_name_without_writing(self):
        work = self.require_trusted_work()
        out_dir = work / 'bad-mirror'
        for bad in ('BadName', '', '../escape', 'my npm'):
            with self.subTest(bad=bad):
                result = self.run_build('--arch', 'x86_64', '--recipe-dir', str(out_dir),
                                        '--mirror-name', bad, env=self.base_env(work))
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(out_dir.exists())


class SandboxCrossValidationTests(unittest.TestCase):
    def test_installed_dual_arch_files_pass_sandbox_container_validation(self):
        sandbox_root = find_sandbox_container()
        if sandbox_root is None:
            self.skipTest('Sibling sandbox-container checkout not found; set SANDBOX_CONTAINER_DIR to cross-validate')
        trusted_root = trusted_temp_root()
        if trusted_root is None:
            self.skipTest('No private trusted temp root found; set NODE_TOOLCHAIN_TEST_TMPDIR to a 0700 directory')

        with tempfile.TemporaryDirectory(prefix='node-tc-xval-', dir=str(trusted_root)) as raw_tmp:
            work = Path(raw_tmp)
            os.chmod(work, 0o700)
            home = work / 'home'
            home.mkdir(mode=0o700)
            xdg_data = work / 'xdg-data'
            xdg_data.mkdir(mode=0o700)

            kit_copy = home / 'node-toolchain'
            (kit_copy / 'recipes').mkdir(parents=True)
            (kit_copy / 'mirrors').mkdir(parents=True)
            (kit_copy / 'tests').mkdir(parents=True)
            shutil.copy2(BUILD_SH, kit_copy / 'build.sh')
            shutil.copy2(NODE_X64_RECIPE, kit_copy / 'recipes/node24.x86_64.json')
            shutil.copy2(NODE_ARM64_RECIPE, kit_copy / 'recipes/node24.aarch64.json')
            shutil.copy2(MIRROR_PROFILE, kit_copy / 'mirrors/npm.json')

            env = {
                'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
                'HOME': str(home),
                'XDG_DATA_HOME': str(xdg_data),
            }
            for arch_flag, subdir in (('x86_64', 'out-x64'), ('arm64', 'out-arm64')):
                res = subprocess.run(
                    ['bash', str(kit_copy / 'build.sh'), '--arch', arch_flag,
                     '--recipe-dir', str(home / '.config' / subdir)],
                    cwd=str(kit_copy),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(res.returncode, 0, res.stderr)

            custom_res = subprocess.run(
                ['bash', str(kit_copy / 'build.sh'), '--arch', 'x86_64',
                 '--recipe-dir', str(home / '.config/out-x64'),
                 '--mirror-name', 'corporate-npm', '--mirror-default', '--no-register-hint'],
                cwd=str(kit_copy),
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(custom_res.returncode, 0, custom_res.stderr)

            x64_recipe = home / '.config/out-x64/node24-24.22.3.json'
            arm_recipe = home / '.config/out-arm64/node24-24.22.3.json'
            mirror_out = home / '.config/out-x64/npm-mirror-1.json'
            custom_mirror_out = home / '.config/out-x64/corporate-npm-mirror-1.json'

            checker = """
import os, sys
from pathlib import Path

sandbox = Path(sys.argv[1])
x64_path = Path(sys.argv[2])
arm_path = Path(sys.argv[3])
mirror_path = Path(sys.argv[4])
custom_mirror_path = Path(sys.argv[5])
client_dir = Path(sys.argv[6])

sys.path.insert(0, str(sandbox / 'setup'))
sys.path.insert(0, str(sandbox / 'network'))

import toolchains
import mirrors
import mirror_settings

for path, expected_arch_token in ((x64_path, 'linux-x64'), (arm_path, 'linux-arm64')):
    toolchains.check_recipe_location(path, os.environ)
    recipe = toolchains.load_recipe(path)
    assert recipe['name'] == 'node24' and recipe['default'] is False
    assert expected_arch_token in recipe['sources'][0]['url']

assert mirrors.main(['add', str(mirror_path)], env=os.environ) == 0
assert mirrors.main(['add', str(custom_mirror_path)], env=os.environ) == 0

lib = mirrors.library_path(os.environ)
installed = mirrors.installed_profiles(lib)
assert set(installed) == {'npm', 'corporate-npm'}, installed
assert installed['npm']['default'] is False
assert installed['corporate-npm']['default'] is True
assert installed['corporate-npm']['upstreams'][0]['probe_path'] == 'ms'

npm_env = mirror_settings.settings(client_dir, {'npm': installed['npm']})
assert npm_env == {
    'npm_config_registry': 'http://127.0.0.1:18081/mirror/npm/registry/',
    'npm_config_audit': 'false',
}, npm_env
"""
            xval = subprocess.run(
                [sys.executable, '-I', '-c', checker,
                 str(sandbox_root), str(x64_recipe), str(arm_recipe),
                 str(mirror_out), str(custom_mirror_out), str(work / 'client')],
                cwd=str(kit_copy / 'tests'),
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(xval.returncode, 0, xval.stdout + '\n' + xval.stderr)


class SmokeScriptTests(unittest.TestCase):
    def setUp(self):
        root = trusted_temp_root()
        self.tmp = tempfile.TemporaryDirectory(prefix='node-tc-smoke-', dir=str(root) if root is not None else None)
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)

    def make_fake_toolchain(self):
        tc_root = self.work / 'toolchains'
        node_bin = tc_root / 'node24/bin'
        node_bin.mkdir(parents=True)

        fake_node = node_bin / 'node'
        fake_node.write_text(
            '#!/usr/bin/env bash\n'
            'set -euo pipefail\n'
            'if [ "${1:-}" = "--version" ]; then\n'
            '  echo "v24.22.3"\n'
            '  exit 0\n'
            'fi\n'
            'if [ "${1:-}" = "-e" ]; then\n'
            '  spec=${3:-}\n'
            '  pkg=${spec%@*}\n'
            '  [ -f "node_modules/$pkg/package.json" ] || exit 1\n'
            '  echo "installed $pkg@2.1.3"\n'
            '  exit 0\n'
            'fi\n'
            'if [ -f "${1:-}" ]; then\n'
            '  echo "node-smoke-ok:24.22.3"\n'
            '  exit 0\n'
            'fi\n'
            'exit 1\n',
            encoding='utf-8',
        )
        os.chmod(fake_node, 0o755)

        fake_npm = node_bin / 'npm'
        fake_npm.write_text(
            '#!/usr/bin/env bash\n'
            'set -euo pipefail\n'
            'if [ "${1:-}" = "--version" ]; then\n'
            '  echo "11.4.0"\n'
            '  exit 0\n'
            'fi\n'
            'if [ "${1:-}" = "init" ]; then\n'
            '  printf \'{"name":"smoke","version":"1.0.0"}\\n\' > package.json\n'
            '  exit 0\n'
            'fi\n'
            'if [ "${1:-}" = "install" ]; then\n'
            '  shift\n'
            '  seen_cache=0\n'
            '  seen_no_audit=0\n'
            '  pkg=""\n'
            '  while (($#)); do\n'
            '    case "$1" in\n'
            '      --cache) seen_cache=1; shift 2 ;;\n'
            '      --no-audit) seen_no_audit=1; shift ;;\n'
            '      --no-fund) shift ;;\n'
            '      --) shift; pkg=${1:-}; shift ;;\n'
            '      *) pkg=$1; shift ;;\n'
            '    esac\n'
            '  done\n'
            '  [ "$seen_cache" = 1 ] && [ "$seen_no_audit" = 1 ] && [ -n "$pkg" ] || exit 1\n'
            '  pkg_name=${pkg%@*}\n'
            '  mkdir -p "node_modules/$pkg_name"\n'
            '  printf \'{"name":"%s","version":"2.1.3"}\\n\' "$pkg_name" > "node_modules/$pkg_name/package.json"\n'
            '  exit 0\n'
            'fi\n'
            'exit 1\n',
            encoding='utf-8',
        )
        os.chmod(fake_npm, 0o755)

        (tc_root / 'node24/env.sh').write_text(
            "export npm_config_cache='/tmp/npm-cache'\n"
            f"export PATH='{node_bin}':\"$PATH\"\n",
            encoding='utf-8',
        )
        return tc_root

    def test_smoke_node_reports_missing_toolchain_with_no_leftovers(self):
        workspace = self.work / 'ws-missing'
        workspace.mkdir()
        env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'SANDBOX_TOOLCHAINS_MOUNT': str(self.work / 'missing')}
        result = subprocess.run(['bash', str(ROOT / 'tests/smoke-node.sh')], cwd=str(workspace),
                                env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('node24', result.stderr)
        self.assertIn('README.md', result.stderr)
        self.assertEqual(list(workspace.iterdir()), [])

    def test_smoke_node_refuses_shadowed_runtime_node(self):
        tc_root = self.make_fake_toolchain()
        workspace = self.work / 'ws-shadow'
        workspace.mkdir()
        env = {
            'PATH': f"{tc_root / 'node24/bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}",
            'SANDBOX_TOOLCHAINS_MOUNT': str(tc_root),
        }
        result = subprocess.run(['bash', str(ROOT / 'tests/smoke-node.sh')], cwd=str(workspace),
                                env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('shadowed', result.stderr)
        self.assertEqual(list(workspace.iterdir()), [])

    def test_smoke_node_passes_with_fake_toolchain_and_cleans_up(self):
        tc_root = self.make_fake_toolchain()
        workspace = self.work / 'ws-ok'
        workspace.mkdir()
        env = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'SANDBOX_TOOLCHAINS_MOUNT': str(tc_root)}
        result = subprocess.run(['bash', str(ROOT / 'tests/smoke-node.sh')], cwd=str(workspace),
                                env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Node.js offline smoke test passed (node24 24.22.3).', result.stdout)
        self.assertEqual(list(workspace.iterdir()), [])

    def test_smoke_npm_mirror_checks_env_and_cleans_up(self):
        tc_root = self.make_fake_toolchain()
        workspace = self.work / 'ws-mirror'
        workspace.mkdir()
        base = {
            'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
            'SANDBOX_TOOLCHAINS_MOUNT': str(tc_root),
        }

        no_reg = subprocess.run(['bash', str(ROOT / 'tests/smoke-npm-mirror.sh')], cwd=str(workspace),
                                env=base, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(no_reg.returncode, 0)
        self.assertIn('npm_config_registry', no_reg.stderr)
        self.assertIn('.sandbox-mirrors.json', no_reg.stderr)

        bad_audit = subprocess.run(
            ['bash', str(ROOT / 'tests/smoke-npm-mirror.sh')], cwd=str(workspace),
            env={
                **base,
                'npm_config_registry': 'http://127.0.0.1:18081/mirror/npm/registry/',
                'npm_config_audit': 'true',
            },
            capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(bad_audit.returncode, 0)
        self.assertIn('npm_config_audit', bad_audit.stderr)

        bad_spec = subprocess.run(
            ['bash', str(ROOT / 'tests/smoke-npm-mirror.sh'), '--registry=https://evil.example'],
            cwd=str(workspace),
            env={
                **base,
                'npm_config_registry': 'http://127.0.0.1:18081/mirror/npm/registry/',
                'npm_config_audit': 'false',
            },
            capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(bad_spec.returncode, 0)
        self.assertIn('Invalid package specification', bad_spec.stderr)

        ok = subprocess.run(
            ['bash', str(ROOT / 'tests/smoke-npm-mirror.sh')], cwd=str(workspace),
            env={
                **base,
                'npm_config_registry': 'http://127.0.0.1:18081/mirror/npm/registry/',
                'npm_config_audit': 'false',
            },
            capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn('npm mirror smoke test passed (ms).', ok.stdout)
        self.assertEqual(list(workspace.iterdir()), [])


class ReadmeTests(unittest.TestCase):
    def test_readme_covers_platforms_dual_arch_non_default_mirror_and_smoke_tests(self):
        text = (ROOT / 'README.md').read_text(encoding='utf-8')
        for expected in (
            'Linux and WSL2',
            'Windows (Podman Machine)',
            'macOS (Apple Silicon Podman Machine)',
            'recipes/node24.x86_64.json',
            'recipes/node24.aarch64.json',
            'mirrors/npm.json',
            'aarch64',
            'sandbox-ref-47+',
            'sandbox-ref-48+',
            'podman machine ssh',
            './build.sh',
            '.\\build.ps1',
            '--arch',
            '--recipe-dir',
            '--mirror-name',
            '--mirror-default',
            '--no-register-hint',
            '-MirrorDefault',
            '--container-toolchain add',
            '--container-toolchain remove node24',
            '--container-mirror add',
            '--container-mirror verify npm',
            '--container-mirror remove npm',
            '/toolchains/node24/env.sh',
            'Node.js 22',
            'npm_config_cache=/tmp/npm-cache',
            'npm_config_registry',
            'npm_config_audit=false',
            'probe_path',
            'package-lock.json',
            '.sandbox-mirrors.json',
            'host CA trust',
            'tests/smoke-node.sh',
            'tests/smoke-npm-mirror.sh',
            'tests\\build_ps1_tests.ps1',
            'NODE_TOOLCHAIN_TEST_TMPDIR',
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)
        self.assertNotIn('cd ~ &&', text)
        self.assertNotIn('cd "$HOME" &&', text)


if __name__ == '__main__':
    unittest.main()
