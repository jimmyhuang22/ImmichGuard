"""Check resolved Compose JSON from stdin without logging values or accessing Docker."""
import json
import sys
from pathlib import PurePosixPath as Path


def need(ok, message):
    if not ok:
        raise ValueError(message)


def absolute(name):
    p = Path(name)
    need(p.is_absolute() and p.anchor == '/' and p != Path('/') and '..' not in p.parts
         and str(p) == name, 'Use normalized absolute paths below /')
    return p


def overlap(a, b):
    return a == b or a in b.parents or b in a.parents


def check(data):
    services = data['services']
    server = services['immich-server']
    worker = services['guard']
    edge = services['guard-edge']
    env = worker['environment']
    need(server['environment'].get('IMMICH_HOST') == '127.0.0.1' and
         str(server['environment'].get('IMMICH_PORT', '2283')) == '2283' and
         not server.get('network_mode'), 'Expected Immich on private loopback port 2283')
    ports = server.get('ports', [])
    need(len(ports) == 1 and ports[0].get('host_ip') == '127.0.0.1' and
         str(ports[0]['target']) == '8742' and ports[0].get('published'),
         'Publish only the gateway on loopback')
    for svc in (worker, edge):
        need(svc['network_mode'] == 'service:immich-server' and not svc.get('ports')
             and svc.get('read_only') and not svc.get('privileged'),
             'Check network namespace and container restrictions')
    direct = env['GUARD_FOLDER']
    need(env['GUARD_INGEST'] == 'off' and direct.strip() and direct.isprintable()
         and not direct.startswith('.') and '/' not in direct and direct.lower() != 'hold',
         'Use a single gallery folder name and disable ingestion')
    prefix = absolute(env['PREFIX'])
    mounts = {v['target']: v for v in worker['volumes']}
    targets = {'/store', '/keys', '/state', '/rescue'}
    need(set(mounts) == targets and len(worker['volumes']) == len(targets),
         'Unexpected or missing Guard bind mounts')
    sources = {}
    for target, mount in mounts.items():
        need(mount['type'] == 'bind' and bool(mount.get('read_only')) == (target == '/keys')
             and not mount.get('bind', {}).get('create_host_path'), 'Check Guard mount restrictions')
        source = absolute(mount['source'])
        need(not any(overlap(source, other) for other in sources.values()),
             'Keep store, keys, state and rescue separate')
        sources[target] = source
    found = 0
    for v in server['volumes']:
        target = absolute(v['target'])
        if target == prefix:
            need(v.get('read_only') and v['type'] == 'bind'
                 and absolute(v['source']) == sources['/store']/direct,
                 'Immich needs the exact gallery mounted read-only')
            found += 1
        else:
            need(not overlap(target, prefix), 'Overlapping Immich mount target')
            if v['type'] == 'bind':
                need(not any(overlap(absolute(v['source']), p) for p in sources.values()),
                     'Immich has an overlapping source mount')
    need(found == 1, 'Missing gallery bind')


if __name__ == '__main__':
    try:
        data = json.load(sys.stdin)
    except ValueError:
        sys.exit('Expected docker compose config --format json on stdin')
    try:
        check(data)
    except (KeyError, TypeError, AttributeError, IndexError):
        sys.exit('Unexpected Compose configuration or service name')
    except ValueError as exc:
        sys.exit(str(exc))
    print('Standalone Compose layout checked. Verify physical storage and upstream routes separately.')
