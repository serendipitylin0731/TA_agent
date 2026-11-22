import asyncio
import contextlib
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import db, files, model

load_dotenv()
ROOT = Path(__file__).resolve().parent.parent
COOKIE = "zhiye_session"
login_attempts = defaultdict(deque)
chat_locks = {}


async def housekeeping():
    while True:
        await asyncio.sleep(3600)
        await run_in_threadpool(db.cleanup)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await run_in_threadpool(db.init_db)
    task = asyncio.create_task(housekeeping())
    yield
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="知页 · 课程助教 API", version="2.0.0", lifespan=lifespan)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        expected = os.getenv("TA_PUBLIC_ORIGIN", "").rstrip("/") or str(request.base_url).rstrip("/")
        if origin and origin.rstrip("/") != expected:
            return JSONResponse({"detail": "拒绝跨站写入请求"}, status_code=403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "拒绝跨站写入请求"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'self'"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def email_address(value):
    value = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._+-]{0,63}@sjtu\.edu\.cn", value):
        raise HTTPException(422, "请使用 username@sjtu.edu.cn 格式的交大邮箱")
    return value


def current_user(request: Request):
    db.cleanup()
    token = request.cookies.get(COOKIE, "")
    digest = hashlib.sha256(token.encode()).hexdigest()
    with db.connect() as conn:
        row = conn.execute("SELECT u.* FROM sessions s JOIN users u ON s.user_id=u.id WHERE s.token=? AND s.expires_at>?", (digest, time.time())).fetchone()
    if not row:
        raise HTTPException(401, "请先登录")
    return db.public_user(row)


def teacher(user):
    if user["role"] not in {"teacher", "admin"}:
        raise HTTPException(403, "需要教师权限")


def course_access(course_id, user, manage=False):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM courses WHERE id=?", (course_id,)).fetchone()
        if not row:
            raise HTTPException(404, "课程不存在")
        owner = user["role"] == "admin" or (user["role"] == "teacher" and row["owner_id"] == user["id"])
        member = conn.execute("SELECT 1 FROM memberships WHERE course_id=? AND email=?", (course_id, user["email"])).fetchone()
        if not owner and (manage or not member):
            raise HTTPException(403, "无权访问此课程")
        return dict(row)


def document_access(document_id, user):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id=?", (document_id,)).fetchone()
    if not row:
        raise HTTPException(404, "资料不存在")
    course_access(row["course_id"], user)
    return dict(row)


def check_document_ids(course_id, ids):
    if ids:
        with db.connect() as conn:
            for doc_id in ids:
                if not conn.execute("SELECT 1 FROM documents WHERE id=? AND course_id=?", (doc_id, course_id)).fetchone():
                    raise HTTPException(403, "选定文件不属于当前课程")


def check_folder(course_id, folder_id):
    if folder_id is not None:
        with db.connect() as conn:
            if not conn.execute("SELECT 1 FROM folders WHERE id=? AND course_id=?", (folder_id, course_id)).fetchone():
                raise HTTPException(422, "文件夹不属于当前课程")


class Login(BaseModel):
    email: str = Field(max_length=100)
    password: str = Field(min_length=1, max_length=128)


class Register(Login):
    username: str = Field(min_length=2, max_length=32, pattern=r"^\S(?:.*\S)?$")
    password: str = Field(min_length=10, max_length=128)


@app.get("/api/status")
def status():
    return {"name": "知页 · 课程助教", "demo_mode": db.demo_mode(), "chat_mode": model.mode(), "retention_days": 7,
            "registration_enabled": db.demo_mode(), "campus_connected": False, "vision_configured": bool(os.getenv("VISION_MODEL_NAME")),
            "model_configured": all(os.getenv(k) for k in ["MODEL_API_KEY", "MODEL_BASE_URL", "MODEL_NAME"])}


@app.post("/api/auth/register", status_code=201)
def register(body: Register):
    if not db.demo_mode():
        raise HTTPException(403, "公开注册未开放；真实校园身份验证接入后启用")
    email = email_address(body.email)
    try:
        with db.connect() as conn:
            uid = conn.execute("INSERT INTO users(email,username,password,role,created_at) VALUES(?,?,?,?,?)", (email, body.username, db.password_hash(body.password), "student", time.time())).lastrowid
            return db.public_user(conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "邮箱或用户名已存在") from exc


@app.post("/api/auth/login")
def login(body: Login, request: Request, response: Response):
    email = email_address(body.email)
    ip = request.client.host if request.client else "local"
    now = time.time()
    # Per-client, bounded in-process throttling. Production proxy must also rate limit.
    for key in list(login_attempts):
        if not login_attempts[key] or login_attempts[key][-1] < now - 600:
            del login_attempts[key]
    attempts = login_attempts[ip]
    while attempts and attempts[0] < now - 600:
        attempts.popleft()
    if len(attempts) >= 20:
        raise HTTPException(429, "登录尝试过多，请稍后重试")
    with db.connect() as conn:
        user = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not user or not db.password_matches(body.password, user["password"]):
            attempts.append(now)
            raise HTTPException(401, "邮箱或密码错误")
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode()).hexdigest()
        old = request.cookies.get(COOKIE)
        if old:
            conn.execute("DELETE FROM sessions WHERE token=?", (hashlib.sha256(old.encode()).hexdigest(),))
        conn.execute("INSERT INTO sessions VALUES(?,?,?)", (digest, user["id"], now + 86400))
    attempts.clear()
    response.set_cookie(COOKIE, token, max_age=86400, httponly=True, samesite="lax", secure=os.getenv("TA_SECURE_COOKIE", "false").lower() == "true")
    return db.public_user(user)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    with db.connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token=?", (hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest(),))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    return user


class Profile(BaseModel):
    username: str = Field(min_length=2, max_length=32, pattern=r"^\S(?:.*\S)?$")
    current_password: str = Field(max_length=128)
    new_password: str = Field(default="", max_length=128)


@app.patch("/api/auth/me")
def update_profile(body: Profile, request: Request, user=Depends(current_user)):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
        if not db.password_matches(body.current_password, row["password"]):
            raise HTTPException(403, "当前密码错误")
        password = row["password"]
        if body.new_password:
            if len(body.new_password) < 10:
                raise HTTPException(422, "新密码至少10位")
            password = db.password_hash(body.new_password)
        try:
            conn.execute("UPDATE users SET username=?,password=? WHERE id=?", (body.username, password, user["id"]))
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "用户名已存在") from exc
        if body.new_password:
            digest = hashlib.sha256(request.cookies.get(COOKIE, "").encode()).hexdigest()
            conn.execute("DELETE FROM sessions WHERE user_id=? AND token!=?", (user["id"], digest))
    return {**user, "username": body.username}


@app.get("/api/admin/users")
def users(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "需要管理员权限")
    with db.connect() as conn:
        return [db.public_user(r) for r in conn.execute("SELECT * FROM users ORDER BY id")]


class RoleChange(BaseModel):
    role: Literal["teacher", "student"]


@app.patch("/api/admin/users/{user_id}/role")
def set_role(user_id: int, body: RoleChange, user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "需要管理员权限")
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, "用户不存在")
        if row["email"] == db.ADMIN_EMAIL:
            raise HTTPException(422, "默认管理员身份不可修改")
        conn.execute("UPDATE users SET role=? WHERE id=?", (body.role, user_id))
    return {"ok": True}


class CourseCreate(BaseModel):
    title: str = Field(min_length=2, max_length=80)
    code: str = Field(min_length=2, max_length=30, pattern=r"^[A-Za-z0-9_-]+$")
    description: str = Field(default="", max_length=500)


@app.get("/api/courses")
def courses(user=Depends(current_user)):
    with db.connect() as conn:
        rows = conn.execute("""SELECT c.*,u.username AS teacher,
          (SELECT COUNT(*) FROM documents d WHERE d.course_id=c.id) AS document_count,
          (SELECT COUNT(*) FROM memberships m WHERE m.course_id=c.id) AS student_count,
          EXISTS(SELECT 1 FROM memberships m WHERE m.course_id=c.id AND m.email=?) AS enrolled,
          (SELECT status FROM join_requests j WHERE j.course_id=c.id AND j.user_id=?) AS request_status
          FROM courses c JOIN users u ON c.owner_id=u.id ORDER BY c.id""", (user["email"], user["id"])).fetchall()
        return [{**dict(r), "can_manage": user["role"] == "admin" or (user["role"] == "teacher" and r["owner_id"] == user["id"]), "can_access": user["role"] == "admin" or (user["role"] == "teacher" and r["owner_id"] == user["id"]) or bool(r["enrolled"])} for r in rows]


@app.post("/api/courses", status_code=201)
def create_course(body: CourseCreate, user=Depends(current_user)):
    teacher(user)
    try:
        with db.connect() as conn:
            cid = conn.execute("INSERT INTO courses(title,code,description,owner_id,created_at) VALUES(?,?,?,?,?)", (body.title, body.code, body.description, user["id"], time.time())).lastrowid
        return {"id": cid}
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "课程编号已存在") from exc


@app.post("/api/courses/{course_id}/join")
def join(course_id: int, user=Depends(current_user)):
    with db.connect() as conn:
        if not conn.execute("SELECT 1 FROM courses WHERE id=?", (course_id,)).fetchone():
            raise HTTPException(404, "课程不存在")
        if conn.execute("SELECT 1 FROM memberships WHERE course_id=? AND email=?", (course_id, user["email"])).fetchone():
            raise HTTPException(409, "已经加入课程")
        conn.execute("""INSERT INTO join_requests(course_id,user_id,created_at) VALUES(?,?,?)
          ON CONFLICT(course_id,user_id) DO UPDATE SET status='pending',created_at=excluded.created_at""", (course_id, user["id"], time.time()))
    return {"status": "pending"}


@app.get("/api/courses/{course_id}/members")
def members(course_id: int, user=Depends(current_user)):
    course_access(course_id, user, manage=True)
    with db.connect() as conn:
        enrolled = [dict(r) for r in conn.execute("SELECT m.email,u.username,m.created_at FROM memberships m LEFT JOIN users u ON u.email=m.email WHERE m.course_id=?", (course_id,))]
        pending = [dict(r) for r in conn.execute("SELECT j.id,j.status,u.email,u.username FROM join_requests j JOIN users u ON u.id=j.user_id WHERE j.course_id=? AND j.status='pending'", (course_id,))]
    return {"members": enrolled, "requests": pending}


class MemberImport(BaseModel):
    emails: list[str] = Field(min_length=1, max_length=500)


@app.post("/api/courses/{course_id}/members")
def import_members(course_id: int, body: MemberImport, user=Depends(current_user)):
    course_access(course_id, user, manage=True)
    emails = list(dict.fromkeys(email_address(v) for v in body.emails))
    with db.connect() as conn:
        before = conn.total_changes
        conn.executemany("INSERT OR IGNORE INTO memberships VALUES(?,?,?)", ((course_id, e, time.time()) for e in emails))
        added = conn.total_changes - before
        conn.executemany("UPDATE join_requests SET status='approved' WHERE course_id=? AND user_id IN (SELECT id FROM users WHERE email=?)", ((course_id, e) for e in emails))
    return {"added": added, "total_submitted": len(emails)}


class Review(BaseModel):
    approve: bool


@app.post("/api/courses/{course_id}/requests/{request_id}")
def review_request(course_id: int, request_id: int, body: Review, user=Depends(current_user)):
    course_access(course_id, user, manage=True)
    with db.connect() as conn:
        row = conn.execute("SELECT j.*,u.email FROM join_requests j JOIN users u ON u.id=j.user_id WHERE j.id=? AND j.course_id=?", (request_id, course_id)).fetchone()
        if not row or row["status"] != "pending":
            raise HTTPException(404, "待处理申请不存在")
        if body.approve:
            conn.execute("INSERT OR IGNORE INTO memberships VALUES(?,?,?)", (course_id, row["email"], time.time()))
        conn.execute("UPDATE join_requests SET status=? WHERE id=?", ("approved" if body.approve else "rejected", request_id))
    return {"ok": True}


@app.get("/api/courses/{course_id}/resources")
def resources(course_id: int, user=Depends(current_user)):
    course_access(course_id, user)
    with db.connect() as conn:
        return {"folders": [dict(r) for r in conn.execute("SELECT * FROM folders WHERE course_id=? ORDER BY id", (course_id,))], "documents": [dict(r) for r in conn.execute("SELECT id,folder_id,name,size,status,created_at FROM documents WHERE course_id=? ORDER BY id", (course_id,))]}


class FolderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[^/\\\x00-\x1f]+$")
    parent_id: int | None = None


@app.post("/api/courses/{course_id}/folders", status_code=201)
def create_folder(course_id: int, body: FolderCreate, user=Depends(current_user)):
    course_access(course_id, user, manage=True)
    check_folder(course_id, body.parent_id)
    with db.connect() as conn:
        fid = conn.execute("INSERT INTO folders(course_id,parent_id,name) VALUES(?,?,?)", (course_id, body.parent_id, body.name)).lastrowid
    return {"id": fid}


async def read_upload(upload):
    data = bytearray()
    while part := await upload.read(1024 * 1024):
        data.extend(part)
        if len(data) > files.MAX_BYTES:
            raise HTTPException(413, "单个文件不得超过20MB")
    return bytes(data)


@app.post("/api/courses/{course_id}/documents", status_code=201)
async def upload_document(course_id: int, file: UploadFile = File(...), folder_id: int | None = Form(None), user=Depends(current_user)):
    course_access(course_id, user, manage=True)
    check_folder(course_id, folder_id)
    data = await read_upload(file)
    try:
        return await run_in_threadpool(files.add_document, course_id, folder_id, file.filename or "", data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/documents/{document_id}")
def document_content(document_id: int, user=Depends(current_user)):
    row = document_access(document_id, user)
    return {k: v for k, v in row.items() if k != "path"}


def serve_file(row, download=False):
    path = Path(row["path"])
    if not path.is_file():
        raise HTTPException(404, "原文件不可用")
    ext = path.suffix.lower()
    mime = files.IMAGE_MIME.get(ext, "application/pdf" if ext == ".pdf" else "application/octet-stream")
    inline = not download and (ext in files.IMAGE_MIME or ext == ".pdf")
    return FileResponse(path, media_type=mime, filename=row["name"], content_disposition_type="inline" if inline else "attachment")


@app.get("/api/documents/{document_id}/file")
def document_file(document_id: int, download: bool = False, user=Depends(current_user)):
    return serve_file(document_access(document_id, user), download)


@app.delete("/api/documents/{document_id}")
def delete_document(document_id: int, user=Depends(current_user)):
    row = document_access(document_id, user)
    course_access(row["course_id"], user, manage=True)
    with db.connect() as conn:
        conn.execute("DELETE FROM chunks_fts WHERE document_id=?", (document_id,))
        conn.execute("DELETE FROM documents WHERE id=?", (document_id,))
    Path(row["path"]).unlink(missing_ok=True)
    return {"ok": True}


class Search(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    document_ids: list[int] = Field(default_factory=list, max_length=20)


@app.post("/api/courses/{course_id}/search")
def search(course_id: int, body: Search, user=Depends(current_user)):
    course_access(course_id, user)
    check_document_ids(course_id, body.document_ids)
    return {"results": files.search(course_id, body.query, body.document_ids, 12)}


@app.post("/api/courses/{course_id}/attachments", status_code=201)
async def upload_attachment(course_id: int, file: UploadFile = File(...), user=Depends(current_user)):
    course_access(course_id, user)
    data = await read_upload(file)
    try:
        name = files.safe_name(file.filename or "")
        pages, status = await run_in_threadpool(files.parse_file, name, data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    aid = secrets.token_urlsafe(18)
    path = db.data_dir() / "attachments" / (secrets.token_hex(16) + Path(name).suffix.lower())
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    mime = files.IMAGE_MIME.get(Path(name).suffix.lower(), "application/octet-stream")
    with db.connect() as conn:
        conn.execute("INSERT INTO attachments(id,course_id,user_id,name,path,mime,text,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)", (aid, course_id, user["id"], name, str(path), mime, "\n\n".join(p[2] for p in pages), status, time.time()))
    return {"id": aid, "name": name, "status": status, "mime": mime}


@app.get("/api/attachments/{attachment_id}/file")
def attachment_file(attachment_id: str, user=Depends(current_user)):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM attachments WHERE id=?", (attachment_id,)).fetchone()
    if not row:
        raise HTTPException(404, "附件已过期或不存在")
    course_access(row["course_id"], user)
    if row["user_id"] != user["id"]:
        course_access(row["course_id"], user, manage=True)
        if not row["conversation_id"]:
            raise HTTPException(403, "附件尚未发送")
    return serve_file(row)


def conversation_access(conversation_id, user):
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
    if not row:
        raise HTTPException(404, "会话不存在或已过期")
    course_access(row["course_id"], user)
    if row["user_id"] != user["id"]:
        course_access(row["course_id"], user, manage=True)
    return dict(row)


@app.get("/api/courses/{course_id}/conversations")
def conversations(course_id: int, review: bool = False, user=Depends(current_user)):
    course_access(course_id, user, manage=review)
    sql = "SELECT c.*,u.username,u.email,(SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) AS message_count FROM conversations c JOIN users u ON u.id=c.user_id WHERE c.course_id=?"
    params = [course_id]
    if not review:
        sql += " AND c.user_id=?"
        params.append(user["id"])
    sql += " ORDER BY c.updated_at DESC LIMIT 100"
    with db.connect() as conn:
        return [dict(r) for r in conn.execute(sql, params)]


@app.get("/api/conversations/{conversation_id}")
def conversation(conversation_id: str, user=Depends(current_user)):
    row = conversation_access(conversation_id, user)
    with db.connect() as conn:
        messages = [db.message_dict(r) for r in conn.execute("SELECT * FROM messages WHERE conversation_id=? ORDER BY id", (conversation_id,))]
        if row["user_id"] != user["id"]:
            conn.execute("INSERT INTO audit_events(actor_id,action,target,created_at) VALUES(?,?,?,?)", (user["id"], "review_conversation", conversation_id, time.time()))
    return {**row, "document_ids": json.loads(row["document_ids"]), "messages": messages, "read_only": row["user_id"] != user["id"]}


class Chat(Search):
    query: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=80)
    attachment_ids: list[str] = Field(default_factory=list, max_length=4)


@app.post("/api/courses/{course_id}/chat")
async def chat(course_id: int, body: Chat, user=Depends(current_user)):
    course_access(course_id, user)
    check_document_ids(course_id, body.document_ids)
    # One active generation per user prevents duplicate appends and bounds model load.
    lock_key = (str(db.data_dir()), user["id"])
    if lock_key in chat_locks:
        raise HTTPException(409, "上一条回答正在生成，请稍候")
    chat_locks[lock_key] = True
    try:
        return await perform_chat(course_id, body, user)
    finally:
        chat_locks.pop(lock_key, None)


async def perform_chat(course_id, body, user):
    cid = body.conversation_id or secrets.token_urlsafe(18)
    history = []
    if body.conversation_id:
        conv = conversation_access(cid, user)
        if conv["course_id"] != course_id or conv["user_id"] != user["id"]:
            raise HTTPException(403, "不能向他人或其他课程的会话发送消息")
        with db.connect() as conn:
            history = [dict(r) for r in conn.execute("SELECT role,content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT 8", (cid,))][::-1]
    attachments = []
    context_images = []
    with db.connect() as conn:
        for document_id in body.document_ids:
            document = conn.execute("SELECT * FROM documents WHERE id=? AND status='image'", (document_id,)).fetchone()
            if document:
                context_images.append({**dict(document), "mime": files.IMAGE_MIME[Path(document["name"]).suffix.lower()]})
        for aid in dict.fromkeys(body.attachment_ids):
            row = conn.execute("SELECT * FROM attachments WHERE id=? AND course_id=? AND user_id=?", (aid, course_id, user["id"])).fetchone()
            if not row or (row["conversation_id"] and row["conversation_id"] != cid):
                raise HTTPException(403, "附件无权使用、已过期或属于其他会话")
            if row["status"] in {"stored_only", "needs_ocr"}:
                raise HTTPException(422, "附件没有可提取文字，当前不能用于问答；请转换格式或先完成OCR")
            attachments.append(dict(row))
    images = [a for a in attachments + context_images if a["mime"].startswith("image/")]
    if len(images) > 4 or sum(Path(a["path"]).stat().st_size for a in images) > files.MAX_BYTES:
        raise HTTPException(422, "图片输入最多4张，总大小不得超过20MB")
    evidence = await run_in_threadpool(files.search, course_id, body.query, body.document_ids)
    try:
        answer, answer_mode = await model.answer(body.query, evidence, history, attachments + context_images)
    except model.ModelError as exc:
        raise HTTPException(503, str(exc)) from exc
    # Only expose evidence actually cited by this answer.
    used = {int(n) for n in re.findall(r"\[(\d+)\]", answer)}
    citations = [{"number": i + 1, "document_id": e["document_id"], "title": e["title"], "page": e["page"], "location": e["location"], "snippet": e["text"][:450]} for i, e in enumerate(evidence) if i + 1 in used]
    public_attachments = [{k: a[k] for k in ("id", "name", "mime", "status")} for a in attachments]
    now = time.time()
    # Re-check access after a slow model call; revoked privileges must not write data.
    with db.connect() as conn:
        fresh_user = conn.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    if not fresh_user:
        raise HTTPException(403, "账号已失效")
    course_access(course_id, db.public_user(fresh_user))
    with db.connect() as conn:
        conn.execute("INSERT OR IGNORE INTO conversations(id,course_id,user_id,title,created_at,updated_at) VALUES(?,?,?,?,?,?)", (cid, course_id, user["id"], body.query[:60], now, now))
        conn.execute("UPDATE conversations SET updated_at=?,document_ids=? WHERE id=?", (now, json.dumps(body.document_ids), cid))
        conn.execute("INSERT INTO messages(conversation_id,role,content,attachments,created_at) VALUES(?,?,?,?,?)", (cid, "user", body.query, json.dumps(public_attachments, ensure_ascii=False), now))
        conn.execute("INSERT INTO messages(conversation_id,role,content,citations,mode,created_at) VALUES(?,?,?,?,?,?)", (cid, "assistant", answer, json.dumps(citations, ensure_ascii=False), answer_mode, now))
        conn.executemany("UPDATE attachments SET conversation_id=? WHERE id=?", ((cid, a["id"]) for a in attachments))
    return {"conversation_id": cid, "answer": answer, "citations": citations, "mode": answer_mode}


@app.get("/api/integrations/campus")
def campus_status(user=Depends(current_user)):
    teacher(user)
    return {"connected": False, "message": "校园接口尚未接入。可先导入交大邮箱名单，接入契约见 docs/campus-integration.md。"}


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
