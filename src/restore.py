"""Operator-only undo, before expiry. Refuse metadata drift."""
from guard import *

def restore(c,job,token=None):
    require(MODE=='enforce')
    h={'x-api-key':token if token else Path('/tmp/operator').read_text().strip()}
    if token:
        required={'asset.read','album.read','asset.delete','asset.update','albumAsset.delete','library.update'}
        if set(read(h,'/api-keys/me')['permissions'])!=required:
            raise SystemExit('Use the six temporary operator permissions listed in OPERATIONS.md')
    if FOLDER:
        # Refuse collisions and missing/tampered held files before any state change.
        audit_job(c,job)
    state,raw=c.execute('select phase,plan from jobs where id=?',(uid(job),)).fetchone()
    require(state=='done')
    p=json.loads(raw)
    verify_files(job,p,True)
    keep=p['items'][0]
    albums=sorted(set().union(*(x['albums'] for x in p['items'])))
    favorite=any(x['isFavorite'] for x in p['items'])
    for i,a in enumerate(p['items']):
        actual=snapshot(h,a['id'])
        expected=dict(a,duplicateId=None,isTrashed=bool(i))
        if i:
            expected['isOffline']=actual['isOffline']
            if 'motion' in a:expected['motion']=dict(a['motion'],isOffline=actual['motion']['isOffline'])
        else:expected.update(albums=albums,isFavorite=favorite)
        require(actual==expected)
    verify_links(api,h,[p])
    with c:
        c.execute('begin immediate')
        require(c.execute('select phase from jobs where id=?',(job,)).fetchone()==('done',))
        for f in p['files']:
            if not f['drop']:c.execute('insert into locks values(?,?,?,-1)',(f['name'],job,f['sha']))
        c.execute('update locks set held=0 where job=?',(job,))
        mark(c,job,'restoring')
    def change(path,payload,method='POST'):
        status,_=api(h,path,method,json.dumps(payload).encode())
        require(200<=status<300)
    for f in reversed(p['files']):
        if f['drop']:
            path=gallery(f['name'])
            if FOLDER:
                # Return the held inode, including ownership, mode, ACLs and xattrs.
                held=HOLD/job/f.get('slot',f['sha'])
                require(not exists(path) and digest(held)[0]==f['sha'])
                move(held,path)
                require(digest(path)[0]==f['sha'])
                continue
            write_verified(path,f['sha'],SAFE/job/f['sha'],mtime=f['mtime'])
            if INGEST or Path('/keys/reader.uid').exists():
                from publisher import grant_read
                grant_read(path)
    change('/trash/restore/assets',dict(ids=p['group']['trashAssetIds']))
    if favorite!=keep['isFavorite']:change('/assets/'+keep['id'],dict(isFavorite=keep['isFavorite']),'PUT')
    for album in set(albums)-set(keep['albums']):
        change('/albums/'+uid(album)+'/assets',dict(ids=[keep['id']]),'DELETE')
    current=[snapshot(h,a['id']) for a in p['items']]
    for lid in {a['libraryId'] for a in current if a['isOffline'] or a.get('motion',{}).get('isOffline')}:
        change('/libraries/'+uid(lid)+'/scan',{})
    for _ in range(60):
        if all(snapshot(h,a['id'])==dict(a,duplicateId=None) for a in p['items']):
            with c:mark(c,job,'restored')
            return
        time.sleep(1)
    raise Conflict()

