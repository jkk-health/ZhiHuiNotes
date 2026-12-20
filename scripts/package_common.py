"""Shared file selection and manifest writing for the 1.6.0 deliverables."""
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'release'
SKIP_DIRS = {
    '.git', '.gradle', '.idea', '.pytest_cache', '.tools', '.vite', 'artifacts',
    '__pycache__', 'build', 'capacitor-cordova-android-plugins', 'dist-android',
    'instance', 'node_modules', 'test-results', 'test-results-personal',
}
PRIVATE_EXTENSIONS = {
    '.db', '.db-journal', '.db-shm', '.db-wal', '.idsig', '.jks', '.key',
    '.keystore', '.log', '.p12', '.pem', '.pfx', '.pyc',
}


def allowed(relative):
    name = relative.name.casefold()
    return (
        not any(part.casefold() in SKIP_DIRS or part.casefold().startswith('.venv')
                for part in relative.parts)
        and not name.startswith('.env')
        and name not in {'.ai-handoff.md', 'local.properties', 'signing.json'}
        and relative.suffix.casefold() not in PRIVATE_EXTENSIONS
        and '.sqlite' not in name
        and not relative.as_posix().startswith('frontend/android/app/src/main/assets/')
    )


def source_tree(root):
    for folder, dirs, files in os.walk(ROOT / root):
        directory = Path(folder)
        dirs[:] = [item for item in dirs
                   if allowed((directory / item).relative_to(ROOT)) and not (directory / item).is_symlink()]
        for item in files:
            file = directory / item
            relative = file.relative_to(ROOT)
            if allowed(relative) and not file.is_symlink():
                yield relative.as_posix(), file


def version():
    return json.loads((ROOT / 'frontend/package.json').read_text(encoding='utf-8'))['version']


def required_files(names):
    for name in names:
        path = ROOT / name
        if not allowed(Path(name)) or not path.is_file() or path.is_symlink():
            raise RuntimeError(f'交付所需文件缺失或不允许：{name}')
        yield name, path


def release_payload(current):
    apk = f'deliverables/智汇笔记-安卓个人版-{current}.apk'
    apk_path, checksum = tuple(required_files((apk, apk + '.sha256')))
    expected = checksum[1].read_text(encoding='utf-8').strip().split()[0]
    if hashlib.sha256(apk_path[1].read_bytes()).hexdigest() != expected:
        raise RuntimeError('APK SHA256 与校验文件不一致')
    yield apk_path
    yield checksum
    yield from required_files(('frontend/dist/index.html',))
    wheel_dir = OUTPUT / 'offline-wheels'
    if not wheel_dir.is_dir():
        wheel_dir = ROOT / 'offline-wheels'
    wheels = sorted(wheel_dir.glob('*.whl'))
    if len(wheels) != 25 or any(file.is_symlink() for file in wheels):
        raise RuntimeError('完整离线交付需要 25 份本地 Python wheels')
    for wheel in wheels:
        yield 'offline-wheels/' + wheel.name, wheel


def write_archive(target, prefix, files):
    target.parent.mkdir(exist_ok=True)
    partial = target.with_suffix('.zip.tmp')
    entries = {}
    for name, path in files:
        if name in entries and entries[name] != path:
            raise RuntimeError(f'归档路径重复：{name}')
        entries[name] = path
    manifest = []
    try:
        with ZipFile(partial, 'w', ZIP_DEFLATED) as archive:
            for name, path in sorted(entries.items()):
                if not allowed(Path(name)) or path.is_symlink():
                    raise RuntimeError(f'禁止归档：{name}')
                data = path.read_bytes()
                archive.writestr(f'{prefix}/{name}', data)
                manifest.append({'path': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
            archive.writestr(f'{prefix}/MANIFEST.json', json.dumps(manifest, ensure_ascii=False, indent=2))
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    print(f'{target}: {len(manifest)} files, {target.stat().st_size} bytes')
    return manifest
