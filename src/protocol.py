import hashlib,json,re,os
from pathlib import Path
# Existing installations require the socket unless explicitly disabled.
mode=os.environ.get('GUARD_INGEST','on')
if mode not in ('on','off'):
    raise ValueError('invalid GUARD_INGEST')
INGEST=mode=='on'
ROUTES={} if not INGEST else json.loads(Path(__file__).with_name('routes.json').read_text())
# Direct layout has one library, no routes, and no site map.
FOLDER=os.environ.get('GUARD_FOLDER')
if FOLDER is not None and (INGEST or not FOLDER.isprintable() or not FOLDER.strip()
        or FOLDER.startswith('.') or FOLDER.lower()=='hold' or Path(FOLDER).name!=FOLDER):
    raise ValueError('invalid GUARD_FOLDER or incompatible ingestion mode')
SITES={} if FOLDER else json.loads(Path(__file__).with_name('sites.json').read_text())
if not isinstance(SITES,dict) or (not FOLDER and not SITES) or not isinstance(ROUTES,dict) or (INGEST and not ROUTES):
    raise ValueError('missing site configuration')
for key,leaf in SITES.items():
    if (not re.fullmatch('[a-z][a-z0-9_-]{0,31}',key) or not isinstance(leaf,str)
            or not leaf.isprintable() or not leaf.strip() or leaf.startswith('.')
            or Path(leaf).name!=leaf or '/' in leaf):
        raise ValueError('unsafe site directory')
if len(set(SITES.values()))!=len(SITES) or (INGEST and {row['site'] for row in ROUTES.values()}!=set(SITES)):
    raise ValueError('route/site mismatch')
SOCKET='/run/immich-guard/publish.sock'
LIMIT=512*1024

def work_id(items):
    return hashlib.sha256(json.dumps(items,sort_keys=True).encode()).hexdigest()

def validate(entry,items):
    site=ROUTES[entry]['site']
    if not isinstance(items,list) or not 1<=len(items)<=256:
        raise ValueError('invalid work')
    names=set()
    keys=set()
    for i in items:
        k=i['key']
        p=Path(i['name'])
        if (set(i)!={'name','key'} or not isinstance(k,list) or len(k)!=6 or k[0]!=site or
            not all(isinstance(x,str) and x.strip() and len(x)<=256 for x in k) or
            k[:3]!=items[0]['key'][:3] or k[1].lower() in ('unknown','none') or
            k[2].lower() in ('unknown','none') or not k[4].isdigit() or
            str(p)!=i['name'] or len(p.parts)<2 or p.parts[0]!=SITES[site] or
            any(s.startswith('.') or not s.isprintable() for s in p.parts) or
            p.suffix.lower() not in {'.jpg','.jpeg','.webp','.heic','.avif','.png','.gif','.mov','.m4v','.mp4'} or
            p in names or tuple(k) in keys):
            raise ValueError('invalid source or component')
        names.add(p)
        keys.add(tuple(k))
    return site
