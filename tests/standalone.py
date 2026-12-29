"""Offline checks for a no-collector setup and strict configuration parsing."""
from pathlib import Path
import tempfile,os,shutil,subprocess,sys
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)
    for f in (root/'src').glob('*.py'):
        shutil.copyfile(f,p/f.name)
    shutil.copyfile(root/'VERSION',p/'VERSION')
    (p/'sites.json').write_text('{"home":"Home"}')
    def check(mode,ok):
        proc=subprocess.run([sys.executable,'-IB','-c',"""
import sys,os
sys.path.insert(0,os.getcwd())
import guard,protocol,pairing
assert not guard.INGEST and not protocol.ROUTES
assert 'publisher' not in sys.modules
assert 'sample' in pairing.db_args()
os.environ['GUARD_DB_NAME']='unexpected=value'
try:pairing.db_args()
except guard.Conflict:pass
else:raise AssertionError('unsafe DB name')
"""],cwd=p,env=dict(os.environ,GUARD_INGEST=mode,PREFIX='/example',GUARD_DB_NAME='sample'),capture_output=True)
        assert (proc.returncode==0)==ok,proc.stderr
        if not ok:assert b'FileNotFoundError' in proc.stderr or b'invalid GUARD_INGEST' in proc.stderr
    check('off',True)
    check('on',False)
    check('typo',False)
print('standalone and rejection checks passed')
