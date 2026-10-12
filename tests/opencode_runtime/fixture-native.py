#!/usr/bin/python3
"""Local control-flow fixture only: emulate native argv, never launch a runtime.

Reads task-local native-fixture.json beside the copied executable and retains
requests. Only real container-tools publishes profile/identity records. These
responses are fixture evidence, never native host evidence. run.py refuses this
file before native dispatch; only selftest.py can inject it at the test boundary.
"""
import json
from pathlib import Path
import sys


def main():
    """Return fixture exit int for scoped CLI args; write local journals, never execute payloads.

    Reads adjacent native-fixture.json; malformed/unknown/mount-changing requests
    raise or return nonzero. No runtime, SIF, candidate, process or service is used.
    """
    root = Path(__file__).resolve().parent
    config = json.loads((root / 'native-fixture.json').read_text())
    args = sys.argv[1:]
    with (root / 'requests.jsonl').open('a') as stream:
        stream.write(json.dumps(args) + '\n')
    state = root / 'instance.json'
    if args == ['--version']:
        print('LOCAL FIXTURE ONLY, not a native runtime')
        return 0
    if args[:3] == ['instance', 'list', '--json'] and len(args) == 4:
        value = json.loads(state.read_text()) if state.exists() else None
        print(json.dumps({'instances': [{'instance': value['name']}] if value else []}))
        return 0
    if args[:2] == ['instance', 'start']:
        def source(target):
            return next(args[i + 1].split(':', 1)[0] for i, x in enumerate(args[:-1])
                        if x == '--bind' and args[i + 1].endswith(':' + target + ':ro'))
        identity = Path(source('/.container-tools-instance-identity')).read_text().splitlines()
        profile = source('/.container-tools-instance-profile')
        assert identity[0] == args[-1] and len(identity) == 3
        state.write_text(json.dumps({'name': identity[0], 'digest': identity[1],
                                     'nonce': identity[2], 'profile': profile}))
        return 0
    if args[:1] == ['exec']:
        uri = next((x for x in args if x.startswith('instance://')), None)
        if uri is None:
            return 125  # Optional broad host projection is unsupported by fixture.
        index = args.index(uri)
        if any(x in args[:index] for x in ('--home', '--bind', '--mount', '--no-mount')):
            return 64  # Existing instances already own their fixed mount profile.
        if not state.exists():
            return 43
        value = json.loads(state.read_text())
        assert uri == 'instance://' + value['name']
        tail = args[index + 1:]
        if tail == ['/bin/cat', '/.container-tools-instance-profile']:
            if config.get('missing_native_profile'):
                return 43
            sys.stdout.buffer.write(Path(config.get('profile_override', value['profile'])).read_bytes())
            return 0
        if tail[:2] == ['/bin/sh', '-c'] and '/.container-tools-instance-identity' in tail[2]:
            if config.get('fail_post_start_probe'):
                return 9
            return 0 if tail[-2] == value['digest'] and tail[-1] in ('', value['nonce']) else 42
        if tail == ['/.container-tools-bootstrap', '/bin/true']:
            return 0
    if args[:2] == ['instance', 'stop'] and len(args) == 3 and state.exists():
        assert args[2] == json.loads(state.read_text())['name']
        state.rename(root / 'stopped-instance.json')
        return 0
    return 64


if __name__ == '__main__':
    sys.exit(main())
