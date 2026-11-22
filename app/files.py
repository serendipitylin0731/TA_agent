"""Bounded parsing of teaching files and course-scoped lexical retrieval."""
import io
import json
import re
import secrets
import time
import zipfile
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

import jieba
import pymupdf
from . import db

MAX_BYTES = 20 * 1024 * 1024
TEXT_LIMIT = 600000
TEXT_EXT = {".txt", ".md", ".csv", ".tsv", ".json", ".jsonl", ".xml", ".html", ".htm", ".py", ".js", ".c", ".cpp", ".java", ".tex", ".log", ".ipynb", ".yaml", ".yml", ".sql"}
OFFICE_EXT = {".docx", ".pptx", ".xlsx", ".odt", ".ods", ".odp"}
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
STORAGE_EXT = {".doc", ".ppt", ".xls", ".mp3", ".mp4", ".wav", ".zip"}
ALLOWED = TEXT_EXT | OFFICE_EXT | set(IMAGE_MIME) | STORAGE_EXT | {".pdf"}
STOP = {"什么", "怎么", "如何", "为什么", "可以", "哪些", "一个", "这个", "我们", "请问", "解释", "一下", "课程", "资料", "以及", "中的", "进行", "问题", "介绍"}


def safe_name(name):
    name = name.replace("\\", "/").split("/")[-1].strip()
    if not name or len(name) > 180 or any(ord(c) < 32 for c in name):
        raise ValueError("文件名为空、过长或包含控制字符")
    return name


def validate_file(name, data):
    name = safe_name(name)
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED:
        raise ValueError("不支持该文件类型；请使用PDF、Office、文本、图片或常见音视频格式")
    if not data or len(data) > MAX_BYTES:
        raise ValueError("文件不能为空，单个文件不得超过20MB")
    if ext in IMAGE_MIME:
        valid = (ext == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n")) or (ext in {".jpg", ".jpeg"} and data.startswith(b"\xff\xd8\xff")) or (ext == ".webp" and data[:4] == b"RIFF" and data[8:12] == b"WEBP")
        if not valid:
            raise ValueError("图片内容与扩展名不一致")
    return name, ext


def parse_file(name, data):
    name, ext = validate_file(name, data)
    pages = []
    if ext == ".pdf":
        try:
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                if doc.needs_pass or len(doc) > 1500:
                    raise ValueError("PDF已加密或超过1500页")
                total = 0
                for i, page in enumerate(doc):
                    text = page.get_text()[:TEXT_LIMIT - total]
                    total += len(text)
                    if text.strip():
                        pages.append((i + 1, f"PDF 第 {i + 1} 页", text))
                    if total >= TEXT_LIMIT:
                        break
        except (RuntimeError, pymupdf.FileDataError) as exc:
            raise ValueError("PDF损坏或无法读取") from exc
        return pages, "indexed" if pages else "needs_ocr"
    if ext in TEXT_EXT:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = data.decode("gb18030")
            except UnicodeDecodeError as exc:
                raise ValueError("文本编码无法识别，请转为UTF-8") from exc
        if ext in {".html", ".htm"}:
            text = re.sub(r"<[^>]+>", " ", text)
        if ext == ".ipynb":
            try:
                notebook = json.loads(text)
                text = "\n\n".join("".join(cell.get("source", [])) for cell in notebook.get("cells", []))
            except (ValueError, AttributeError, TypeError) as exc:
                raise ValueError("Notebook格式无效") from exc
        text = text[:TEXT_LIMIT]
        return ([(None, "正文", text)] if text.strip() else []), ("indexed" if text.strip() else "stored_only")
    if ext in OFFICE_EXT:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries = archive.infolist()
                if len(entries) > 2000 or sum(x.file_size for x in entries) > 40 * 1024 * 1024:
                    raise ValueError("Office解压体积过大")
                paths = [x.filename for x in entries]
                if ext == ".docx":
                    selected = ["word/document.xml"]
                elif ext == ".pptx":
                    selected = sorted([p for p in paths if re.fullmatch(r"ppt/slides/slide\d+\.xml", p)], key=lambda s: int(re.search(r"slide(\d+)\.xml", s)[1]))
                elif ext == ".xlsx":
                    shared = []
                    if "xl/sharedStrings.xml" in paths:
                        root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
                        shared = [''.join(n.text or '' for n in item.iter() if n.tag.rsplit('}', 1)[-1] == 't') for item in root]
                    total = 0
                    selected = sorted((p for p in paths if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", p)), key=lambda s: int(re.search(r"sheet(\d+)\.xml", s)[1]))
                    for path in selected:
                        root = ElementTree.fromstring(archive.read(path))
                        rows = []
                        for row in root.iter():
                            if row.tag.rsplit('}', 1)[-1] != 'row':
                                continue
                            cells = []
                            for cell in row:
                                value = next((n.text or '' for n in cell if n.tag.rsplit('}', 1)[-1] == 'v'), '')
                                if cell.get('t') == 's':
                                    try:
                                        value = shared[int(value)]
                                    except (ValueError, IndexError) as exc:
                                        raise ValueError('表格字符串引用无效') from exc
                                elif cell.get('t') == 'inlineStr':
                                    value = ''.join(n.text or '' for n in cell.iter() if n.tag.rsplit('}', 1)[-1] == 't')
                                cells.append(value)
                            rows.append('\t'.join(cells))
                        text = '\n'.join(rows)[:TEXT_LIMIT - total]
                        total += len(text)
                        if text.strip():
                            pages.append((None, PurePosixPath(path).name, text))
                        if total >= TEXT_LIMIT:
                            break
                    return pages, 'indexed' if pages else 'stored_only'
                else:
                    selected = ["content.xml"]
                total = 0
                for i, path in enumerate(selected):
                    root = ElementTree.fromstring(archive.read(path))
                    text = " ".join(n.text for n in root.iter() if n.text and n.text.strip())[:TEXT_LIMIT - total]
                    total += len(text)
                    if text.strip():
                        pages.append((i + 1 if ext == ".pptx" else None, f"幻灯片 {i + 1}" if ext == ".pptx" else PurePosixPath(path).name, text))
                    if total >= TEXT_LIMIT:
                        break
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError, NotImplementedError) as exc:
            raise ValueError("Office文件损坏或格式无效") from exc
        return pages, "indexed" if pages else "stored_only"
    return [], "image" if ext in IMAGE_MIME else "stored_only"


def terms(text):
    return list(dict.fromkeys(t.lower() for t in jieba.lcut(text) if len(t.strip()) >= 2 and t not in STOP and re.search(r"\w", t)))[:24]


def add_document(course_id, folder_id, name, data):
    name = safe_name(name)
    pages, status = parse_file(name, data)
    path = db.data_dir() / "documents" / (secrets.token_hex(16) + Path(name).suffix.lower())
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    try:
        with db.connect() as conn:
            doc_id = conn.execute("INSERT INTO documents(course_id,folder_id,name,path,size,status,text,created_at) VALUES(?,?,?,?,?,?,?,?)", (course_id, folder_id, name, str(path), len(data), status, "\n\n".join(p[2] for p in pages), time.time())).lastrowid
            for page, location, text in pages:
                for start in range(0, len(text), 1100):
                    body = text[start:start + 1300]
                    if not body.strip():
                        continue
                    chunk_id = conn.execute("INSERT INTO chunks(document_id,course_id,page,location,text) VALUES(?,?,?,?,?)", (doc_id, course_id, page, location, body)).lastrowid
                    conn.execute("INSERT INTO chunks_fts(text,chunk_id,course_id,document_id) VALUES(?,?,?,?)", (" ".join(jieba.lcut(body.lower())), chunk_id, course_id, doc_id))
            return dict(conn.execute("SELECT id,course_id,folder_id,name,size,status,created_at FROM documents WHERE id=?", (doc_id,)).fetchone())
    except Exception:
        path.unlink(missing_ok=True)
        raise


def search(course_id, query, document_ids=None, limit=6):
    tokens = terms(query)
    if not tokens:
        return []
    match = " OR ".join('"' + t.replace('"', '""') + '"' for t in tokens)
    params = [match, course_id]
    sql = """SELECT c.id AS chunk_id,c.document_id,c.page,c.location,c.text,d.name AS title,
      bm25(chunks_fts) AS score FROM chunks_fts JOIN chunks c ON c.id=chunks_fts.chunk_id
      JOIN documents d ON d.id=c.document_id WHERE chunks_fts MATCH ? AND c.course_id=?"""
    if document_ids:
        sql += " AND c.document_id IN (" + ",".join("?" for _ in document_ids) + ")"
        params.extend(document_ids)
    sql += " ORDER BY score LIMIT ?"
    params.append(limit)
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(sql, params)]
