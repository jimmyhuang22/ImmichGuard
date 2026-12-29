"""Trusted local dispatcher only. The downloader never chooses Gallery paths."""
import hashlib,json,sys
from types import SimpleNamespace
from pathlib import Path
import store,outbox
from store import require

from protocol import SITES as sites

def process(c,items,records=None,indexed=None,cut=lambda _:None,dates=None):
    manifest=outbox.manifest(items)
    for item in items:
        site=item.key[0]
        require(site in sites and item.name.startswith(sites[site]+'/'))
        store.gallery(item.name)
    identity=hashlib.sha256(json.dumps(manifest).encode()).hexdigest()
    base=store.STATE/'receipts'
    base.mkdir(exist_ok=True,mode=0o700)
    path=base/(identity+'.json')
    with outbox.serial(base):
        if not path.exists():
            outbox.start(c,path,items)
        task=outbox.read(path)
        require(task['manifest']==manifest)
        if task['phase']=='intent' and records is None:
            return {'phase':'intent','needed':task['needed']}
        def verified():
            require(records is not None and len(records)==len(task['needed']))
            result={}
            for i in task['needed']:
                row=records[str(i)]
                require(row['identity']==list(items[i-1].key))
                p=Path('/stage')/row['file']
                require(p.resolve(strict=True)==p and p.is_relative_to('/stage/'+items[i-1].key[0]))
                stamp=row.get('mtime_ns')
                if 'mtime_ns' in row:
                    require(type(stamp) is int and 0<stamp<2**63)
                result[i]=(p,row['sha'],stamp)
            return result
        phase=outbox.advance(c,path,items,verified,cut,indexed,dates)
        return {'phase':phase,'needed':[]}

if __name__=='__main__':
    store.verify_layout()
    request=json.load(sys.stdin)
    items=[SimpleNamespace(name=v['name'],key=tuple(v['key'])) for v in request['items']]
    print(json.dumps(process(store.connect(),items,request.get('records'),request.get('indexed'))))
