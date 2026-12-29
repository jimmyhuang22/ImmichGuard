"""Build from the source tree. Only send the image inputs to the Docker daemon."""
import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true', help='require cached base images')
    args = parser.parse_args()
    version = (ROOT/'VERSION').read_text().strip()
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9.]+)?', version):
        raise SystemExit('Invalid VERSION')
    tag = 'local/immich-guard:' + version
    if args.offline:
        for base in re.findall(r'^FROM (\S+)', (ROOT/'Dockerfile').read_text(), re.M):
            subprocess.run(['docker', 'image', 'inspect', base], stdout=subprocess.DEVNULL, check=True)
    with tempfile.TemporaryDirectory() as directory:
        names = 'guard store restore pairing outbox receipt framing protocol publisher resolver'
        sources = [ROOT/'Dockerfile', ROOT/'VERSION', *(ROOT/'src'/(n+'.py') for n in names.split())]
        for path in sources:
            if path.resolve() != path:
                raise SystemExit('Linked input')
            shutil.copyfile(path, Path(directory)/path.name)
        subprocess.run(['docker', 'build', '--platform=linux/amd64', '--network=none',
                        '--pull=false', '--build-arg', 'VERSION='+version, '-t', tag, directory],
                       check=True)
    print(tag)


if __name__ == '__main__':
    main()
