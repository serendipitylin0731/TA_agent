"""Course data, authentication and seven-day retention."""
import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ADMIN_EMAIL = "manager@sjtu.edu.cn"
DEMO_PASSWORD = "ZhiyeDemo2026!"
RETENTION = 7 * 86400


def demo_mode():
    return os.getenv("TA_DEMO_MODE", "true").lower() == "true"


def data_dir():
    path = Path(os.getenv("TA_DATA_DIR", "storage")).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def connect():
    conn = sqlite3.connect(data_dir() / "campus.db", timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def password_hash(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def password_matches(password, encoded):
    try:
        algorithm, salt, expected = encoded.split("$")
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260000).hex()
        return algorithm == "pbkdf2_sha256" and secrets.compare_digest(actual, expected)
    except ValueError:
        return False


def public_user(row):
    return {k: row[k] for k in ("id", "email", "username", "role")}


def init_db():
    with connect() as conn:
        conn.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users (
          id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
          username TEXT NOT NULL UNIQUE, password TEXT NOT NULL,
          role TEXT NOT NULL CHECK(role IN ('admin','teacher','student')), created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
          token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS courses (
          id INTEGER PRIMARY KEY, title TEXT NOT NULL, code TEXT NOT NULL UNIQUE,
          description TEXT NOT NULL, owner_id INTEGER NOT NULL REFERENCES users(id), created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memberships (
          course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
          email TEXT NOT NULL COLLATE NOCASE, created_at REAL NOT NULL, PRIMARY KEY(course_id,email)
        );
        CREATE TABLE IF NOT EXISTS join_requests (
          id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
          user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          status TEXT NOT NULL DEFAULT 'pending', created_at REAL NOT NULL, UNIQUE(course_id,user_id)
        );
        CREATE TABLE IF NOT EXISTS folders (
          id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
          parent_id INTEGER REFERENCES folders(id), name TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS documents (
          id INTEGER PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
          folder_id INTEGER REFERENCES folders(id), name TEXT NOT NULL, path TEXT NOT NULL,
          size INTEGER NOT NULL, status TEXT NOT NULL, text TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chunks (
          id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
          course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE, page INTEGER, location TEXT NOT NULL, text TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text, chunk_id UNINDEXED, course_id UNINDEXED, document_id UNINDEXED);
        CREATE TABLE IF NOT EXISTS conversations (
          id TEXT PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
          user_id INTEGER NOT NULL REFERENCES users(id), title TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
          id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
          role TEXT NOT NULL, content TEXT NOT NULL, citations TEXT NOT NULL DEFAULT '[]',
          attachments TEXT NOT NULL DEFAULT '[]', mode TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS attachments (
          id TEXT PRIMARY KEY, course_id INTEGER NOT NULL REFERENCES courses(id), user_id INTEGER NOT NULL REFERENCES users(id),
          conversation_id TEXT REFERENCES conversations(id) ON DELETE CASCADE,
          name TEXT NOT NULL, path TEXT NOT NULL, mime TEXT NOT NULL, text TEXT NOT NULL, status TEXT NOT NULL, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_events (
          id INTEGER PRIMARY KEY, actor_id INTEGER NOT NULL REFERENCES users(id), action TEXT NOT NULL, target TEXT NOT NULL, created_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_chunks_course ON chunks(course_id,document_id);
        CREATE INDEX IF NOT EXISTS idx_conversations_course ON conversations(course_id,updated_at);
        CREATE INDEX IF NOT EXISTS idx_messages_time ON messages(created_at);
        """)
        if 'document_ids' not in {r['name'] for r in conn.execute('PRAGMA table_info(conversations)')}:
            conn.execute("ALTER TABLE conversations ADD COLUMN document_ids TEXT NOT NULL DEFAULT '[]'")
        if demo_mode():
            if not conn.execute("SELECT 1 FROM users WHERE email=?", (ADMIN_EMAIL,)).fetchone():
                admins = conn.execute("SELECT id,email FROM users WHERE role='admin'").fetchall()
                if len(admins) == 1:
                    previous = admins[0]
                    conn.execute("UPDATE users SET email=?,username=? WHERE id=?", (ADMIN_EMAIL, "manager", previous["id"]))
                    conn.execute("INSERT OR IGNORE INTO memberships(course_id,email,created_at) SELECT course_id,?,created_at FROM memberships WHERE email=?", (ADMIN_EMAIL, previous["email"]))
                    conn.execute("DELETE FROM memberships WHERE email=?", (previous["email"],))
                    conn.execute("DELETE FROM sessions WHERE user_id=?", (previous["id"],))
            for email, username, role in [(ADMIN_EMAIL, "manager", "admin"), ("teacher_demo@sjtu.edu.cn", "陈老师", "teacher"), ("student_demo@sjtu.edu.cn", "同学小叶", "student")]:
                if not conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                    conn.execute("INSERT INTO users(email,username,password,role,created_at) VALUES(?,?,?,?,?)", (email, username, password_hash(DEMO_PASSWORD), role, time.time()))
        elif not conn.execute("SELECT 1 FROM users WHERE email=?", (ADMIN_EMAIL,)).fetchone():
            password = os.getenv("TA_ADMIN_PASSWORD", "")
            if len(password) < 12 or password == DEMO_PASSWORD:
                raise RuntimeError("非演示模式首次启动需要至少12位的 TA_ADMIN_PASSWORD")
            conn.execute("INSERT INTO users(email,username,password,role,created_at) VALUES(?,?,?,?,?)", (ADMIN_EMAIL, "管理员", password_hash(password), "admin", time.time()))
        if not demo_mode():
            for row in conn.execute("SELECT password FROM users"):
                if password_matches(DEMO_PASSWORD, row["password"]):
                    raise RuntimeError("生产模式不能使用演示密码数据库，请使用新的 TA_DATA_DIR")
    if demo_mode():
        seed_courses()
    cleanup()


def seed_courses():
    from .files import add_document
    with connect() as conn:
        if conn.execute("SELECT 1 FROM courses").fetchone():
            return
        teacher = conn.execute("SELECT id FROM users WHERE email='teacher_demo@sjtu.edu.cn'").fetchone()[0]
        now = time.time()
        course = conn.execute("INSERT INTO courses(title,code,description,owner_id,created_at) VALUES(?,?,?,?,?)", ("人工智能导论", "CS1601", "从一个问题出发，理解人工智能的基本方法。", teacher, now)).lastrowid
        conn.execute("INSERT INTO courses(title,code,description,owner_id,created_at) VALUES(?,?,?,?,?)", ("数据科学基础", "CS2501", "用数据探索问题，在实践中建立直觉。", teacher, now))
        conn.execute("INSERT INTO memberships VALUES(?,?,?)", (course, "student_demo@sjtu.edu.cn", now))
        folder = conn.execute("INSERT INTO folders(course_id,name) VALUES(?,?)", (course, "课程讲义")).lastrowid
        nested = conn.execute("INSERT INTO folders(course_id,parent_id,name) VALUES(?,?,?)", (course, folder, "第 02 章 · 机器学习")).lastrowid
    samples = [
        ("课程导览.md", None, "# 人工智能导论 · 课程导览\n\n本课程介绍人工智能、监督学习、神经网络和模型评估。每周阅读讲义并完成一次实践练习。\n\n## 学习建议\n先理解概念，再手工计算简单例子，最后用代码验证。课堂提问可以围绕假设、方法和局限展开。\n\n## 课程约定\n智能体用于辅助理解，不代写作业，不替代独立思考。示例资料由知页项目原创，仅用于原型演示。"),
        ("梯度下降与学习率.md", nested, "# 梯度下降与学习率\n\n## 梯度下降\n梯度下降是一种迭代优化方法。它沿损失函数梯度的反方向更新参数，使损失逐步减小。更新公式为 θ(t+1) = θ(t) − α∇L(θ(t))，其中 α 是学习率。\n\n## 学习率的影响\n学习率过大，可能导致损失震荡甚至发散；学习率过小，收敛速度会变慢。对光滑凸函数且步长合适的情况，梯度下降可逼近全局最优解。神经网络通常是非凸问题，不能保证找到全局最优。\n\n## 一个计算例子\n设 L(w)=w²，初始 w=2，学习率 α=0.1。梯度为 2w=4，更新后 w=2−0.1×4=1.6，损失从 4 降为 2.56。\n\n## 批量与随机方法\n批量梯度下降使用全部训练样本计算梯度；随机梯度下降使用单个样本；小批量梯度下降在二者之间折中。\n\n原创教学示例，不包含真实师生信息。"),
        ("模型评估与过拟合.md", nested, "# 模型评估与过拟合\n\n过拟合是模型过度拟合训练数据及其噪声，导致泛化能力下降的现象。通常表现为训练误差低，而验证误差高。\n\n将数据划分为训练集、验证集和测试集。训练集用于拟合参数，验证集用于选择超参数，测试集用于最终评估。测试集不能参与模型调参，否则会引入数据泄漏。\n\n缓解过拟合可以使用正则化、早停、增加训练数据、数据增强或降低模型复杂度。分类任务可使用准确率、精确率、召回率、F1；类别不平衡时不能只看准确率。"),
        ("实践任务 · 线性回归.md", folder, "# 实践任务 · 线性回归\n\n使用线性回归预测连续数值。模型形式为 y=wx+b，均方误差衡量预测值与真实值的差异。\n\n任务：生成一组模拟数据，划分训练集与测试集，使用梯度下降优化 w 和 b，绘制损失曲线，并讨论学习率对收敛的影响。\n\n提交实验过程、结果解释和独立完成声明。请勿提交真实个人信息。"),
    ]
    for name, folder_id, text in samples:
        add_document(course, folder_id, name, text.encode())


def cleanup():
    cutoff = time.time() - RETENTION
    with connect() as conn:
        expired = [r["path"] for r in conn.execute("SELECT path FROM attachments WHERE created_at<=? OR conversation_id IN (SELECT id FROM conversations WHERE updated_at<=?)", (cutoff, cutoff))]
        conn.execute("DELETE FROM attachments WHERE created_at<=? OR conversation_id IN (SELECT id FROM conversations WHERE updated_at<=?)", (cutoff, cutoff))
        deleted = conn.execute("DELETE FROM messages WHERE created_at<=?", (cutoff,)).rowcount
        if deleted:
            conn.execute("""UPDATE conversations SET title=COALESCE((SELECT substr(content,1,60)
              FROM messages WHERE conversation_id=conversations.id AND role='user' ORDER BY id LIMIT 1),'课程对话')""")
        conn.execute("DELETE FROM conversations WHERE updated_at<=?", (cutoff,))
        conn.execute("DELETE FROM sessions WHERE expires_at<=?", (time.time(),))
        conn.execute("DELETE FROM audit_events WHERE created_at<=?", (cutoff,))
    for path in expired:
        Path(path).unlink(missing_ok=True)


def message_dict(row):
    result = dict(row)
    for key in ("citations", "attachments"):
        result[key] = json.loads(result[key])
    return result
