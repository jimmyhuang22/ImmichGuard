import subprocess as sp,sys,uuid,time
from pathlib import Path
name='ig-db-'+uuid.uuid4().hex[:10]
engine=['docker']
def run(*args,data=None):return sp.check_output(engine+list(args),input=data).decode().strip()
pg=Path('Dockerfile').read_text().split()[1]
try:
 run('run','--rm','-d','--network=none','--pull=never','--name',name,'--platform=linux/amd64','-e','POSTGRES_HOST_AUTH_METHOD=trust','-e','POSTGRES_DB=sampledb','-e','PGDATA=/tmp/db','--entrypoint','docker-entrypoint.sh',pg,'postgres','-p','5438','-c','listen_addresses=127.0.0.1')
 for i in range(40):
  time.sleep(1)
  if sp.call(engine+['exec',name,'pg_isready','-p','5438','-h','127.0.0.1','-U','postgres','-d','sampledb'],stdout=sp.DEVNULL)==0:break
 script=b"""CREATE ROLE fixture_reader LOGIN;
CREATE TABLE public.asset (id uuid, "originalPath" text, "livePhotoVideoId" uuid);
INSERT INTO public.asset("livePhotoVideoId") VALUES ('11111111-1111-1111-1111-111111111111');\n"""+Path('deploy/links.sql').read_bytes()
 print(run('exec','-i',name,'psql','-p','5438','-U','postgres','-v','reader=fixture_reader','-d','sampledb',data=script))
 print(run('run','--network=container:'+name,'--rm','--pull=never','--platform=linux/amd64','--user=0','-e','GUARD_DB_HOST=127.0.0.1','-e','GUARD_DB_NAME=sampledb','-e','GUARD_DB_USER=fixture_reader','-e','GUARD_DB_PORT=5438','-e','GUARD_INGEST=off','-e','PREFIX=/external','--entrypoint=python',sys.argv[1],'-c',"""import pathlib;pathlib.Path('sites.json').write_text('{"example":"Example"}')
from pairing import refcounts
a='11111111-1111-1111-1111-111111111111'
b='22222222-2222-2222-2222-222222222222'
assert refcounts([a,b])=={a:1,b:0}
print('read-only pair checks passed')"""))
finally:
 sp.run(engine+['rm','-f','-v',name],stdout=sp.DEVNULL)
