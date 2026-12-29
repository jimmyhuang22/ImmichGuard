"""Offline source checks with an anonymous fixture. No daemon or live mount."""
import json,os,sys,shutil,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    for f in (root/'src').glob('*.py'):
        shutil.copyfile(f,p/f.name)
    shutil.copyfile(root/'VERSION',p/'VERSION')
    (p/'sites.json').write_text('{"sample":"Library"}')
    (p/'routes.json').write_text('{"ingest":{"site":"sample"}}')
    os.environ['GUARD_INGEST']='on'
    os.environ['PREFIX']='/example'
    sys.path.insert(0,tmp)
    import protocol,store,guard,publisher,receipt,handoff,restore
    assert store.VERSION==(root/'VERSION').read_text().strip()
    item=dict(key=['sample','owner','work','image','1','v1'],name='Library/sample.jpg')
    assert protocol.validate('ingest',[item])=='sample'
    assert store.key(item['key'])
    for bad in ['Other/sample.jpg','Library/../x.jpg','/Library/x.jpg']:
        try:protocol.validate('ingest',[dict(item,name=bad)])
        except ValueError:continue
        raise AssertionError(bad)
    for bad in ['..','/root','a/b']:
        (p/'sites.json').write_text(json.dumps({'sample':bad}))
        try:exec((p/'protocol.py').read_bytes(),{'__file__':str(p/'protocol.py')})
        except ValueError:continue
        raise AssertionError(bad)
print('offline import and protocol checks passed')

# In-memory fixtures only. The filesystem integration test uses a disposable
# Linux volume because renameat2 and the ACLs are part of the publication path.
with tempfile.TemporaryDirectory() as tmp:
    from types import SimpleNamespace
    import outbox
    p=Path(tmp)
    store.STATE=p
    s=p/'sealed'
    s.write_bytes(b'fixture')
    stamp=1704067199123456789
    os.utime(s,ns=(stamp,stamp))
    rows=[SimpleNamespace(name=item['name'],key=tuple(item['key']))]
    class Stop(Exception):pass
    def stop(phase):
        assert phase=='staged'
        raise Stop
    for value in [stamp,True,0,-1,'1',stamp-1,2**63]:
        task=p/'task.json'
        outbox.save(task,dict(manifest=outbox.manifest(rows),needed=[1],phase='intent',files={}))
        try:
            phase=outbox.advance(None,task,rows,lambda:{1:(s,store.digest(s)[0],value)},stop)
            assert phase=='review' and value!=stamp
        except Stop:
            assert value==stamp==outbox.read(task)['files']['1']['mtime_ns']
print('durable timestamp binding and mismatch rejection passed')
