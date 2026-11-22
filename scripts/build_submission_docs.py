"""Build printable HTML and DOCX without extra dependencies; optionally print PDF."""
import argparse
import html
import re
import struct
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
        if match := re.fullmatch(r'!\[([^\]]*)\]\(([^)]+)\)', line):
            yield 'image', (match[1], match[2])
        elif line.startswith('```'):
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
    text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'<a href="\2">\1</a>', text)
    return text


def plain(text):
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'\1（\2）', text).replace('`', '').replace('**', '')


def image_path(relative):
    path = (SUBMISSION / relative).resolve()
    if not path.is_relative_to(SUBMISSION.resolve()) or path.suffix.lower() != '.png' or not path.is_file():
        raise ValueError(f'设计书图片无效：{relative}')
    return path


def html_document(items, title='知页 · 课程助教设计书'):
    content = []
    for kind, body in items:
        if kind == 'image':
            label, relative = body
            image_path(relative)
            content.append(f'<figure class="figure"><img src="{html.escape(relative, quote=True)}" alt="{html.escape(label, quote=True)}"><figcaption>{html.escape(label)}</figcaption></figure>')
        elif kind == 'table':
            content.append('<table>' + ''.join('<tr>' + ''.join(f'<{"th" if i == 0 else "td"}>{inline(c)}</{"th" if i == 0 else "td"}>' for c in row) + '</tr>' for i, row in enumerate(body)) + '</table>')
        elif kind == 'code':
            content.append('<pre>' + html.escape(body) + '</pre>')
        elif kind == 'li':
            content.append('<p class="list">• ' + inline(body) + '</p>')
        else:
            content.append(f'<{kind}>' + inline(body) + f'</{kind}>')
    return '''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>__DOCUMENT_TITLE__</title><style>
@page{size:A4;margin:19mm 18mm}*{box-sizing:border-box}body{font:10.5pt/1.75 "Noto Sans CJK SC","Microsoft YaHei",sans-serif;color:#273245;max-width:900px;margin:40px auto;padding:20px}h1{font-size:27pt;color:#a62d3d;letter-spacing:2px;border-bottom:3px solid #a62d3d;padding-bottom:16px;margin-bottom:20px}h2{font-size:15pt;color:#a62d3d;margin-top:20px;break-after:avoid}h3{font-size:12pt;margin-top:18px;break-after:avoid}p{text-align:justify;margin:7px 0;orphans:3;widows:3}a{color:#884052;overflow-wrap:anywhere}code{font:10pt monospace;background:#f4f5f7;padding:2px 4px;overflow-wrap:anywhere}pre{font:9pt/1.6 "Noto Sans Mono CJK SC",monospace;background:#f5f6f9;border:1px solid #e7e9ed;padding:15px;white-space:pre-wrap;break-inside:avoid}table{border-collapse:collapse;width:100%;break-inside:avoid;font-size:9pt;margin:16px 0}th,td{border:1px solid #e0e3e8;padding:6px 10px;text-align:left}th{background:#f6edf0;color:#923749}tr{break-inside:avoid}thead{display:table-header-group}.list{padding-left:12px}.figure{margin:16px 0;break-inside:avoid}.figure img{display:block;width:100%;border:1px solid #e1e5ec}.figure figcaption{font-size:9pt;color:#8791a2;text-align:center;margin-top:7px}@media print{body{margin:0;padding:0;max-width:none}h1{margin-top:0}.figure img{max-height:110mm;object-fit:contain}a{text-decoration:none}}
</style></head><body>'''.replace('__DOCUMENT_TITLE__', html.escape(title), 1) + '\n'.join(content) + '</body></html>'


def paragraph(text, style='Normal'):
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r><w:t xml:space="preserve">{escape(plain(text))}</w:t></w:r></w:p>'


def docx_document(items, target):
    body = []
    images = []
    for kind, value in items:
        if kind == 'image':
            label, relative = value
            data = image_path(relative).read_bytes()
            if data[:8] != b'\x89PNG\r\n\x1a\n':
                raise ValueError(f'设计书图片不是PNG：{relative}')
            width, height = struct.unpack('>II', data[16:24])
            cx = min(5943600, round(3960000 * width / height))
            cy = round(cx * height / width)
            number = len(images) + 1
            images.append((f'image{number}.png', data))
            body.append(f'''<w:p><w:pPr><w:jc w:val="center"/><w:keepNext/></w:pPr><w:r><w:drawing>
<wp:inline xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" distT="0" distB="0" distL="0" distR="0">
<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{number}" name="{html.escape(label, quote=True)}"/>
<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">
<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="{number}" name="image{number}.png"/><pic:cNvPicPr/></pic:nvPicPr>
<pic:blipFill><a:blip xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" r:embed="rIdImage{number}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>
<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>
</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>''')
            body.append(paragraph(label, 'Caption'))
        elif kind == 'table':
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
    for name, size in [('Normal',22),('Title',48),('Heading1',32),('Heading2',26),('Heading3',24),('Code',19),('Caption',18)]:
        styles += f'<w:style w:type="paragraph" w:styleId="{name}"><w:name w:val="{name}"/><w:pPr>' + ('<w:keepNext/>' if name.startswith('Heading') else '') + f'</w:pPr><w:rPr><w:sz w:val="{size}"/>' + ('<w:b/><w:color w:val="A62D3D"/>' if name in {'Title','Heading1','Heading2','Heading3'} else '') + '</w:rPr></w:style>'
    styles += '</w:styles>'
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('[Content_Types].xml','<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
        archive.writestr('_rels/.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        image_relations = ''.join(f'<Relationship Id="rIdImage{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/{name}"/>' for i, (name, _) in enumerate(images, 1))
        archive.writestr('word/_rels/document.xml.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>' + image_relations + '</Relationships>')
        archive.writestr('word/document.xml',document)
        archive.writestr('word/styles.xml',styles)
        for name, data in images:
            archive.writestr(f'word/media/{name}', data)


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
        target = SUBMISSION / '知页-智能体设计书.pdf'
        with tempfile.TemporaryDirectory(prefix='zhiye-print-') as profile:
            result = subprocess.run([str(args.chrome), '--headless', '--no-sandbox', '--disable-gpu', '--no-pdf-header-footer', f'--user-data-dir={profile}', f'--print-to-pdf={target}', html_path.as_uri()], capture_output=True, text=True, timeout=60)
        if result.returncode or not target.exists():
            raise RuntimeError('PDF打印失败，请使用浏览器打开HTML后打印为PDF')
        print(f'已生成PDF：{target.name} ({target.stat().st_size:,} bytes)')


if __name__ == '__main__':
    main()
