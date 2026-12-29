"""The downloader has no Immich credentials. Resolve published paths through the local API."""
import json,time,hashlib
from pathlib import Path
from types import SimpleNamespace
import guard,store,outbox
from protocol import ROUTES,SITES
from store import require

def catalog(key):
    return store.STATE/'works'/hashlib.sha256(json.dumps(key).encode()).hexdigest()

def remember(items):
    p=catalog(list(items[0].key[:3]))
    p.parent.mkdir(exist_ok=True,mode=0o700)
    value=outbox.manifest(items)
    if p.exists():require(outbox.read(p)==value)
    else:outbox.save(p,value)

def lookup(c,entry,key):
    require(isinstance(key,list) and len(key)==3 and ROUTES[entry]['site']==key[0])
    p=catalog(key)
    if not p.exists():
        rows=c.execute("SELECT 1 FROM sources WHERE json_extract(identity,'$[0]')=? AND json_extract(identity,'$[1]')=? AND json_extract(identity,'$[2]')=? LIMIT 1",key).fetchone()
        return dict(phase='review' if rows else 'unknown')
    for name,k in outbox.read(p):
        require(json.loads(k)[:3]==key)
        if store.protect(c,k,name) not in ('skip','present'):return dict(phase='review')
    return dict(phase='done')

def parents(group):
    for item in group:
        path=store.ROOT
        for part in Path(item.name).parts[:-1]:
            path=path/part
            if not path.exists():
                require(path.parent!=store.ROOT)
                path.mkdir(mode=0o700)
                path.chmod(0o755)
                store.sync(path.parent)
            require(path.resolve(strict=True)==path and path.is_dir())

last_scan={}
def resolve(c,group):
    ids={}
    library=json.loads(Path('/keys/libraries.json').read_text())[group[0].key[0]]
    guard.uid(library)
    for item in group:
        if store.protect(c,store.key(item.key),item.name)!='present':continue
        path=store.PREFIX/item.name
        matches=set()
        for visibility in ('timeline','archive','hidden'):
            query=dict(originalPath=str(path.parent),libraryId=library,visibility=visibility,size=250)
            for _ in range(200):
                status,b=guard.api(guard.service(),'/search/metadata','POST',json.dumps(query).encode())
                require(status==200)
                assets=json.loads(b)['assets']
                matches.update(a['id'] for a in assets['items'] if a['originalPath']==str(path) and a['libraryId']==library)
                if assets.get('nextCursor'):query['cursor']=assets['nextCursor']
                elif assets.get('nextPage'):query['page']=int(assets['nextPage'])
                else:break
            else:require(False)
            if matches:break
        require(len(matches)<=1)
        if matches:ids[item.name]=matches.pop()
        elif time.monotonic()-last_scan.get(library,-3600)>60:
            token=Path('/keys/scan').read_text().strip()
            require(token and '\n' not in token)
            code,_=guard.api({'x-api-key':token},'/libraries/'+library+'/scan','POST',b'{}')
            require(200<=code<300)
            last_scan[library]=time.monotonic()
    return ids
