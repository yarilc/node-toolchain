"""Host unit tests for node-toolchain recipes, mirror profile, and build.sh."""

import atexit
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
KIT = 'node-toolchain'
VERSION = (ROOT / 'VERSION').read_text(encoding='utf-8').strip()
# The variables of a Hull session that provides the guest cache and scratch.
SESSION = {'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
           'HULL_CACHE_DIR': '/hull-cache', 'HULL_SCRATCH_DIR': '/hull-scratch'}
MAINTAINERS = '\n## Maintainers: working from a clone\n'
# The Hull wrappers that the registration hint of both build scripts names.
WRAPPERS = 'hull-core, hull-amber, hull-cobalt, hull-jade, hull-opal, hull-quartz or hull-slate'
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
    for var in ('NODE_TOOLCHAIN_TEST_TMPDIR', 'HULL_TEST_TMPDIR'):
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


_ASSEMBLED_REFERENCES = {}


def _resolve_reference_tree(checkout):
    """Return an assembled hull-core tree when checkout is the hull monorepo."""
    if (checkout / 'agent' / 'profile.json').is_file():
        return checkout
    if not (
        (checkout / 'tools' / 'assemble.py').is_file()
        and (checkout / 'products' / 'hull-core' / 'agent' / 'profile.json').is_file()
    ):
        return checkout
    key = str(checkout.resolve())
    cached = _ASSEMBLED_REFERENCES.get(key)
    if cached is not None and (cached / 'agent' / 'profile.json').is_file():
        return cached
    dest = Path(tempfile.mkdtemp(prefix='hull-ref-'))
    os.chmod(dest, 0o700)
    atexit.register(shutil.rmtree, dest, True)
    subprocess.run(
        [sys.executable, '-I', str(checkout / 'tools' / 'assemble.py'), 'build', 'hull-core', '--output', str(dest)],
        check=True,
        capture_output=True,
        text=True,
    )
    tree = dest / 'hull-core'
    _ASSEMBLED_REFERENCES[key] = tree
    return tree


def find_sandbox_container():
    """Locate sibling hull checkout for real cross-validation, if present."""
    override = os.environ.get('HULL_REFERENCE_DIR', '').strip()
    candidates = [Path(override)] if override else []
    candidates.append(ROOT.parent / 'hull')
    for candidate in candidates:
        if (candidate / 'setup/toolchains.py').is_file() and (candidate / 'setup/mirrors.py').is_file():
            return _resolve_reference_tree(candidate)
    return None


class RecipeAndMirrorTests(unittest.TestCase):
    def test_dual_arch_node24_recipes_are_pinned_schema_2(self):
        expected = {
            NODE_X64_RECIPE: (
                'https://nodejs.org/dist/v24.24.0/node-v24.24.0-linux-x64.tar.xz',
                'e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17',
            ),
            NODE_ARM64_RECIPE: (
                'https://nodejs.org/dist/v24.24.0/node-v24.24.0-linux-arm64.tar.xz',
                '1d72b6c0f94bed300f455af7a57c373b1b899cf6768c51176b336a200db5de31',
            ),
        }
        for path, (url, sha256) in expected.items():
            with self.subTest(recipe=path.name):
                recipe = json.loads(path.read_text(encoding='utf-8'))
                self.assertEqual(recipe['schema'], 2)
                self.assertEqual(recipe['name'], 'node24')
                self.assertEqual(recipe['version'], '24.24.0')
                self.assertIs(recipe['default'], False)
                self.assertEqual(recipe['path'], ['bin'])
                self.assertEqual(recipe['env'], {'npm_config_cache': {'value': '/hull-cache/npm'}})
                self.assertEqual(recipe['registries'], ['npm'])
                self.assertEqual(recipe['check'], ['node', '--version'])
                self.assertEqual(recipe['sources'], [{
                    'url': url,
                    'sha256': sha256,
                    'strip_components': 1,
                }])
                self.assertTrue(all(0 < len(note) <= 300 for note in recipe['notes']))
                self.assertTrue(any('own Node.js' in note and 'env.sh' in note for note in recipe['notes']))
                self.assertTrue(any('--hull-mirror add <file>' in note for note in recipe['notes']))

    def test_recipes_keep_data_off_memory_and_home_storage(self):
        # toolchain-kit-storage: caches go to /hull-cache, executed data to /hull-scratch.
        for path in (NODE_X64_RECIPE, NODE_ARM64_RECIPE):
            recipe = json.loads(path.read_text(encoding='utf-8'))
            self.assertNotIn('TMPDIR', recipe['env'], f'{path.name} sets TMPDIR')
            for name, item in recipe['env'].items():
                with self.subTest(recipe=path.name, variable=name):
                    self.assertNotRegex(item.get('value', ''), r'(^|[\s=:])(/tmp|/var/tmp|/hull-home)(/|:|\s|$)',
                                        f'{path.name}: {name} names /tmp, /var/tmp or /hull-home')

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
        self.assertIn(f'any sandbox wrapper ({WRAPPERS})', result.stdout)

        out_dir = home / '.config/node-toolchain'
        recipe_out = out_dir / 'node24-24.24.0.json'
        mirror_out = out_dir / 'npm-mirror-1.json'
        self.assertTrue(out_dir.is_dir())
        self.assertEqual(stat.S_IMODE(out_dir.stat().st_mode), 0o700)
        self.assertEqual(recipe_out.read_bytes(), NODE_X64_RECIPE.read_bytes())
        self.assertEqual(mirror_out.read_bytes(), MIRROR_PROFILE.read_bytes())
        self.assertEqual(
            sorted(p.name for p in out_dir.iterdir()),
            ['node24-24.24.0.json', 'npm-mirror-1.json'],
        )
        tc_idx = result.stdout.find('--hull-toolchain add ' + str(recipe_out))
        mirror_idx = result.stdout.find('--hull-mirror add ' + str(mirror_out))
        self.assertGreater(tc_idx, -1)
        self.assertGreater(mirror_idx, tc_idx)
        self.assertIn('hull-core --hull-mirror verify npm', result.stdout)
        self.assertIn('.hull-mirrors.json', result.stdout)

    def test_arm64_and_aarch64_install_reviewed_arm64_recipe(self):
        work = self.require_trusted_work()
        for arch_flag in ('arm64', 'aarch64'):
            with self.subTest(arch=arch_flag):
                out_dir = work / f'out-{arch_flag}'
                result = self.run_build('--arch', arch_flag, '--recipe-dir', str(out_dir), env=self.base_env(work))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((out_dir / 'node24-24.24.0.json').read_bytes(), NODE_ARM64_RECIPE.read_bytes())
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
        self.assertEqual((xdg / 'node-toolchain/node24-24.24.0.json').read_bytes(), NODE_X64_RECIPE.read_bytes())
        self.assertEqual((xdg / 'node-toolchain/npm-mirror-1.json').read_bytes(), MIRROR_PROFILE.read_bytes())

        spaced = work / "operator's node dir"
        result = self.run_build('--arch', 'x64', '--recipe-dir', str(spaced), env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("operator'\"'\"'s node dir/node24-24.24.0.json", result.stdout)
        self.assertIn("operator'\"'\"'s node dir/npm-mirror-1.json", result.stdout)

    def test_atomic_reinstall_replaces_both_files(self):
        work = self.require_trusted_work()
        out_dir = work / 'out'
        out_dir.mkdir(mode=0o700)
        for name in ('node24-24.24.0.json', 'npm-mirror-1.json'):
            (out_dir / name).write_text('{"stale": true}\n', encoding='utf-8')
        result = self.run_build('--arch', 'x86_64', '--recipe-dir', str(out_dir), env=self.base_env(work))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((out_dir / 'node24-24.24.0.json').read_bytes(), NODE_X64_RECIPE.read_bytes())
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
        self.assertIn(expected_cd + 'hull-core --hull-toolchain add', result.stdout)
        self.assertIn(expected_cd + 'hull-core --hull-mirror add', result.stdout)

    def test_kit_in_home_without_tests_directory_is_refused(self):
        work = self.require_trusted_work()
        home = work / 'home'
        home.mkdir(mode=0o700)
        kit_copy = home / f'{KIT}-v{VERSION}'
        (kit_copy / 'recipes').mkdir(parents=True)
        (kit_copy / 'mirrors').mkdir(parents=True)
        shutil.copy2(BUILD_SH, kit_copy / 'build.sh')
        shutil.copy2(NODE_X64_RECIPE, kit_copy / 'recipes/node24.x86_64.json')
        shutil.copy2(NODE_ARM64_RECIPE, kit_copy / 'recipes/node24.aarch64.json')
        shutil.copy2(MIRROR_PROFILE, kit_copy / 'mirrors/npm.json')
        result = self.run_build('--arch', 'x86_64', script=kit_copy / 'build.sh', env=self.base_env(home))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f'the kit has no tests directory ({kit_copy / "tests"}); move the kit into a subdirectory '
                      'such as ~/kits/ and run the build again', result.stderr)
        self.assertEqual(sorted(path.name for path in home.iterdir()), [kit_copy.name])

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
        self.assertNotIn('--hull-toolchain add', result.stdout)
        self.assertNotIn('--hull-mirror add', result.stdout)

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
            self.skipTest('Sibling hull checkout not found; set HULL_REFERENCE_DIR to cross-validate')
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

            x64_recipe = home / '.config/out-x64/node24-24.24.0.json'
            arm_recipe = home / '.config/out-arm64/node24-24.24.0.json'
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
            '  echo "v24.24.0"\n'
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
            '  echo "node-smoke-ok:24.24.0"\n'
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
            "export npm_config_cache='/hull-cache/npm'\n"
            f"export PATH='{node_bin}':\"$PATH\"\n",
            encoding='utf-8',
        )
        return tc_root

    def test_smoke_node_reports_missing_toolchain_with_no_leftovers(self):
        workspace = self.work / 'ws-missing'
        workspace.mkdir()
        env = {**SESSION, 'HULL_TOOLCHAINS_MOUNT': str(self.work / 'missing')}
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
            **SESSION,
            'PATH': f"{tc_root / 'node24/bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}",
            'HULL_TOOLCHAINS_MOUNT': str(tc_root),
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
        env = {**SESSION, 'HULL_TOOLCHAINS_MOUNT': str(tc_root)}
        result = subprocess.run(['bash', str(ROOT / 'tests/smoke-node.sh')], cwd=str(workspace),
                                env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Node.js offline smoke test passed (node24 24.24.0).', result.stdout)
        self.assertEqual(list(workspace.iterdir()), [])

    def test_smoke_tests_require_hull_cache_and_scratch(self):
        tc_root = self.make_fake_toolchain()
        workspace = self.work / 'ws-guard'
        workspace.mkdir()
        for script in ('tests/smoke-node.sh', 'tests/smoke-npm-mirror.sh'):
            for missing in ('HULL_CACHE_DIR', 'HULL_SCRATCH_DIR'):
                with self.subTest(script=script, missing=missing):
                    env = {**SESSION, 'HULL_TOOLCHAINS_MOUNT': str(tc_root)}
                    del env[missing]
                    result = subprocess.run(['bash', str(ROOT / script)], cwd=str(workspace),
                                            env=env, capture_output=True, text=True, timeout=30)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('HULL_CACHE_DIR=/hull-cache and HULL_SCRATCH_DIR=/hull-scratch', result.stderr)
                    self.assertIn('README prerequisites', result.stderr)
                    self.assertEqual(list(workspace.iterdir()), [])

    def test_smoke_npm_mirror_checks_env_and_cleans_up(self):
        tc_root = self.make_fake_toolchain()
        workspace = self.work / 'ws-mirror'
        workspace.mkdir()
        base = {
            **SESSION,
            'HULL_TOOLCHAINS_MOUNT': str(tc_root),
        }

        no_reg = subprocess.run(['bash', str(ROOT / 'tests/smoke-npm-mirror.sh')], cwd=str(workspace),
                                env=base, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(no_reg.returncode, 0)
        self.assertIn('npm_config_registry', no_reg.stderr)
        self.assertIn('.hull-mirrors.json', no_reg.stderr)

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
            'hull-opal',
            'podman machine ssh',
            './build.sh',
            '.\\build.ps1',
            '--arch',
            '--recipe-dir',
            '--mirror-name',
            '--mirror-default',
            '--no-register-hint',
            '-MirrorDefault',
            '--hull-toolchain add',
            '--hull-toolchain remove node24',
            '--hull-mirror add',
            '--hull-mirror verify npm',
            '--hull-mirror remove npm',
            '/toolchains/node24/env.sh',
            'own Node.js',
            'npm_config_cache=/hull-cache/npm',
            'npm_config_registry',
            'npm_config_audit=false',
            'probe_path',
            'package-lock.json',
            '.hull-mirrors.json',
            'host CA trust',
            'tests/smoke-node.sh',
            'tests/smoke-npm-mirror.sh',
            'tests\\build_ps1_tests.ps1',
            'NODE_TOOLCHAIN_TEST_TMPDIR',
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)
        self.assertNotIn('hull-ref-', text)
        self.assertNotIn('cd ~ &&', text)
        self.assertNotIn('cd "$HOME" &&', text)


    def test_readme_describes_libraries_and_podman_machine_recreation(self):
        text = (ROOT / 'README.md').read_text(encoding='utf-8')

        def section(heading):
            start = text.index(heading + '\n')
            match = re.search(r'^(?:##|###) ', text[start + len(heading) + 1:], re.M)
            end = start + len(heading) + 1 + match.start() if match else len(text)
            return text[start:end]

        operators = section('## Operators')
        windows = section('### Windows (Podman Machine)')
        macos = section('### macOS (Apple Silicon Podman Machine)')
        for expected in (
            '~/.local/share/hull-toolchains',
            '~/.local/share/hull-mirrors',
            'standalone WSL2',
            '%USERPROFILE%\\.config\\hull\\shared\\',
            '~/.config/hull/shared/',
        ):
            with self.subTest(section='Operators', expected=expected):
                self.assertIn(expected, operators)
        for expected in (
            '%USERPROFILE%\\.config\\hull\\shared\\mirrors\\',
            '%USERPROFILE%\\.config\\hull\\shared\\toolchains\\',
            'hull-core --hull-toolchain restore',
            'podman machine stop hull',
            'podman machine set hull --import-native-ca',
            'podman machine start hull',
        ):
            with self.subTest(section='Windows', expected=expected):
                self.assertIn(expected, windows)
        for expected in (
            '~/.config/hull/shared/mirrors/',
            '~/.config/hull/shared/toolchains/',
            'hull-core --hull-toolchain restore',
        ):
            with self.subTest(section='macOS', expected=expected):
                self.assertIn(expected, macos)
        with self.subTest(section='README'):
            self.assertNotIn('its toolchain and mirror libraries are removed', text)
            self.assertNotRegex(text, r'podman machine (?:stop|start|set)(?! hull\b)')

    def test_readme_names_the_minimum_hull_in_every_platform_section(self):
        text = (ROOT / 'README.md').read_text(encoding='utf-8')
        for title in ('### Linux and WSL2', '### Windows (Podman Machine)',
                      '### macOS (Apple Silicon Podman Machine)'):
            start = text.index(title + '\n')
            match = re.search(r'^(?:##|###) ', text[start + len(title) + 1:], re.M)
            end = start + len(title) + 1 + match.start() if match else len(text)
            section = text[start:end]
            for expected in ('**a Hull release at `v1.2.0` or later**',
                             'HULL_CACHE_DIR=/hull-cache',
                             'HULL_SCRATCH_DIR=/hull-scratch',
                             'echo "$HULL_CACHE_DIR $HULL_SCRATCH_DIR"'):
                with self.subTest(section=title, expected=expected):
                    self.assertIn(expected, section)

    def test_readme_installs_the_release_of_version(self):
        text = (ROOT / 'README.md').read_text(encoding='utf-8')
        operator, heading, maintainers = text.partition(MAINTAINERS)
        self.assertTrue(heading, 'missing maintainer section')
        for repo_only in ('git clone', 'git pull', 'tests/', 'tests\\', 'unittest', 'this checkout'):
            with self.subTest(repo_only=repo_only):
                self.assertNotIn(repo_only, operator)
        self.assertIn(f'git clone https://github.com/yarilc/{KIT}.git', maintainers)
        self.assertIn('git pull', maintainers)
        download = f'https://github.com/yarilc/{KIT}/releases/download/v{VERSION}/'
        attestation = f'--signer-workflow yarilc/{KIT}/.github/workflows/release.yml'
        sections = {
            '### Linux and WSL2': (f'{download}{KIT}-v{VERSION}.tar.gz', f"grep ' {KIT}-v{VERSION}.tar.gz$' SHA256SUMS | sha256sum -c -",
                                   f'tar -xzf {KIT}-v{VERSION}.tar.gz', f'cd ~/kits/{KIT}-v{VERSION}'),
            '### Windows (Podman Machine)': (f'{download}{KIT}-v{VERSION}.zip', 'Get-FileHash', 'Unblock-File',
                                             f'Expand-Archive -LiteralPath {KIT}-v{VERSION}.zip -DestinationPath C:\\Kits',
                                             f'Set-Location -LiteralPath C:\\Kits\\{KIT}-v{VERSION}'),
            '### macOS (Apple Silicon Podman Machine)': (f'{download}{KIT}-v{VERSION}.tar.gz',
                                                         f"grep ' {KIT}-v{VERSION}.tar.gz$' SHA256SUMS | shasum -a 256 -c -",
                                                         f'cd ~/kits/{KIT}-v{VERSION}'),
        }
        headings = list(sections)
        for index, title in enumerate(headings):
            start = operator.index(title + '\n')
            end = operator.index('\n## ', start)
            if index + 1 < len(headings):
                end = min(end, operator.index(headings[index + 1] + '\n'))
            section = operator[start:end]
            for expected in ('#### Install from a release', f'{download}SHA256SUMS', 'gh attestation verify',
                             attestation, *sections[title]):
                with self.subTest(section=title, expected=expected):
                    self.assertIn(expected, section)
        for expected in (f'cd /home/me/kits/{KIT}-v{VERSION} && hull-core --hull-toolchain add',
                         f"Set-Location -LiteralPath 'C:\\Kits\\{KIT}-v{VERSION}'",
                         'does not prove where the archive came from', '## Upgrading and rolling back',
                         'hull-core --hull-toolchain verify node24'):
            with self.subTest(expected=expected):
                self.assertIn(expected, operator)


if __name__ == '__main__':
    unittest.main()
