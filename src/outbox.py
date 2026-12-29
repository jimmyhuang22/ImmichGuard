"""One protected work directory per immutable post. Trusted single local writer only."""
import json, os, fcntl
from pathlib import Path
from uuid import uuid4
from contextlib import contextmanager
import store
from store import require,digest,exists

def save(path,data):
    tmp=path.with_suffix('.writing')
    with tmp.open('w') as f:
        json.dump(data,f,sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)
    store.sync(path.parent)

def read(path):
    return json.loads(path.read_text())

@contextmanager
def serial(directory):
    with (directory/'writer.lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def manifest(items):
    require(bool(items) and len({i.name for i in items})==len(items))
    require(len({i.key for i in items})==len(items))
    require(all(i.key[:3]==items[0].key[:3] for i in items))
    return [[i.name,store.key(i.key)] for i in items]

def states(c,items):
    return [store.protect(c,store.key(i.key),i.name) for i in items]

def reconcile_move(c,item,proof):
    # Guard 1.0 can exit after renameat2 and before SQLite commit. Only reclaim
    # our precise staged inode, with a durable intent, no foreign lock or mapping.
    p=store.gallery(item.name)
    h=proof['sha']
    identity=store.key(item.key)
    with c:
        c.execute('begin immediate')
        require(not exists(Path('/store/incoming')/proof['tmp']))
        st=p.lstat()
        require([st.st_dev,st.st_ino]==proof['inode'] and digest(p)[0]==h)
        require(not c.execute('select 1 from locks where path=? or sha=?',(item.name,h)).fetchone())
        rows=c.execute('select identity,path,sha from sources where identity=? or path=?',(identity,item.name)).fetchall()
        require(rows in ([],[(identity,item.name,h)]))
        store.sync(p.parent)
        if not rows:c.execute('insert into sources values(?,?,?)',(identity,item.name,h))

def advance(c,path,items,receipt,cut=lambda name:None,indexed=None):
    """No network on replay. receipt returns None unless private native proof exists."""
    task=read(path)
    require(task['manifest']==manifest(items))
    if task['phase']=='review':return 'review'
    def persist(phase):
        task['phase']=phase
        save(path,task)
        return phase
    try:
        if task['phase']=='intent':
            records=receipt()
            require(records is not None and sorted(records)==task['needed'])
            for n in task['needed']:
                src,h=records[n]
                require(digest(src)[0]==h)
                task['files'][str(n)]={'src':str(src),'sha':h,'tmp':uuid4().hex}
            persist('staged')
            cut('staged')
        for n,item in enumerate(items,1):
            rec=task['files'].get(str(n))
            h=rec['sha'] if rec else None
            with c:
                c.execute('begin immediate')
                state=store.protect(c,store.key(item.key),item.name,h)
            if state in ('skip','present'):continue
            if state=='wait':return 'wait'
            require(rec is not None and task['phase'] not in ('done','indexed'))
            tmp=Path('/store/incoming')/rec['tmp']
            if state=='review' and 'inode' in rec and not exists(tmp):
                reconcile_move(c,item,rec)
                if len(task['files'])==1:cut('published')
                continue
            require(state=='fetch')
            store.write_verified(tmp,h,src=Path(rec['src']))
            st=tmp.stat()
            rec['inode']=[st.st_dev,st.st_ino]
            persist('prepared')
            cut('prepared')
            result=store.collector(c,'publish',item.key,item.name,tmp.name)
            if result=='wait':return 'wait'
            require(result in ('published','present','skip'))
            cut('published')
        with c:
            c.execute('begin immediate')
            seen=states(c,items)
            if 'wait' in seen:return 'wait'
            require(all(s in ('skip','present') for s in seen))
            hashes=[]
            for i,s in zip(items,seen):
                h=c.execute('select sha from sources where path=? and identity=?',(i.name,store.key(i.key))).fetchone()[0]
                hashes.append(h)
            final=list(zip(seen,hashes))
            if task['phase']=='done' and task['result']==[list(x) for x in final]:return 'done'
            task['result']=final
            if indexed is None and 'present' in seen:return persist('index_pending')
            for i,(s,h) in zip(items,final):
                if s=='present' and indexed.get(i.name)!=h:return persist('index_pending')
            cut('ack')
            return persist('done')
    except (store.Conflict,FileNotFoundError,ValueError,KeyError):
        return persist('review')

def start(c,path,items):
    # Persist before letting the downloader write *any* completion state.
    require(not exists(path))
    with c:
        c.execute('begin immediate')
        seen=states(c,items)
        if 'wait' in seen:return None
        needed=[i for i,s in enumerate(seen,1) if s=='fetch']
        phase='review' if 'review' in seen else ('intent' if needed else 'staged')
        save(path,dict(manifest=manifest(items),needed=needed,phase=phase,files={}))
        return needed if phase!='review' else None
