#!/usr/bin/python3
"""Collect opt-in U7 host evidence in a new private, retained fixture.

Requires an explicit staged bundle and disposable data root, separate from code.
No native OpenCode registry calls, model work, or live-state discovery. Every
child is bounded; reports and exact cleanup outcomes survive interruption.
Exit 0 is scoped proof, not U7 acceptance; 1 failed, 77 unavailable, 130 interrupted.
The lifecycle/cleanup mechanism is retained from operator-run host proof 35beee.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import pwd
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess
import sys
import time

CODE = Path(__file__).resolve().parent
ROOT = CODE  # CLI supplies the input bundle; imports never create outputs.
AUTHORITY = None
RESULTS = None
SYSTEM_PATH = '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
PROFILE_KEYS = set('schema schema_version path_encoding record_digest profile_digest instance_name backend profile_grammar runtime_argument_digest uid gid hostname home instance_root image_path image_identity bootstrap_path bootstrap_identity projection_grammar projection_digest group_mode mount_plan_digest supplementary_groups mounts'.split())
CHECKS = ['prerequisites', 'installed-wrapper', 'profile-authority', 'start-1', 'identity',
          'tls-auth', 'status-1', 'start-2', 'reuse', 'restart-broker', 'backend-preserved',
          'tls-after-restart', 'stop', 'state-removed-instance-retained', 'exact-instance-cleanup']


class Unavailable(Exception):
    """A prerequisite or safe execution boundary is unavailable; exit 77."""


def sha(path, deadline=None):
    """Return streaming SHA256 for Path; raise on optional monotonic deadline/read error."""
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            if deadline and time.monotonic() > deadline:
                raise TimeoutError('hash budget exhausted')
            h.update(block)
    return h.hexdigest()


def atomic_json(path, value):
    """Publish task-owned value as JSON at Path via same-directory 0600 temp; raise on I/O."""
    temporary = path.with_name(path.name + '.' + secrets.token_hex(3))
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def configure(bundle, data_root, results_root):
    """Set bundle/data_root/results_root path strings or Paths; return None or ValueError.

    Bundle and outputs must be separate descendants of an existing canonical
    absolute caller-authorized data root. Outputs must be outside the checkout.
    Results may be retained/reused as a parent; each Run always allocates a new child.
    """
    global ROOT, AUTHORITY, RESULTS
    paths = [Path(p) for p in (bundle, data_root, results_root)]
    if any(not p.is_absolute() or p != p.resolve()
           or not re.fullmatch(r'[A-Za-z0-9_./-]+', str(p)) for p in paths):
        raise ValueError('roots must be canonical absolute paths without shell/config delimiters')
    bundle, authority, results = paths
    checkout = CODE.parents[1]
    if (not bundle.is_dir() or not authority.is_dir() or authority == Path('/')
            or not bundle.is_relative_to(authority) or bundle == authority
            or not results.is_relative_to(authority) or results == authority
            or results.is_relative_to(bundle) or bundle.is_relative_to(results)
            or results.is_relative_to(CODE)
            or ((checkout / '.git').exists() and results.is_relative_to(checkout))):
        raise ValueError('results must be beneath the data root, separate from bundle/code/checkout')
    ROOT, AUTHORITY, RESULTS = bundle, authority, results


def container_markers():
    """Return container marker names only; read no inherited config/secret values."""
    found = [key for key in ('SINGULARITY_CONTAINER', 'APPTAINER_CONTAINER', 'container') if key in os.environ]
    found += [str(p) for p in (Path('/.dockerenv'), Path('/run/.containerenv'),
                               Path('/.singularity.d'), Path('/.container-tools-instance-profile')) if p.exists()]
    return found


def validate_runtime(path):
    """Check executable Path, return None or Unavailable for local fixture; raise on I/O."""
    with path.open('rb') as stream:
        if b'Local control-flow fixture only' in stream.read(512):
            raise Unavailable('local fixture cannot be dispatched as native proof')


def validate_native_version(text):
    """Require native version string, return None or Unavailable; reject fixture success."""
    if not re.search(r'(?:singularity|apptainer).*version\s+\S+', text, re.IGNORECASE):
        raise Unavailable('selected executable did not identify a native runtime')


def validate_profile(value, expected):
    """Return closed tool-validated dict matching expected fields; raise ValueError, no writes."""
    if set(value) != PROFILE_KEYS or value['schema'] != 'container-tools.instance-profile-inspect/v1' or value['schema_version'] != 1:
        raise ValueError('unrecognized instance profile schema')
    if value['path_encoding'] != 'backslash-escaped-bytes':
        raise ValueError('unrecognized path encoding')
    for key, wanted in expected.items():
        if value.get(key) != wanted:
            raise ValueError('instance profile mismatch: ' + key)
    digest = value['profile_digest']
    if not re.fullmatch('[0-9a-f]{64}', digest) or value['instance_name'] != 'mkchad-' + digest[:32]:
        raise ValueError('instance name/digest mismatch')
    if not re.fullmatch('[0-9a-f]{64}', value['record_digest']):
        raise ValueError('malformed record digest')
    return value


def identity_digest(value):
    """Return full digest from closed pinned identity dict; raise ValueError, no writes."""
    if not isinstance(value, dict) or set(value) != {'schema', 'identity'} or value['schema'] != 'container-tools.instance-identity/v1':
        raise ValueError('unrecognized instance identity schema')
    digest = value['identity']
    if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('invalid prepared profile digest')
    return digest


def exact_absence(value):
    """Return bool for supported empty native list JSON; reject ambiguous listing data."""
    return value == [] or (isinstance(value, dict) and set(value) == {'instances'} and value['instances'] == [])


class Run:
    """Own one private fixture, phase journal and bounded exact cleanup.

    Uses configure's explicit roots. Writes reports/fixtures only under RESULTS;
    commands raise on failure and cleanup preserves ambiguous authority for review.
    """

    def __init__(self):
        """Allocate a unique task root and interrupted-safe report; raise on missing roots/I/O."""
        if RESULTS is None or AUTHORITY is None:
            raise ValueError('configure explicit bundle/data/results roots first')
        os.umask(0o077)
        RESULTS.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.root = RESULTS / secrets.token_hex(3)
        self.root.mkdir(mode=0o700)
        self.started = time.monotonic()
        self.deadline = self.started + 900
        self.password = secrets.token_urlsafe(32)
        self.version = '2.0.26-mkchad.0'
        self.env = {'PATH': SYSTEM_PATH, 'HOME': str(self.root), 'LANG': 'C', 'LC_ALL': 'C', 'TZ': 'UTC'}
        self.data = {'schema': 'mkchad.u7-host-evidence/v2', 'scope': 'host-only Linux x64 Node24 CPU integration',
                     'behavior_changed': False, 'u7_acceptance': False, 'root': str(self.root),
                     'status': 'running', 'checks': {k: 'not-run' for k in CHECKS}, 'phases': [],
                     'cleanup': {'status': 'not-needed'}, 'limitations': [
                         'Coordinator owns integration and authoritative U7 acceptance.',
                         'No GPU, ARM64, U30, editor, TUI, CE or provider qualification.',
                         'Package compatibility metadata is source-only.',
                         'Task runtime front end enforces private CPU HOME/mount/storage profile; production wrappers/tools unchanged.',
                         'Managed image-selector inventory may be unavailable: explicit SIF used without changing any symlink.']}
        self.dispatch_attempted = False
        self.stopped = False
        self.expected = None
        self.profile = None
        self.save()

    def save(self):
        """Publish current JSON/Markdown and pointer; return None, raise on task-owned I/O."""
        self.data['duration_seconds'] = round(time.monotonic() - self.started, 3)
        atomic_json(self.root / 'result.json', self.data)
        text = '# U7 evidence: ' + self.data['scope'] + '\n\n' + '**Status: ' + self.data['status'] + '**\n\n'
        text += 'Report: ' + self.data['schema'] + '. Product behavior_changed: false. U7 acceptance: false (coordinator-owned).\n\n'
        text += '## Checks\n\n' + '\n'.join('- ' + key + ': ' + value for key, value in self.data['checks'].items())
        text += '\n\n## Cleanup\n\n```json\n' + json.dumps(self.data['cleanup'], indent=2) + '\n```\n'
        if 'error' in self.data:
            text += '\n## Failure\n\n' + self.data['error'] + '\n'
        text += '\n## Scope and limitations\n\n' + '\n'.join('- ' + x for x in self.data['limitations'])
        text += '\n\nPer-phase argv, exit/timeout/duration: result.json. Captures: *.stdout / *.stderr.\n'
        text += 'Exact native argv: rt/native.jsonl. Fixture secrets remain only in private fixture config/TLS files.\n'
        temporary = self.root / 'RESULTS.md.new'
        temporary.write_text(text)
        os.replace(temporary, self.root / 'RESULTS.md')
        atomic_json(RESULTS / 'latest-result.json', {'root': str(self.root), 'result': str(self.root / 'result.json'),
                                                    'report': str(self.root / 'RESULTS.md'), 'status': self.data['status']})

    def check(self, name, condition=True):
        """Record named bool assertion; return None or raise ValueError after preserving failure."""
        self.data['checks'][name] = 'passed' if condition else 'failed'
        self.save()
        if not condition:
            raise ValueError('check failed: ' + name)

    def command(self, name, argv, timeout=60, cwd=None, stdin=None, allow_failure=False):
        """Return (stdout text, exit int) for bounded argv; retain redacted phase captures.

        name labels task files; timeout is seconds, cwd is optional Path, stdin
        optional bytes. allow_failure permits nonzero exits, never timeouts.
        All calls share the current run deadline, including cleanup's single budget.
        Raises on timeout, interruption, child failure or I/O. Terminates only the
        newly spawned transient child group; never uses lifecycle state PIDs.
        """
        argv = [str(x) for x in argv]
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('total test budget exhausted')
        limit = min(timeout, remaining)
        phase = {'name': name, 'argv': argv, 'cwd': str(cwd or getattr(self, 'work', self.root)),
                 'timeout_seconds': limit, 'exit': None, 'timeout': False, 'status': 'running'}
        self.data['phases'].append(phase)
        self.save()
        before = time.monotonic()
        out = self.root / (name + '.stdout')
        err = self.root / (name + '.stderr')
        process = None
        try:
            with out.open('wb') as stdout, err.open('wb') as stderr:
                process = subprocess.Popen(argv, env=self.env, cwd=phase['cwd'], stdin=subprocess.PIPE,
                                           stdout=stdout, stderr=stderr, start_new_session=True)
                try:
                    process.communicate(input=stdin, timeout=limit)
                except subprocess.TimeoutExpired:
                    phase['timeout'] = True
                    raise TimeoutError('phase timed out: ' + name)
                phase['exit'] = process.returncode
        finally:
            if process is not None and process.poll() is None:
                # Only the freshly spawned transient child group, never state-file PIDs.
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=2)
                phase['exit'] = process.returncode
            phase['duration_seconds'] = round(time.monotonic() - before, 3)
            phase['status'] = 'passed' if phase['exit'] == 0 and not phase['timeout'] else 'failed'
            for path in (out, err):
                if path.exists():
                    content = path.read_bytes().replace(self.password.encode(), b'[fixture-secret-redacted]')
                    content = content.replace(base64.b64encode(('opencode:' + self.password).encode()), b'[fixture-auth-redacted]')
                    path.write_bytes(content)
            self.save()
        if phase['exit'] and not allow_failure:
            raise ValueError('phase failed: ' + name + '; inspect retained stdout/stderr')
        return out.read_text(), phase['exit']

    def wrapper(self, name, verb):
        """Return validated installed-wrapper JSON for phase name/verb; raise on failure.

        Executes public lifecycle in the private fixture; cleanup uses its shared
        budget. stop requires inactive, other verbs healthy; captures are retained.
        """
        text, _ = self.command(name, [self.wrapper_path, verb, '--json'], timeout=90)
        value = json.loads(text)
        wanted = 'inactive' if verb == 'stop' else 'healthy'
        if value.get('ok') is not True or value.get('command') != verb or value.get('status') != wanted:
            raise ValueError('unexpected wrapper result: ' + name)
        return value

    def inspect(self, name, native=False):
        """Return validated root/native profile against frozen identity; retain phase captures.

        name labels the phase; native selects exact-name native capture. All calls
        share the current deadline. Full-digest lookup needs no later identity index.
        Native authority is read only from the exact name and validated by the
        real profile API, avoiding instance inspect's internal /tmp report.
        Missing/malformed/mismatched records raise; no cleanup authority is inferred.
        """
        if native:
            capture = name + '-record'
            self.command(capture, [self.root / 'rt' / self.backend, 'exec',
                'instance://' + self.expected['instance_name'], '/bin/cat',
                '/.container-tools-instance-profile'], timeout=20)
            selector = [self.root / (capture + '.stdout')]
        else:
            manifest = self.instance_root / 'profiles' / (self.expected['profile_digest'] + '.manifest')
            if not manifest.exists():
                raise ValueError('expected published instance profile is missing')
            selector = ['--ct-instance-root', self.instance_root, self.expected['profile_digest']]
        text, _ = self.command(name, [self.tools, 'instance', 'profile', 'inspect', '--json',
                                       *selector], timeout=20)
        value = validate_profile(json.loads(text), self.expected)
        if not native:
            self.validate_journals(value)
        return value

    def validate_journals(self, profile):
        """Validate bounded task journals against frozen identity and validated profile dict.

        Return None or raise on conflicting/malformed authority; absent indexes
        are valid at publication. A pending nonce is subsequently verified by
        managed stop's real protocol. Never repair or discard journal records.
        """
        name = self.expected['instance_name']
        for suffix, limit in (('.identity', 5120), ('.pending', 142)):
            path = self.instance_root / (name + suffix)
            if not path.exists() and not path.is_symlink():
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError('ambiguous instance journal: ' + suffix)
            with path.open('rb') as stream:
                content = stream.read(limit)
            if len(content) >= limit:
                raise ValueError('oversized instance journal: ' + suffix)
            if suffix == '.identity':
                wanted = 'name=' + name + '\nimage=' + self.expected['image_path'] + '\nidentity=' + profile['image_identity'] + '\nprofile=' + self.expected['profile_digest'] + '\n'
                valid = content == wanted.encode()
            else:
                prefix = (name + '\n' + self.expected['profile_digest'] + '\n').encode()
                valid = content.startswith(prefix) and re.fullmatch(b'[0-9a-f]{32}\n', content[len(prefix):]) is not None
            if not valid:
                raise ValueError('malformed or mismatched instance journal: ' + suffix)

    def prepare(self, runtime_override):
        """Prepare private assets/provenance, frozen identity and exact fresh absence.

        runtime_override is optional absolute executable path. Return None;
        raise Unavailable for prerequisites or ValueError for invalid authority.
        Writes only this fixture; identity never publishes an instance profile.
        """
        markers = container_markers()
        if markers:
            self.data['container_markers'] = markers
            raise Unavailable('run from host shell: container invocation refused before runtime/candidate execution')
        if platform.system() != 'Linux' or platform.machine() != 'x86_64' or sys.version_info < (3, 9):
            raise Unavailable('native Linux x86_64 host and Python >= 3.9 required')
        if runtime_override:
            candidate = Path(runtime_override)
            if not candidate.is_absolute() or candidate.name not in ('singularity', 'apptainer'):
                raise Unavailable('--runtime requires an absolute singularity or apptainer executable')
        else:
            candidate = next((Path(d) / n for n in ('singularity', 'apptainer')
                              for d in (*SYSTEM_PATH.split(':'), '/opt/singularity/bin', '/opt/apptainer/bin')
                              if os.access(Path(d) / n, os.X_OK)), None)
        if candidate is None or not candidate.is_file() or not os.access(candidate, os.X_OK):
            raise Unavailable('no provisioned native runtime in safe paths; supply --runtime /absolute/path')
        self.backend = candidate.name
        if self.backend == 'apptainer' and shutil.which('singularity', path=SYSTEM_PATH):
            raise Unavailable('installed wrapper prefers Singularity; select that provisioned runtime to keep the fixture front end authoritative')
        runtime = candidate.resolve()
        validate_runtime(runtime)
        try:
            manifest = json.loads((ROOT / 'manifest.json').read_text())
            if manifest['schema'] != 1 or set(manifest) != {'schema', 'sources', 'tools_identity', 'image', 'candidate', 'files'}:
                raise ValueError('unrecognized input manifest')
            listed = set(manifest['files'])
            actual = {str(p.relative_to(ROOT)) for p in (ROOT / 'inputs').rglob('*') if p.is_file()}
            if listed != actual or not listed:
                raise ValueError('staged input inventory differs')
            for name, value in manifest['files'].items():
                path = ROOT / name
                if (not path.resolve().is_relative_to(ROOT / 'inputs') or path.is_symlink()
                        or set(value) != {'sha256', 'bytes'} or path.stat().st_size != value['bytes']
                        or sha(path, self.deadline) != value['sha256']):
                    raise ValueError('staged input hash mismatch: ' + name)
            self.image = Path(manifest['image']['path'])
            if (not self.image.is_absolute() or self.image.is_symlink()
                    or sha(self.image, self.deadline) != manifest['image']['sha256']):
                raise ValueError('selected SIF differs from staged actual image hash')
            self.version = manifest['candidate']['version']
            if (self.version not in ('2.0.26-mkchad.0', '2.0.26-mkchad.1')
                    or manifest['candidate']['package_admission'] != 'source-only'
                    or sha(ROOT / 'inputs/package/bin/opencode') != manifest['candidate']['binary_sha256']
                    or sha(ROOT / f'inputs/opencode-ai-{self.version}-linux-x64.tgz') != manifest['candidate']['tarball_sha256']
                    or manifest['tools_identity']['source_commit'] != manifest['sources']['msk_containers/container_tools']):
                raise ValueError('candidate/tool identity differs from declared inputs')
        except (OSError, KeyError, ValueError) as error:
            raise Unavailable('invalid/unavailable staged inputs: ' + str(error)) from error
        self.data['provenance'] = manifest
        if sha(ROOT / 'probe.py') != sha(CODE / 'probe.py'):
            raise Unavailable('bundle probe differs from selected runner; stage a fresh snapshot')
        self.data['runner_hashes'] = {p.name: sha(p) for p in CODE.glob('*.py')}
        self.data['runtime'] = {'path': str(runtime), 'family': self.backend, 'sha256': sha(runtime)}
        self.image_stat = (self.image.stat().st_dev, self.image.stat().st_ino, self.image.stat().st_size,
                           self.image.stat().st_mtime_ns, self.image.stat().st_ctime_ns)
        self.home = self.root / 'h'
        self.work = self.root / 'w'
        self.state = self.root / 's'
        for path in (self.home, self.work, self.state, self.root / 't', self.root / 'rt',
                     self.home / '.config', self.home / 'c', self.home / 'd', self.home / 'r',
                     self.root / 'rc', self.root / 'rtmp'):
            path.mkdir(parents=True, exist_ok=True, mode=0o700)
        config = self.home / '.config'
        shutil.copytree(ROOT / 'inputs/mkchad', config / 'mkchad')
        (config / 'mkchad/opencode.jsonc').write_text(json.dumps({'update': 'disable', 'share': 'disabled', 'snapshots': False}))
        (config / 'mkchad/opencode-server.json').write_text(json.dumps({'tls_proxy': True, 'username': 'opencode', 'password': self.password}))
        (config / 'mkchad/opencode-server.json').chmod(0o600)
        (self.root / 'models.json').write_text('{}\n')
        (config / 'npm-user.conf').write_text('')
        (config / 'npm-global.conf').write_text('')
        (config / 'ct_runtime.conf').write_text('CT_SINGULARITY_CACHE_DIR=' + str(self.root / 'rc') + '\nCT_SINGULARITY_TMP_DIR=' + str(self.root / 'rtmp') + '\n')
        filesystems = sorted({line.split()[2] for line in Path('/proc/mounts').read_text().splitlines()})
        (config / 'ct_mount.conf').write_text('--exclude-fs ' + ' '.join(filesystems) + '\n--add-path ' + str(self.root) + ' ' + str(ROOT) + '\n')
        env = {'PATH': str(self.root / 'rt') + ':' + SYSTEM_PATH, 'HOME': str(self.home),
               'USER': pwd.getpwuid(os.getuid()).pw_name, 'LANG': 'C', 'LC_ALL': 'C', 'TZ': 'UTC',
               'XDG_CONFIG_HOME': str(config), 'XDG_STATE_HOME': str(self.state),
               'XDG_CACHE_HOME': str(self.home / 'c'), 'XDG_DATA_HOME': str(self.home / 'd'),
               'XDG_RUNTIME_DIR': str(self.home / 'r'), 'TMPDIR': str(self.root / 't'),
               'CT_MOUNT_CFG': str(config / 'ct_mount.conf'), 'CT_RUNTIME_CFG': str(config / 'ct_runtime.conf'),
               'CT_RUNTIME_OPERATION_TIMEOUT': '30', 'CT_RUNTIME_STORAGE_TIMEOUT': '10',
               'NVIM_CONT_LOCATION': str(self.image), 'NVIM_CONTAINER_DIR': str(self.root / 'unused-selector'),
               'MKCHAD_GPU': 'none', 'PYTHONDONTWRITEBYTECODE': '1'}
        payload = {k: env[k] for k in ('XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME')}
        payload.update({'TMPDIR': str(self.root / 't'), 'OPENCODE_DB': str(self.home / 'd/fixture.db'),
                        'OPENCODE_CONFIG_PROJECT_DISABLE': '1',
                        'OPENCODE_DISABLE_MODELS_FETCH': '1', 'OPENCODE_MODELS_PATH': str(self.root / 'models.json'),
                        'OPENCODE_DISABLE_AUTOUPDATE': '1', 'OPENCODE_DISABLE_FILEWATCHER': '1',
                        'OPENCODE_DISABLE_FFF': '1', 'PYTHONDONTWRITEBYTECODE': '1',
                        'NPM_CONFIG_USERCONFIG': str(config / 'npm-user.conf'),
                        'NPM_CONFIG_GLOBALCONFIG': str(config / 'npm-global.conf'),
                        'NPM_CONFIG_CACHE': str(self.home / 'c/npm')})
        host_env = dict(env)
        host_env['PATH'] = SYSTEM_PATH
        for prefix in ('SINGULARITY', 'APPTAINER'):
            host_env[prefix + '_CACHEDIR'] = str(self.root / 'rc')
            host_env[prefix + '_TMPDIR'] = str(self.root / 'rtmp')
            host_env[prefix + '_CONFIGDIR'] = str(self.home / ('.' + prefix.lower()))
        self.profile = {'runtime': str(runtime), 'image': str(self.image), 'root': str(self.root),
                        'authority': str(AUTHORITY), 'bundle': str(ROOT), 'home': str(self.home),
                        'tmp': str(self.root / 't'), 'journal': str(self.root / 'rt/native.jsonl'),
                        'host_env': host_env, 'payload_env': payload}
        self.env = env
        atomic_json(self.root / 'rt/profile.json', self.profile)
        shim = self.root / 'rt' / self.backend
        shutil.copyfile(CODE / 'profile-runtime.py', shim)
        shim.chmod(0o755)
        text, _ = self.command('runtime-version', [shim, '--version'], timeout=10)
        validate_native_version(text)
        self.data['runtime']['version'] = text.strip()
        self.data['runtime']['fixture_frontend_sha256'] = sha(shim)
        self.check('prerequisites')
        self.command('install', ['/bin/bash', ROOT / 'inputs/wrappers/bin/install_nvim.sh'], timeout=30)
        installed = self.home / '.local/bin'
        for source in (ROOT / 'inputs/tools').iterdir():
            shutil.copyfile(source, installed / source.name)
            (installed / source.name).chmod(0o755)
        for output in installed.iterdir():
            source = ROOT / ('inputs/tools/' + output.name if (ROOT / 'inputs/tools' / output.name).is_file()
                             else 'inputs/wrappers/nvim/bin/' + output.name)
            if sha(output) != sha(source):
                raise ValueError('installed wrapper/tool mismatch')
        self.check('installed-wrapper')
        self.wrapper_path = installed / 'mkchad-opencode-server'
        self.tools = installed / 'container-tools'
        text, _ = self.command('tools-version', [self.tools, '--version', '--json'], timeout=5)
        if json.loads(text) != manifest['tools_identity']:
            raise Unavailable('complete staged container-tools identity does not match pin')
        self.npm = self.home / '.local/share/msk_containers/npm-global'
        prefix = self.npm / 'linux-x64-node24'
        shutil.copytree(ROOT / 'inputs/package', prefix / 'lib/node_modules/opencode-ai')
        (prefix / 'bin').mkdir(parents=True)
        (prefix / 'bin/opencode').symlink_to('../lib/node_modules/opencode-ai/bin/opencode')
        self.instance_root = self.home / '.local/share/mkchad/tmp/container-instances'
        # Exact profile options from the installed persistent launcher; env/payload
        # do not participate in profile identity. This interface never starts one.
        text, _ = self.command('prepare-profile', [self.tools, 'instance', 'identity', '--' + self.backend,
            '--ct-instance-root', self.instance_root, '--ct-bind', str(self.npm) + ':/opt/msk/npm-global',
            '--ct-bind', str(self.state) + ':' + str(self.state), '--ct-gpu', 'none',
            '--ct-bootstrap', installed / 'mkchad-container-bootstrap', '--', self.image, '/bin/true', '--json'], cwd=self.home)
        digest = identity_digest(json.loads(text))
        name = 'mkchad-' + digest[:32]
        self.expected = {'profile_digest': digest, 'instance_name': name, 'home': str(self.home),
                         'instance_root': str(self.instance_root), 'image_path': str(self.image),
                         'backend': self.backend, 'uid': str(os.getuid()), 'profile_grammar': 'ct-instance-profile-v4',
                         'bootstrap_path': str(installed / 'mkchad-container-bootstrap')}
        self.profile['instance'] = name
        atomic_json(self.root / 'rt/profile.json', self.profile)
        self.data['expected_instance'] = self.expected
        if self.instance_root.exists() or self.instance_root.is_symlink():
            raise ValueError('fresh identity unexpectedly has existing instance authority')
        text, _ = self.command('exact-absence', [shim, 'instance', 'list', '--json', name], timeout=15)
        listing = json.loads(text)
        if not exact_absence(listing):
            raise ValueError('prepared exact task name already exists; refusing adoption')
        self.check('profile-authority')
        hostname = re.sub(r'[^\w_.-]', '_', socket.gethostname(), flags=re.ASCII)
        self.state_file = self.state / 'mkchad/opencode' / hostname / 'state.json'
        self.control = self.state_file.with_name('control.sock')
        if len(str(self.control).encode()) >= 104:
            raise Unavailable('fixture control socket path too long')
        atomic_json(self.root / 'fixture.json', {'root': str(self.root), 'state_file': str(self.state_file),
                                               'candidate_version': self.version})
        if self.version == '2.0.26-mkchad.1':
            self.verify_image_candidate(shim)

    def verify_image_candidate(self, shim):
        """Prove U29 bytes in the selected SIF before writable-prefix use.

        shim is the existing isolated runtime Path. Run the bounded image probe
        through it; refuse wrong Node key, manifest, binary digest or version.
        Writes an image-candidate check/report, not helper/GPU qualification.
        """
        text, _ = self.command('image-candidate', [shim, 'exec', self.image, 'python3',
            ROOT / 'probe.py', 'image', self.root / 'fixture.json'], timeout=25)
        observed = json.loads(text)
        expected = dict(version=self.version, manifest_version=self.version,
                        binary_sha256=self.data['provenance']['candidate']['binary_sha256'],
                        node_prefix_key='linux-x64-node24')
        self.check('image-candidate', observed == expected)

    def state_snapshot(self, name):
        """Return validated schema-4 state and retain named snapshot; raise on authority/cwd mismatch."""
        value = json.loads(self.state_file.read_text())
        if value.get('schema') != 4 or value.get('transport') != 'tls-proxy':
            raise ValueError('expected schema-4 explicit TLS lifecycle state')
        backend = value['backend']
        if backend['server_version'] != self.version or 'serve' not in backend['argv']:
            raise ValueError('backend is not selected explicit foreground v2 serve')
        if backend['executable'] != '/opt/msk/npm-global/linux-x64-node24/lib/node_modules/opencode-ai/bin/opencode':
            raise ValueError('selected binary does not match private installed package')
        if value['cwd'] != str(self.home):
            raise ValueError('published launch context is not fixture HOME')
        control = self.control.stat()
        if not stat.S_ISSOCK(control.st_mode) or str(value['broker']['control_ino']) != str(control.st_ino) or str(value['broker']['control_dev']) != str(control.st_dev):
            raise ValueError('fixture control socket differs from recorded broker authority')
        atomic_json(self.root / (name + '.state.json'), value)
        return value

    def evidence(self):
        """Run scoped lifecycle proof, retaining reports; return None or raise on failed assertion.

        Require HOME published context, state-root detached backend cwd and caller
        work cwd, authenticated TLS and persistence. Cleanup is owned by the caller.
        """
        self.dispatch_attempted = True
        initial = self.wrapper('start-1', 'start')
        self.check('start-1')
        first = self.state_snapshot('first')
        root_profile = self.inspect('instance-root-proof')
        native_profile = self.inspect('instance-native-proof', native=True)
        if root_profile != native_profile:
            raise ValueError('native and task-root profiles differ after launch')
        text, _ = self.command('identity', [self.home / '.local/bin/nvim_shell', '-c',
            'exec python3 ' + str(ROOT / 'probe.py') + ' identity ' + str(self.root / 'fixture.json')])
        identity = json.loads(text)
        expected_env = {key: self.env[key] for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME')}
        expected_env['OPENCODE_DB'] = self.profile['payload_env']['OPENCODE_DB']
        expected_env['XDG_RUNTIME_DIR'] = str(self.home / '.local/share/mkchad/tmp')
        self.check('identity', identity['cwd'] == str(self.work) and identity['backend_cwd'] == str(self.state_file.parent)
                   and all(identity['environment'].get(k) == v and identity['backend_environment'].get(k) == v
                           for k, v in expected_env.items())
                   and identity['environment']['NPM_CONFIG_PREFIX'] == '/opt/msk/npm-global/linux-x64-node24'
                   and identity['environment']['MSK_NPM_GLOBAL_ROOT'] == '/opt/msk/npm-global/linux-x64-node24'
                   and identity['architecture'] == 'x86_64' and identity['node_prefix_key'] == 'linux-x64-node24'
                    and identity['candidate_version'] in (self.version, 'opencode v' + self.version)
                   and identity['binary_sha256'] == self.data['provenance']['candidate']['binary_sha256'])
        self.http('tls-auth')
        control_stat = (self.control.stat().st_dev, self.control.stat().st_ino)
        observed = self.wrapper('status-1', 'status')
        self.check('status-1', observed['state']['generation'] == first['generation'])
        repeated = self.wrapper('start-2', 'start')
        self.check('start-2')
        reused = self.state_snapshot('reused')
        self.check('reuse', initial['state']['generation'] == repeated['state']['generation'] == reused['generation']
                   and first['backend'] == reused['backend'] and first['proxy'] == reused['proxy']
                   and control_stat == (self.control.stat().st_dev, self.control.stat().st_ino))
        self.wrapper('restart-broker', 'restart-broker')
        self.check('restart-broker')
        replacement = self.state_snapshot('replacement')
        self.check('backend-preserved', replacement['backend'] == first['backend']
                   and replacement['generation'] != first['generation'] and replacement['proxy']['pid'] != first['proxy']['pid'])
        self.http('tls-after-restart')
        self.wrapper('stop', 'stop')
        self.stopped = True
        self.check('stop')
        self.inspect('instance-after-server-stop', native=True)
        self.check('state-removed-instance-retained', not self.state_file.exists() and not self.control.exists())
        current = self.image.stat()
        if (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns, current.st_ctime_ns) != self.image_stat:
            raise ValueError('selected image changed during run')

    def http(self, name):
        """Run named bounded authenticated/rejected-auth TLS probe; return None or raise.

        Sends synthetic password on stdin only and retains nonsecret HTTP evidence.
        """
        self.command(name, ['/usr/bin/python3', CODE / 'probe.py', 'http', self.root / 'fixture.json'],
                     timeout=25, stdin=(self.password + '\n').encode())
        self.check(name)

    def cleanup(self):
        """Stop managed state then proved exact instance; return None, preserve/report failures.

        Revalidate full root/native profiles before both stop boundaries. No guessed
        names, broad listing, --all or lifecycle-PID signals. Uses one 180s allowance.
        """
        if not self.dispatch_attempted:
            return
        self.data['cleanup'] = {'status': 'incomplete', 'instance': self.expected['instance_name'],
                                'fixture_preserved': True}
        self.save()
        # A cleanup allowance is separate from the 15-minute evidence budget.
        self.deadline = time.monotonic() + 180
        try:
            # Observations first prevent `stop` from creating an instance after a
            # failed initial start. No native stop occurs before managed stop.
            root_profile = self.inspect('cleanup-preflight-root')
            native_profile = self.inspect('cleanup-preflight-native', native=True)
            if root_profile != native_profile:
                raise ValueError('native and task-root profiles differ; refusing managed/native stop')
            if not self.stopped:
                self.wrapper('cleanup-managed-stop', 'stop')
                self.stopped = True
            if self.state_file.exists() or self.control.exists():
                raise ValueError('managed stop retained authority; refusing native stop')
            root_profile = self.inspect('cleanup-root-proof')
            native_profile = self.inspect('cleanup-native-proof', native=True)
            if root_profile != native_profile:
                raise ValueError('native and task-root profiles differ; refusing native stop')
            self.command('cleanup-exact-instance', [self.root / 'rt' / self.backend, 'instance', 'stop',
                                                     self.expected['instance_name']], timeout=30)
            text, _ = self.command('cleanup-absence', [self.root / 'rt' / self.backend, 'instance', 'list', '--json',
                                                      self.expected['instance_name']], timeout=15)
            listing = json.loads(text)
            if not exact_absence(listing):
                raise ValueError('exact instance still listed after stop')
            self.data['cleanup']['status'] = 'complete'
            self.check('exact-instance-cleanup')
        except Exception as error:
            self.data['cleanup']['error'] = str(error).replace(self.password, '[redacted]')
            self.data['checks']['exact-instance-cleanup'] = 'failed'
        self.save()


def main():
    """Parse explicit CLI roots/opt-in and collect proof; return 0/1/77/130 with retained report.

    Refuses absent opt-in before allocating outputs. Host prerequisite failures
    get an unavailable report; interruption always attempts bounded exact cleanup.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-native', action='store_true', help='mandatory native opt-in')
    parser.add_argument('--bundle', required=True, help='absolute staged input bundle')
    parser.add_argument('--data-root', required=True, help='existing absolute disposable root')
    parser.add_argument('--results-root', help='absolute retained output parent; default DATA/runtime-results')
    parser.add_argument('--runtime', help='explicit absolute native runtime executable')
    if '--run-native' not in sys.argv[1:] and not any(x in sys.argv[1:] for x in ('-h', '--help')):
        print('runtime evidence unavailable: --run-native opt-in required', file=sys.stderr)
        return 77
    args = parser.parse_args()
    if not args.run_native:
        print('runtime evidence unavailable: --run-native opt-in required', file=sys.stderr)
        return 77
    try:
        configure(args.bundle, args.data_root, args.results_root or str(Path(args.data_root) / 'runtime-results'))
        run = Run()
    except (ValueError, OSError) as error:
        print('invalid runtime test roots: ' + str(error), file=sys.stderr)
        return 2
    print('U7 retained results: ' + str(run.root), flush=True)
    def interrupted(signum, frame):
        raise KeyboardInterrupt('signal ' + str(signum))
    signal.signal(signal.SIGTERM, interrupted)
    code = 1
    try:
        run.prepare(args.runtime)
        run.evidence()
        run.data['status'], code = 'passed-scoped-host-checks', 0
    except Unavailable as error:
        run.data['status'], run.data['error'], code = 'unavailable', str(error), 77
    except KeyboardInterrupt:
        run.data['status'], run.data['error'], code = 'interrupted', 'Interrupted; cleanup attempted once within bounded allowance.', 130
    except Exception as error:
        run.data['status'], run.data['error'], code = 'failed', str(error).replace(run.password, '[redacted]'), 1
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        run.cleanup()
        if run.data['cleanup']['status'] == 'incomplete' and code == 0:
            run.data['status'], code = 'failed-cleanup', 1
        if code:
            for key, value in run.data['checks'].items():
                if value == 'not-run':
                    run.data['checks'][key] = 'unavailable: run stopped before this check'
        run.save()
        print('Report: ' + str(run.root / 'RESULTS.md') + '\nStatus: ' + run.data['status'], flush=True)
    return code


if __name__ == '__main__':
    sys.exit(main())
