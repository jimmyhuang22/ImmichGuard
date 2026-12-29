"""Isolated path, ledger and metadata checks. No Docker or Immich access."""
from contextlib import closing
import os
from pathlib import Path
import shutil
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    app = Path(tmp).resolve()
    for f in (root / 'src').glob('*.py'):
        shutil.copyfile(f, app/f.name)
    shutil.copyfile(root/'VERSION', app/'VERSION')
    os.environ.update(PREFIX='/external', GUARD_FOLDER='Family', GUARD_INGEST='off')
    sys.path.insert(0,str(app))
    import store,guard
    assert not store.SITES and not store.INGEST
    store.ROOT,store.HOLD,store.SAFE,store.STATE = (app/n for n in ('Family','hold','rescue','state'))
    for folder in (store.ROOT,store.HOLD,store.SAFE,store.STATE):
        folder.mkdir()
    store.DB=store.STATE/'guard.db'
    store.init()
    with closing(store.connect()) as c:
        assert c.execute('pragma integrity_check').fetchone()==('ok',)

    def refuse(func,*args):
        try:func(*args)
        except (store.Conflict,ValueError):return
        raise AssertionError('Invalid fixture accepted')

    # Keep both hashes for Immich, but never pay for SHA-1 on a rescue readback.
    import base64
    import hashlib
    from unittest.mock import patch

    media = store.ROOT/'fixture'
    for size in (0, 1, 524287, 524288, 524289, 3145759):
        data = b'x' * size
        media.write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        assert store.digest(media) == (sha, base64.b64encode(hashlib.sha1(data).digest()).decode())
        dest = store.SAFE/sha
        with patch.object(hashlib, 'sha1', side_effect=AssertionError('unexpected SHA-1')):
            assert store.sha256_file(media) == sha
            with patch.object(store, 'move', store.move if sys.platform == 'linux' else os.rename):
                store.write_verified(dest, sha, src=media)
        assert dest.read_bytes() == data

    def corrupt(path):
        with path.open('r+b') as stream:
            stream.seek(524288)
            stream.write(b'y')

    corrupt(dest)
    refuse(store.write_verified, dest, sha, media)
    corrupt(media)
    refuse(store.write_verified, store.SAFE/'bad', sha, media)
    assert not (store.SAFE/'bad').exists()
    media.write_bytes(data)

    def corrupt_after_move(src, dst):
        os.rename(src, dst)
        corrupt(dst)

    with patch.object(store, 'move', corrupt_after_move):
        refuse(store.write_verified, store.SAFE/'post', sha, media)
    link = app/'link-to-media'
    link.symlink_to(media)
    refuse(store.sha256_file, link)
    link.unlink()
    os.link(media, link)
    refuse(store.sha256_file, media)
    link.unlink()
    media.unlink()

    refuse(store.init)
    store.FOLDER='Different'
    refuse(store.connect)
    store.FOLDER=None
    refuse(store.connect)
    store.FOLDER='Family'
    (store.ROOT/'Weekend').mkdir()
    (store.ROOT/'alias').symlink_to(store.HOLD)
    assert store.gallery('Weekend/桥.jpg')==store.ROOT/'Weekend/桥.jpg'
    assert store.gallery('photo.jpg')==store.ROOT/'photo.jpg'
    for bad in ('','.','../file','/etc/file','Weekend/../x','.trash/file','alias/file','./file','a//b'):
        refuse(store.gallery,bad)
    for name in ('hold','Hold','..','/','a/b','/x','', '.config'):
        os.environ['GUARD_FOLDER']=name
        refuse(exec, (app/'protocol.py').read_bytes(), {'__file__':str(app/'protocol.py')})
    a=dict(tags=[],visibility='timeline',exif=None)
    guard.check_metadata([a,a])
    for delta in [dict(tags=['extra']),dict(visibility='archive'),
                  *[dict(exif={k:v}) for k,v in [('rating',2),('description','new'),('latitude',0),('longitude',1)]]]:
        refuse(guard.check_metadata,[a,dict(a,**delta)])
print('Layout, ledger identity, path and metadata checks passed')
