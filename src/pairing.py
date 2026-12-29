"""Plan paired motion components without changing the Immich database."""
import re, subprocess, uuid, time, os, select
from contextlib import contextmanager
from contextvars import ContextVar
from store import Conflict
from pathlib import Path
from store import require

def companion(a,v):
    require(a['type']=='IMAGE' and v['type']=='VIDEO' and not v['livePhotoVideoId'])
    require(v['ownerId']==a['ownerId'] and v['libraryId']==a['libraryId'])
    require(v['visibility']=='hidden' and not v['duplicateId'] and not v['isTrashed'])
    require(Path(a['originalPath']).with_suffix('')==Path(v['originalPath']).with_suffix(''))

_batch=ContextVar('link_batch',default=None)

def db_args():
    host=os.getenv('GUARD_DB_HOST','database')
    user=os.getenv('GUARD_DB_USER','guard_links')
    db=os.getenv('GUARD_DB_NAME','immich')
    port=int(os.getenv('GUARD_DB_PORT','5432'))
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,252}',host) and 1<=port<=65535)
    for value in (user,db):
        require(re.fullmatch('[A-Za-z_][A-Za-z0-9_-]{0,62}',value))
    return ['-h',host,'-p',str(port),'-U',user,'-d',db]

class Session:
    proc=None
    def close(self):
        proc,self.proc=self.proc,None
        if proc is None:return
        try:
            proc.stdin.close()
            proc.wait(timeout=1)
        except (OSError,subprocess.TimeoutExpired):
            proc.kill()
            proc.wait()
        finally:
            proc.stdout.close()

    def query(self,sql):
        if self.proc is None:
            env=dict(PGPASSFILE='/keys/links.pgpass',PGCONNECT_TIMEOUT='3',
                     LD_LIBRARY_PATH='/opt/client',LC_ALL='C')
            self.proc=subprocess.Popen(['/opt/client/psql','-XqAtw','-v','ON_ERROR_STOP=1',
                *db_args()],stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env)
        proc=self.proc
        end=time.monotonic()+7
        # A fresh read-only transaction every time. Do not reuse a snapshot.
        token=uuid.uuid4().hex.encode()
        payload=memoryview(sql.encode()+b"\n\\echo "+token+b"\n")
        os.set_blocking(proc.stdin.fileno(),False)
        while payload:
            remain=end-time.monotonic()
            if remain<=0 or not select.select([],[proc.stdin],[],remain)[1]:
                raise TimeoutError()
            payload=payload[os.write(proc.stdin.fileno(),payload):]
        data=bytearray()
        while not data.endswith(token+b'\n'):
            remain=end-time.monotonic()
            if remain<=0 or not select.select([proc.stdout],[],[],remain)[0]:
                raise TimeoutError()
            b=os.read(proc.stdout.fileno(),65536)
            if not b or len(data)+len(b)>524288:raise OSError('link results unavailable')
            data.extend(b)
        return data[:-len(token)-1].decode()

@contextmanager
def link_batch():
    session=Session()
    old=_batch.set(session)
    try:yield
    finally:
        _batch.reset(old)
        session.close()

def refcounts(ids):
    # Only canonical, server-issued UUIDs reach this statement. No shared
    # mutable cache. Read-only transaction; refuse partial rows under RLS.
    checked=[str(uuid.UUID(i)) for i in ids]
    require(0<len(checked)<=5000)
    values=','.join("('%s'::uuid)"%i for i in checked)
    query="""BEGIN READ ONLY;
    SET LOCAL row_security=off;
    SET LOCAL statement_timeout='3s';
    SELECT t.v,count(a."livePhotoVideoId") FROM (VALUES """+values+""") t(v)
    LEFT JOIN public.asset a ON a."livePhotoVideoId"=t.v GROUP BY t.v;
    COMMIT;"""
    session=_batch.get()
    if session is None:
        with link_batch():return refcounts(checked)
    try:
        data=session.query(query)
        counts={v:int(num) for v,num in (s.split('|') for s in data.splitlines())}
        require(len(data.splitlines())==len(checked) and set(counts)==set(checked))
        return counts
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        session.close()
        raise Conflict('link verification unavailable') from exc

def verify_links(api,h,plans):
    refs={}
    for p in plans:
        for a in p['items'][1:]:
            motion=a.get('motion')
            if not motion and a['type']!='VIDEO':continue
            video=(motion or a)['id']
            require(video not in refs)
            refs[video]=int(bool(motion))
    if refs:require(refcounts(refs)==refs)
