"""Render an illustrated usage guide with vector callouts over original screenshots."""
import argparse
import html
import json
import re
import subprocess
import tempfile
from pathlib import Path

if __package__:
    from .build_submission_docs import SUBMISSION, blocks, html_document
else:
    from build_submission_docs import SUBMISSION, blocks, html_document


def annotate_figures(document):
    metadata = json.loads((SUBMISSION / 'screenshots' / 'guide-annotations.json').read_text())

    def render(match):
        relative, label, caption = match.groups()
        name = Path(html.unescape(relative)).name
        data = metadata[name]
        crop = data['crop']
        if not data['marks'] or crop['width'] <= 0 or crop['height'] <= 0:
            raise ValueError(f'截图缺少可用的操作标注：{name}')
        max_width = 70 * crop['width'] / crop['height']
        print_width = min(174, max_width) * 72 / 25.4
        radius = crop['width'] * 8.3 / print_width
        stroke = crop['width'] / 260
        annotations = []
        legends = []
        for mark in data['marks']:
            x, y, width, height = (mark[key] for key in ['x', 'y', 'width', 'height'])
            if x + width < crop['x'] or x > crop['x'] + crop['width'] or y + height < crop['y'] or y > crop['y'] + crop['height']:
                raise ValueError(f'标注超出截图范围：{name} {mark["step"]}')
            cx = max(crop['x'] + radius + stroke, min(crop['x'] + crop['width'] - radius - stroke, x - radius * .35))
            cy = max(crop['y'] + radius + stroke, min(crop['y'] + crop['height'] - radius - stroke, y - radius * .35))
            step = html.escape(mark['step'])
            annotations.append(f'''<g class="callout"><title>{step}：{html.escape(mark['label'])}</title>
<rect x="{x - 4:.2f}" y="{y - 4:.2f}" width="{width + 8:.2f}" height="{height + 8:.2f}" rx="9" fill="none" stroke="white" stroke-width="{stroke + 5:.2f}"/>
<rect x="{x - 4:.2f}" y="{y - 4:.2f}" width="{width + 8:.2f}" height="{height + 8:.2f}" rx="9" fill="none" stroke="#c6243d" stroke-width="{stroke:.2f}"/>
<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{radius:.2f}" fill="#c6243d" stroke="white" stroke-width="{stroke * .55:.2f}"/>
<text x="{cx:.2f}" y="{cy:.2f}" text-anchor="middle" dominant-baseline="central" fill="white" font-family="Arial,sans-serif" font-weight="700" font-size="{radius * .95:.2f}">{step}</text></g>''')
            legends.append(f'<span><b>{step}</b>{html.escape(mark["label"])}</span>')
        return f'''<figure class="figure guide-figure">
<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{label}" viewBox="{crop['x']:.2f} {crop['y']:.2f} {crop['width']:.2f} {crop['height']:.2f}" style="--figure-max-width:{max_width:.2f}mm">
<title>{label}</title><image href="{relative}" width="{data['width']}" height="{data['height']}"/>{''.join(annotations)}</svg>
<figcaption>{caption}<span class="annotation-legend">{''.join(legends)}</span></figcaption></figure>'''

    return re.sub(r'<figure class="figure"><img src="([^"]+)" alt="([^"]*)"><figcaption>(.*?)</figcaption></figure>', render, document)


def main():
    parser = argparse.ArgumentParser(description='生成使用与演示PDF，不重新生成设计书')
    parser.add_argument('--chrome', type=Path, required=True, help='Chrome/Chromium可执行文件')
    args = parser.parse_args()
    source = SUBMISSION / '03-原型使用与演示.md'
    output = SUBMISSION / '知页-原型使用与演示.pdf'
    html_path = source.with_suffix('.html')
    document = annotate_figures(html_document(list(blocks(source.read_text())), title='知页 · 原型使用与演示'))
    # No cover page or forced section breaks; keep headings with the following text.
    layout = '''
@page{size:A4;margin:17mm 18mm}
body{font-size:11pt;line-height:1.65}
h1{font-size:24pt;letter-spacing:1px;margin:0 0 18px;padding-bottom:12px}
h2{font-size:15pt;margin:18px 0 9px}
p{margin:9px 0;orphans:2;widows:2}
pre{font-size:10pt;line-height:1.65;padding:12px 14px;margin:11px 0}
table{font-size:10.5pt;margin:11px 0}
th,td{padding:7px 10px}
code{font-size:9.5pt}
.guide-figure{margin:13px 0 16px;break-inside:avoid}
.guide-figure svg{display:block;width:100%;height:auto;margin:0 auto;background:#fff;border:1px solid #e1e5ec}
.guide-figure figcaption{font-size:9pt;line-height:1.5;margin-top:7px}
.annotation-legend{display:flex;flex-wrap:wrap;justify-content:center;gap:5px 13px;margin-top:7px;color:#4d596c}
.annotation-legend>span{display:inline-flex;align-items:center;gap:5px;white-space:nowrap}
.annotation-legend b{display:inline-flex;align-items:center;justify-content:center;background:#c6243d;color:white;min-width:20px;height:18px;padding:1px 4px;border-radius:4px;font:600 9pt Arial,sans-serif}
@media print{.guide-figure svg{max-width:var(--figure-max-width)}}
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
