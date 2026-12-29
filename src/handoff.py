"""Trusted collector-side handoff. Only this caller owns the progress record.
Never pass shell commands or paths from a remote client to transport.
"""
from pathlib import Path
import os,hashlib,json,fcntl,tempfile

from protocol import SITES

def persist(path,data):
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as f:
        json.dump(data,f,sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,path)
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def deliver(directory,items,transport,native,lookup,cut=lambda name:None):
    """Called before downloading or advancing stamps/history. Re-enter on restart.
    native(None) reads existing private receipts without downloading. native(indices)
    may stage exactly those indices. lookup reads verified Immich index evidence.
    """
    if not items:raise ValueError('empty work')
    site=items[0]['key'][0]
    if any(i['key'][:3]!=items[0]['key'][:3] or len(i['key'])!=6 or
           not i['name'].startswith(SITES[site]+'/') for i in items):
        raise ValueError('mixed work')
    work=hashlib.sha256(json.dumps(items,sort_keys=True).encode()).hexdigest()
    directory=Path(directory)
    path=directory/(work+'.json')
    with (directory/(work+'.lock')).open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        previous=json.loads(path.read_text()) if path.exists() else {}
        def remember(phase):
            persist(path,dict(phase=phase,items=items))
            return phase
        result=transport(dict(items=items))
        if result['phase']=='intent':
            records=native(None)
            if records is None:
                if previous:
                    # Private writer may have stopped before its receipt landed.
                    return remember('review')
                remember('downloading')
                records=native(result['needed'])
                cut('native')
            if not records:return remember('review')
            result=transport(dict(items=items,records=records))
            cut('published')
        if result['phase']=='index_pending':
            evidence=lookup(items)
            if evidence is not None:
                result=transport(dict(items=items,indexed=evidence))
        phase=result['phase']
        if phase not in ('done','review','index_pending','wait'):raise RuntimeError(phase)
        cut('ack')
        return remember(phase)
