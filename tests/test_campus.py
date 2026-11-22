import asyncio
import io
import json
import time
import zipfile
from pathlib import Path

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app import db, files, model
from app.main import app, login_attempts


@pytest.fixture
def clients(monkeypatch, tmp_path):
    monkeypatch.setenv('TA_DATA_DIR', str(tmp_path))
    monkeypatch.setenv('TA_DEMO_MODE', 'true')
    monkeypatch.setenv('TA_CHAT_MODE', 'demo')
    monkeypatch.delenv('TA_PUBLIC_ORIGIN', raising=False)
    login_attempts.clear()
    with TestClient(app) as student:
        teacher = TestClient(app)
        admin = TestClient(app)
        for c, email in [(student, 'student_demo@sjtu.edu.cn'), (teacher, 'teacher_demo@sjtu.edu.cn'), (admin, db.ADMIN_EMAIL)]:
            assert c.post('/api/auth/login', json={'email': email, 'password': db.DEMO_PASSWORD}).status_code == 200
        yield student, teacher, admin
        teacher.close()
        admin.close()


def register(client, email='new_student@sjtu.edu.cn', name='新同学'):
    return client.post('/api/auth/register', json={'email': email, 'username': name, 'password': 'NewStudent2026!'})


def test_demo_identities_session_cookie_and_logout(clients):
    student, teacher, admin = clients
    assert [c.get('/api/auth/me').json()['role'] for c in clients] == ['student', 'teacher', 'admin']
    assert admin.get('/api/auth/me').json()['email'] == 'manager@sjtu.edu.cn'
    assert admin.get('/api/auth/me').json()['username'] == 'manager'
    response = student.post('/api/auth/login', json={'email': 'STUDENT_DEMO@SJTU.EDU.CN', 'password': db.DEMO_PASSWORD})
    assert 'HttpOnly' in response.headers['set-cookie']
    assert 'SameSite=lax' in response.headers['set-cookie']
    assert response.headers['cache-control'] == 'no-store'
    assert 'password' not in response.json()
    with db.connect() as conn:
        token = conn.execute('SELECT token FROM sessions LIMIT 1').fetchone()[0]
        assert len(token) == 64
    assert student.post('/api/auth/logout').status_code == 200
    assert student.get('/api/auth/me').status_code == 401


def test_existing_demo_admin_is_renamed_without_losing_owned_data(clients):
    student, teacher, admin = clients
    admin_id = admin.get('/api/auth/me').json()['id']
    course_id = admin.post('/api/courses', json={'title': '管理员演示课程', 'code': 'MANAGER101'}).json()['id']
    with db.connect() as conn:
        conn.execute('UPDATE users SET email=?,username=? WHERE id=?', ('legacy_admin@sjtu.edu.cn', '历史演示管理员', admin_id))
        conn.execute('INSERT INTO memberships VALUES(?,?,?)', (1, 'legacy_admin@sjtu.edu.cn', time.time()))
    db.init_db()
    assert admin.get('/api/auth/me').status_code == 401
    response = admin.post('/api/auth/login', json={'email': 'manager@sjtu.edu.cn', 'password': db.DEMO_PASSWORD})
    assert response.status_code == 200
    assert response.json()['id'] == admin_id
    assert response.json()['username'] == 'manager'
    assert admin.post('/api/auth/login', json={'email': 'legacy_admin@sjtu.edu.cn', 'password': db.DEMO_PASSWORD}).status_code == 401
    with db.connect() as conn:
        assert conn.execute('SELECT owner_id FROM courses WHERE id=?', (course_id,)).fetchone()[0] == admin_id
        assert conn.execute('SELECT 1 FROM memberships WHERE email=?', ('manager@sjtu.edu.cn',)).fetchone()
        assert not conn.execute('SELECT 1 FROM users WHERE email=?', ('legacy_admin@sjtu.edu.cn',)).fetchone()


@pytest.mark.parametrize('email', ['a@gmail.com', 'a@sjtu.edu.cn.evil.org', 'a@mail.sjtu.edu.cn', 'a b@sjtu.edu.cn'])
def test_registration_restricts_email_domain(clients, email):
    assert register(clients[0], email=email).status_code == 422


def test_register_duplicates_and_cannot_self_promote(clients):
    student, _, admin = clients
    assert register(student).status_code == 201
    assert register(student).status_code == 409
    assert register(student, email=db.ADMIN_EMAIL, name='冒用管理员').status_code == 409
    users = admin.get('/api/admin/users').json()
    assert users[-1]['role'] == 'student'
    assert student.patch('/api/admin/users/1/role', json={'role': 'teacher'}).status_code == 403
    assert admin.patch('/api/admin/users/1/role', json={'role': 'student'}).status_code == 422
    assert admin.patch(f"/api/admin/users/{users[-1]['id']}/role", json={'role': 'teacher'}).status_code == 200
    assert student.get('/api/admin/users').status_code == 403


def test_profile_requires_current_password_and_revokes_other_sessions(clients):
    student, _, _ = clients
    another = TestClient(app)
    another.post('/api/auth/login', json={'email': 'student_demo@sjtu.edu.cn', 'password': db.DEMO_PASSWORD})
    body = {'username': '新用户名', 'current_password': 'incorrect', 'new_password': 'ChangedPassword2026!'}
    assert student.patch('/api/auth/me', json=body).status_code == 403
    body['current_password'] = db.DEMO_PASSWORD
    assert student.patch('/api/auth/me', json=body).status_code == 200
    assert another.get('/api/auth/me').status_code == 401
    assert student.get('/api/auth/me').json()['username'] == '新用户名'
    another.close()


def test_course_creation_and_join_approval(clients):
    student, teacher, _ = clients
    assert student.post('/api/courses', json={'title':'越权课程', 'code':'NO'}).status_code == 403
    assert teacher.post('/api/courses', json={'title':'新课程', 'code':'NEW101'}).status_code == 201
    assert teacher.post('/api/courses', json={'title':'重复', 'code':'NEW101'}).status_code == 409
    assert student.get('/api/courses/2/resources').status_code == 403
    assert student.post('/api/courses/2/join').status_code == 200
    requests = teacher.get('/api/courses/2/members').json()['requests']
    assert len(requests) == 1
    assert student.post(f"/api/courses/2/requests/{requests[0]['id']}", json={'approve':True}).status_code == 403
    assert teacher.post(f"/api/courses/2/requests/{requests[0]['id']}", json={'approve':True}).status_code == 200
    assert student.get('/api/courses/2/resources').status_code == 200


def test_rejected_join_can_be_resubmitted_and_pre_enrollment(clients):
    student, teacher, _ = clients
    student.post('/api/courses/2/join')
    request = teacher.get('/api/courses/2/members').json()['requests'][0]
    teacher.post(f"/api/courses/2/requests/{request['id']}", json={'approve': False})
    assert student.get('/api/courses/2/resources').status_code == 403
    assert student.post('/api/courses/2/join').status_code == 200
    result = teacher.post('/api/courses/2/members', json={'emails':['future@sjtu.edu.cn','future@sjtu.edu.cn']})
    assert result.json()['added'] == 1
    assert teacher.post('/api/courses/2/members', json={'emails':['ok@sjtu.edu.cn','bad@gmail.com']}).status_code == 422
    assert not any(m['email']=='ok@sjtu.edu.cn' for m in teacher.get('/api/courses/2/members').json()['members'])
    assert register(student, 'future@sjtu.edu.cn', '未来同学').status_code == 201
    student.post('/api/auth/login', json={'email':'future@sjtu.edu.cn','password':'NewStudent2026!'})
    assert student.get('/api/courses/2/resources').status_code == 200


def test_nested_folder_and_file_permissions(clients):
    student, teacher, _ = clients
    parent = teacher.post('/api/courses/1/folders', json={'name':'实验资料'}).json()['id']
    child = teacher.post('/api/courses/1/folders', json={'name':'嵌套目录','parent_id':parent}).json()['id']
    assert teacher.post('/api/courses/2/folders', json={'name':'非法跨课目录','parent_id':parent}).status_code == 422
    assert student.post('/api/courses/1/folders', json={'name':'越权'}).status_code == 403
    assert student.post('/api/courses/1/documents', files={'file':('x.md', b'data')}).status_code == 403
    result = teacher.post('/api/courses/1/documents', data={'folder_id':child}, files={'file':('../../nested.txt','安全的文本文件内容'.encode())})
    assert result.status_code == 201
    doc = result.json()
    assert doc['name'] == 'nested.txt'
    assert doc['folder_id'] == child
    assert 'path' not in student.get(f"/api/documents/{doc['id']}").json()
    assert student.get(f"/api/documents/{doc['id']}/file").status_code == 200
    assert student.delete(f"/api/documents/{doc['id']}").status_code == 403
    assert teacher.delete(f"/api/documents/{doc['id']}").status_code == 200
    assert student.get(f"/api/documents/{doc['id']}").status_code == 404


def test_search_is_scoped_stateless_and_document_selection_is_checked(clients):
    student, teacher, _ = clients
    private = teacher.post('/api/courses/2/documents', files={'file':('private.md','秘密课程唯一口令百合花'.encode())}).json()['id']
    assert student.get(f'/api/documents/{private}').status_code == 403
    assert student.get(f'/api/documents/{private}/file').status_code == 403
    assert student.post('/api/courses/1/search',json={'query':'梯度下降','document_ids':[private]}).status_code == 403
    result=student.post('/api/courses/1/search',json={'query':'学习率过大会怎样'}).json()['results']
    assert result and all(r['document_id'] != private for r in result)
    assert not student.post('/api/courses/1/search',json={'query':'秘密课程唯一口令百合花'}).json()['results']
    with db.connect() as conn:
        assert not conn.execute("SELECT name FROM sqlite_master WHERE name LIKE 'search_history%'").fetchall()
        assert conn.execute('SELECT COUNT(*) FROM conversations').fetchone()[0] == 0


def test_chat_citations_teacher_read_only_and_student_privacy(clients):
    student, teacher, admin = clients
    result = student.post('/api/courses/1/chat', json={'query':'什么是梯度下降？'}).json()
    cid = result['conversation_id']
    assert result['mode'] == 'demo' and '未调用大模型' in result['answer']
    assert result['citations'] and result['citations'][0]['document_id']
    assert len(student.get(f'/api/conversations/{cid}').json()['messages']) == 2
    assert student.get('/api/courses/1/conversations?review=true').status_code == 403
    assert teacher.get('/api/courses/1/conversations?review=true').json()[0]['id'] == cid
    assert teacher.get(f'/api/conversations/{cid}').json()['read_only']
    assert teacher.post('/api/courses/1/chat', json={'query':'越权续写', 'conversation_id':cid}).status_code == 403
    register(admin, 'other@sjtu.edu.cn', '另一位同学')
    teacher.post('/api/courses/1/members', json={'emails':['other@sjtu.edu.cn']})
    admin.post('/api/auth/login', json={'email':'other@sjtu.edu.cn', 'password':'NewStudent2026!'})
    assert admin.get(f'/api/conversations/{cid}').status_code == 403
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM audit_events WHERE action='review_conversation'").fetchone()[0] == 1


def test_other_teacher_cannot_review_course(clients):
    student, teacher, admin = clients
    cid=student.post('/api/courses/1/chat', json={'query':'梯度下降'}).json()['conversation_id']
    user=register(admin,'other_teacher@sjtu.edu.cn','另一位老师').json()
    admin.patch(f"/api/admin/users/{user['id']}/role",json={'role':'teacher'})
    teacher.post('/api/auth/login',json={'email':'other_teacher@sjtu.edu.cn','password':'NewStudent2026!'})
    assert teacher.get('/api/courses/1/conversations?review=true').status_code == 403
    assert teacher.get(f'/api/conversations/{cid}').status_code == 403


def test_attachment_ownership_and_course_scope(clients):
    student, teacher, _ = clients
    a=student.post('/api/courses/1/attachments',files={'file':('question.txt','附件中的练习问题'.encode())}).json()
    assert teacher.get(f"/api/attachments/{a['id']}/file").status_code == 403
    assert teacher.post('/api/courses/1/chat',json={'query':'附件是什么','attachment_ids':[a['id']]}).status_code == 403
    result=student.post('/api/courses/1/chat',json={'query':'阅读附件','attachment_ids':[a['id']]}).json()
    assert teacher.get(f"/api/attachments/{a['id']}/file").status_code == 200
    assert student.post('/api/courses/1/chat',json={'query':'新会话重复使用','attachment_ids':[a['id']]}).status_code == 403
    assert student.get(f"/api/conversations/{result['conversation_id']}").json()['messages'][0]['attachments'][0]['name']=='question.txt'


def test_image_demo_is_honest_and_unreadable_files_are_rejected(clients):
    student, teacher, _ = clients
    image = b'\x89PNG\r\n\x1a\n' + b'example'
    a=student.post('/api/courses/1/attachments',files={'file':('diagram.png',image)}).json()
    result=student.post('/api/courses/1/chat',json={'query':'图片是什么','attachment_ids':[a['id']]}).json()
    assert '演示模式不识别图像' in result['answer']
    a=student.post('/api/courses/1/attachments',files={'file':('old.doc',b'old office')}).json()
    assert student.post('/api/courses/1/chat',json={'query':'阅读文件','attachment_ids':[a['id']]}).status_code == 422
    assert teacher.post('/api/courses/1/documents',files={'file':('evil.svg',b'<svg/>')}).status_code == 422
    assert teacher.post('/api/courses/1/documents',files={'file':('bad.png',b'not an image')}).status_code == 422


def test_retention_removes_old_messages_in_active_conversation_and_files(clients):
    student, _, _ = clients
    a=student.post('/api/courses/1/attachments',files={'file':('question.md',b'question text')}).json()
    cid=student.post('/api/courses/1/chat',json={'query':'梯度下降','attachment_ids':[a['id']]}).json()['conversation_id']
    old=time.time()-db.RETENTION-1
    with db.connect() as conn:
        path=Path(conn.execute('SELECT path FROM attachments WHERE id=?',(a['id'],)).fetchone()[0])
        conn.execute('UPDATE messages SET created_at=? WHERE role=\'user\'',(old,))
        conn.execute('UPDATE attachments SET created_at=?',(old,))
    result=student.get(f'/api/conversations/{cid}').json()
    assert len(result['messages'])==1
    assert result['title']=='课程对话'
    assert not path.exists()
    with db.connect() as conn:
        conn.execute('UPDATE conversations SET updated_at=?',(old,))
    assert student.get(f'/api/conversations/{cid}').status_code == 404


def test_expiring_conversation_removes_recent_attachment(clients):
    student, _, _ = clients
    a=student.post('/api/courses/1/attachments',files={'file':('a.md',b'hi')}).json()
    cid=student.post('/api/courses/1/chat',json={'query':'question','attachment_ids':[a['id']]}).json()['conversation_id']
    with db.connect() as conn:
        path=Path(conn.execute('SELECT path FROM attachments WHERE id=?',(a['id'],)).fetchone()[0])
        conn.execute('UPDATE conversations SET updated_at=?',(time.time()-db.RETENTION-10,))
    db.cleanup()
    assert not path.exists()
    assert student.get(f'/api/conversations/{cid}').status_code == 404


def test_csrf_and_security_headers(clients):
    student, _, _ = clients
    assert student.post('/api/auth/logout',headers={'Origin':'https://evil.example'}).status_code == 403
    assert student.post('/api/auth/logout',headers={'Sec-Fetch-Site':'cross-site'}).status_code == 403
    response=student.get('/')
    assert response.status_code==200
    assert response.headers['x-content-type-options']=='nosniff'
    assert 'frame-ancestors' in response.headers['content-security-policy']


def test_pdf_original_page_and_scan_status():
    doc=pymupdf.open()
    doc.new_page().insert_text((72,72),'Gradient descent uses learning rate.')
    doc.new_page()
    pages,status=files.parse_file('notes.pdf',doc.tobytes())
    assert status=='indexed' and pages[0][0]==1 and 'PDF 第 1 页'==pages[0][1]
    scan=pymupdf.open();scan.new_page()
    assert files.parse_file('scan.pdf',scan.tobytes())==([], 'needs_ocr')
    with pytest.raises(ValueError):files.parse_file('bad.pdf',b'invalid PDF')


@pytest.mark.parametrize('name,entry,xml',[
    ('notes.docx','word/document.xml','<document><p>课程资料与梯度下降</p></document>'),
    ('slides.pptx','ppt/slides/slide1.xml','<slide><t>学习率与优化</t></slide>'),
    ('table.xlsx','xl/worksheets/sheet1.xml','<worksheet><sheetData><row><c t="inlineStr"><is><t>模型评估</t></is></c><c><v>42</v></c></row></sheetData></worksheet>'),
    ('text.odt','content.xml','<document><p>课程内容</p></document>'),
])
def test_office_formats(name,entry,xml):
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as archive:archive.writestr(entry,xml)
    pages,status=files.parse_file(name,data.getvalue())
    assert status=='indexed' and pages[0][2]


def test_real_model_request_includes_context_and_image_and_filters_false_citations(monkeypatch,tmp_path):
    monkeypatch.setenv('TA_CHAT_MODE','model');monkeypatch.setenv('MODEL_API_KEY','test-secret')
    monkeypatch.setenv('MODEL_BASE_URL','https://model.example/v1');monkeypatch.setenv('MODEL_NAME','text-model');monkeypatch.setenv('VISION_MODEL_NAME','vision-model')
    image=tmp_path/'example.png';image.write_bytes(b'example-image')
    captured={}
    class FakeClient:
        def __init__(self,**kwargs):pass
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
        async def post(self,url,**kwargs):
            captured.update(kwargs)
            return httpx.Response(200,json={'choices':[{'message':{'content':'有依据[1]，伪引用[99]'}}]},request=httpx.Request('POST',url))
    monkeypatch.setattr(model.httpx,'AsyncClient',FakeClient)
    evidence=[{'title':'课程讲义','location':'PDF 第 2 页','text':'梯度下降向负梯度更新。'}]
    result,mode=asyncio.run(model.answer('解释图片',evidence,[],[{'mime':'image/png','path':str(image),'text':'','name':'example.png'}]))
    assert mode=='model' and '[1]' in result and '[99]' not in result
    assert captured['json']['model']=='vision-model'
    assert captured['json']['messages'][-1]['content'][1]['type']=='image_url'
    assert '课程讲义' in captured['json']['messages'][0]['content']


def test_model_failure_does_not_persist_chat(clients,monkeypatch):
    async def fail(*args):raise model.ModelError('模型服务不可用')
    monkeypatch.setattr(model,'answer',fail)
    response=clients[0].post('/api/courses/1/chat',json={'query':'梯度下降'})
    assert response.status_code==503
    assert clients[0].get('/api/courses/1/conversations').json()==[]


def test_selected_image_document_reaches_vision_context_and_scope_is_saved(clients,monkeypatch):
    student,teacher,_=clients
    doc=teacher.post('/api/courses/1/documents',files={'file':('diagram.png',b'\x89PNG\r\n\x1a\nexample')}).json()
    captured=[]
    async def inspect_context(query,evidence,history,attachments):
        captured.extend(attachments)
        return '已收到课程图片（测试响应）','model'
    monkeypatch.setattr(model,'answer',inspect_context)
    response=student.post('/api/courses/1/chat',json={'query':'解释这张课程图片','document_ids':[doc['id']]}).json()
    assert captured[0]['mime']=='image/png'
    result=student.get(f"/api/conversations/{response['conversation_id']}").json()
    assert result['document_ids']==[doc['id']]
    assert result['messages'][0]['attachments']==[]


def test_recent_user_message_replaces_expired_conversation_title(clients):
    student,_,_=clients
    first=student.post('/api/courses/1/chat',json={'query':'敏感的旧问题'}).json()
    cid=first['conversation_id']
    student.post('/api/courses/1/chat',json={'query':'最新的问题','conversation_id':cid})
    with db.connect() as conn:
        conn.execute('UPDATE messages SET created_at=? WHERE id IN (SELECT id FROM messages ORDER BY id LIMIT 2)',(time.time()-db.RETENTION-1,))
    assert student.get(f'/api/conversations/{cid}').json()['title']=='最新的问题'


def test_visual_model_requires_explicit_configuration(monkeypatch,tmp_path):
    monkeypatch.setenv('TA_CHAT_MODE','model')
    monkeypatch.delenv('VISION_MODEL_NAME',raising=False)
    image=tmp_path/'a.png';image.write_bytes(b'example')
    with pytest.raises(model.ModelError,match='VISION_MODEL_NAME'):
        asyncio.run(model.answer('图片',[],[],[{'mime':'image/png','path':str(image),'name':'a.png','text':''}]))


def test_office_container_rejects_excessive_entries():
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as archive:
        for i in range(2001):archive.writestr(f'item{i}.xml','<a/>')
    with pytest.raises(ValueError,match='展开|解压'):
        files.parse_file('many.docx',data.getvalue())


def test_spreadsheet_resolves_shared_strings_instead_of_index_numbers():
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as archive:
        archive.writestr('xl/sharedStrings.xml','<sst><si><t>学习率</t></si><si><t>损失</t></si></sst>')
        archive.writestr('xl/worksheets/sheet1.xml','<worksheet><sheetData><row><c t="s"><v>0</v></c><c t="s"><v>1</v></c><c><v>0.05</v></c></row></sheetData></worksheet>')
    pages,status=files.parse_file('data.xlsx',data.getvalue())
    assert status=='indexed'
    assert pages[0][2]=='学习率\t损失\t0.05'


def test_production_refuses_demo_credentials_and_public_registration(clients,monkeypatch,tmp_path):
    monkeypatch.setenv('TA_DEMO_MODE','false')
    with pytest.raises(RuntimeError,match='演示密码'):db.init_db()
    assert register(clients[0]).status_code==403
    monkeypatch.setenv('TA_DATA_DIR',str(tmp_path/'production'))
    monkeypatch.delenv('TA_ADMIN_PASSWORD',raising=False)
    with pytest.raises(RuntimeError,match='TA_ADMIN_PASSWORD'):db.init_db()
    monkeypatch.setenv('TA_ADMIN_PASSWORD','ProductionExample2026!')
    db.init_db()
    with db.connect() as conn:
        rows=conn.execute('SELECT * FROM users').fetchall()
        assert len(rows)==1 and rows[0]['email']==db.ADMIN_EMAIL and rows[0]['role']=='admin'
