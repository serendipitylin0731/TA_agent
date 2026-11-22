"""Render the usage guide as a compact, continuously flowing A4 PDF."""
import argparse
import subprocess
import tempfile
from pathlib import Path

if __package__:
    from .build_submission_docs import SUBMISSION, blocks, html_document
else:
    from build_submission_docs import SUBMISSION, blocks, html_document


def main():
    parser = argparse.ArgumentParser(description='生成使用与演示PDF，不重新生成设计书')
    parser.add_argument('--chrome', type=Path, required=True, help='Chrome/Chromium可执行文件')
    args = parser.parse_args()
    source = SUBMISSION / '03-原型使用与演示.md'
    output = source.with_suffix('.pdf')
    html_path = source.with_suffix('.html')
    document = html_document(list(blocks(source.read_text())), title='知页 · 原型使用与演示')
    # No cover page or forced section breaks; keep headings with the following text.
    layout = '''
@page{size:A4;margin:17mm 18mm}
body{font-size:12pt;line-height:1.8}
h1{font-size:24pt;letter-spacing:1px;margin:0 0 18px;padding-bottom:12px}
h2{font-size:15pt;margin:18px 0 9px}
p{margin:9px 0;orphans:2;widows:2}
pre{font-size:10pt;line-height:1.65;padding:12px 14px;margin:11px 0}
table{font-size:10.5pt;margin:11px 0}
th,td{padding:7px 10px}
code{font-size:9.5pt}
'''
    document = document.replace('</style>', layout + '</style>')
    html_path.write_text(document)
    with tempfile.TemporaryDirectory(prefix='zhiye-guide-print-') as profile:
        result = subprocess.run([
            str(args.chrome), '--headless', '--no-sandbox', '--disable-gpu',
            '--no-pdf-header-footer', f'--user-data-dir={profile}',
            f'--print-to-pdf={output}', html_path.as_uri(),
        ], capture_output=True, text=True, timeout=60)
    if result.returncode or not output.is_file():
        raise RuntimeError('使用与演示PDF生成失败，请用浏览器打开HTML打印')
    print(f'已生成：{output.name} ({output.stat().st_size:,} bytes)')


if __name__ == '__main__':
    main()
