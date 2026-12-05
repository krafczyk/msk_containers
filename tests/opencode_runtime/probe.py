#!/usr/bin/python3
"""Bounded task-fixture identity or authenticated TLS probe; never model work.

HTTP password is read only from stdin. Output contains selected nonsecret
identity/HTTP evidence. Reads only the explicit fixture and its recorded backend.
Backend cwd/environment reads require current boot/birth/exact argv/executable
evidence on an opened proc directory, checked before, between and after reads.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import ssl
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request


def _read_at(directory, name, limit):
    """Read a bounded proc file relative to the retained directory; fail on overflow."""
    fd = os.open(name, os.O_RDONLY | os.O_CLOEXEC, dir_fd=directory)
    with os.fdopen(fd, 'rb') as stream:
        value = stream.read(limit + 1)
    if len(value) > limit:
        raise ValueError('oversized fixture process evidence: ' + name)
    return value


def _validate_backend(directory, state):
    """Require recorded boot, birth, exact argv and runtime/launch file identities."""
    process = state['backend']
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    if not boot or boot != state.get('boot_id'):
        raise ValueError('fixture backend boot identity changed')
    value = _read_at(directory, 'stat', 65536).decode('ascii')
    try:
        birth = value[value.rindex(')') + 2:].split()[19]
    except (ValueError, IndexError):
        raise ValueError('malformed fixture backend birth evidence') from None
    if not birth.isdecimal() or birth != process.get('start_time'):
        raise ValueError('fixture backend birth identity changed')
    raw = _read_at(directory, 'cmdline', 1024 * 1024)
    argv = process.get('argv')
    if (not isinstance(argv, list) or not argv or any(not isinstance(v, str) or not v for v in argv)
            or not raw or not raw.endswith(b'\0')
            or [os.fsdecode(v) for v in raw[:-1].split(b'\0')] != argv):
        raise ValueError('fixture backend argv identity changed')
    runtime = os.stat('exe', dir_fd=directory)
    if ((str(runtime.st_dev), str(runtime.st_ino)) !=
            (process.get('process_executable_dev'), process.get('process_executable_ino'))
            or os.readlink('exe', dir_fd=directory) != process.get('process_executable')):
        raise ValueError('fixture backend runtime executable identity changed')
    executable = process.get('executable')
    if not isinstance(executable, str) or not executable.startswith('/'):
        raise ValueError('invalid fixture backend launch executable')
    launch = os.stat(executable)
    if (str(launch.st_dev), str(launch.st_ino)) != (process.get('executable_dev'), process.get('executable_ino')):
        raise ValueError('fixture backend launch executable identity changed')
    # Recheck birth after corroborating argv/executable, before any private read.
    if _read_at(directory, 'stat', 65536).decode('ascii').rsplit(')', 1)[-1].split()[19] != birth:
        raise ValueError('fixture backend birth identity changed')


def backend_identity(state, keys):
    """Return a dict of current backend cwd and selected env for state/key-name inputs.

    Raises ValueError on identity mismatch/oversized evidence and OSError on procfs
    denial or process death. A retained Linux proc directory cannot retarget a reused
    PID. Validation brackets both reads; nothing is returned on a later mismatch.
    No signals, process discovery or credential output are authorized.
    """
    pid = state.get('backend', {}).get('pid')
    if not isinstance(pid, int) or isinstance(pid, bool) or not 0 < pid <= 2147483647:
        raise ValueError('invalid fixture backend PID')
    directory = os.open('/proc/' + str(pid), os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        _validate_backend(directory, state)
        cwd = os.readlink('cwd', dir_fd=directory)
        _validate_backend(directory, state)
        values = _read_at(directory, 'environ', 1024 * 1024).split(b'\0')
        _validate_backend(directory, state)
        selected = {key.encode(): key for key in keys}
        env = {key: '' for key in keys}
        for value in values:
            key, separator, content = value.partition(b'=')
            if separator and key in selected:
                env[selected[key]] = content.decode()
        return {'backend_cwd': cwd, 'backend_environment': env}
    finally:
        os.close(directory)


def main():
    """Emit selected JSON evidence for identity/http CLI args; raise on mismatch or denial.

    Identity corroborates the explicit fixture backend before any cwd/env read or
    output. Child version calls and HTTP sockets have five-second deadlines; HTTP
    credentials arrive only on stdin and are never included in output. The
    fixture's candidate_version selects the exact backend (.0 for old fixtures).
    Image mode observes the embedded x64/Node24 binary and component manifest
    independently of any writable prefix. It does not exercise the PTY helper.
    """
    mode, fixture_path = sys.argv[1:]
    fixture = json.loads(Path(fixture_path).read_text())
    if mode == 'image':
        binary = Path('/nvim/node-v24.21.0-linux-x64/lib/node_modules/opencode-ai/bin/opencode')
        manifest = json.loads(Path('/usr/share/mkchad/component-manifest.json').read_text())
        version = next(item['contract']['version'] for item in manifest['relationships']
                       if item['target_component'] == 'opencode')
        digest = hashlib.sha256()
        with binary.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        print(json.dumps(dict(binary_sha256=digest.hexdigest(),
            version=subprocess.check_output([str(binary), '--version'], timeout=5).decode().strip(),
            manifest_version=version, node_prefix_key=subprocess.check_output(['node', '-p',
                "process.platform + '-' + process.arch + '-node' + process.versions.node.split('.')[0]"],
                timeout=5).decode().strip())))
        return
    state_file = Path(fixture['state_file'])
    state = json.loads(state_file.read_text()) if state_file.exists() else None
    if mode == 'identity':
        keys = ('HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME',
                 'XDG_RUNTIME_DIR', 'OPENCODE_DB', 'MSK_NPM_GLOBAL_ROOT', 'NPM_CONFIG_PREFIX')
        if not state:
            raise ValueError('expected fixture backend state')
        backend = backend_identity(state, keys[:7])
        binary = Path('/opt/msk/npm-global/linux-x64-node24/bin/opencode')
        result = {'cwd': os.getcwd(), 'environment': {k: os.environ.get(k) for k in keys},
                  'binary': str(binary.resolve()), 'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest()}
        result['architecture'] = platform.machine()
        result['node_prefix_key'] = subprocess.check_output(['node', '-p',
            "process.platform + '-' + process.arch + '-node' + process.versions.node.split('.')[0]"], timeout=5).decode().strip()
        result['candidate_version'] = subprocess.check_output([str(binary), '--version'], timeout=5).decode().strip()
        result['java_version'] = subprocess.check_output(['/usr/lib/jvm/java-21-openjdk/bin/java', '--version'],
                                                         stderr=subprocess.STDOUT, timeout=5).decode().splitlines()[0]
        result['python_version'] = platform.python_version()
        result.update(backend)
        print(json.dumps(result))
        return
    if mode != 'http' or not state or state['transport'] != 'tls-proxy':
        raise ValueError('expected fixture TLS state')
    url = urllib.parse.urlsplit(state['url'])
    if url.scheme != 'https' or url.hostname != '127.0.0.1' or url.username or url.path:
        raise ValueError('unexpected TLS endpoint')
    ca = Path(state['ca_path']).resolve()
    if not ca.is_relative_to(Path(fixture['root']).resolve()):
        raise ValueError('CA outside fixture')
    password = sys.stdin.readline().rstrip('\n')
    context = ssl.create_default_context(cafile=str(ca))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context))
    observations = []
    for label, credential in [('authenticated', password), ('rejected-auth', password + '-wrong'), ('missing-auth', None)]:
        request = urllib.request.Request(state['url'] + '/api/info')
        if credential is not None:
            request.add_header('Authorization', 'Basic ' + base64.b64encode(('opencode:' + credential).encode()).decode())
        try:
            with opener.open(request, timeout=5) as response:
                code, body = response.status, response.read(65537)
        except urllib.error.HTTPError as error:
            code, body = error.code, error.read(65537)
        if len(body) > 65536:
            raise ValueError('oversized info')
        if label == 'authenticated':
            info = json.loads(body)
            if code != 200 or info.get('pid') != state['backend']['pid'] or info.get('version') != fixture.get('candidate_version', '2.0.26-mkchad.0'):
                raise ValueError('info differs from selected backend')
            if info.get('capabilities', {}).get('persistentPty') is not True:
                raise ValueError('required runtime capability unavailable')
            paths = info.get('paths', {})
            if not Path(paths.get('tmp', '/')).is_relative_to(Path(fixture['root'])):
                raise ValueError('info temporary path outside fixture')
            observations.append({'check': label, 'status': code, 'info': info})
        else:
            if code not in (401, 403):
                raise ValueError('endpoint did not reject authentication')
            observations.append({'check': label, 'status': code})
    print(json.dumps(observations))


if __name__ == '__main__':
    main()
