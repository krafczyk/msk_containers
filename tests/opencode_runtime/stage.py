#!/usr/bin/python3
"""Stage a private standalone U7 input/code snapshot from explicit local inputs.

No runtime, candidate, package download or install is executed. The selected
container-tools binary is called only for its bounded compile-time JSON identity.
Git blobs freeze the requested commits; selected worktree paths must be clean.
All authored outputs go to a fresh --output beneath caller-authorized --data-root.
Failure retains partial output without overwriting any prior bundle.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from run import CODE, sha

TOOLS = ('container-tools', 'ct_args.sh', 'ct_exec.sh', 'ct_instance_exec.sh',
         'ct_mount_detector.sh', 'ct_shell.sh')


def git(source, *args):
    """Return bytes from bounded Git query on explicit Path source; raise on failure."""
    return subprocess.check_output(['git', '-C', str(source), *args], timeout=30)


def snapshot(source, commit, paths, destination):
    """Write selected clean Git blobs to destination; return None or raise ValueError/I/O.

    source/destination are Paths; commit is full SHA, paths a list of tracked
    prefixes. Reject dirty selection, non-blob or symbolic tree entries.
    """
    if git(source, 'rev-parse', 'HEAD').decode().strip() != commit:
        raise ValueError('source HEAD differs from requested commit: ' + str(source))
    if git(source, 'status', '--porcelain', '--', *paths).strip():
        raise ValueError('selected source paths are dirty: ' + str(source))
    entries = git(source, 'ls-tree', '-r', commit, '--', *paths).decode().splitlines()
    if not entries:
        raise ValueError('empty source selection')
    for entry in entries:
        metadata, name = entry.split('\t')
        mode, kind, oid = metadata.split()
        if kind != 'blob' or mode not in ('100644', '100755'):
            raise ValueError('unsupported source tree entry: ' + name)
        output = destination / name
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(git(source, 'cat-file', 'blob', oid))
        output.chmod(0o755 if mode == '100755' else 0o600)


def copy_checked(source, target, expected=None):
    """Copy regular non-symlink Path, return SHA256; raise on expected digest/read mismatch.

    Writes target only in the newly allocated bundle; executable mode follows source.
    """
    if not source.is_file() or source.is_symlink():
        raise ValueError('input must be a regular nonsymbolic file: ' + str(source))
    before = sha(source)
    if expected is not None and before != expected:
        raise ValueError('input SHA256 differs: ' + str(source))
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    target.chmod(0o755 if os.access(source, os.X_OK) else 0o600)
    if sha(target) != before or sha(source) != before:
        raise ValueError('input changed while copying: ' + str(source))
    return before


def stage(args):
    """Create standalone bundle from parsed explicit CLI inputs; return manifest dict.

    candidate_version selects .0 (historical default) or U29 .1; it must match
    the installed package. This harness remains Linux x64/Node24/CPU only.
    Fails closed on path, commit, image/package/tool identity mismatch. Calls no
    native runtime/candidate; retains partial bundle on failure for diagnosis.
    """
    os.umask(0o077)
    root, authority = Path(args.output), Path(args.data_root)
    checkout = CODE.parents[1]
    if (not authority.is_absolute() or not authority.is_dir() or authority == Path('/')
            or authority != authority.resolve() or not root.is_absolute() or root != root.resolve()
            or root == authority or not root.is_relative_to(authority)
            or root.is_relative_to(CODE)
            or ((checkout / '.git').exists() and root.is_relative_to(checkout))
            or any(not re.fullmatch(r'[A-Za-z0-9_./-]+', str(p)) for p in (root, authority))):
        raise ValueError('output must be a fresh canonical path beneath data root, outside code/checkout')
    for key in ('wrapper_source', 'mkchad_source', 'tools_bin', 'package', 'tarball', 'image'):
        value = Path(getattr(args, key))
        if not value.is_absolute() or not value.exists():
            raise ValueError('explicit absolute existing input required: ' + key)
    for key in ('wrapper_commit', 'mkchad_commit', 'tools_commit'):
        if not re.fullmatch('[0-9a-f]{40}', getattr(args, key)):
            raise ValueError('full source commit required: ' + key)
    for key in ('image_sha256', 'binary_sha256', 'tarball_sha256'):
        if not re.fullmatch('[0-9a-f]{64}', getattr(args, key)):
            raise ValueError('full SHA256 required: ' + key)
    image = Path(args.image)
    if image.is_symlink() or not image.is_file() or sha(image) != args.image_sha256:
        raise ValueError('selected image SHA256 differs or image is symbolic')
    version = getattr(args, 'candidate_version', '2.0.26-mkchad.0')
    if version not in ('2.0.26-mkchad.0', '2.0.26-mkchad.1'):
        raise ValueError('unsupported selected candidate version')
    metadata = json.loads((Path(args.package) / 'package.json').read_text())
    if (metadata.get('name') != 'opencode-ai' or metadata.get('version') != version
            or metadata.get('os') != ['linux'] or metadata.get('cpu') != ['x64']
            or metadata.get('libc') != ['glibc'] or metadata['mkchad']['evidence'] != 'source-only'
            or metadata['mkchad']['binarySha256'] != args.binary_sha256):
        raise ValueError('selected Linux x64 source-only package metadata differs')
    root.mkdir(mode=0o700)  # Never overwrite/reuse an existing bundle.
    inputs = root / 'inputs'
    snapshot(Path(args.wrapper_source), args.wrapper_commit,
             ['bin/install_nvim.sh', 'nvim/bin'], inputs / 'wrappers')
    snapshot(Path(args.mkchad_source), args.mkchad_commit,
             ['lua', 'java', 'scripts'], inputs / 'mkchad')
    for name in TOOLS:
        copy_checked(Path(args.tools_bin) / name, inputs / 'tools' / name)
        (inputs / 'tools' / name).chmod(0o755)
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(root), 'TMPDIR': str(root),
           'LANG': 'C', 'LC_ALL': 'C'}
    identity = json.loads(subprocess.check_output([str(inputs / 'tools/container-tools'), '--version', '--json'],
                                                 env=env, cwd=root, timeout=5))
    expected = {'source_commit': args.tools_commit, 'architecture': 'x86_64',
                'product_version': '1.0.0-dev', 'mount_plan_grammar': 'ct-mount-plan-v1'}
    if identity != expected:
        raise ValueError('closed container-tools identity differs')
    copy_checked(Path(args.package) / 'package.json', inputs / 'package/package.json')
    copy_checked(Path(args.package) / 'bin/opencode', inputs / 'package/bin/opencode', args.binary_sha256)
    (inputs / 'package/bin/opencode').chmod(0o755)
    copy_checked(Path(args.tarball), inputs / f'opencode-ai-{version}-linux-x64.tgz', args.tarball_sha256)
    for name in ('run.py', 'profile-runtime.py', 'probe.py'):
        copy_checked(CODE / name, root / name)
    manifest = {'schema': 1,
                'sources': {'msk_containers': args.wrapper_commit, 'mkchad': args.mkchad_commit,
                            'msk_containers/container_tools': args.tools_commit},
                'tools_identity': identity,
                'image': {'path': str(image), 'sha256': args.image_sha256, 'bytes': image.stat().st_size},
                'candidate': {'version': metadata['version'], 'binary_sha256': args.binary_sha256,
                              'tarball_sha256': args.tarball_sha256, 'package_admission': 'source-only',
                              'installation': 'exact installed package copied; npm-style prefix and bin symlink; no npm/network'},
                'files': {str(p.relative_to(root)): {'sha256': sha(p), 'bytes': p.stat().st_size}
                          for p in sorted(inputs.rglob('*')) if p.is_file()}}
    (root / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main():
    """Parse staging CLI; return 0 after snapshot, 1 on failure, retaining partial output."""
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('output', 'data-root', 'wrapper-source', 'wrapper-commit', 'mkchad-source',
                 'mkchad-commit', 'tools-bin', 'tools-commit', 'package', 'tarball', 'image',
                 'image-sha256', 'binary-sha256', 'tarball-sha256'):
        parser.add_argument('--' + flag, required=True)
    parser.add_argument('--candidate-version', choices=('2.0.26-mkchad.0', '2.0.26-mkchad.1'),
                        default='2.0.26-mkchad.0', help='exact installed candidate version; historical default .0')
    args = parser.parse_args()
    try:
        manifest = stage(args)
        print(json.dumps({'bundle': args.output, 'files': len(manifest['files']),
                          'staged_bytes': sum(v['bytes'] for v in manifest['files'].values())}))
        return 0
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        print('staging failed (partial output retained): ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
