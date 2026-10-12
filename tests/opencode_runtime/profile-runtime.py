#!/usr/bin/python3
"""Task-only native-runtime front end, copied next to a private profile.json.

Reapplies isolation even through the installed status wrapper's env -i boundary.
Executes only the selected SIF or exact task instance. Records nonsecret native
argv before exec; never enumerates unrelated instances or changes runtime modes.
"""
import json
import os
from pathlib import Path
import sys


def native_command(profile, args):
    """Return exact native argv for scoped args, or raise ValueError on bad scope.

    Apply private HOME/mounts only to image execution or instance creation;
    existing-instance exec inherits fixed mounts and gets clean payload env.
    profile is the private runtime selection/isolation dictionary; no side effects.
    """
    if args == ['--version']:
        return [profile['runtime'], *args]
    if args[:1] == ['exec'] or args[:2] == ['instance', 'start']:
        offset = 1 if args[0] == 'exec' else 2
        image = profile['image']
        targets = [x for x in args[offset:] if x == image or x.startswith('instance://')]
        if len(targets) != 1:
            raise ValueError('runtime target is not uniquely scoped')
        target = targets[0]
        target_index = args.index(target)
        for index, value in enumerate(args[:target_index]):
            if value == '--nv':
                raise ValueError('CPU-only fixture')
            if value in ('--bind', '--mount'):
                descriptor = args[index + 1]
                if value == '--mount':
                    parts = dict(part.split('=', 1) for part in descriptor.split(',') if '=' in part)
                    sources = [parts.get('src', parts.get('source', ''))]
                else:
                    sources = [part.split(':', 1)[0] for part in descriptor.split(',')]
                if any(not Path(source).resolve().is_relative_to(Path(profile['authority'])) for source in sources):
                    raise ValueError('host projection/mount outside task refused before native launch')
        if target.startswith('instance://') and target != 'instance://' + profile.get('instance', ''):
            raise ValueError('runtime instance is not authorized')
        if args[:2] == ['instance', 'start'] and (args[-2] != image or args[-1] != profile.get('instance')):
            raise ValueError('instance start does not match prepared identity')
        flags = ['--cleanenv']
        if target.startswith('instance://'):
            # Fixed HOME and mounts belong to instance start, including probes
            # and profile reads. Reapplying them to exec changes that protocol.
            if any(x in args[:target_index] for x in ('--home', '--bind', '--mount', '--no-mount')):
                raise ValueError('instance exec cannot change the fixed mount profile')
        else:
            flags += ['--home', profile['home'] + ':' + profile['home'],
                      '--no-mount', 'cwd,hostfs,bind-paths',
                      '--bind', profile['tmp'] + ':/tmp,' + profile['tmp'] + ':/var/tmp',
                      '--bind', profile['root'] + ':' + profile['root'],
                      '--bind', profile['bundle'] + ':' + profile['bundle'] + ':ro']
        for key, value in profile['payload_env'].items():
            flags.extend(['--env', key + '=' + value])
        return [profile['runtime'], *args[:offset], *flags, *args[offset:]]
    name = profile.get('instance')
    if name and args in (['instance', 'list', '--json', name], ['instance', 'stop', name]):
        return [profile['runtime'], *args]
    raise ValueError('unsupported or unscoped runtime command')


def main():
    """Execute one native call with private storage, or exit 125 before runtime."""
    profile = json.loads((Path(__file__).resolve().parent / 'profile.json').read_text())
    command = native_command(profile, sys.argv[1:])
    with open(profile['journal'], 'a', encoding='utf-8') as stream:
        stream.write(json.dumps({'argv': command}) + '\n')
    # Preserve only container-tools' reserved bridges, never caller credentials.
    env = {key: value for key, value in os.environ.items()
           if key in ('SINGULARITYENV_CONTAINER_TOOLS_PROFILE', 'SINGULARITYENV_USER',
                      'APPTAINERENV_CONTAINER_TOOLS_PROFILE', 'APPTAINERENV_USER')}
    env.update(profile['host_env'])
    os.execve(profile['runtime'], command, env)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        print('U7 fixture runtime refused: ' + str(error), file=sys.stderr)
        sys.exit(125)
