"""Disposable Linux fixture only. Exercise the real ledger and files with a simulated Immich API."""
import json,uuid,sys,os,threading,tempfile
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import urllib.request
sys.path.insert(0,'/app')
import store
assert os.environ['PREFIX']=='/external' and os.environ['GUARD_FIXTURE']=='anonymous'
assert Path('/keys/recovery').read_text().strip()=='dummy'
group,owner,lib,keep,drop=[str(uuid.uuid4()) for _ in range(5)]
rows={}
files={}
for index,key in enumerate((keep,drop)):
    name='Example/'+key+'.jpg'
    if store.FOLDER and index==0:name=key+'.jpg'
    p=store.gallery(name)
    for path,data in [(p,b'anonymous media'),(Path(str(p)+'.xmp'),b'fixture caption')]:
        with path.open('xb') as f:f.write(data)
        files[path]=data
    rows[key]=dict(id=key,ownerId=owner,libraryId=lib,originalPath='/external/'+name,
         checksum=store.digest(p)[1],type='IMAGE',duplicateId=group,isOffline=False,
         isFavorite=False,visibility='timeline',fileCreatedAt='now',fileModifiedAt='now',
         isTrashed=False,tags=[],people=[],exifInfo={'description':'sample'})
def attrs(p):
    s=p.stat()
    return s.st_ino,s.st_uid,s.st_gid,s.st_mode,s.st_mtime_ns
if store.FOLDER:
    for f in files:f.chmod(0o640)
    before={p:attrs(p) for p in files}
class Mock(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,obj):
        data=json.dumps(obj).encode()
        self.send_response(200)
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.path=='/api/api-keys/me':
            return self.reply(dict(permissions=['asset.read','album.read']))
        if self.path.startswith('/api/albums?'):return self.reply([])
        self.reply(rows[self.path.split('/')[-1]])
    def route_probe(self):
        self.reply([self.command,self.path,self.headers.get('Authorization')])
    do_PATCH=do_PUT=do_DELETE=do_OPTIONS=route_probe
    def do_POST(self):
        if self.headers.get('Authorization')=='Bearer fixture':
            return self.route_probe()
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if self.path=='/api/duplicates/resolve':
            assert payload['groups'][0]['duplicateId']==group
            assert len(list(store.SAFE.glob('*/manifest.json')))==1
            for k in rows:rows[k]['duplicateId']=None
            rows[drop]['isTrashed']=True
            self.reply([dict(id=group,success=True)])
        else:
            assert self.path=='/api/trash/restore/assets' and payload['ids']==[drop]
            rows[drop]['isTrashed']=False
            self.reply({})
server=ThreadingHTTPServer(('127.0.0.1',2283),Mock)
threading.Thread(target=server.serve_forever,daemon=True).start()
g=dict(duplicateId=group,keepAssetIds=[keep],trashAssetIds=[drop])
import subprocess as sp,time
endpoint='http://127.0.0.1:'+('8742' if store.FOLDER else '8741')
request=urllib.request.Request(endpoint+'/api/duplicates/resolve',
    json.dumps(dict(groups=[g])).encode(),{'Content-Type':'application/json','x-api-key':'dummy'})
if store.FOLDER:
    for attempt in range(30):
        try:
            urllib.request.urlopen('http://127.0.0.1:8741/health',timeout=2).close()
            urllib.request.urlopen(endpoint+'/api/assets/'+keep,timeout=2).close()
            break
        except OSError as e:
            if attempt==29:raise
            time.sleep(.3)
    else:raise RuntimeError('Gateway unavailable')
    sp.run([sys.executable,'guard.py','check-key'],check=True)
    # Exercise the deployed Caddy matchers, including negative method/path cases.
    def probe(method,path,allowed=True):
        req=urllib.request.Request(endpoint+'/api/'+path,method=method,
            headers={'Authorization':'Bearer fixture'})
        try:
            with urllib.request.urlopen(req,timeout=5) as resp:
                assert allowed and json.load(resp)==[method,'/api/'+path,'Bearer fixture'],path
        except urllib.error.HTTPError as error:
            assert not allowed and error.code==403,(method,path,error.code)
    for method,paths in {
        'POST':f'system-metadata/admin-onboarding admin/config/storage-template/preview search/smart search/statistics search/random search/large-assets download/info download/archive auth/change-password uploads tags tags/assets/search stacks libraries libraries/{lib}/validate',
        'PUT':f'admin/config users/me/onboarding users/me users/me/preferences uploads/{keep}/sidecar albums/assets tags tags/assets tags/{keep}/assets',
        'PATCH':f'users/me/preferences users/me uploads/{keep} tags/{keep} stacks/{keep}',
        'DELETE':f'uploads/{keep} tags/{keep}/assets tags/{keep} stacks/{keep} tags/assets stacks stacks/{keep}/assets/{drop} assets/{keep}/video/stream/{group}',
        'OPTIONS':'uploads',
    }.items():
        for path in paths.split():probe(method,path)
    for method,path in [('DELETE','uploads'),('DELETE','admin/config'),('POST','admin/config'),
                        ('POST','trash/restore'),('POST','admin/users'),('PUT','users/me/unknown'),
                        ('DELETE','libraries/'+lib),('POST','duplicates/unknown')]:
        probe(method,path,False)
    print('Gateway method, path and authorization forwarding checks passed')
    rows[drop]['exifInfo']['description']='extra text'
    try:urllib.request.urlopen(request,timeout=12)
    except urllib.error.HTTPError as e:assert e.code==409
    else:raise AssertionError('Metadata difference should block before merge')
    assert not rows[drop]['isTrashed'] and not list(store.SAFE.iterdir())
    rows[drop]['exifInfo']['description']='sample'
assert json.load(urllib.request.urlopen(request,timeout=12))[0]['success']
with store.connect() as c:
    job,phase=c.execute('select id,phase from jobs').fetchone()
    assert phase=='done' and len(list((store.HOLD/job).iterdir()))==2
    for path in files:assert path.exists()==(keep in path.name)
    if store.FOLDER:
        sp.run([sys.executable,'guard.py','verify-job',job],check=True)
        assert job in sp.check_output([sys.executable,'guard.py','jobs'],text=True)
    import guard,restore
    with Path('/tmp/operator').open('x') as f:f.write('dummy')
    try:
        with guard.writer():restore.restore(c,job)
    finally:Path('/tmp/operator').unlink()
    assert c.execute('select phase from jobs').fetchone()==('restored',)
    assert not c.execute('select 1 from locks').fetchone()
    assert all(p.read_bytes()==b for p,b in files.items())
    assert not rows[drop]['isTrashed']
    if store.FOLDER:
        assert all(attrs(p)==saved for p,saved in before.items())
        assert not list((store.HOLD/job).iterdir())
        assert (store.SAFE/job/'manifest.json').is_file()
print('backup, isolation, restore, XMP and lock release passed')
