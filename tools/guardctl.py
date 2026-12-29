"""Standalone setup and operations for a trusted local Linux Compose project."""
import argparse
import getpass
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_compose import check, overlap

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / 'deploy'
DOCKER = ['docker', 'compose', '--env-file', '.env']
ENV = Path('guard.env')
UID = 65432


def need(ok, message):
    if not ok:
        raise SystemExit(message)


def run(cmd, **kwargs):
    return subprocess.run(cmd, check=True, **kwargs)


def config(cmd):
    return json.loads(run(cmd + ['config', '--format', 'json'], stdout=subprocess.PIPE).stdout)


def dc(base, env=ENV):
    return DOCKER + ['--env-file', str(env), '-f', str(base), '-f', str(DEPLOY/'standalone.yaml')]


def credential(path):
    if path:
        info = path.lstat()
        need(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o077 and info.st_size < 4096,
             'Use a private regular key file with mode 0600')
        token = path.read_text().strip()
    else:
        need(sys.stdin.isatty(), 'Use a terminal for the hidden prompt or supply --key-file')
        token = getpass.getpass('Immich API key (hidden): ').strip()
    need(token and len(token)<4096 and token.isascii() and token.isprintable() and ' ' not in token,
         'Expected one API key')
    return token


def safe(path):
    need(path.is_absolute() and path.resolve()==path and path.parent!=path
         and all(c.isprintable() and c not in "'$" for c in str(path)),
         'Use plain absolute paths without symlinks, dollar signs or single quotes')
    return path


def setup(base, args):
    need(not os.path.lexists(ENV), 'guard.env already exists. Inspect it instead of rerunning setup.')
    need(os.geteuid()==0 or not args.apply, 'Use a host administrator for setup --apply')
    need(0<=args.reader_uid<2**31, 'Invalid Immich reader UID')
    base_data = config(DOCKER + ['-f', str(base)])
    server = base_data['services']['immich-server']
    bind = [v for v in server['volumes'] if v['target']==args.prefix and v['type']=='bind']
    need(len(bind)==1 and bind[0].get('read_only'), 'Expected an existing read-only bind at --prefix')
    gallery = safe(Path(bind[0]['source']))
    parent = safe(gallery.parent)
    need(gallery.is_dir() and not gallery.is_mount(), 'Gallery must be a directory under a dedicated mount')
    need(set(parent.iterdir())=={gallery}, 'Use a dedicated parent containing only the gallery. See INSTALL.md.')
    rescue = safe(args.rescue)
    root = safe(args.data)
    hold = parent/'hold'
    for p in (rescue,root,hold):
        need(p.parent.is_dir() and not os.path.lexists(p), f'Need an unused directory name under an existing parent: {p}')
    need(not overlap(root,rescue) and not overlap(parent,rescue) and not overlap(parent,root),
         'Gallery parent, rescue and data paths must be separate')
    need(rescue.parent.stat().st_dev!=gallery.stat().st_dev, 'Mount the independent rescue filesystem first')
    ports=server.get('ports',[])
    need(len(ports)==1 and str(ports[0]['target'])=='2283' and str(ports[0].get('published','')).isdigit(),
         'Need one existing published Immich port, or configure manually')
    values = dict(line.split('=',1) for line in (DEPLOY/'standalone.env.example').read_text().splitlines() if line)
    values.update(GUARD_STORE=parent, GUARD_FOLDER=gallery.name, GUARD_CONFIG=safe(DEPLOY),
                  GUARD_STATE=root/'state', GUARD_KEYS=root/'keys', GUARD_RESCUE=rescue,
                  GUARD_PREFIX=safe(Path(args.prefix)), GUARD_PORT=ports[0]['published'])
    text = ''.join(f"{k}='{v}'\n" for k,v in values.items())
    # Validate the rendered overlay before creating persistent paths or reading a secret.
    with tempfile.NamedTemporaryFile('w') as f:
        f.write(text)
        f.flush()
        rendered = config(dc(base, f.name))
        check(rendered)
        need(rendered['name']==base_data['name'],'Unexpected Compose project change')
        need(not any(k in os.environ for k in values),'Unset GUARD_* overrides before setup')
    print(f"Project {rendered['name']} | {gallery} -> {args.prefix} | reader UID {args.reader_uid}")
    print(f"Create {hold}, {root}, {rescue} and guard.env. Gallery permissions are not changed.")
    if not args.apply:
        print('Preview only. Review mounts and backup before adding --apply.')
        return
    token = credential(args.key_file)
    for p in (root, hold, rescue, root/'state', root/'keys'):
        p.mkdir(mode=0o700)
        if p!=root:
            p.chmod(0o700)
            os.chown(p,UID,UID)
    for name, value in [('reader.uid',str(args.reader_uid)),('recovery',token)]:
        with (root/'keys'/name).open('x') as f:
            f.write(value+'\n')
            os.fchmod(f.fileno(),0o600)
            os.fchown(f.fileno(),UID,UID)
    with ENV.open('x') as f:
        f.write(text)
    print('Prepared. No services started. Keep using the same Compose project.')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action',required=True)
    p = sub.add_parser('setup',help='Preview settings, create only with --apply')
    p.add_argument('--prefix',required=True)
    p.add_argument('--reader-uid',required=True,type=int)
    p.add_argument('--rescue',required=True,type=Path)
    p.add_argument('--data',type=Path,default=Path('/srv/immichguard'))
    p.add_argument('--apply',action='store_true')
    p.add_argument('--key-file',type=Path)
    p=sub.add_parser('start',help='Check and start only an existing backed-up test stack')
    p.add_argument('--first-install',action='store_true',help='Initialize a new empty Guard ledger')
    for action in ('check','jobs','status','verify','restore'):
        p=sub.add_parser(action)
        if action in ('verify','restore'):
            p.add_argument('job',type=uuid.UUID)
        if action=='restore':
            p.add_argument('--key-file',type=Path)
    args=parser.parse_args()
    files=[Path(n) for n in ('compose.yml','compose.yaml','docker-compose.yml','docker-compose.yaml') if Path(n).is_file()]
    need(len(files)==1 and Path('.env').is_file(), 'Run in a single-file Immich Compose project with .env')
    base=files[0]
    if args.action=='setup':
        return setup(base,args)
    cmd=dc(base)
    check(config(cmd))
    if args.action in ('check','start'):
        need(run(cmd+['ps','-q','immich-server'],stdout=subprocess.PIPE).stdout.strip(),
             'The existing test server must already be running under this Compose project')
        print('Compose layout OK',flush=True)
        # Validate the actual bind mount as the non-root Caddy user, before init.
        print('Checking gateway readability and syntax as the Caddy service user',flush=True)
        run(cmd+['run','--rm','--no-deps','-T','--entrypoint','caddy','guard-edge',
                 'validate','--config','/etc/caddy/Caddyfile','--adapter','caddyfile'])
        for test in ('doctor','check-key'):
            run(cmd+['run','--rm','--no-deps','-T','guard',test])
        if args.action=='start':
            action='init' if args.first_install else 'status'
            run(cmd+['run','--rm','--no-deps','-T','guard',action])
            print('Ledger ready. If startup fails, retry start without --first-install.',flush=True)
            up=cmd+['up','-d','--pull','never','--wait','--wait-timeout','180']
            run(up+['immich-server'])
            run(up+['guard','guard-edge'])
            run(cmd+['exec','-T','guard','python','guard.py','status'])
        return
    cli=cmd+['exec','-T','guard','python','guard.py']
    if args.action=='restore':
        run(cli+['verify-job',str(args.job)])
        run(cli+['restore-stdin',str(args.job)],input=(credential(args.key_file)+'\n').encode())
        print('Revoke the temporary operator key now.')
    elif args.action=='verify':
        run(cli+['verify-job',str(args.job)])
    else:
        run(cli+[args.action])


if __name__=='__main__':
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f'Compose operation failed ({exc.returncode}). Check service status before retrying.')
    except (KeyError,IndexError,TypeError,json.JSONDecodeError):
        sys.exit('Unexpected Compose project or service name. See INSTALL.md for manual setup.')
    except (OSError,ValueError) as exc:
        sys.exit(str(exc))
