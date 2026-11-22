"""Whitelist-only source packaging, with an enforced decimal 1GB cap."""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 1_000_000_000
FOLDERS = ['app', 'web', 'scripts', 'tests', 'demo', 'submission']
DOCS = ['architecture.md', 'campus-integration.md', 'deployment.md', 'evaluation.md', 'coverage.md']
TOP_LEVEL = ['README.md', 'requirements.txt', '.env.example', '.gitignore', '.gitattributes', 'THIRD_PARTY_NOTICES.md', 'Competition.md']
EXTENSIONS = {'.py', '.mjs', '.js', '.css', '.html', '.md', '.txt', '.svg', '.png', '.jpg', '.jpeg', '.webp', '.pdf', '.docx', '.json', '.ttf', '.woff', '.woff2'}


def files_to_pack():
    selected = [ROOT / name for name in TOP_LEVEL if (ROOT / name).is_file()]
    selected += [ROOT / 'docs' / name for name in DOCS]
    for folder in FOLDERS:
        for path in (ROOT / folder).rglob('*'):
            if not path.is_file() or path.is_symlink() or '__pycache__' in path.parts:
                continue
            if path.suffix.lower() not in EXTENSIONS and path.name != 'LICENSE':
                continue
            selected.append(path)
    return sorted(set(selected))


def main():
    destination = ROOT / 'dist'
    destination.mkdir(exist_ok=True)
    target = destination / 'zhiye-campus-ta-source.zip'
    paths = files_to_pack()
    total = sum(p.stat().st_size for p in paths)
    if total >= LIMIT:
        raise RuntimeError('源文件总大小超过1GB，停止打包')
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=7) as archive:
        for path in paths:
            relative = path.relative_to(ROOT)
            if any(part in {'.git', '.venv', 'storage', '.env', '.aws', 'legacy'} for part in relative.parts):
                raise RuntimeError(f'禁止打包运行数据或凭证：{relative}')
            archive.write(path, Path('zhiye-campus-ta') / relative)
    if target.stat().st_size >= LIMIT:
        target.unlink()
        raise RuntimeError('压缩包超过1GB')
    with zipfile.ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise RuntimeError('压缩包完整性检查失败')
    manifest = {'archive':target.name,'files':len(paths),'uncompressed_bytes':total,'archive_bytes':target.stat().st_size,'limit_bytes':LIMIT,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'excluded':['.env','.git','.venv','storage','docs/legacy','report']}
    (destination / 'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(manifest,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
