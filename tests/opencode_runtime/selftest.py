#!/usr/bin/python3
"""Deterministic U7 boundary tests; never launch a native runtime/SIF/candidate.

Requires --bundle (read-only staged inputs), --data-root and --output (fresh
external local-check directory). Retains transcripts/fixtures separately from
native evidence. RealToolContracts uses the pinned real tool with disclosed
fake native/image observations; only tests inject them, never the native CLI.
"""
import argparse
import importlib.util
import contextlib
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import socket
import sys
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import run
import probe
import stage

spec = importlib.util.spec_from_file_location('profile_runtime', run.CODE / 'profile-runtime.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)
LOCAL = None


class Boundaries(unittest.TestCase):
    """Retain private fixtures testing refusal, reporting, identity and exact cleanup.

    setUp allocates only beneath explicit LOCAL; no runtime/candidate is launched.
    Assertions raise through unittest and transcript is retained by main.
    """

    def setUp(self):
        """Allocate local-only report and output parent; return None or raise on I/O."""
        self.patch = patch.object(run, 'RESULTS', LOCAL / ('t-' + secrets.token_hex(3)))
        self.patch.start()
        run.RESULTS.mkdir()
        self.r = run.Run()
        self.r.data.update(schema='mkchad.u7-local-boundary-fixture/v2',
                           scope='LOCAL FIXTURE ONLY: mocked boundaries, no native proof')
        self.r.save()

    def tearDown(self):
        """Restore module output selection; retain local fixtures and reports."""
        self.patch.stop()

    def test_container_refusal_writes_report_without_dispatch(self):
        with patch.object(run, 'container_markers', return_value=['SINGULARITY_CONTAINER']), patch.object(run.subprocess, 'Popen') as child:
            with self.assertRaisesRegex(run.Unavailable, 'run from host shell'):
                self.r.prepare(None)
            child.assert_not_called()
        self.r.data['status'] = 'unavailable'
        self.r.save()
        self.assertEqual(json.loads((run.RESULTS / 'latest-result.json').read_text())['status'], 'unavailable')
        self.assertTrue((self.r.root / 'RESULTS.md').is_file())

    def test_private_real_installer_complete_package_and_bash_syntax(self):
        home = self.r.root / 'install-home'
        home.mkdir(mode=0o700)
        env = {'HOME': str(home), 'PATH': run.SYSTEM_PATH, 'LANG': 'C', 'LC_ALL': 'C', 'TMPDIR': str(home)}
        installer = run.ROOT / 'inputs/wrappers/bin/install_nvim.sh'
        subprocess.run(['/bin/bash', str(installer)], env=env, cwd=home, check=True, timeout=30)
        subprocess.run(['/bin/bash', str(installer), '--check'], env=env, cwd=home, check=True, timeout=30)
        installed = home / '.local/bin'
        for tool in (run.ROOT / 'inputs/tools').iterdir():
            shutil.copyfile(tool, installed / tool.name)
            (installed / tool.name).chmod(0o755)
        selected = subprocess.check_output(['/bin/bash', '-c',
            '. "$HOME/.local/bin/ct_launcher.sh"; ct_launcher_path ct_exec.sh'], env=env, cwd=home, timeout=5).decode().strip()
        self.assertEqual(selected, str(installed / 'ct_exec.sh'))
        for script in [installer, *(run.ROOT / 'inputs/wrappers/nvim/bin').iterdir(),
                       *(p for p in (run.ROOT / 'inputs/tools').iterdir() if p.suffix == '.sh')]:
            subprocess.run(['/bin/bash', '-n', str(script)], env=env, cwd=home, check=True, timeout=5)
        manifest = json.loads((run.ROOT / 'manifest.json').read_text())
        actual = json.loads(subprocess.check_output([str(installed / 'container-tools'), '--version', '--json'],
                                                    env=env, cwd=home, timeout=5))
        self.assertEqual(actual, manifest['tools_identity'])

    def test_malformed_and_missing_runtime_before_dispatch(self):
        with patch.object(run, 'container_markers', return_value=[]), patch.object(run.subprocess, 'Popen') as child:
            for candidate in ('relative/singularity', '/no-such-u7-runtime/singularity', '/usr/bin/python3'):
                with self.assertRaises(run.Unavailable):
                    self.r.prepare(candidate)
            child.assert_not_called()

    def test_local_fixture_refused_as_native_before_dispatch(self):
        native = self.r.root / 'singularity'
        shutil.copyfile(run.CODE / 'fixture-native.py', native)
        native.chmod(0o755)
        with patch.object(run, 'container_markers', return_value=[]), patch.object(run.subprocess, 'Popen') as child:
            with self.assertRaisesRegex(run.Unavailable, 'local fixture'):
                self.r.prepare(str(native))
            child.assert_not_called()
        for text in ('LOCAL FIXTURE ONLY, not a native runtime', '', 'unexpected tool'):
            with self.assertRaises(run.Unavailable):
                run.validate_native_version(text)
        run.validate_native_version('singularity-ce version v3.10.0.r115.ge4932a5d3')

    def test_native_opt_in_required_without_allocating_outputs(self):
        with patch.object(sys, 'argv', ['run.py']), patch.object(run, 'Run') as allocate, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run.main(), 77)
            allocate.assert_not_called()

    def test_explicit_roots_reject_unrooted_checkout_and_bundle_outputs(self):
        bundle, authority = run.ROOT, run.AUTHORITY
        with patch.object(run, 'ROOT'), patch.object(run, 'AUTHORITY'), patch.object(run, 'RESULTS'):
            for output in ('relative', str(run.CODE / 'output'), str(bundle / 'local-checks'),
                           str(authority), '/unrooted-u7-results'):
                with self.assertRaises(ValueError):
                    run.configure(str(bundle), str(authority), output)

    def test_stage_snapshot_and_reuse_refusal_without_candidate_execution(self):
        """Stage selected-version synthetic bytes; refuse reuse and metadata mismatch."""
        inputs = self.r.root / 'stage-inputs'
        (inputs / 'package/bin').mkdir(parents=True)
        binary = inputs / 'package/bin/opencode'
        binary.write_bytes(b'LOCAL STAGING FIXTURE ONLY: never executable')
        metadata = json.loads((run.ROOT / 'inputs/package/package.json').read_text())
        metadata['mkchad']['binarySha256'] = run.sha(binary)
        (inputs / 'package/package.json').write_text(json.dumps(metadata))
        tarball, image = inputs / 'fixture.tgz', inputs / 'placeholder.sif'
        tarball.write_bytes(b'LOCAL STAGING FIXTURE ONLY: not a tarball')
        image.write_bytes(b'LOCAL STAGING FIXTURE ONLY: not a SIF')
        pins = json.loads((run.ROOT / 'manifest.json').read_text())['sources']
        output = self.r.root / 'snapshot'
        args = argparse.Namespace(output=str(output), data_root=str(run.AUTHORITY),
            wrapper_source=str(run.CODE.parents[1]), wrapper_commit=pins['msk_containers'],
            mkchad_source=str(run.CODE.parents[2] / 'mkchad'), mkchad_commit=pins['mkchad'],
            tools_bin=str(run.ROOT / 'inputs/tools'), tools_commit=pins['msk_containers/container_tools'],
            package=str(inputs / 'package'), tarball=str(tarball), image=str(image),
            image_sha256=run.sha(image), binary_sha256=run.sha(binary), tarball_sha256=run.sha(tarball),
            candidate_version=metadata['version'])
        manifest = stage.stage(args)
        self.assertEqual(manifest['sources'], pins)
        self.assertEqual(manifest['candidate']['version'], metadata['version'])
        self.assertEqual(run.sha(output / 'probe.py'), run.sha(run.CODE / 'probe.py'))
        self.assertFalse((output / 'fixture-native.py').exists())
        self.assertEqual(manifest['files']['inputs/package/bin/opencode']['sha256'], run.sha(binary))
        before = (output / 'manifest.json').read_bytes()
        with self.assertRaises(FileExistsError):
            stage.stage(args)
        self.assertEqual((output / 'manifest.json').read_bytes(), before)
        args.output = str(self.r.root / 'mismatch-unallocated')
        args.binary_sha256 = '0' * 64
        with self.assertRaisesRegex(ValueError, 'metadata differs'):
            stage.stage(args)
        self.assertFalse(Path(args.output).exists())

    def test_staging_rejects_symbolic_or_changed_artifact(self):
        source = self.r.root / 'artifact'
        source.write_bytes(b'fixture artifact')
        link = self.r.root / 'symbolic-artifact'
        link.symlink_to(source)
        target = self.r.root / 'never-copied'
        for path, expected in ((link, None), (source, '0' * 64)):
            with self.assertRaises(ValueError):
                stage.copy_checked(path, target, expected)
            self.assertFalse(target.exists())

    def test_timeout_and_secret_redaction_retained(self):
        with self.assertRaises(TimeoutError):
            self.r.command('timeout', ['/usr/bin/python3', '-c', 'import time; time.sleep(5)'], timeout=0.05)
        phase = json.loads((self.r.root / 'result.json').read_text())['phases'][-1]
        self.assertTrue(phase['timeout'])
        self.assertIsNotNone(phase['exit'])
        self.r.command('redaction', ['/usr/bin/python3', '-c', 'import sys; print(sys.stdin.read())'], stdin=self.r.password.encode())
        self.assertNotIn(self.r.password, (self.r.root / 'redaction.stdout').read_text())

    def test_cleanup_cannot_reset_an_exhausted_combined_budget(self):
        self.r.deadline = 0
        with patch.object(run.subprocess, 'Popen') as child:
            with self.assertRaisesRegex(TimeoutError, 'total test budget'):
                self.r.command('expired-cleanup', ['/bin/true'])
            child.assert_not_called()

    def test_interrupted_child_retains_exit_and_evidence(self):
        with patch.object(run.subprocess.Popen, 'communicate', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.r.command('interrupted', ['/usr/bin/python3', '-c', 'import time; time.sleep(5)'])
        phase = json.loads((self.r.root / 'result.json').read_text())['phases'][-1]
        self.assertIsNotNone(phase['exit'])
        self.assertEqual(phase['status'], 'failed')

    def test_exact_profile_mismatch_refuses_cleanup(self):
        digest = 'a' * 64
        value = {k: '' for k in run.PROFILE_KEYS}
        value.update(schema='container-tools.instance-profile-inspect/v1', schema_version=1,
                     path_encoding='backslash-escaped-bytes', profile_digest=digest,
                     record_digest='b' * 64, instance_name='mkchad-' + digest[:32], home='/task/h')
        run.validate_profile(value, {'home': '/task/h', 'profile_digest': digest})
        for key, wrong in [('home', '/live/home'), ('instance_name', 'mkchad-c'), ('schema_version', 2)]:
            broken = dict(value, **{key: wrong})
            with self.assertRaises(ValueError):
                run.validate_profile(broken, {'home': '/task/h', 'profile_digest': digest})
        self.r.dispatch_attempted = True
        self.r.expected = {'instance_name': value['instance_name']}
        with patch.object(self.r, 'inspect', side_effect=ValueError('mismatched profile')), patch.object(self.r, 'wrapper') as wrapper, patch.object(self.r, 'command') as command:
            self.r.cleanup()
            wrapper.assert_not_called()
            command.assert_not_called()
        self.assertEqual(self.r.data['cleanup']['status'], 'incomplete')

    def test_verified_cleanup_orders_managed_stop_before_native_stop(self):
        self.r.dispatch_attempted = True
        self.r.backend = 'singularity'
        self.r.state_file = self.r.root / 'absent-state'
        self.r.control = self.r.root / 'absent-control'
        self.r.expected = {'instance_name': 'mkchad-' + 'a' * 32}
        order = []
        def command(name, argv, **kwargs):
            order.append(name)
            return ('{"instances":[]}', 0)
        with patch.object(self.r, 'inspect', return_value={'verified': True}), patch.object(self.r, 'wrapper', side_effect=lambda *a, **k: order.append('managed-stop')), patch.object(self.r, 'command', side_effect=command):
            self.r.cleanup()
        self.assertEqual(order, ['managed-stop', 'cleanup-exact-instance', 'cleanup-absence'])
        self.assertEqual(self.r.data['cleanup']['status'], 'complete')

    def test_native_scope_blocks_live_mount_and_unscoped_list(self):
        profile = {'runtime': '/usr/bin/singularity', 'authority': str(run.AUTHORITY),
                   'image': '/chosen.sif', 'instance': 'mkchad-' + 'a' * 32,
                   'home': str(self.r.root), 'root': str(self.r.root), 'bundle': str(run.ROOT),
                   'tmp': str(self.r.root / 't'), 'payload_env': {'OPENCODE_DB': str(self.r.root / 'db')}}
        for argv in (['instance', 'stop', '--all'], ['instance', 'list', '--json'],
                     ['exec', '--bind', '/home:/home', '/chosen.sif', '/bin/true'],
                     ['exec', 'instance://mkchad-' + 'b' * 32, '/bin/true']):
            with self.assertRaises(ValueError):
                runtime.native_command(profile, argv)
        command = runtime.native_command(profile, ['exec', '/chosen.sif', '/bin/true'])
        self.assertIn('--cleanenv', command)
        self.assertIn('cwd,hostfs,bind-paths', command)
        self.assertIn(profile['home'] + ':' + profile['home'], command)
        instance_command = runtime.native_command(profile, ['exec', 'instance://' + profile['instance'], '/bin/true'])
        self.assertNotIn('--home', instance_command)
        self.assertNotIn('--bind', instance_command)
        with self.assertRaises(ValueError):
            runtime.native_command(profile, ['exec', '--home', profile['home'], 'instance://' + profile['instance'], '/bin/true'])

    def test_closed_identity_and_exact_absence(self):
        valid = {'schema': 'container-tools.instance-identity/v1', 'identity': 'a' * 64}
        self.assertEqual(run.identity_digest(valid), 'a' * 64)
        for value in (dict(valid, extra=True), dict(valid, identity='a' * 32), dict(valid, schema='future'), []):
            with self.assertRaises(ValueError):
                run.identity_digest(value)
        for value in ([], {'instances': []}):
            self.assertTrue(run.exact_absence(value))
        for value in ({}, {'instances': None}, {'instances': [], 'extra': True}, {'instances': ['existing']}):
            self.assertFalse(run.exact_absence(value))

    def test_different_valid_records_refuse_before_managed_stop(self):
        self.r.dispatch_attempted = True
        self.r.expected = {'instance_name': 'mkchad-' + 'a' * 32}
        with patch.object(self.r, 'inspect', side_effect=[{'record': 'root'}, {'record': 'native'}]), patch.object(self.r, 'wrapper') as wrapper, patch.object(self.r, 'command') as command:
            self.r.cleanup()
            wrapper.assert_not_called()
            command.assert_not_called()
        self.assertEqual(self.r.data['cleanup']['status'], 'incomplete')

    def test_managed_stop_failure_never_permits_native_stop(self):
        self.r.dispatch_attempted = True
        self.r.expected = {'instance_name': 'mkchad-' + 'a' * 32}
        with patch.object(self.r, 'inspect', return_value={'verified': True}), patch.object(self.r, 'wrapper', side_effect=ValueError('fixture stop failure')), patch.object(self.r, 'command') as command:
            self.r.cleanup()
            command.assert_not_called()
        self.assertEqual(self.r.data['cleanup']['status'], 'incomplete')

    def test_published_state_cwd_is_home_not_payload_or_state_root(self):
        self.r.home, self.r.work = self.r.root / 'h', self.r.root / 'w'
        self.r.state_file = self.r.root / 's/state.json'
        self.r.state_file.parent.mkdir()
        self.r.control = self.r.state_file.with_name('control.sock')
        with socket.socket(socket.AF_UNIX) as control:
            control.bind(str(self.r.control))
            identity = self.r.control.stat()
            state = {'schema': 4, 'transport': 'tls-proxy', 'cwd': str(self.r.home),
                     'backend': {'server_version': '2.0.26-mkchad.0', 'argv': ['opencode', 'serve'],
                                 'executable': '/opt/msk/npm-global/linux-x64-node24/lib/node_modules/opencode-ai/bin/opencode'},
                     'broker': {'control_dev': str(identity.st_dev), 'control_ino': str(identity.st_ino)}}
            self.r.state_file.write_text(json.dumps(state))
            self.assertEqual(self.r.state_snapshot('home')['cwd'], str(self.r.home))
            self.r.version = '2.0.26-mkchad.1'
            with self.assertRaisesRegex(ValueError, 'selected explicit foreground v2 serve'):
                self.r.state_snapshot('old-binary')
            state['backend']['server_version'] = self.r.version
            self.r.state_file.write_text(json.dumps(state))
            self.assertEqual(self.r.state_snapshot('u29')['backend']['server_version'], self.r.version)
            for wrong in (self.r.work, self.r.state_file.parent):
                with self.subTest(cwd=str(wrong)):
                    self.r.state_file.write_text(json.dumps(dict(state, cwd=str(wrong))))
                    with self.assertRaises(ValueError):
                        self.r.state_snapshot('wrong')

    def test_u29_image_bytes_cannot_be_masked_by_writable_package(self):
        self.r.version = '2.0.26-mkchad.1'
        self.r.image = self.r.root / 'placeholder.sif'
        self.r.data['provenance'] = {'candidate': {'binary_sha256': 'fixture-hash'}}
        evidence = dict(version=self.r.version, binary_sha256='fixture-hash',
                        manifest_version=self.r.version, node_prefix_key='linux-x64-node24')
        with patch.object(self.r, 'command', return_value=(json.dumps(evidence), 0)) as command:
            self.r.verify_image_candidate(self.r.root / 'rt/singularity')
            self.assertIn('exec', command.call_args.args[1])
        for field, wrong in [('version', '1.18.35-mkchad.2'), ('binary_sha256', 'old'),
                             ('manifest_version', '2.0.26-mkchad.0'),
                             ('node_prefix_key', 'linux-arm64-node24'),
                             ('node_prefix_key', 'linux-x64-node22')]:
            with self.subTest(field=field, wrong=wrong), patch.object(self.r, 'command',
                    return_value=(json.dumps(dict(evidence, **{field: wrong})), 0)):
                with self.assertRaisesRegex(ValueError, 'image-candidate'):
                    self.r.verify_image_candidate(self.r.root / 'rt/singularity')

    def test_identity_distinguishes_detached_backend_and_caller_cwd(self):
        self.r.home, self.r.work = self.r.root / 'h', self.r.root / 'w'
        self.r.state_file = self.r.root / 's/state.json'
        keys = ('HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME')
        self.r.env.update({key: str(self.r.home / key) for key in keys})
        self.r.profile = {'payload_env': {'OPENCODE_DB': str(self.r.home / 'fixture.db')}}
        self.r.data['provenance'] = {'candidate': {'binary_sha256': 'fixture-hash'}}
        env = {key: self.r.env[key] for key in keys}
        env.update(OPENCODE_DB=self.r.profile['payload_env']['OPENCODE_DB'],
                   XDG_RUNTIME_DIR=str(self.r.home / '.local/share/mkchad/tmp'),
                   NPM_CONFIG_PREFIX='/opt/msk/npm-global/linux-x64-node24',
                   MSK_NPM_GLOBAL_ROOT='/opt/msk/npm-global/linux-x64-node24')
        identity = {'cwd': str(self.r.work), 'backend_cwd': str(self.r.state_file.parent),
                    'environment': env, 'backend_environment': env, 'architecture': 'x86_64',
                    'node_prefix_key': 'linux-x64-node24', 'candidate_version': '2.0.26-mkchad.0',
                    'binary_sha256': 'fixture-hash'}
        class IdentityComplete(Exception):
            pass
        with patch.object(self.r, 'wrapper'), patch.object(self.r, 'state_snapshot'), patch.object(self.r, 'inspect'), patch.object(self.r, 'http', side_effect=IdentityComplete):
            with patch.object(self.r, 'command', return_value=(json.dumps(identity), 0)):
                with self.assertRaises(IdentityComplete):
                    self.r.evidence()
            self.assertEqual(self.r.data['checks']['identity'], 'passed')
            for field, wrong in [('cwd', self.r.home), ('cwd', self.r.state_file.parent),
                                 ('backend_cwd', self.r.home), ('backend_cwd', self.r.work)]:
                with self.subTest(field=field, cwd=str(wrong)):
                    with patch.object(self.r, 'command', return_value=(json.dumps(dict(identity, **{field: str(wrong)})), 0)):
                        with self.assertRaisesRegex(ValueError, 'check failed: identity'):
                            self.r.evidence()

    def probe_boundary(self, mutation=None, during=None):
        """Return (output, reads, error) for optional state mutation/read fault on local proc fixture.

        Creates only task-owned fake proc entries; patches proc reads without
        inspecting unrelated processes. No signals/native execution are possible.
        """
        root = self.r.root / ('proc-' + secrets.token_hex(3))
        root.mkdir(mode=0o700)
        proc = root / 'selected'
        proc.mkdir()
        executable = root / 'executable'
        executable.write_bytes(b'fixture executable')
        executable_stat = executable.stat()
        (proc / 'exe').symlink_to(executable)
        (proc / 'cwd').symlink_to(root)
        stat_text = '424242 (fixture name) S ' + ' '.join(['0'] * 18 + ['12345', '0'])
        (proc / 'stat').write_text(stat_text)
        (proc / 'cmdline').write_bytes(b'fixture\0serve\0')
        (proc / 'environ').write_bytes(b'HOME=/fixture/home\0OPENCODE_DB=/fixture/db\0OPENCODE_SERVER_PASSWORD=synthetic-private\0')
        state = {'boot_id': 'fixture-boot', 'backend': {'pid': 424242, 'start_time': '12345',
                 'argv': ['fixture', 'serve'], 'process_executable': str(executable),
                 'process_executable_dev': str(executable_stat.st_dev),
                 'process_executable_ino': str(executable_stat.st_ino), 'executable': str(executable),
                 'executable_dev': str(executable_stat.st_dev), 'executable_ino': str(executable_stat.st_ino)}}
        if mutation:
            mutation(state)
        state_file = root / 'state.json'
        state_file.write_text(json.dumps(state))
        fixture = root / 'fixture.json'
        fixture.write_text(json.dumps({'root': str(root), 'state_file': str(state_file)}))
        reads, output = [], io.StringIO()
        real_bytes, real_text, real_open, real_link = Path.read_bytes, Path.read_text, os.open, os.readlink
        def mapped(path):
            path = str(path)
            if path == '/proc/424242' or path.startswith('/proc/424242/'):
                return proc / path.removeprefix('/proc/424242').lstrip('/')
            return Path(path)
        def read_bytes(path):
            if str(path) == '/opt/msk/npm-global/linux-x64-node24/bin/opencode':
                return b'candidate'
            if str(path) == '/proc/424242/environ':
                reads.append('environ')
            return real_bytes(mapped(path))
        def read_text(path, *args, **kwargs):
            if str(path) == '/proc/sys/kernel/random/boot_id':
                return 'fixture-boot\n'
            return real_text(mapped(path), *args, **kwargs)
        def open_fd(path, *args, **kwargs):
            if str(path) == 'environ' and kwargs.get('dir_fd') is not None:
                reads.append('environ')
                if during == 'birth-change-environ':
                    (proc / 'stat').write_text(stat_text.replace('12345', '12346'))
            return real_open(mapped(path) if kwargs.get('dir_fd') is None else path, *args, **kwargs)
        def readlink(path, *args, **kwargs):
            if str(path) in ('cwd', '/proc/424242/cwd'):
                reads.append('cwd')
                if during == 'denied':
                    raise PermissionError('fixture procfs denial')
                if during == 'birth-change':
                    (proc / 'stat').write_text(stat_text.replace('12345', '12346'))
            return real_link(mapped(path) if kwargs.get('dir_fd') is None else path, *args, **kwargs)
        with patch.object(sys, 'argv', ['probe.py', 'identity', str(fixture)]), patch.dict(os.environ, {'HOME': '/fixture/home'}, clear=True), patch.object(Path, 'read_bytes', read_bytes), patch.object(Path, 'read_text', read_text), patch.object(probe.os, 'open', open_fd), patch.object(probe.os, 'readlink', readlink), patch.object(probe.subprocess, 'check_output', return_value=b'fixture-version\n'), contextlib.redirect_stdout(output):
            try:
                probe.main()
            except (ValueError, OSError) as error:
                return output.getvalue(), reads, error
        return output.getvalue(), reads, None

    def test_probe_wrong_birth_refuses_before_sensitive_reads(self):
        output, reads, error = self.probe_boundary(lambda state: state['backend'].update(start_time='12346'))
        self.assertIsInstance(error, ValueError)
        self.assertEqual(reads, [])
        self.assertEqual(output, '')

    def test_probe_valid_identity_outputs_only_selected_nonsecret_environment(self):
        output, reads, error = self.probe_boundary()
        self.assertIsNone(error)
        self.assertEqual(reads, ['cwd', 'environ'])
        value = json.loads(output)
        self.assertEqual(value['backend_environment']['HOME'], '/fixture/home')
        self.assertEqual(value['backend_environment']['OPENCODE_DB'], '/fixture/db')
        self.assertEqual(set(value['backend_environment']), {'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME',
                         'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_RUNTIME_DIR', 'OPENCODE_DB'})
        self.assertNotIn('synthetic-private', output)
        self.assertNotIn('OPENCODE_SERVER_PASSWORD', output)

    def test_probe_boot_argv_and_executable_mismatches_refuse_reads(self):
        mutations = [lambda s: s.update(boot_id='wrong-boot'),
                     lambda s: s['backend'].update(argv=['other', 'serve']),
                     lambda s: s['backend'].update(process_executable_ino='0'),
                     lambda s: s['backend'].update(executable_ino='0'),
                     lambda s: s['backend'].update(pid=True)]
        for index, mutation in enumerate(mutations):
            with self.subTest(mismatch=index):
                output, reads, error = self.probe_boundary(mutation)
                self.assertIsInstance(error, ValueError)
                self.assertEqual(reads, [])
                self.assertEqual(output, '')

    def test_probe_birth_change_during_cwd_read_refuses_environment_and_output(self):
        output, reads, error = self.probe_boundary(during='birth-change')
        self.assertIsInstance(error, ValueError)
        self.assertEqual(reads, ['cwd'])
        self.assertEqual(output, '')

    def test_probe_procfs_denial_is_failure_without_output(self):
        output, reads, error = self.probe_boundary(during='denied')
        self.assertIsInstance(error, PermissionError)
        self.assertEqual(reads, ['cwd'])
        self.assertEqual(output, '')

    def test_probe_birth_change_during_environment_read_refuses_output(self):
        output, reads, error = self.probe_boundary(during='birth-change-environ')
        self.assertIsInstance(error, ValueError)
        self.assertEqual(reads, ['cwd', 'environ'])
        self.assertEqual(output, '')


class RealToolContracts(unittest.TestCase):
    """Pinned-tool preparation/publication with test-injected fake native responses.

    Writes task-local profiles/journals and local-only evidence. It never executes
    a SIF/candidate/service; image observations are synthetic and cleanup's managed
    wrapper is a disclosed protocol stub.
    """

    def setUp(self):
        """Allocate labeled local fixture and placeholder image; retain all output externally."""
        self.patch = patch.object(run, 'RESULTS', LOCAL)
        self.patch.start()
        self.r = run.Run()
        self.r.data.update(schema='mkchad.u7-local-control-flow-fixture/v2',
                           scope='LOCAL FIXTURE ONLY: real pinned tool; fake native boundary; placeholder image',
                           status='local-fixture')
        self.r.save()
        native = self.r.root / 'native'
        native.mkdir()
        self.native = native / 'singularity'
        shutil.copyfile(run.CODE / 'fixture-native.py', self.native)
        self.native.chmod(0o755)
        (native / 'native-fixture.json').write_text('{}')
        self.image = self.r.root / 'placeholder.sif'
        self.image.write_bytes(b'LOCAL FIXTURE: not a SIF')
        self.manifest = json.loads((run.ROOT / 'manifest.json').read_text())
        self.manifest['image'] = {'path': str(self.image), 'sha256': run.sha(self.image), 'bytes': self.image.stat().st_size}

    def tearDown(self):
        """Preserve local-only report and restore output selection; return None."""
        self.r.save()
        self.patch.stop()

    def prepare_fixture(self, image_observation=None):
        """Prepare real tool with local fake runtime/image observation; return None.

        image_observation optionally overrides the synthetic image JSON dict to
        test refusal. Only image-candidate is intercepted; other commands use the
        existing runner unchanged. Retain explicitly local-only observations and
        propagate preparation/comparison errors. No candidate is copied/executed.
        """
        read_text, copytree, real_command = Path.read_text, shutil.copytree, self.r.command
        def read(path, *args, **kwargs):
            return json.dumps(self.manifest) if path == run.ROOT / 'manifest.json' else read_text(path, *args, **kwargs)
        def copy(source, dest, *args, **kwargs):
            if source == run.ROOT / 'inputs/package':
                Path(dest).mkdir(parents=True)
                return dest
            return copytree(source, dest, *args, **kwargs)
        def command(name, argv, **kwargs):
            if name != 'image-candidate':
                return real_command(name, argv, **kwargs)
            self.assertEqual(argv, [self.r.root / 'rt' / self.r.backend, 'exec', self.image,
                                   'python3', run.ROOT / 'probe.py', 'image', self.r.root / 'fixture.json'])
            self.assertEqual(kwargs, {'timeout': 25})
            observed = image_observation if image_observation is not None else dict(
                version=self.manifest['candidate']['version'],
                manifest_version=self.manifest['candidate']['version'],
                binary_sha256=self.manifest['candidate']['binary_sha256'],
                node_prefix_key='linux-x64-node24')
            self.r.data.setdefault('local_image_observations', []).append(dict(
                scope='LOCAL FIXTURE ONLY: synthetic observation; no image execution',
                argv=[str(arg) for arg in argv], observed=observed))
            self.r.save()
            return json.dumps(observed), 0
        with patch.object(Path, 'read_text', read), patch.object(shutil, 'copytree', copy), patch.object(self.r, 'command', side_effect=command), patch.object(run, 'container_markers', return_value=[]), patch.object(run.socket, 'gethostname', return_value='f'), patch.object(run, 'validate_runtime'), patch.object(run, 'validate_native_version'):
            self.r.prepare(str(self.native))
        self.r.tools = run.ROOT / 'inputs/tools/container-tools'

    def test_selected_version_controls_local_image_observation(self):
        """Selected .1 requests the image boundary; historical .0 never requests it."""
        self.prepare_fixture()
        self.assertEqual(self.r.version, self.manifest['candidate']['version'])
        observations = self.r.data.get('local_image_observations', [])
        phases = [phase['name'] for phase in self.r.data['phases']]
        for delegated in ('runtime-version', 'install', 'tools-version', 'prepare-profile', 'exact-absence'):
            self.assertIn(delegated, phases)
        if self.r.version == '2.0.26-mkchad.1':
            self.assertEqual(len(observations), 1)
            self.assertEqual(self.r.data['checks']['image-candidate'], 'passed')
        else:
            self.assertEqual(observations, [])
            self.assertNotIn('image-candidate', self.r.data['checks'])

    def test_local_image_mismatch_propagates_from_preparation(self):
        """A selected .1 synthetic mismatch fails real preparation before publication."""
        if self.manifest['candidate']['version'] != '2.0.26-mkchad.1':
            self.skipTest('historical .0 preparation has no image observation')
        candidate = self.manifest['candidate']
        observed = dict(version=candidate['version'], manifest_version=candidate['version'],
                        binary_sha256='0' * 64, node_prefix_key='linux-x64-node24')
        with self.assertRaisesRegex(ValueError, 'check failed: image-candidate'):
            self.prepare_fixture(image_observation=observed)
        self.assertEqual(len(self.r.data['local_image_observations']), 1)
        self.assertEqual(self.r.data['checks']['image-candidate'], 'failed')
        self.assertFalse(self.r.instance_root.exists())
        self.assertFalse((self.native.parent / 'instance.json').exists())

    def launch_fixture(self, fail_probe=False, phase='fixture-tool-exec'):
        """Return captured (stdout, exit) from real publication using fake native boundary.

        fail_probe injects post-start failure; phase names retained captures. No
        payload runs; the real staged tool owns profile/pending/index publication.
        """
        (self.native.parent / 'native-fixture.json').write_text(json.dumps({'fail_post_start_probe': fail_probe}))
        identity_argv = next(p['argv'] for p in self.r.data['phases'] if p['name'] == 'prepare-profile')
        argv = list(identity_argv)
        argv[0] = str(self.r.tools)
        argv[2] = 'exec'
        if argv[-1] == '--json':
            argv.pop()
        return self.r.command(phase, argv, cwd=self.r.home, allow_failure=fail_probe)

    def test_real_identity_does_not_publish_and_prepare_reaches_authority(self):
        self.prepare_fixture()
        self.assertEqual(self.r.data['checks']['profile-authority'], 'passed')
        self.assertFalse(self.r.instance_root.exists())
        text, code = self.r.command('fixture-unpublished-inspect', [run.ROOT / 'inputs/tools/container-tools', 'instance', 'profile', 'inspect', '--json', '--ct-instance-root', self.r.instance_root, self.r.expected['profile_digest']], allow_failure=True)
        self.assertEqual((text, code), ('', 125))
        self.assertIn('select a valid stable profile manifest', (self.r.root / 'fixture-unpublished-inspect.stderr').read_text())

    def test_real_publication_root_and_native_protocol(self):
        self.prepare_fixture()
        self.launch_fixture()
        self.assertEqual(self.r.inspect('fixture-root'), self.r.inspect('fixture-native', native=True))

    def test_post_launch_missing_and_mismatched_profiles_refuse_cleanup(self):
        self.prepare_fixture()
        self.launch_fixture()
        self.r.dispatch_attempted = True
        path = self.r.instance_root / 'profiles' / (self.r.expected['profile_digest'] + '.manifest')
        path.rename(path.with_suffix('.retained'))
        with patch.object(self.r, 'wrapper') as wrapper:
            self.r.cleanup()
            wrapper.assert_not_called()
        self.assertEqual(self.r.data['cleanup']['status'], 'incomplete')
        self.assertTrue((self.native.parent / 'instance.json').exists())
        path.with_suffix('.retained').rename(path)
        for field, wrong in [('home', '/wrong/home'), ('profile_digest', '0' * 64),
                             ('image_path', '/wrong.sif'), ('backend', 'apptainer')]:
            with self.subTest(field=field), patch.dict(self.r.expected, {field: wrong}), patch.object(self.r, 'wrapper') as wrapper:
                self.r.cleanup()
                wrapper.assert_not_called()
                self.assertEqual(self.r.data['cleanup']['status'], 'incomplete')
        path.write_bytes(b'malformed fixture profile')
        with patch.object(self.r, 'wrapper') as wrapper:
            self.r.cleanup()
            wrapper.assert_not_called()
        self.assertEqual(self.r.data['cleanup']['status'], 'incomplete')

    def test_failed_start_publication_before_index_allows_only_ordered_cleanup(self):
        self.prepare_fixture()
        _, code = self.launch_fixture(fail_probe=True)
        self.assertEqual(code, 1)
        name = self.r.expected['instance_name']
        self.assertFalse((self.r.instance_root / (name + '.identity')).exists())
        self.assertTrue((self.r.instance_root / (name + '.pending')).exists())
        self.assertEqual(self.r.inspect('fixture-pending-root'), self.r.inspect('fixture-pending-native', native=True))
        self.r.dispatch_attempted = True
        with patch.object(self.r, 'wrapper', side_effect=lambda *a, **k: self.launch_fixture(phase='fixture-managed-stop-protocol')) as wrapper:
            self.r.cleanup()
            wrapper.assert_called_once_with('cleanup-managed-stop', 'stop')
        self.assertEqual(self.r.data['cleanup']['status'], 'complete')
        self.assertFalse((self.r.instance_root / (name + '.pending')).exists())
        self.assertTrue((self.r.instance_root / (name + '.identity')).exists())
        phases = [p['name'] for p in self.r.data['phases']]
        self.assertLess(phases.index('fixture-managed-stop-protocol'), phases.index('cleanup-exact-instance'))
        self.assertLess(phases.index('cleanup-native-proof'), phases.index('cleanup-exact-instance'))

    def test_conflicting_index_and_pending_journal_preserved(self):
        self.prepare_fixture()
        self.launch_fixture()
        self.r.dispatch_attempted = True
        index = self.r.instance_root / (self.r.expected['instance_name'] + '.identity')
        original = index.read_bytes()
        index.write_bytes(b'malformed fixture index')
        with patch.object(self.r, 'wrapper') as wrapper:
            self.r.cleanup()
            wrapper.assert_not_called()
        self.assertEqual(index.read_bytes(), b'malformed fixture index')
        index.write_bytes(original)
        pending = index.with_suffix('.pending')
        pending.write_bytes(b'malformed fixture pending')
        with patch.object(self.r, 'wrapper') as wrapper:
            self.r.cleanup()
            wrapper.assert_not_called()
        self.assertEqual(pending.read_bytes(), b'malformed fixture pending')
        self.assertEqual(self.r.data['cleanup']['status'], 'incomplete')
        self.assertTrue((self.native.parent / 'instance.json').exists())

    def test_missing_or_malformed_native_profile_refuses_cleanup(self):
        self.prepare_fixture()
        self.launch_fixture()
        self.r.dispatch_attempted = True
        bad = self.r.root / 'bad-native.manifest'
        bad.write_bytes(b'malformed native fixture record')
        for config in ({'missing_native_profile': True}, {'profile_override': str(bad)}):
            (self.native.parent / 'native-fixture.json').write_text(json.dumps(config))
            with patch.object(self.r, 'wrapper') as wrapper:
                self.r.cleanup()
                wrapper.assert_not_called()
            self.assertEqual(self.r.data['cleanup']['status'], 'incomplete')
            self.assertTrue((self.native.parent / 'instance.json').exists())


def main():
    """Run selected/default local classes with explicit external roots; return 0/1/2.

    Reject reused output before writes. Transcript and labeled fixture reports
    remain beneath output; supplied bundle is read-only. Never invoke native main.
    """
    global LOCAL
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', required=True)
    parser.add_argument('--data-root', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('tests', nargs='*', help='optional unittest class/method names')
    args = parser.parse_args()
    try:
        run.configure(args.bundle, args.data_root, args.output)
        LOCAL = run.RESULTS
        LOCAL.mkdir(mode=0o700)
    except (ValueError, OSError) as error:
        print('invalid local-test roots: ' + str(error), file=sys.stderr)
        return 2
    with (LOCAL / ('selftest-' + secrets.token_hex(3) + '.txt')).open('x') as transcript:
        suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(cls) for cls in (Boundaries, RealToolContracts))
        if args.tests:
            suite = unittest.defaultTestLoader.loadTestsFromNames(args.tests, sys.modules[__name__])
        result = unittest.TextTestRunner(stream=transcript, verbosity=2).run(suite)
    print('Transcript: ' + str(transcript.name))
    print('Local boundary tests: ' + str(result.testsRun) + '; passed=' + str(result.wasSuccessful()))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
