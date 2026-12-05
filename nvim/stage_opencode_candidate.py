#!/usr/bin/env python3
"""Stage an offline U29 candidate overlay context; never build or run an image.

Inputs: explicit x64/arm64 local tarball and fresh output beneath an existing
external parent. Reuses the maintained architecture Dockerfile through its tool
builds, replacing only its final published-OpenCode installation. Output contains
Dockerfile, exact tarball, candidate component manifest and selection receipt.
Exit 1 on package/recipe/output mismatch or I/O; partial outputs are retained.
The operator owns Docker/SIF builds and runtime/helper qualification separately.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile

HERE = Path(__file__).resolve().parent
SELECTION = json.loads((HERE / 'opencode-candidates.json').read_text())


def sha(path):
    """Return streaming SHA256 of a Path; raise OSError on unreadable input."""
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def validate_package(package, arch):
    """Validate an absolute local Path against the selected U29 arch; return pin.

    Hash the full archive and compare its package metadata to the reviewed pins.
    No extraction or binary execution occurs. Raise ValueError/KeyError/I/O on
    mismatch. Helper identity is inherited U29 evidence, not a new helper run.
    """
    pin = SELECTION['architectures'][arch]
    if not package.is_absolute():
        raise ValueError('explicit absolute local package required')
    if sha(package) != pin['sha256']:
        raise ValueError('candidate package SHA256 differs from selected U29 bytes')
    with tarfile.open(package, 'r:gz') as archive:
        metadata = json.load(archive.extractfile('package/package.json'))
    managed = metadata['mkchad']
    if (metadata['name'] != 'opencode-ai' or metadata['version'] != SELECTION['version']
            or metadata['os'] != ['linux'] or metadata['cpu'] != [arch]
            or metadata['libc'] != ['glibc'] or metadata['bin'] != {'opencode': './bin/opencode'}
            or managed['family'] != 'mkchad-v2' or managed['evidence'] != 'source-only'
            or managed['binarySha256'] != pin['binary_sha256']
            or managed['webSha256'] != SELECTION['web_sha256']
            or managed['pty']['sha256'] != pin['helper_sha256']
            or managed['toolchain']['bun'] != '1.4.2'):
        raise ValueError('candidate package metadata differs from U29 selection')
    return pin


def stage_candidate(args):
    """Stage argparse inputs without execution; return selection dict.

    Refuse wrong package bytes/metadata, unrecognized maintained recipes and reused
    or in-checkout output before copying. Retain the architecture Dockerfile's
    existing Fedora/tool selections; the generated build checks Node and package
    identity again. No registry lookup or qualification claim is made here.
    """
    package, output = Path(args.package), Path(args.output)
    if (not output.is_absolute() or not output.parent.is_dir()
            or output.resolve().is_relative_to(HERE.parent)):
        raise ValueError('external absolute output with existing parent required')
    pin = validate_package(package, args.arch)
    folder = 'x86' if args.arch == 'x64' else 'aarch64'
    definition = HERE / folder / f'nvim_container_{folder}.dockerfile'
    text = definition.read_text()
    marker = '# Baseline tools make a fresh MkChad launch work before a user-managed runtime'
    if text.count(marker) != 1:
        raise ValueError('maintained Dockerfile candidate boundary differs')
    base_recipe = text.split(marker)[0]
    output.mkdir(mode=0o700)
    shutil.copyfile(package, output / 'candidate.tgz')
    if sha(output / 'candidate.tgz') != pin['sha256']:
        raise ValueError('copied candidate package SHA256 differs')
    manifest = json.loads((HERE / 'component-manifest.json').read_text())
    versions = {item['target_component']: item['contract']['version'] for item in manifest['relationships']}
    for item in manifest['relationships']:
        if item['target_component'] == 'opencode':
            item['contract']['version'] = SELECTION['version']
    manifest['build_id'] = (f"nvim-{versions['prereq-neovim']}-node-{versions['prereq-node']}"
                            f"-opencode-{SELECTION['version']}-candidate-{args.arch}")
    (output / 'component-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    result = dict(selection='local-candidate', version=SELECTION['version'], architecture=args.arch,
                  recipe_source=str(definition.relative_to(HERE)), recipe_sha256=sha(definition),
                  package=pin, web_sha256=SELECTION['web_sha256'],
                  qualification='unavailable; context only')
    (output / 'candidate-selection.json').write_text(json.dumps(result, indent=2) + '\n')
    prefix = f"/nvim/node-v{versions['prereq-node']}-linux-{args.arch}"
    key = f"linux-{args.arch}-node{versions['prereq-node'].split('.')[0]}"
    # Keep build-time writable state private; no global image environment changes
    # may override the production bootstrap's runtime writable-prefix selection.
    recipe = base_recipe + f'''# Exact local candidate; independent of the published release selection.
COPY candidate.tgz /tmp/mkchad-candidate/candidate.tgz
RUN set -eu; \\
    mkdir -p /tmp/mkchad-candidate/home /tmp/mkchad-candidate/tmp; \\
    export HOME=/tmp/mkchad-candidate/home TMPDIR=/tmp/mkchad-candidate/tmp; \\
    export XDG_CONFIG_HOME=$HOME/config XDG_DATA_HOME=$HOME/data XDG_STATE_HOME=$HOME/state XDG_CACHE_HOME=$HOME/cache XDG_RUNTIME_DIR=$HOME/run; \\
    export OPENCODE_DB=$HOME/fixture.db OPENCODE_SERVICE_DIR=$HOME/service; \\
    export npm_config_cache=$HOME/npm-cache npm_config_userconfig=$HOME/npmrc npm_config_globalconfig=$HOME/global-npmrc; \\
    mkdir -p "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME" "$XDG_CACHE_HOME" "$XDG_RUNTIME_DIR" "$OPENCODE_SERVICE_DIR"; \\
    touch "$npm_config_userconfig" "$npm_config_globalconfig"; \\
    test "$(node -p "process.platform + '-' + process.arch + '-node' + process.versions.node.split('.')[0]")" = {key}; \\
    test "$(npm prefix --global)" = {prefix}; \\
    echo '{pin['sha256']}  /tmp/mkchad-candidate/candidate.tgz' | sha256sum --check --strict -; \\
    npm install --global --offline --ignore-scripts --no-audit --no-fund --prefix {prefix} /tmp/mkchad-candidate/candidate.tgz; \\
    test "$(command -v opencode)" = {prefix}/bin/opencode; \\
    echo '{pin['binary_sha256']}  {prefix}/lib/node_modules/opencode-ai/bin/opencode' | sha256sum --check --strict -; \\
    test "$(opencode --version)" = {SELECTION['version']}; \\
    rm -rf /tmp/mkchad-candidate
COPY component-manifest.json /usr/share/mkchad/component-manifest.json
COPY candidate-selection.json /usr/share/mkchad/candidate-selection.json
'''
    (output / 'Dockerfile').write_text(recipe)
    return result


def main():
    """Parse candidate CLI and emit JSON selection; return 0 or diagnosed exit 1."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arch', required=True, choices=('x64', 'arm64'))
    parser.add_argument('--package', required=True)
    parser.add_argument('--check-package', action='store_true',
                        help='validate exact local package only; write nothing, require no image')
    parser.add_argument('--output')
    args = parser.parse_args()
    if not args.check_package and not args.output:
        parser.error('--output is required for context staging')
    try:
        result = (validate_package(Path(args.package), args.arch) if args.check_package
                  else stage_candidate(args))
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError, KeyError, tarfile.TarError) as error:
        print('candidate staging failed (partial output retained): ' + str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
