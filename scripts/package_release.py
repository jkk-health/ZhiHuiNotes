"""Package the current Web and Android release, evidence and offline runtime."""
import json
import os
from pathlib import Path

from package_common import OUTPUT, ROOT, allowed, release_payload, required_files, source_tree, version, write_archive


def runtime_files():
    runtime = Path(os.getenv('ZH_PYTHON_RUNTIME', str(ROOT / 'python-runtime')))
    if not runtime.is_dir():
        runtime = Path('D:/CodexDependencies/python/cpython-3.11.16-windows-x86_64-none')
    if not (runtime / 'python.exe').is_file():
        raise RuntimeError('缺少便携 Python 3.11，请设置 ZH_PYTHON_RUNTIME')
    for folder, dirs, files in os.walk(runtime):
        directory = Path(folder)
        dirs[:] = [item for item in dirs if allowed(Path(item)) and not (directory / item).is_symlink()]
        for item in files:
            file = directory / item
            path = file.relative_to(runtime)
            if allowed(path) and not file.is_symlink():
                yield 'python-runtime/' + path.as_posix(), file


def package():
    current = version()
    target = OUTPUT / f'智汇笔记-完整交付包-{current}.zip'
    files = list(release_payload(current))
    files += list(required_files(('README.md', '.gitignore', '.python-version', 'setup.ps1', 'start-demo.ps1')))
    for root in ('backend', 'frontend', 'docs', 'scripts', '界面调节面板'):
        files.extend(source_tree(root))
    # Archive the checked-in sample with a neutral name. Local .env files are never opened.
    example = ROOT / 'backend/.env.example'
    if not example.is_file():
        example = ROOT / 'backend/env.example'
    if example.is_file() and not example.is_symlink():
        files.append(('backend/env.example', example))
    for name in ('PRODUCT.md', 'DESIGN.md', '.impeccable/design.json',
                 '.impeccable/review/glass-minimal-finish.md', '.impeccable/review/glass-minimal-documentation.md',
                 'deliverables/智汇笔记-10分钟演示.mp4', 'deliverables/智汇笔记-总结-交付版.pptx',
                 'deliverables/视频旁白与章节.json'):
        file = ROOT / name
        if file.is_file() and not file.is_symlink():
            files.append((name, file))
    files.extend(runtime_files())
    manifest = write_archive(target, '智汇笔记', files)
    (OUTPUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    package()
