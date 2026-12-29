"""Guard's single local publication endpoint. No downloader-supplied host paths."""
import json,logging,os,re,socket,stat,struct,threading
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace as Item
import guard,receipt,store,resolver
from store import require
SERVICE_UID=os.geteuid()
COLLECTOR_UID=int(os.environ.get('GUARD_COLLECTOR_UID','985'))
if store.INGEST and not (0<SERVICE_UID<2**31 and 0<COLLECTOR_UID<2**31 and SERVICE_UID!=COLLECTOR_UID):
    raise ValueError('invalid process identities')
from protocol import ROUTES, SOCKET, LIMIT, work_id, validate

def verify_index(group,ids,dates):
    """Only trusted API readback can turn a present item into an acknowledgement."""
    evidence={}
    libraries=json.loads(Path('/keys/libraries.json').read_text())
    for i in group:
        if i.name not in ids:
            continue
        asset=guard.uid(ids[i.name])
        row=guard.read(guard.service(),'/assets/'+asset)
        require(row['id']==asset and row['libraryId']==libraries[i.key[0]])
        require(row['originalPath']==str(store.PREFIX/i.name) and not row['isTrashed'])
        row['exif']=row.get('exifInfo')
        files=[]
        guard.add_files(row,False,files)
        evidence[i.name]=files[0]['sha']
        from datetime import datetime
        try:
            fields=[row.get('fileCreatedAt'),row.get('fileModifiedAt'),
                    (row.get('exif') or {}).get('dateTimeOriginal')]
            instants=[datetime.fromisoformat(value.replace('Z','+00:00')) for value in fields if value]
            if all(fields) and all(v.tzinfo for v in instants):
                dates[i.name]=[round(v.timestamp()*1_000_000_000) for v in instants]
        except (ValueError,AttributeError,OverflowError):
            pass
    return evidence

def serve(entry,request):
    if 'lookup' in request:
        with guard.writer(),closing(store.connect()) as c:
            return resolver.lookup(c,entry,request['lookup'])
    manifest=request['items']
    site=validate(entry,manifest)
    group=[Item(name=i['name'],key=tuple(i['key'])) for i in manifest]
    work=work_id(manifest)
    records=request.get('records')
    if records is not None:
        require(isinstance(records,dict) and len(records)<=len(group))
        for n,rec in records.items():
            require(n in {str(i) for i in range(1,len(group)+1)})
            require(rec['file']==f'{site}/{work}/sealed/{n}')
            require(re.fullmatch('[0-9a-f]{64}',rec['sha']))
    with guard.writer(),closing(store.connect()) as c:
        dates={}
        resolver.parents(group)
        if request.get('resolve') is True:
            evidence=verify_index(group,resolver.resolve(c,group),dates)
        else:evidence=verify_index(group,request['indexed'],dates) if 'indexed' in request else None
        ans=receipt.process(c,group,records,evidence,dates=dates)
        if ans['phase']=='index_pending':
            ans['present']=[i.name for i in group if store.protect(c,store.key(i.key),i.name)=='present']
        if ans['phase']=='done':resolver.remember(group)
        return ans

def loop(sock):
    while True:
        with sock.accept()[0] as peer:
            try:
                peer.settimeout(30)
                require(struct.unpack('3i',peer.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]==COLLECTOR_UID)
                raw=peer.makefile('rb').readline(LIMIT+1)
                require(len(raw)<=LIMIT and raw.endswith(b'\n'))
                entry,request=json.loads(raw)
                result=serve(entry,request)
                peer.sendall(json.dumps(result).encode()+b'\n')
            except Exception as exc:
                logging.warning('publication refused %s',type(exc).__name__)

def start():
    require(guard.MODE=='enforce' and os.geteuid()==SERVICE_UID)
    path=Path(SOCKET)
    meta=path.parent.stat()
    require(meta.st_uid==SERVICE_UID and meta.st_gid==COLLECTOR_UID and stat.S_IMODE(meta.st_mode)==0o2750)
    if path.exists():
        require(stat.S_ISSOCK(path.lstat().st_mode))
        path.unlink()
    sock=socket.socket(socket.AF_UNIX)
    sock.bind(str(path))
    require(path.stat().st_gid==COLLECTOR_UID)
    path.chmod(0o660)
    sock.listen(8)
    threading.Thread(target=loop,args=(sock,),daemon=True).start()

def grant_read(path):
    reader=int(Path('/keys/reader.uid').read_text().strip())
    require(0<=reader<2**31)
    readers={reader}
    if store.INGEST:
        require(reader not in (COLLECTOR_UID,SERVICE_UID))
        readers.add(COLLECTOR_UID)
    users=sorted(readers-{0,SERVICE_UID})
    if not users:return
    entries=[(1,6,0xffffffff),*((2,4,u) for u in users),(4,0,0xffffffff),(16,4,0xffffffff),(32,0,0xffffffff)]
    raw=struct.pack('<I',2)+b''.join(struct.pack('<HHI',*e) for e in entries)
    os.setxattr(path,'system.posix_acl_access',raw,follow_symlinks=False)
    require(os.getxattr(path,'system.posix_acl_access',follow_symlinks=False)==raw)
    store.sync(path)
