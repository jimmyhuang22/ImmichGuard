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
