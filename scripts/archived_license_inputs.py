# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Read release-pinned license audit inputs without restoring retired package trees."""
from functools import cache
import hashlib
import json
import posixpath
from pathlib import Path, PurePosixPath
import tarfile
import zipfile


class ReleaseInputs:
    def __init__(self, root, cache_directory, sdk_archive=None):
        self.root = Path(root)
        self.cache = Path(cache_directory)
        self.lock = json.loads((self.root / 'packages/official-sources.lock.json').read_bytes())
        self.sdk_archive = sdk_archive

    def archive(self, spec, preferred=None):
        name = spec['url'].rsplit('/', 1)[1]
        path = preferred if preferred and preferred.is_file() else self.cache / name
        if not path.is_file():
            raise ValueError(f'Missing pinned audit input {name}. Place the asset from '
                             f"{spec['url']} in {self.cache} and rerun.")
        with path.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != spec['sha256']:
            raise ValueError(f'Pinned release archive has changed: {path}')
        return path

    @cache
    def integration_files(self):
        spec = self.lock['sdkSource']
        path = self.archive(spec, self.sdk_archive or self.root / 'artifacts/v1.0.0' / spec['url'].rsplit('/', 1)[1])
        files = {}
        links = {}
        with tarfile.open(path, 'r:gz') as archive:
            for entry in archive:
                key = PurePosixPath(entry.name).relative_to('clyth-1.0.0').as_posix()
                if entry.issym():
                    links[key] = posixpath.normpath(posixpath.join(posixpath.dirname(key),entry.linkname))
                if entry.isfile():
                    if key in files:
                        raise ValueError(f'Duplicate integration file: {key}')
                    files[key] = archive.extractfile(entry).read()
        for key,target in links.items():
            if target in files:
                files[key] = files[target]
        return files

    @cache
    def package_files(self, name):
        path = self.archive(self.lock['packages'][name])
        with zipfile.ZipFile(path) as archive:
            return {item.filename: archive.read(item) for item in archive.infolist() if not item.is_dir()}

    def read(self, name):
        path = self.root / name
        if path.is_file():
            return path.read_bytes()
        if name in self.integration_files():
            return self.integration_files()[name]
        for package, spec in self.lock['packages'].items():
            base = spec['path'] + '/'
            if name.startswith(base) and name[len(base):] in spec['files']:
                leaf = name[len(base):]
                data = self.package_files(package)[leaf]
                expected = spec['files'][leaf]
                if isinstance(expected, list):
                    expected, header = expected
                    data = header.encode() + b'\n' + data.partition(b'\n')[2]
                if hashlib.sha256(data).hexdigest() != expected:
                    raise ValueError(f'Changed qualified source: {name}')
                return data
        raise ValueError(f'Missing maintained or release-pinned license input: {name}')
