"""Single-owner Immich 4.0 duplicate resolution gateway."""
from store import *
from framing import read_body
from datetime import datetime
from pairing import companion,verify_links,link_batch
import signal, sys, time, uuid, http.client, threading, logging, fcntl
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from contextlib import closing

MODE=os.getenv('MODE','enforce')
PORT=int(os.getenv('IMMICH_PORT','2283'))
RESOLVE='/duplicates/resolve'
MAX=2**20
serial=threading.Lock()
logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')

def uid(v):
    require(str(uuid.UUID(v))==v)
    return v

def api(headers,path,method='GET',body=None):
    with closing(http.client.HTTPConnection('127.0.0.1',PORT,timeout=90)) as c:
        h=dict(headers)
        if body is not None:h['Content-Type']='application/json'
        c.request(method,'/api'+path,body,h)
        r=c.getresponse()
        b=r.read(8*MAX+1)
        require(len(b)<=8*MAX)
        return r.status,b

def read(h,path):
    status,b=api(h,path)
    if status in (401,403):raise PermissionError()
    if status!=200:raise ConnectionError(status)
    return json.loads(b)

def service():
    s=Path('/keys/recovery').read_text().strip()
    require(s and '\n' not in s)
    return {'Authorization':s} if s.startswith('Bearer ') else {'x-api-key':s}

def single(h,i):
    a=read(h,'/assets/'+uid(i))
    require(a['id']==i and a['libraryId'] and a['type'] in ('IMAGE','VIDEO') and not a.get('stack') and not a.get('isEdited'))
    data={k:a[k] for k in ('id','libraryId','ownerId','originalPath','checksum','isTrashed','duplicateId','isOffline','isFavorite','visibility','fileCreatedAt','fileModifiedAt')}
    data['albums']=sorted(x['id'] for x in read(h,'/albums?assetId='+i))
    data['tags']=sorted(x['id'] for x in a['tags'])
    data['exif']=a.get('exifInfo')
    data.update(type=a['type'],livePhotoVideoId=a.get('livePhotoVideoId'),
                people=sorted(x['id'] for x in a['people']))
    return data

def snapshot(h,i):
    a=single(h,i)
    require(a['visibility'] in ('timeline','archive'))
    if a['livePhotoVideoId']:
        v=single(h,a['livePhotoVideoId'])
        companion(a,v)
        a['motion']=v
    return a

def add_files(a,drop,files):
    n=str(Path(a['originalPath']).relative_to(PREFIX))
    p=gallery(n)
    suffixes=('.mp4','.mov','.m4v') if a['type']=='VIDEO' else ('.jpg','.jpeg','.png','.webp','.avif','.heic','.gif')
    require(not a['isOffline'] and p.suffix.lower() in suffixes)
    require(not any(exists(f) for f in (p.with_suffix('.xmp'),p.with_suffix('.XMP'),Path(str(p)+'.XMP'))))
    digest256,checksum=digest(p)
    if a['checksum']!=checksum:
        # Immich 4 external scans use a path checksum, never treat it as content evidence.
        path_hash=hashlib.sha1(('path:'+a['originalPath']).encode()).digest()
        require(a['checksum']==base64.b64encode(path_hash).decode())
        st=p.stat()
        require(abs(st.st_mtime-datetime.fromisoformat(a['fileModifiedAt']).timestamp())<0.002)
        require(st.st_size==(a['exif'] or {}).get('fileSizeInByte'))
    files.append(dict(name=n,sha=digest256,drop=drop,media=True,mtime=p.stat().st_mtime_ns))
    x=gallery(n+'.xmp')
    if exists(x):files.append(dict(name=n+'.xmp',sha=sha256_file(x),drop=drop,media=False,mtime=x.stat().st_mtime_ns))


def check_metadata(items):
    """Direct layout can undo album/favorite unions, not arbitrary EXIF merges."""
    keep=items[0]
    base=keep['exif'] or {}
    for other in items[1:]:
        extra=other['exif'] or {}
        require(keep['visibility']==other['visibility'])
        require(set(other['tags'])<=set(keep['tags']))
        require((extra.get('rating') or 0)<=(base.get('rating') or 0))
        require(not extra.get('description') or extra['description']==base.get('description'))
        for field in ('latitude','longitude'):
            require(extra.get(field) is None or extra[field]==base.get(field))

def plan(h,g):
    require(set(g)=={'duplicateId','keepAssetIds','trashAssetIds'})
    keep,drop=g['keepAssetIds'],g['trashAssetIds']
    require(type(keep)==type(drop)==list and len(keep)==1 and 1<=len(drop)<=50)
    require(len(set(keep+drop))==1+len(drop))
    items=[];files=[]
    for i in keep+drop:
        a=snapshot(h,i)
        require(not a['isOffline'] and not a['isTrashed'] and a['duplicateId']==uid(g['duplicateId']))
        add_files(a,i in drop,files)
        if 'motion' in a:add_files(a['motion'],i in drop,files)
        items.append(a)
    if FOLDER:check_metadata(items)
    require(len({x['ownerId'] for x in items})==1)
    require(len({x['name'] for x in files})==len(files))
    used=set()
    for idx,f in enumerate(files):
        if f['drop']:
            if f['sha'] in used:f['slot']=str(idx)+'-'+f['sha']
            used.add(f['sha'])
    return dict(group=g,items=items,files=files)

def mark(c,j,phase):
    require(c.execute('update jobs set phase=?,updated=unixepoch() where id=?',(phase,j)).rowcount==1)
    c.execute('insert into audit(job,phase) values(?,?)',(j,phase))
    if phase in ('cancel','restored','rejected'):c.execute('delete from locks where job=?',(j,))
    if phase=='done':
        c.execute('delete from locks where job=? and held=-1',(j,))
        c.execute('update locks set held=1 where job=?',(j,))
    logging.log(logging.WARNING if phase=='review' else logging.INFO,'job=%s phase=%s',j,phase)

def reserve(c,plans):
    with c:
        c.execute('begin immediate')
        for j,p in plans.items():
            c.execute('insert into jobs(id,phase,plan) values(?,?,?)',(j,'backup',json.dumps(p)))
            for f in p['files']:
                n=f['name']
                if f['drop'] and f['media']:
                    row=c.execute('select sha from sources where path=?',(n,)).fetchone()
                    require(row is None or row==(f['sha'],))
                c.execute('insert into locks values(?,?,?,?)',(n,j,f['sha'],0 if f['drop'] else -1))
            mark(c,j,'backup')

def backup(j,p):
    b=SAFE/j
    b.mkdir();sync(SAFE)
    for f in p['files']:write_verified(b/f['sha'],f['sha'],gallery(f['name']))
    raw=json.dumps(p,sort_keys=True).encode()
    write_verified(b/'manifest.json',hashlib.sha256(raw).hexdigest(),content=raw)

def verify_files(j,p,moving=False):
    b=SAFE/j
    require(not b.is_symlink() and json.loads((b/'manifest.json').read_text())==p)
    require(not (HOLD/j).is_symlink())
    names={f['name'] for f in p['files']}
    for f in p['files']:
        h=f['sha'];src=gallery(f['name']);dst=HOLD/j/f.get('slot',h)
        require(sha256_file(b/h)==h)
        if f['media'] and f['name']+'.xmp' not in names:require(not exists(gallery(f['name']+'.xmp')))
        if exists(src):require(sha256_file(src)==h and (not f['drop'] or not exists(dst)))
        else:require(moving and f['drop'] and sha256_file(dst)==h)

def finish(c,h,j,p,moving=False):
    verify_files(j,p,moving)
    for i,b in enumerate(p['items']):
        expected=dict(b,duplicateId=None,isTrashed=bool(i))
        if i==0:
            expected['albums']=sorted(set().union(*(x['albums'] for x in p['items'])))
            expected['isFavorite']=any(x['isFavorite'] for x in p['items'])
        elif moving and not exists(gallery(str(Path(b['originalPath']).relative_to(PREFIX)))):
            expected['isOffline']=snapshot(h,b['id'])['isOffline']
        require(snapshot(h,b['id'])==expected)
    verify_links(api,h,[p])
    folder=HOLD/j
    folder.mkdir(exist_ok=True);sync(HOLD)
    with c:mark(c,j,'moving')
    for f in p['files']:
        if not f['drop']:continue
        src=gallery(f['name']);dst=folder/f.get('slot',f['sha'])
        if exists(src):
            require(sha256_file(src)==f['sha'])
            move(src,dst)
        require(sha256_file(dst)==f['sha'])
    with c:mark(c,j,'done')

@contextmanager
def writer():
    with serial,link_batch(),(STATE/'control.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        yield

def recover(c):
    for j,state,raw in c.execute("select id,phase,plan from jobs where phase in ('backup','sent','confirmed','moving','restoring')").fetchall():
        try:
            if state in ('backup','sent','restoring'):
                with c:mark(c,j,'cancel' if state=='backup' else 'review')
            else:finish(c,service(),j,json.loads(raw),state=='moving')
        except (Conflict,FileNotFoundError):
            with c:mark(c,j,'review')
        except Exception as exc:logging.warning('recovery deferred %s %s',j,type(exc).__name__)

def submit(c,h,body):
    groups=json.loads(body)['groups']
    require(type(groups)==list and 0<len(groups)<=100 and set(json.loads(body))=={'groups'})
    require(len({g['duplicateId'] for g in groups})==len(groups))
    svc=service()
    plans={str(uuid.uuid4()):plan(h,g) for g in groups}
    verify_links(api,svc,plans.values())
    reserve(c,plans)
    try:
        for j,p in plans.items():backup(j,p)
        for j,p in plans.items():
            verify_files(j,p)
            require([snapshot(svc,a['id']) for a in p['items']]==p['items'])
    except Exception:
        with c:
            for j in plans:mark(c,j,'cancel')
        raise
    with c:
        for j in plans:mark(c,j,'sent')
    status,b=api(h,RESOLVE,'POST',json.dumps(dict(groups=groups)).encode())
    results=json.loads(b) if status==200 else []
    with c:
        for j,p in plans.items():
            matches=[a['success'] for a in results if a['id']==p['group']['duplicateId']]
            mark(c,j,'confirmed' if matches==[True] else 'rejected' if matches==[False] else 'review')
    recover(c)
    return status,b

def pending(c):
    return c.execute("select count(*) from jobs where phase not in ('cancel','rejected','restored','done')").fetchone()[0]

def handle(c,h,path,method,body):
    require((method,path) in [('POST',RESOLVE),('POST','/trash/empty'),('POST','/trash/restore/assets'),('DELETE','/assets')])
    if MODE=='observe':
        result=api(h,path,method,body)
        if path==RESOLVE:
            with c:c.execute('insert into seen(digest) values(?)',(hashlib.sha256(body).hexdigest(),))
        return result
    if path==RESOLVE:
        require(len(json.loads(body)['groups'])<=100)
        return submit(c,h,body)
    if path=='/trash/empty':require(not pending(c))
    else:
        args=json.loads(body)
        require(not args.get('force') and isinstance(args['ids'],list))
        for i in args['ids']:
            require(not c.execute("""select 1 from jobs,json_each(jobs.plan,'$.items') a
                where jobs.phase not in ('cancel','rejected','restored') and json_extract(a.value,'$.id')=? 
                and (jobs.phase!='done' or a.key>0) limit 1""",(uid(i),)).fetchone())
    return api(h,path,method,body)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,s,b):
        self.send_response(s)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(b)))
        self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.path!='/health':return self.reply(404,b'{}')
        with closing(connect()) as c:self.reply(200,json.dumps(dict(version=VERSION,mode=MODE,ingest=INGEST,pending=pending(c))).encode())
    def do_POST(self):
        try:
            self.path=self.path.partition('?')[0]
            require(self.path.startswith('/api/'))
            self.connection.settimeout(15)
            self.close_connection=True
            data=read_body(self.headers,self.rfile,MAX)
            h={k:self.headers[k] for k in ('Authorization','Cookie','x-api-key','x-immich-session-token') if k in self.headers}
            if not h:raise PermissionError()
            if self.path=='/api/duplicates/resolve' and self.headers.get_content_type()!='application/json':raise Conflict()
            with writer(),closing(connect()) as c:res=handle(c,h,self.path[4:],self.command,data)
        except PermissionError:res=403,b'{}'
        except (ValueError,TypeError,KeyError,Conflict,sqlite3.IntegrityError):res=409,b'{"error":"Guard conflict"}'
        except Exception as exc:
            logging.error('request interrupted %s',type(exc).__name__)
            res=503,b'{"error":"check status before retry"}'
        self.reply(*res)
    do_DELETE=do_POST

def loop():
    while True:
        try:
            with writer(),closing(connect()) as c:recover(c)
        except Exception as exc:logging.error('ledger unavailable %s',type(exc).__name__)
        time.sleep(15)

def jobs(c):
    """Only local operators see job identifiers. Never print paths or asset metadata."""
    sql="""select id,phase,datetime(updated,'unixepoch'),json_array_length(plan,'$.items')-1
           from jobs order by updated desc,rowid desc limit 50"""
    for ident,phase,updated,drops in c.execute(sql):
        print(ident,phase,updated+' UTC',drops)

def audit_job(c,ident):
    row=c.execute('select phase,plan from jobs where id=?',(uid(ident),)).fetchone()
    require(row and row[0]=='done')
    plan_data=json.loads(row[1])
    require(not (HOLD/ident).is_symlink() and not (SAFE/ident).is_symlink())
    manifest=SAFE/ident/'manifest.json'
    require(not manifest.is_symlink() and json.loads(manifest.read_bytes())==plan_data)
    for f in plan_data['files']:
        require(digest(SAFE/ident/f['sha'])[0]==f['sha'])
        if f['drop']:
            require(digest(HOLD/ident/f.get('slot',f['sha']))[0]==f['sha'])
            require(not exists(gallery(f['name'])))
            require(c.execute('select held,sha from locks where job=? and path=?',
                              (ident,f['name'])).fetchone()==(1,f['sha']))
    print('Verified rescue copies, quarantine, locks and absent source paths:',ident)

def main(args):
    try:
        verify_layout()
    except (Conflict,OSError,ValueError) as exc:
        raise SystemExit('Storage check failed: '+str(exc)) from None
    if args==['check-key']:
        try:
            permissions=read(service(),'/api-keys/me')['permissions']
            require(set(permissions)=={'asset.read','album.read'})
        except (OSError,ValueError,Conflict,KeyError,http.client.HTTPException):
            raise SystemExit('Check Immich readiness and recovery key. Grant exactly asset.read and album.read.') from None
        print('Immich accepted the read-only recovery key.')
        return
    if args==['doctor']:
        service()
        print('Local storage and key format checked. No API or database access tested.')
        return
    if args==['init']:return init()
    with closing(connect()) as c:
        if args and args[0] in ('check','publish','register'):
            print(collector(c,args[0],args[2:8],args[1],*args[8:]));return
        if args==['jobs']:return jobs(c)
        if len(args)==2 and args[0]=='verify-job':
            with writer():return audit_job(c,args[1])
        if args==['status']:
            print(c.execute('select phase,count(*) from jobs group by phase').fetchall());return
        if len(args)==2 and args[0]=='restore-stdin':
            from restore import restore
            token=sys.stdin.readline(4096).strip()
            if not token or not token.isascii() or not token.isprintable():
                raise SystemExit('Supply the temporary key on standard input')
            with writer():return restore(c,args[1],token)
        if args and args[0]=='restore':
            from restore import restore
            with writer():return restore(c,*args[1:])
        require(not args and MODE=='enforce')
    if MODE=='enforce':
        sys.modules['guard']=sys.modules[__name__]
        flag=STATE/'ever-started'
        flag.touch()
        sync(flag)
        sync(STATE)
        if INGEST:
            import publisher
            publisher.start()
    server=ThreadingHTTPServer(('127.0.0.1',8741),Handler)
    server.daemon_threads=False
    def stop(*_):
        threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,stop)
    if MODE=='enforce':threading.Thread(target=loop,daemon=True).start()
    with server:server.serve_forever()

if __name__=='__main__':main(sys.argv[1:])

