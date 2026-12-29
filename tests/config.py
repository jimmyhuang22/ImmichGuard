"""Render an anonymous overlay without a running engine or a real .env file."""
import copy
import json
import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'tools'))
from check_compose import check

env = {k: v for k, v in os.environ.items() if k in ('PATH','HOME','DOCKER_CONFIG')}
doc = json.loads(subprocess.check_output([
    'docker','compose','-p','guard-fixture','--env-file','deploy/standalone.env.example',
    '-f','tests/base.yaml','-f','deploy/standalone.yaml','config','--format','json'],
    cwd=root, env=env))
check(doc)
assert float(doc['services']['guard']['cpus']) == 1.0
assert int(doc['services']['guard']['mem_limit']) == 256 * 1024**2
services = doc['services']
assert services['guard']['image'] == 'local/immich-guard:'+(root/'VERSION').read_text().strip()
assert services['guard-edge']['cap_add'] == ['NET_BIND_SERVICE']
for mutate in (
    lambda s: s['immich-server']['ports'].append({'target':2283}),
    lambda s: s['immich-server']['ports'][0].update(host_ip='0.0.0.0'),
    lambda s: s['immich-server']['environment'].update(IMMICH_HOST='0.0.0.0'),
    lambda s: s['guard']['environment'].update(GUARD_FOLDER='../photos'),
    lambda s: s['guard']['environment'].update(GUARD_FOLDER='hold'),
    lambda s: s['guard']['environment'].update(GUARD_INGEST='on'),
    lambda s: s['guard-edge'].update(network_mode='host'),
    lambda s: s['immich-server']['volumes'].append(dict(type='bind',source='/srv/media/hold',target='/other')),
    lambda s: next(v for v in s['guard']['volumes'] if v['target']=='/rescue').update(source='/srv/media'),
    lambda s: next(v for v in s['immich-server']['volumes'] if v['target']=='/external').update(read_only=False),
):
    bad = copy.deepcopy(doc)
    mutate(bad['services'])
    try:
        check(bad)
    except ValueError:
        continue
    raise AssertionError('Unsafe overlay passed')
print('Compose overlay and 10 invalid configurations checked')
