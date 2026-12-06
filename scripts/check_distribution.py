"""Check release archives without opening or printing local credentials."""

from email.parser import BytesParser
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import zipfile


FORBIDDEN_DIRECTORIES = {'.nit-cache', '.git', '.venv', 'venv', '__pycache__', 'reports', 'homework', '.aws', '.codex', '.agents', 'build', 'dist'}
TOKEN = re.compile(rb'\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}')
SIGNED_URL = re.compile(rb'X-Amz-Signature=[0-9a-fA-F]{32,}')


def check_distribution(directory: Path = Path('dist')) -> None:
    archives = sorted(directory.glob('*.whl')) + sorted(directory.glob('*.tar.gz'))
    if not any(path.suffix == '.whl' for path in archives) or not any(path.name.endswith('.tar.gz') for path in archives):
        raise ValueError('Build both a wheel and a source distribution first')
    versions = set()
    for archive in archives:
        if archive.suffix == '.whl':
            with zipfile.ZipFile(archive) as handle:
                files = {name: handle.read(name) for name in handle.namelist() if not name.endswith('/')}
            metadata = next(value for name, value in files.items() if name.endswith('.dist-info/METADATA'))
            if any(name.startswith(('tests/', 'scripts/')) for name in files):
                raise ValueError(f'Development modules were packaged into {archive.name}')
        else:
            with tarfile.open(archive, 'r:gz') as handle:
                files = {item.name: handle.extractfile(item).read() for item in handle.getmembers() if item.isfile()}
            metadata = next(value for name, value in files.items() if name.count('/') == 1 and name.endswith('/PKG-INFO'))
        for name, content in files.items():
            path = PurePosixPath(name)
            forbidden = (
                path.is_absolute() or '..' in path.parts
                or bool(FORBIDDEN_DIRECTORIES.intersection(path.parts))
                or path.name.startswith('.nit-auth')
                or (path.name.startswith('.env') and path.name != '.env.example')
                or path.name in {'.pypirc', '.DS_Store'}
                or path.suffix.lower() in {'.pyc', '.pyo', '.xlsx', '.xls', '.log', '.part'}
            )
            if forbidden:
                raise ValueError(f'Private or generated file in {archive.name}: {name}')
            if TOKEN.search(content) or SIGNED_URL.search(content):
                raise ValueError(f'Possible real token or signed URL in {archive.name}: {name}')
        for required in ('LICENSE', 'NOTICE'):
            if not any(PurePosixPath(name).name == required for name in files):
                raise ValueError(f'Missing {required} in {archive.name}')
        if archive.name.endswith('.tar.gz'):
            readme_path = next(name for name in files if name.count('/') == 1 and name.endswith('/README.md'))
            readme = files[readme_path].decode('utf-8')
            local_images = re.findall(r'<img\b[^>]*\bsrc="([^"]+)"', readme)
            local_images += re.findall(r'!\[[^\]]*\]\(([^)]+)\)', readme)
            for image in local_images:
                if image.startswith(('https://', 'http://', 'data:')):
                    continue
                if str(PurePosixPath(readme_path).parent / image) not in files:
                    raise ValueError(f'Missing README image in {archive.name}: {image}')
        message = BytesParser().parsebytes(metadata)
        if message['Name'] != 'nit-tools' or message['License-Expression'] != 'Apache-2.0':
            raise ValueError(f'Unexpected project name or license metadata in {archive.name}')
        if message['Description-Content-Type'] != 'text/markdown':
            raise ValueError(f'Missing Markdown README metadata in {archive.name}')
        versions.add(message['Version'])
        print(f'Checked {archive.name}: {len(files)} files; no private or generated files found')
    if len(versions) != 1:
        raise ValueError('Release directory contains multiple project versions')


if __name__ == '__main__':
    check_distribution(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('dist'))
