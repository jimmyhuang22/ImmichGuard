"""Isolated AMD64 smoke test. No network, published ports or host bind mounts."""
import base64
from pathlib import Path
import subprocess as sp
import sys
import uuid


def docker(*args, data=None):
    return sp.check_output(['docker', *args], input=data, timeout=90).decode().strip()


def main():
    image = sys.argv[1]
    edge = 'caddy:2.11.7-alpine'
    name = 'guard-fixture-' + uuid.uuid4().hex
    flags = ['--pull=never', '--platform=linux/amd64', '--read-only', '--memory=256m',
             '--cap-drop=ALL', '--security-opt=no-new-privileges:true']
    paths = ['/store', '/state', '/rescue', '/keys', '/tmp']
    mounts = [arg for p in paths for arg in ('--tmpfs', p+':uid=65432,gid=65432,mode=0700')]
    created = []
    try:
        created.append(docker('run', '-d', '--network=none', '--name', name, *flags, *mounts,
                              '-e', 'PREFIX=/external', '-e', 'GUARD_FOLDER=Family',
                              '-e', 'GUARD_INGEST=off', '-e', 'GUARD_FIXTURE=anonymous',
                              '--entrypoint=python', image, '-c', 'import time;time.sleep(180)'))
        docker('exec', name, 'sh', '-ec', """umask 077
mkdir /store/Family /store/Family/Example /store/hold
echo dummy >/keys/recovery
echo 65432 >/keys/reader.uid""")
        print(docker('exec', name, 'python', 'guard.py', 'doctor'))
        docker('exec', name, 'python', 'guard.py', 'init')
        docker('exec', name, 'sh', '-ec', """
if PREFIX=/changed python guard.py status 2>/dev/null; then exit 1; fi
if python guard.py init 2>/dev/null; then exit 1; fi
""")
        docker('exec', '-d', name, 'sh', '-c', 'exec python guard.py >/tmp/guard.log 2>&1')
        config = base64.b64encode(Path('deploy/Caddyfile').read_bytes()).decode()
        created.append(docker('run', '-d', '--network=container:'+name, *flags, '--cap-add=NET_BIND_SERVICE', '--user=65532:65532',
                              '--tmpfs', '/config:uid=65532', '--tmpfs', '/data:uid=65532',
                              '--entrypoint=sh', edge, '-ec',
                              'echo "$1" | base64 -d | exec caddy run --adapter caddyfile --config -',
                              'fixture', config))
        print(docker('exec', '-i', name, 'python', '-B', '-', data=Path('tests/roundtrip.py').read_bytes()))
        result = docker('exec', name, 'python', 'guard.py', 'jobs')
        assert 'restored' in result and 'dummy' not in result
        print('Standalone Caddy round trip and ledger checks passed')
    except Exception:
        if created:sp.run(['docker','exec',name,'cat','/tmp/guard.log'])
        for ident in created:
            sp.run(['docker','logs','--tail','8',ident])
        raise
    finally:
        for ident in reversed(created):
            docker('rm', '-f', '-v', ident)


if __name__ == '__main__':
    main()
