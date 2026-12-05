#!/usr/bin/env python3
"""Exercise U30 local image selection and U29 runtime staging without a runtime.

Uses small synthetic packages in TMPDIR; no candidate binary or Docker is run.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'tests/opencode_runtime'))
import stage
import probe


class CandidateTests(unittest.TestCase):
    """Protect exact local selection, release separation and explicit refusal."""

    def test_tls_info_uses_exact_selected_u29_version(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state_file, fixture = root / 'state.json', root / 'fixture.json'
            state_file.write_text(json.dumps(dict(transport='tls-proxy', url='https://127.0.0.1:12345',
                ca_path=str(root / 'fixture-ca.pem'), backend={'pid': 424242})))
            fixture.write_text(json.dumps(dict(root=str(root), state_file=str(state_file),
                candidate_version='2.0.26-mkchad.1')))
            class Response:
                status = 200

                def __init__(self, version):
                    self.version = version

                def read(self, limit):
                    return json.dumps(dict(pid=424242, version=self.version,
                        capabilities={'persistentPty': True}, paths={'tmp': str(root / 'tmp')})).encode()

            with patch.object(sys, 'argv', ['probe.py', 'http', str(fixture)]), \
                    patch.object(sys, 'stdin', io.StringIO('synthetic-test-password\n')), \
                    patch.object(probe.ssl, 'create_default_context'), \
                    patch.object(probe.urllib.request, 'build_opener') as build, \
                    contextlib.redirect_stdout(io.StringIO()):
                build.return_value.open.side_effect = [contextlib.nullcontext(Response('2.0.26-mkchad.1')),
                    probe.urllib.error.HTTPError('', 401, '', {}, io.BytesIO(b'{}')),
                    probe.urllib.error.HTTPError('', 401, '', {}, io.BytesIO(b'{}'))]
                probe.main()
                build.return_value.open.side_effect = [contextlib.nullcontext(Response('2.0.26-mkchad.0'))]
                with self.assertRaisesRegex(ValueError, 'info differs from selected backend'):
                    probe.main()

    def test_u29_runtime_staging_preserves_selected_version(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            package = root / 'package'
            (package / 'bin').mkdir(parents=True)
            binary = package / 'bin/opencode'
            binary.write_bytes(b'fixture only')
            metadata = dict(name='opencode-ai', version='2.0.26-mkchad.1', os=['linux'],
                            cpu=['x64'], libc=['glibc'], mkchad=dict(evidence='source-only',
                            binarySha256=stage.sha(binary)))
            (package / 'package.json').write_text(json.dumps(metadata))
            image, tarball = root / 'fixture.sif', root / 'fixture.tgz'
            image.write_bytes(b'not an image')
            tarball.write_bytes(b'not a tarball')
            tools = root / 'tools'
            tools.mkdir()
            for name in stage.TOOLS:
                (tools / name).write_bytes(b'fixture only')
            args = argparse.Namespace(output=str(root / 'bundle'), data_root=str(root),
                wrapper_source=str(REPO), wrapper_commit='a' * 40,
                mkchad_source=str(REPO), mkchad_commit='b' * 40,
                tools_bin=str(tools), tools_commit='c' * 40,
                package=str(package), tarball=str(tarball), image=str(image),
                image_sha256=stage.sha(image), binary_sha256=stage.sha(binary),
                tarball_sha256=stage.sha(tarball), candidate_version='2.0.26-mkchad.1')
            identity = dict(source_commit='c' * 40, architecture='x86_64',
                            product_version='1.0.0-dev', mount_plan_grammar='ct-mount-plan-v1')
            with patch.object(stage, 'snapshot'), patch.object(stage.subprocess, 'check_output',
                    return_value=json.dumps(identity).encode()):
                result = stage.stage(args)
            self.assertEqual(result['candidate']['version'], args.candidate_version)
            self.assertTrue((Path(args.output) / 'inputs/opencode-ai-2.0.26-mkchad.1-linux-x64.tgz').is_file())
            args.output = str(root / 'old-refused')
            metadata['version'] = '2.0.26-mkchad.0'
            (package / 'package.json').write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, 'metadata differs'):
                stage.stage(args)
            self.assertFalse(Path(args.output).exists())

    def test_candidate_context(self):
        spec = importlib.util.spec_from_file_location('candidate', REPO / 'nvim/stage_opencode_candidate.py')
        candidate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(candidate)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            binary = b'not executable; staging only'
            pin = dict(sha256='', binary_sha256=hashlib.sha256(binary).hexdigest(),
                       helper_sha256='d' * 64, source_tree='e' * 40,
                       execution_profile='native-x64')
            metadata = dict(name='opencode-ai', version='2.0.26-mkchad.1', os=['linux'],
                cpu=['x64'], libc=['glibc'], bin={'opencode': './bin/opencode'},
                mkchad=dict(family='mkchad-v2', evidence='source-only',
                    binarySha256=pin['binary_sha256'], webSha256='f' * 64,
                    pty={'sha256': pin['helper_sha256']}, toolchain={'bun': '1.4.2'}))
            tarball = root / 'candidate.tgz'
            def write_package(metadata):
                with tarfile.open(tarball, 'w:gz') as archive:
                    for name, data in [('package/package.json', json.dumps(metadata).encode()),
                                       ('package/bin/opencode', binary)]:
                        member = tarfile.TarInfo(name)
                        member.size = len(data)
                        archive.addfile(member, io.BytesIO(data))
            write_package(metadata)
            pin['sha256'] = candidate.sha(tarball)
            selection = dict(version=metadata['version'], web_sha256='f' * 64,
                             architectures={'x64': pin, 'arm64': dict(pin)})
            args = argparse.Namespace(arch='x64', package=str(tarball), output=str(root / 'context'))
            with patch.object(candidate, 'SELECTION', selection):
                result = candidate.stage_candidate(args)
                recipe = (root / 'context/Dockerfile').read_text()
                source = (REPO / 'nvim/x86/nvim_container_x86.dockerfile').read_text()
                boundary = '# Baseline tools make a fresh MkChad launch work before a user-managed runtime'
                self.assertTrue(recipe.startswith(source.split(boundary)[0]))
                self.assertIn('linux-x64-node24', recipe)
                self.assertIn('npm install --global --offline --ignore-scripts', recipe)
                self.assertNotIn('OPENCODE_RELEASE_BASE', recipe)
                self.assertNotIn('opencode-ai-1.18.35', recipe)
                self.assertEqual(result['qualification'], 'unavailable; context only')
                manifest = json.loads((root / 'context/component-manifest.json').read_text())
                version = next(x['contract']['version'] for x in manifest['relationships']
                               if x['target_component'] == 'opencode')
                self.assertEqual(version, metadata['version'])
                with self.assertRaises(FileExistsError):
                    candidate.stage_candidate(args)
                wrong = argparse.Namespace(**vars(args))
                wrong.arch = 'arm64'
                wrong.output = str(root / 'refused-arch')
                with self.assertRaises((ValueError, KeyError)):
                    candidate.stage_candidate(wrong)
                self.assertFalse(Path(wrong.output).exists())
                args.output = str(root / 'wrong-hash')
                pin['sha256'] = '0' * 64
                with self.assertRaisesRegex(ValueError, 'SHA256'):
                    candidate.stage_candidate(args)
                self.assertFalse(Path(args.output).exists())
                metadata['cpu'] = ['arm64']
                write_package(metadata)
                selection['architectures']['arm64'].update(sha256=candidate.sha(tarball),
                    execution_profile='docker-emulated-arm64')
                args.arch, args.output = 'arm64', str(root / 'arm-context')
                candidate.stage_candidate(args)
                recipe = (root / 'arm-context/Dockerfile').read_text()
                self.assertIn('linux-arm64-node24', recipe)
                self.assertIn('/nvim/node-v24.21.0-linux-arm64', recipe)


if __name__ == '__main__':
    unittest.main()
