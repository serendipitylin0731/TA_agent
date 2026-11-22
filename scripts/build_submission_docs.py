"""Build printable HTML and DOCX without extra dependencies; optionally print PDF."""
import argparse
import html
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
SUBMISSION = ROOT / 'submission'


def blocks(text):
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if line.startswith('```'):
            body = []
            i += 1
            while i < len(lines) and not lines[i].startswith('```'):
                body.append(lines[i])
                i += 1
            yield 'code', '\n'.join(body)
        elif line.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                cells = [v.strip() for v in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-+:?', c) for c in cells):
                    rows.append(cells)
                i += 1
            yield 'table', rows
            continue
        elif match := re.match(r'^(#{1,4})\s+(.*)', line):
            yield 'h' + str(len(match[1])), match[2]
        elif re.match(r'^[-*]\s+', line):
            yield 'li', line[2:]
        else:
            yield 'p', line
        i += 1


def inline(text):
    text = html.escape(text)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    text = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'<a href="\2">\1</a>', text)
    return text


def plain(text):
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'\1（\2）', text).replace('`', '')


def html_document(items):
    content = []
    for kind, body in items:
        if kind == 'table':
            content.append('<table>' + ''.join('<tr>' + ''.join(f'<{"th" if i == 0 else "td"}>{inline(c)}</{"th" if i == 0 else "td"}>' for c in row) + '</tr>' for i, row in enumerate(body)) + '</table>')
        elif kind == 'code':
            content.append('<pre>' + html.escape(body) + '</pre>')
        elif kind == 'li':
            content.append('<p class="list">• ' + inline(body) + '</p>')
        else:
            content.append(f'<{kind}>' + inline(body) + f'</{kind}>')
    for image, label in [('02-student-home.png', '网页原型：学生学习空间'), ('04-reading-chat.png', '网页原型：阅读资料与侧栏提问')]:
        if (SUBMISSION / 'screenshots' / image).exists():
            content.append(f'<section class="figure"><h2>{label}</h2><img src="screenshots/{image}" alt="{label}"><p>真实浏览器截图，使用原创演示资料与本地测试账号。</p></section>')
    return '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>知页 · 课程助教设计书</title><style>
@page{size:A4;margin:19mm 18mm}*{box-sizing:border-box}body{font:11pt/1.9 "Noto Sans CJK SC","Microsoft YaHei",sans-serif;color:#273245;max-width:900px;margin:40px auto;padding:20px}h1{font-size:30pt;color:#a62d3d;letter-spacing:2px;border-bottom:3px solid #a62d3d;padding-bottom:20px;margin-bottom:25px}h2{font-size:17pt;color:#a62d3d;margin-top:30px;break-after:avoid}h3{font-size:13pt;margin-top:22px;break-after:avoid}p{text-align:justify;margin:10px 0;orphans:3;widows:3}a{color:#884052;overflow-wrap:anywhere}code{font:10pt monospace;background:#f4f5f7;padding:2px 4px;overflow-wrap:anywhere}pre{font:10pt/1.8 "Noto Sans Mono CJK SC",monospace;background:#f5f6f9;border:1px solid #e7e9ed;padding:15px;white-space:pre-wrap;break-inside:avoid}table{border-collapse:collapse;width:100%;font-size:9pt;margin:20px 0}th,td{border:1px solid #e0e3e8;padding:8px 10px;text-align:left}th{background:#f6edf0;color:#923749}tr{break-inside:avoid}thead{display:table-header-group}.list{padding-left:12px}.figure{break-before:page}.figure img{display:block;width:100%;border:1px solid #e1e5ec}.figure p{font-size:9pt;color:#8791a2}@media print{body{margin:0;padding:0;max-width:none}h1{margin-top:0}.figure img{max-height:220mm;object-fit:contain}a{text-decoration:none}}
</style></head><body>''' + '\n'.join(content) + '</body></html>'


def paragraph(text, style='Normal'):
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r><w:t xml:space="preserve">{escape(plain(text))}</w:t></w:r></w:p>'


def docx_document(items, target):
    body = []
    for kind, value in items:
        if kind == 'table':
            body.append('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>' + ''.join(f'<w:{side} w:val="single" w:sz="4" w:color="DDE2EA"/>' for side in ['top','left','bottom','right','insideH','insideV']) + '</w:tblBorders></w:tblPr>')
            for row in value:
                body.append('<w:tr>' + ''.join('<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/></w:tcPr>' + paragraph(cell) + '</w:tc>' for cell in row) + '</w:tr>')
            body.append('</w:tbl>')
        elif kind == 'code':
            body.extend(paragraph(line, 'Code') for line in value.splitlines())
        else:
            style = {'h1':'Title','h2':'Heading1','h3':'Heading2','h4':'Heading3'}.get(kind, 'Normal')
            body.append(paragraph(('• ' if kind == 'li' else '') + value, style))
    ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    document = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{ns}"><w:body>' + ''.join(body) + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1080" w:right="1020" w:bottom="1080" w:left="1020"/></w:sectPr></w:body></w:document>'
    styles = f'<?xml version="1.0" encoding="UTF-8"?><w:styles xmlns:w="{ns}"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="宋体"/><w:sz w:val="22"/><w:color w:val="273245"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="130" w:line="340" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
    for name, size in [('Normal',22),('Title',48),('Heading1',32),('Heading2',26),('Heading3',24),('Code',19)]:
        styles += f'<w:style w:type="paragraph" w:styleId="{name}"><w:name w:val="{name}"/><w:pPr>' + ('<w:keepNext/>' if name.startswith('Heading') else '') + f'</w:pPr><w:rPr><w:sz w:val="{size}"/>' + ('<w:b/><w:color w:val="A62D3D"/>' if name in {'Title','Heading1','Heading2','Heading3'} else '') + '</w:rPr></w:style>'
    styles += '</w:styles>'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml','<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
        archive.writestr('_rels/.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        archive.writestr('word/_rels/document.xml.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        archive.writestr('word/document.xml',document)
        archive.writestr('word/styles.xml',styles)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--chrome', type=Path, help='可选的Chrome/Chromium可执行文件，生成PDF')
    args = parser.parse_args()
    items = list(blocks((SUBMISSION / '02-智能体设计书.md').read_text()))
    html_path = SUBMISSION / '02-智能体设计书.html'
    html_path.write_text(html_document(items))
    docx_document(items, SUBMISSION / '02-智能体设计书.docx')
    print('已生成设计书 HTML、DOCX')
    if args.chrome:
        target = SUBMISSION / '02-智能体设计书.pdf'
        with tempfile.TemporaryDirectory(prefix='zhiye-print-') as profile:
            result = subprocess.run([str(args.chrome), '--headless', '--no-sandbox', '--disable-gpu', '--no-pdf-header-footer', f'--user-data-dir={profile}', f'--print-to-pdf={target}', html_path.as_uri()], capture_output=True, text=True, timeout=60)
        if result.returncode or not target.exists():
            raise RuntimeError('PDF打印失败，请使用浏览器打开HTML后打印为PDF')
        print(f'已生成PDF：{target.name} ({target.stat().st_size:,} bytes)')


if __name__ == '__main__':
    main()
