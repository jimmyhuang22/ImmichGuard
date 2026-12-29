"""Guard: private ledger and same-filesystem moves. One trusted writer."""
import os, sqlite3, hashlib, ctypes, stat, json, base64
from pathlib import Path
from contextlib import contextmanager

os.umask(0o077)
from protocol import SITES,INGEST,FOLDER
ROOT=Path('/store')/(FOLDER or 'Gallery')
HOLD=Path('/store/hold')
SAFE=Path('/rescue')
STATE=Path('/state')
DB=STATE/'guard.db'
PREFIX=Path(os.environ['PREFIX'])
VERSION=Path(__file__).with_name('VERSION').read_text().strip()

class Conflict(Exception):pass

def require(cond):
    if not cond:raise Conflict()

def connect():
    c=sqlite3.connect(DB.as_uri()+'?mode=rw',uri=True,timeout=10)
    c.execute('pragma synchronous=FULL')
    try:
        require(c.execute('pragma user_version').fetchone()==(2 if FOLDER else 1,))
        if FOLDER:
            require(c.execute('select folder,prefix from layout').fetchall()==[(FOLDER,str(PREFIX))])
    except Exception:
        c.close()
        raise
    return c

def init():
    require(not DB.exists() and not any(STATE.iterdir()) and not any(HOLD.iterdir()) and not any(SAFE.iterdir()))
    with sqlite3.connect(DB) as c:
        c.executescript("""
        begin;
        create table jobs(id text primary key,phase text,plan text,created int default(unixepoch()),updated int default(unixepoch()));
        create table sources(identity text primary key,path text unique,sha text);
        create table locks(path text primary key,job text,sha text,held integer);
        create index lock_job on locks(job);
        create table audit(id integer primary key,job text,phase text,at int default(unixepoch()));
        create table seen(digest text,at int default(unixepoch()));
        pragma user_version=1;
        """)
        if FOLDER:
            # A v1 ledger stores site-relative paths. Never reinterpret one as direct.
            c.execute('create table layout(folder text,prefix text)')
            c.execute('insert into layout values(?,?)',(FOLDER,str(PREFIX)))
            c.execute('pragma user_version=2')
    sync(STATE)

def sync(p):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)

def exists(p):return os.path.lexists(p)

def gallery(name):
    n=Path(name)
    require(not n.is_absolute() and '..' not in n.parts and str(n)==name and name not in ('','.'))
    if FOLDER:
        require(all(part.isprintable() and not part.startswith('.') for part in n.parts))
    else:
        require(len(n.parts)>=2 and n.parts[0] in SITES.values())
    p=ROOT/n
    require(p.parent.resolve(strict=True)==p.parent)
    if FOLDER:
        require(p.parent.stat().st_dev==HOLD.stat().st_dev)
    return p

def digest(p,out=None):
    return _hash_file(p,out,True)

def sha256_file(p,out=None):
    # Only the initial Immich media checksum comparison needs SHA-1.
    return _hash_file(p,out,False)[0]

def _hash_file(p,out,include_sha1):
    s=p.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_nlink==1)
    h=hashlib.sha256()
    old=hashlib.sha1() if include_sha1 else None
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        require(os.path.samestat(s,os.fstat(f.fileno())))
        while b:=f.read(524288):
            h.update(b)
            if old is not None:old.update(b)
            if out:out.write(b)
    end=p.lstat()
    require(os.path.samestat(s,end) and s.st_ctime_ns==end.st_ctime_ns)
    return h.hexdigest(),(base64.b64encode(old.digest()).decode() if old is not None else None)

def move(a,b):
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.renameat2(-100,os.fsencode(a),-100,os.fsencode(b),1):
        raise OSError(ctypes.get_errno(),'atomic move refused')
    sync(a.parent);sync(b.parent)

def write_verified(p,h,src=None,content=None,mtime=None):
    if not exists(p):
        tmp=p.with_name('.'+p.name+'.part')
        if exists(tmp):
            require(tmp.is_file() and not tmp.is_symlink())
            tmp.unlink()
        with tmp.open('xb') as f:
            if src:require(sha256_file(src,f)==h)
            else:f.write(content)
            f.flush()
            if mtime is not None:os.utime(f.fileno(),ns=(mtime,mtime))
            os.fsync(f.fileno())
        require(sha256_file(tmp)==h)
        move(tmp,p)
    require(sha256_file(p)==h)

def layout_check(ok, reason):
    if not ok:raise Conflict(reason)

def mounts():
    # ismount() misses bind mounts on the same filesystem as the container.
    return {line.split()[4] for line in Path('/proc/self/mountinfo').read_text().splitlines()}

def direct_layout():
    # Separate bind mounts can share st_dev but cannot support renameat2.
    points=mounts()
    for target in ('/state','/rescue','/store','/keys'):
        layout_check(target in points, 'Missing Docker mount: '+target)
    layout_check(not any(p.startswith('/store/') for p in points),
                 'Remove nested mounts. Bind the gallery and hold parent once at /store.')
    layout_check(not ROOT.samefile(HOLD),'Gallery and hold must be distinct')
    layout_check(SAFE.stat().st_dev!=ROOT.stat().st_dev and not STATE.samefile(SAFE),
                 'Use a separate filesystem for rescue and separate paths for state and rescue')
    for p in (ROOT,HOLD,STATE,SAFE):
        layout_check(os.access(p,os.R_OK|os.W_OK|os.X_OK),
                     f'Grant UID {os.geteuid()} read/write/traverse access to {p}')
    for p in (HOLD,STATE,SAFE):
        layout_check(p.stat().st_uid==os.geteuid() and not p.stat().st_mode & 0o077,
                     f'Expected UID {os.geteuid()} and mode 0700 on {p}')
    layout_check(os.geteuid()!=0 and os.environ['PREFIX']==str(PREFIX),
                 'Use a non-root Guard UID and a normalized absolute gallery prefix')
    for name in ('recovery','reader.uid'):
        p=Path('/keys')/name
        layout_check(p.is_file() and p.resolve()==p and not p.stat().st_mode & 0o077
                     and p.stat().st_uid==os.geteuid() and os.access(p,os.R_OK),
                     f'Provide {p} owned by UID {os.geteuid()} with mode 0600')
    reader=Path('/keys/reader.uid').read_text().strip()
    layout_check(reader.isascii() and reader.isdigit() and len(reader)<=10 and int(reader)<2**31,
                 'Set reader.uid to the numeric Immich reader UID')

def verify_layout():
    layout_check(PREFIX.is_absolute() and PREFIX!=Path('/') and '..' not in PREFIX.parts,
                 'Choose an absolute non-root gallery prefix')
    for p in (ROOT,HOLD,STATE,SAFE):
        layout_check(p.is_dir() and p.resolve()==p, f'Missing or symlinked directory: {p}')
    layout_check(ROOT.stat().st_dev==HOLD.stat().st_dev,'Keep hold on the gallery filesystem')
    if FOLDER:direct_layout()
    else:require({'/rescue','/state'}<=mounts())

def key(parts):
    require(len(parts)==6 and parts[0] in SITES and all(isinstance(x,str) and 0<len(x)<=256 for x in parts))
    return json.dumps(parts,separators=(',',':'))

def protect(c,identity,name,sha=None):
    rows=c.execute('select identity,path,sha from sources where identity=? or path=?',(identity,name)).fetchall()
    if rows:
        if len(rows)!=1 or rows[0][:2]!=(identity,name) or (sha and rows[0][2]!=sha):return 'review'
    lock=c.execute('select job,sha,held from locks where path=?',(name,)).fetchone()
    p=gallery(name)
    if lock:
        job,h,held=lock
        if held!=1 or exists(p):return 'wait'
        if not rows or rows[0][2]!=h:return 'review'
        return 'skip' if digest(HOLD/job/h)[0]==h else 'review'
    if exists(p):
        return 'present' if rows and digest(p)[0]==rows[0][2] else 'review'
    if sha and c.execute('select 1 from locks where sha=?',(sha,)).fetchone():return 'review'
    return 'fetch'

def collector(c,op,parts,name,tmp=None):
    require(INGEST)
    identity=key(parts)
    with c:
        c.execute('begin immediate')
        p=gallery(name)
        if op=='register':
            require(not c.execute('select 1 from locks where path=?',(name,)).fetchone())
            c.execute('insert into sources values(?,?,?)',(identity,name,digest(p)[0]))
            return 'registered'
        if op=='check':return protect(c,identity,name)
        require(op=='publish' and tmp and Path(tmp).name==tmp and tmp not in ('.','..'))
        a=Path('/store/incoming')/tmp
        require(a.parent.resolve()==a.parent)
        h=digest(a)[0]
        state=protect(c,identity,name,h)
        if state!='fetch':return state
        sync(a)
        from publisher import grant_read
        grant_read(a)
        move(a,p)
        c.execute('insert or ignore into sources values(?,?,?)',(identity,name,h))
        return 'published'

