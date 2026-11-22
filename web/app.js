const $ = (s, root = document) => root.querySelector(s);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icons = {
  home:'<path d="m3 10 9-7 9 7v10H3Z"/><path d="M9 20v-7h6v7"/>',
  book:'<path d="M3 4c4-1 7 0 9 2 2-2 5-3 9-2v15c-4-1-7 0-9 2-2-2-5-3-9-2Z"/><path d="M12 6v15"/>',
  chat:'<path d="M20 15a3 3 0 0 1-3 3H8l-5 3V6a3 3 0 0 1 3-3h11a3 3 0 0 1 3 3Z"/><path d="M7 8h9M7 12h6"/>',
  search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  users:'<circle cx="9" cy="7" r="3"/><path d="M3 21v-3a6 6 0 0 1 12 0v3M16 4a3 3 0 0 1 0 6M18 15a5 5 0 0 1 3 5"/>',
  folder:'<path d="M3 6h7l2 3h9v11H3Z"/>',
  file:'<path d="M5 3h9l5 5v13H5Z"/><path d="M14 3v6h5M9 13h6M9 17h4"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  upload:'<path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/>',
  send:'<path d="m21 3-7 18-4-8-8-3Z"/><path d="m10 13 11-10"/>',
  attach:'<path d="m8 13 6-6a3 3 0 0 1 4 4l-8 8a5 5 0 0 1-7-7l9-9"/>',
  close:'<path d="m6 6 12 12M6 18 18 6"/>',
  check:'<path d="m5 12 4 4L19 6"/>',
  clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  shield:'<path d="m12 3 8 3v7c0 4-8 8-8 8s-8-4-8-8V6Z"/><path d="m8 12 3 3 5-6"/>',
  settings:'<path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3"/><circle cx="16" cy="17" r="3"/>',
  logout:'<path d="M10 4H4v16h6M9 12h12m-4-4 4 4-4 4"/>',
  chevron:'<path d="m9 5 7 7-7 7"/>',
  spark:'<path d="m12 3 3 6 6 3-6 3-3 6-3-6-6-3 6-3Z"/>',
  download:'<path d="M12 3v13m-5-5 5 5 5-5M4 17v4h16v-4"/>',
  trash:'<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/>',
  menu:'<path d="M3 6h18M3 12h18M3 18h18"/>',
};
const icon = name => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || icons.file}</svg>`;
const state = {user:null,status:{},courses:[],course:null,view:'home',resources:{folders:[],documents:[]},conversations:[],messages:[],conversation:null,attachments:[],draft:'',uploading:false,scope:[],folder:null,reader:null,busy:false,review:false};
const roles = {admin:'管理员',teacher:'教师',student:'学生'};
const statusNames = {indexed:'可检索',needs_ocr:'待 OCR',image:'图片 · 未索引',stored_only:'仅原文件'};
const date = value => new Date(value * 1000).toLocaleDateString('zh-CN',{month:'2-digit',day:'2-digit'});
const bytes = n => n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`;
let toastTimer;
function toast(text){ $('#toast').textContent = text; $('#toast').classList.add('show'); clearTimeout(toastTimer); toastTimer=setTimeout(()=>$('#toast').classList.remove('show'),4500); }
async function api(path, options={}){
  const settings={credentials:'same-origin',...options};
  if(settings.body && !(settings.body instanceof FormData)){ settings.headers={'Content-Type':'application/json',...settings.headers}; settings.body=JSON.stringify(settings.body); }
  const response=await fetch(`/api${path}`,settings);
  const data=await response.json().catch(()=>({}));
  if(!response.ok){
    if(response.status===401 && state.user){state.user=null; renderLogin();}
    const detail=Array.isArray(data.detail) ? data.detail.map(e=>e.msg).join('；') : data.detail;
    throw new Error(detail || `请求失败 (${response.status})`);
  }
  return data;
}
function brand(){return '<img src="/brand.svg" alt="知页"><div><b>知页<span>课程助教</span></b><small>ZHIYE · CAMPUS AI</small></div>';}
function renderLogin(register=false){
  $('#app').innerHTML=`<main class="login"><section class="login-story"><a class="brand" href="/">${brand()}</a><div class="story-copy"><span class="eyebrow">与知识相遇，让思考发生</span><h1>每一个问题，<br>都值得翻开<br><em>新的一页。</em></h1><p>你的课程资料，你的专属助教。<br>从有据可循的解答，到真正理解的那一刻。</p></div><div class="story-art"><div class="orbit"></div><div class="art-paper"><span>KNOWLEDGE, CONNECTED.</span><b>从提问<br>走向理解</b><div class="paper-line"></div><div class="paper-line short"></div><div class="paper-math">∇L(θ) &nbsp; · &nbsp; 学习不止于答案</div></div><div class="art-badge">${icon('spark')} 让知识彼此连接</div></div><footer>上海交通大学 · 校园教学场景原型</footer></section><section class="login-form"><div class="login-box"><span class="pill">${state.status.demo_mode?'初赛演示 · 本地身份':'课程学习平台'}</span><h2>${register?'开启你的学习空间':'欢迎回到知页'}</h2><p class="muted">${register?'使用交大邮箱创建学生账号':'使用交大邮箱，连接你的课程与知识'}</p><form id="login-form">${register?'<label>用户名<input name="username" minlength="2" maxlength="32" required placeholder="你希望大家如何称呼你"></label>':''}<label>交大邮箱<input name="email" type="email" required autocomplete="username" placeholder="username@sjtu.edu.cn" value="${!register&&state.status.demo_mode?'student_demo@sjtu.edu.cn':''}"></label><label>密码<input name="password" type="password" required minlength="${register?10:1}" maxlength="128" autocomplete="${register?'new-password':'current-password'}" placeholder="${register?'至少10位字符':'请输入密码'}" value="${!register&&state.status.demo_mode?'ZhiyeDemo2026!':''}"></label><p class="form-error" id="login-error" role="alert"></p><button class="primary wide" type="submit">${register?'创建账号':'进入学习空间'}</button></form>${state.status.demo_mode?`<div class="login-switch">${register?'已有账号？':'第一次来到知页？'}<button class="text-button" id="switch-login">${register?'返回登录':'注册学生账号'}</button></div><div class="demo-accounts"><span>快速体验不同身份</span><div>${[['student','学生'],['teacher','教师'],['admin','管理员']].map(([r,n])=>`<button data-demo="${r}">${icon(r==='admin'?'shield':r==='teacher'?'book':'users')}${n}</button>`).join('')}</div><small>测试密码：ZhiyeDemo2026!</small></div><p class="login-notice">演示注册仅校验邮箱格式，不代表已验证校园身份。</p>`:'<p class="login-notice">请使用管理员提供的账号。校园统一认证尚未接入。</p>'}</div></section></main>`;
  $('#login-form').onsubmit=async event=>{
    event.preventDefault(); const button=$('button[type=submit]',event.target); button.disabled=true;
    const body=Object.fromEntries(new FormData(event.target));
    try{if(register) await api('/auth/register',{method:'POST',body}); state.user=await api('/auth/login',{method:'POST',body:{email:body.email,password:body.password}}); await loadCourses(); render();}catch(e){$('#login-error').textContent=e.message;}finally{button.disabled=false;}
  };
  $('#switch-login')?.addEventListener('click',()=>renderLogin(!register));
  document.querySelectorAll('[data-demo]').forEach(button=>button.onclick=async()=>{
    const email=button.dataset.demo==='admin'?'serendipity_lin@sjtu.edu.cn':`${button.dataset.demo}_demo@sjtu.edu.cn`;
    try{button.disabled=true; state.user=await api('/auth/login',{method:'POST',body:{email,password:'ZhiyeDemo2026!'}}); await loadCourses(); render();}catch(e){toast(e.message);button.disabled=false;}
  });
}
async function loadCourses(){
  state.courses=await api('/courses');
  state.course=state.courses.find(c=>c.id===state.course?.id&&c.can_access)||state.courses.find(c=>c.can_access)||null;
  await loadCourse();
}
async function loadCourse(){
  state.folder=null; state.draft=''; state.messages=[]; state.conversation=null;state.attachments=[];state.scope=[];state.reader=null;state.review=false;
  if(state.course){[state.resources,state.conversations]=await Promise.all([api(`/courses/${state.course.id}/resources`),api(`/courses/${state.course.id}/conversations`)]);}else{state.resources={folders:[],documents:[]};state.conversations=[];}
}
function navButton(view,label,name){return `<button class="nav-item ${state.view===view?'active':''}" data-nav="${view}">${icon(name)}${label}${view==='resources'?`<span class="count">${state.resources.documents.length}</span>`:''}</button>`;}
function render(){
  if(!state.user){renderLogin();return;}
  const canManage=state.course?.can_manage;
  $('#app').innerHTML=`<div class="shell"><aside class="sidebar"><a class="brand" href="/">${brand()}</a><div class="workspace-switch"><span class="course-avatar">${icon('book')}</span><div><small>当前课程</small><select id="course-select" aria-label="切换课程">${state.courses.filter(c=>c.can_access).map(c=>`<option value="${c.id}" ${c.id===state.course?.id?'selected':''}>${esc(c.title)}</option>`).join('')||'<option>尚未加入课程</option>'}</select></div></div><nav aria-label="主导航">${navButton('home','学习空间','home')}${navButton('chat','知页问答','spark')}${navButton('resources','课程资料','folder')}<div class="nav-label">课程协作</div>${navButton('discover','发现课程','book')}${canManage?navButton('members','学生与申请','users')+navButton('review','教学会话','chat'):''}${state.user.role==='admin'?navButton('admin','身份管理','shield'):''}${state.user.role!=='student'?navButton('integrations','校园接入','settings'):''}</nav><div class="recent"><div class="nav-label">最近的对话<button class="icon-button" data-action="new-chat" aria-label="新建对话">${icon('plus')}</button></div>${state.conversations.slice(0,5).map(c=>`<button class="recent-item" data-conversation="${esc(c.id)}">${icon('chat')}<span>${esc(c.title)}</span></button>`).join('')||'<p class="muted small">从一个好问题开始。</p>'}</div><div class="sidebar-bottom"><div class="privacy-mini">${icon('shield')}<span>课程内可见 · 对话保留至多7天</span></div><button class="user-profile" data-action="profile"><span class="avatar">${esc(state.user.username.slice(-2))}</span><span><b>${esc(state.user.username)}</b><small>${roles[state.user.role]}</small></span>${icon('settings')}</button></div></aside><div class="main-shell"><header class="topbar"><button class="icon-button mobile-menu" data-action="menu" aria-label="展开导航">${icon('menu')}</button><div class="breadcrumb">我的学习空间<span>/</span><b>${esc(state.course?.title||'课程中心')}</b></div><div class="top-actions"><span class="term">2026 — 2027 · 秋季学期</span><button class="global-search" data-action="search">${icon('search')}搜索课程资料<kbd>⌘ K</kbd></button><span class="avatar small-avatar">${esc(state.user.username.slice(-1))}</span></div></header><main class="main-content" id="main-content"></main><footer class="page-footer"><span>知页 · 让知识有据可循</span><span>${state.status.chat_mode==='demo'?'演示模式 · 未调用大模型':'模型回答请结合原文核验'}</span></footer></div></div>`;
  bindShell(); renderView();
}
function bindShell(){
  document.querySelectorAll('[data-nav]').forEach(b=>b.onclick=()=>navigate(b.dataset.nav));
  document.querySelectorAll('[data-conversation]').forEach(b=>b.onclick=()=>openConversation(b.dataset.conversation));
  $('#course-select').onchange=async event=>{if(state.busy||state.uploading){event.target.value=state.course.id;toast('请等待当前操作完成');return;}try{state.course=state.courses.find(c=>c.id===Number(event.target.value));await loadCourse();state.view='home';render();}catch(e){toast(e.message);}};
  document.querySelectorAll('[data-action]').forEach(b=>b.onclick=()=>({search:searchDialog,profile:profileDialog,'new-chat':newChat,menu:()=>$('.sidebar').classList.toggle('mobile-open')}[b.dataset.action]?.()));
}
function navigate(view){
  if(state.busy||state.uploading){toast('请等待当前操作完成');return;}
  if(['chat','resources','members','review'].includes(view)&&!state.course){toast('请先申请加入课程');view='discover';}
  if(view==='chat'&&state.review){state.messages=[];state.conversation=null;state.review=false;}
  state.view=view;state.reader=null;render();
}
function newChat(){if(state.busy||state.uploading)return;state.draft='';state.messages=[];state.conversation=null;state.scope=[];state.attachments=[];state.review=false;navigate('chat');}
function pageHeading(eyebrow,title,description,actions=''){return `<div class="page-heading"><div><span class="eyebrow">${eyebrow}</span><h1>${title}</h1><p class="muted">${description}</p></div><div class="heading-actions">${actions}</div></div>`;}
function renderMath(root){if(window.renderMathInElement)root.querySelectorAll('.message-content').forEach(el=>window.renderMathInElement(el,{throwOnError:false,trust:false}));}
function renderView(){
  const main=$('#main-content');
  ({home:renderHome,chat:renderChat,resources:renderResources,discover:renderDiscover,members:renderMembers,review:renderReview,admin:renderAdmin,integrations:renderIntegrations}[state.view]||renderHome)(main);renderMath(main);
}
function documentCard(d){return `<button class="document-card" data-document="${d.id}"><span class="file-tile ${d.name.endsWith('.pdf')?'pdf':''}">${icon('file')}<small>${esc(d.name.split('.').pop().toUpperCase())}</small></span><b>${esc(d.name.replace(/\.[^.]+$/,''))}</b><span>${esc(statusNames[d.status])}<i>·</i>${bytes(d.size)}</span><small>更新于 ${date(d.created_at)} ${icon('chevron')}</small></button>`;}
function renderHome(main){
  main.innerHTML=`<div class="welcome-row"><div><span class="eyebrow">YOUR LEARNING SPACE</span><h1>${esc(state.user.username)}，今天想探索什么？</h1><p class="muted">让零散的知识，成为理解的起点。</p></div><span class="pill subtle">${icon('book')}${esc(state.course?.code||'课程中心')}</span></div><section class="hero"><div class="hero-copy"><span class="hero-tag">${icon('spark')} 你的课程，专属的 AI 助教</span><h2>让每一个问题，<br>都有据可循。</h2><p>连接讲义、课件与笔记，<br>在课程资料里找到答案，也找到思路。</p><button class="primary" id="start-chat">${icon('chat')}开启一次探索</button><span class="hero-footnote">回答附带原文引用 · 支持图片与文件提问</span></div><div class="hero-visual" aria-hidden="true"><div class="visual-orbit orbit-one"></div><div class="visual-orbit orbit-two"></div><div class="floating-tag tag-top">${icon('check')}来源清晰，思路更清晰</div><div class="knowledge-paper"><span>COURSE NOTES <b>02</b></span><div class="paper-title">知识，从此连接。</div><div class="paper-line"></div><div class="paper-line short"></div><div class="graph"><svg viewBox="0 0 240 100"><path d="M10 8v80h220" fill="none" stroke="#d3dbe4"/><path d="M20 18C65 15 60 75 111 74s45-15 108-17" fill="none" stroke="#a62d3d" stroke-width="3"/><circle cx="111" cy="74" r="5" fill="#a62d3d"/><path d="M111 74v-44" stroke="#a62d3d" stroke-dasharray="3 4"/></svg></div><small>θ(t+1) = θ(t) − α∇L(θ(t))</small></div><div class="floating-tag tag-bottom">${icon('book')}从一页资料，到一个答案</div></div></section><div class="overview-stats"><div>${icon('folder')}<span><b>${state.resources.documents.length}<small> 份</small></b><span>课程资料，随时查阅</span></span></div><div>${icon('chat')}<span><b>${state.conversations.length}<small> 次</small></b><span>属于你的学习对话</span></span></div><div>${icon('shield')}<span><b>7<small> 天</small></b><span>对话保留上限</span></span></div></div><div class="home-lower"><section class="home-documents"><div class="section-title"><h2>从课程资料开始</h2><button class="text-button" id="all-resources">查看全部 ${icon('chevron')}</button></div><div class="document-grid">${state.resources.documents.slice(0,3).map(documentCard).join('')||'<div class="empty">课程资料正在等待教师上传。</div>'}</div></section><section class="question-starters"><div class="section-title"><h2>试着问一问</h2><span class="tiny-label">灵感起点</span></div>${['学习率过大为什么会导致震荡？','如何区分过拟合和欠拟合？','帮我理解梯度下降的更新过程'].map((q,i)=>`<button data-question="${esc(q)}"><span class="question-number">0${i+1}</span><span>${q}</span>${icon('plus')}</button>`).join('')}<p>${icon('spark')} 好问题，让理解再进一步。</p></section></div>`;
  $('#start-chat').onclick=newChat;$('#all-resources').onclick=()=>navigate('resources');
  bindDocuments(main);main.querySelectorAll('[data-question]').forEach(b=>b.onclick=()=>{newChat();sendMessage(b.dataset.question);});
}
function bindDocuments(root){root.querySelectorAll('[data-document]').forEach(b=>b.onclick=()=>openDocument(Number(b.dataset.document),Number(b.dataset.page)||null));}
function renderDiscover(main){
  main.innerHTML=pageHeading('COURSE EXPLORER','把课堂延伸到这里','发现课程，申请加入，开始你的专属学习旅程。',state.user.role!=='student'?`<button class="primary" id="create-course">${icon('plus')}创建课程</button>`:'')+`<div class="course-grid">${state.courses.map((c,i)=>`<article class="course-card"><div class="course-banner color-${i%3}">${icon('book')}<span>${esc(c.code)}</span></div><div class="course-body"><span class="tiny-label">${esc(c.teacher)} · 课程空间</span><h2>${esc(c.title)}</h2><p>${esc(c.description||'在课程资料中连接知识与问题。')}</p><div class="course-meta">${c.document_count} 份资料<span>${c.student_count} 位同学</span></div><button class="${c.can_access?'secondary':'primary'} wide" data-enter="${c.id}" ${!c.can_access&&c.request_status==='pending'?'disabled':''}>${c.can_access?'进入课程':c.request_status==='pending'?'申请待审核':c.request_status==='rejected'?'重新申请加入':'申请加入课程'}</button></div></article>`).join('')||'<div class="empty">还没有课程。教师可以创建第一个课程。</div>'}</div>`;
  $('#create-course')?.addEventListener('click',createCourseDialog);
  main.querySelectorAll('[data-enter]').forEach(b=>b.onclick=async()=>{const course=state.courses.find(c=>c.id===Number(b.dataset.enter));try{if(course.can_access){state.course=course;await loadCourse();navigate('home');}else{await api(`/courses/${course.id}/join`,{method:'POST'});await loadCourses();render();toast('申请已提交，等待教师审核');}}catch(e){toast(e.message);}});
}
function folderPath(id){const result=[];let current=state.resources.folders.find(f=>f.id===id);while(current){result.unshift(current.name);current=state.resources.folders.find(f=>f.id===current.parent_id);}return result.join(' / ');}
function folderTree(parent=null,depth=0){return state.resources.folders.filter(f=>f.parent_id===parent).map(f=>`<button class="folder-item ${state.folder===f.id?'selected':''}" data-folder="${f.id}" style="padding-left:${16+depth*16}px">${icon('folder')}${esc(f.name)}</button>${folderTree(f.id,depth+1)}`).join('');}
function renderResources(main){
  if(!state.course)return;
  const docs=state.folder===null?state.resources.documents:state.resources.documents.filter(d=>d.folder_id===state.folder);
  main.innerHTML=pageHeading('COURSE LIBRARY','把知识放在触手可及的地方','保留资料的组织方式，让每一份内容都能被找到。',state.course.can_manage?`<button class="secondary" id="new-folder">${icon('plus')}新建文件夹</button><button class="secondary" id="upload-directory">上传文件夹</button><button class="primary" id="upload-documents">${icon('upload')}上传资料</button>`:'')+`<section class="library"><aside class="folder-tree"><span class="nav-label">资料目录</span><button class="folder-item ${state.folder===null?'selected':''}" data-folder="all">${icon('book')}全部资料<span>${state.resources.documents.length}</span></button>${folderTree()}</aside><div class="file-list"><div class="file-list-head"><b>${state.folder===null?'全部资料':esc(folderPath(state.folder))}</b><span>${docs.length} 份文件</span></div><div class="file-table"><div class="file-table-header"><span>文件名称</span><span>索引状态</span><span>大小</span><span>更新日期</span><span></span></div>${docs.map(d=>`<div class="file-row"><button data-document="${d.id}">${icon('file')}<span><b>${esc(d.name)}</b><small>${esc(folderPath(d.folder_id)||'课程根目录')}</small></span></button><span class="status-badge ${d.status==='indexed'?'green':''}">${esc(statusNames[d.status])}</span><span class="muted">${bytes(d.size)}</span><span class="muted">${date(d.created_at)}</span><div><a class="icon-button" href="/api/documents/${d.id}/file?download=true" aria-label="下载 ${esc(d.name)}">${icon('download')}</a>${state.course.can_manage?`<button class="icon-button danger-text" data-delete="${d.id}" aria-label="删除 ${esc(d.name)}">${icon('trash')}</button>`:''}</div></div>`).join('')||'<div class="empty">这个位置还没有资料。</div>'}</div><div class="library-note">${icon('shield')}仅课程成员可访问。带文字层的 PDF、Office 与文本可检索；扫描件需要 OCR。</div></div></section><input type="file" id="document-input" multiple hidden><input type="file" id="directory-input" webkitdirectory multiple hidden>`;
  main.querySelectorAll('[data-folder]').forEach(b=>b.onclick=()=>{state.folder=b.dataset.folder==='all'?null:Number(b.dataset.folder);renderResources(main);});bindDocuments(main);
  $('#new-folder')?.addEventListener('click',createFolderDialog);
  $('#upload-documents')?.addEventListener('click',()=>$('#document-input').click());$('#upload-directory')?.addEventListener('click',()=>$('#directory-input').click());
  $('#document-input').onchange=e=>uploadDocuments([...e.target.files],false);$('#directory-input').onchange=e=>uploadDocuments([...e.target.files],true);
  main.querySelectorAll('[data-delete]').forEach(b=>b.onclick=()=>confirmDialog('删除这份资料？','删除后将同时移除原文件和检索索引。已有对话中的文字引用保留至消息过期。',async()=>{await api(`/documents/${b.dataset.delete}`,{method:'DELETE'});await refreshResources();renderResources(main);}));
}
async function refreshResources(){state.resources=await api(`/courses/${state.course.id}/resources`);}
async function uploadDocuments(selected,directory){
  if(!selected.length)return;const courseId=state.course.id;const rootFolder=state.folder;const paths=new Map([['',rootFolder]]);const errors=[];let success=0;
  toast(`正在上传 ${selected.length} 份资料…`);
  for(const file of selected){
    try{
      let folderId=rootFolder;
      if(directory){const parts=file.webkitRelativePath.split('/').slice(0,-1);let path='';for(const part of parts){const parent=path;path=path?`${path}/${part}`:part;if(!paths.has(path)){const existing=state.resources.folders.find(f=>f.name===part&&f.parent_id===paths.get(parent));paths.set(path,existing?.id||(await api(`/courses/${courseId}/folders`,{method:'POST',body:{name:part,parent_id:paths.get(parent)}})).id);}folderId=paths.get(path);}}
      const form=new FormData();form.append('file',file);if(folderId!==null)form.append('folder_id',folderId);await api(`/courses/${courseId}/documents`,{method:'POST',body:form});success++;
    }catch(e){errors.push(`${file.name}：${e.message}`);}
  }
  if(state.course?.id===courseId){await refreshResources();renderView();}
  if(errors.length)dialog('上传结果',`<p>成功 ${success} 份，失败 ${errors.length} 份。</p><div class="upload-errors">${errors.map(e=>`<p>${esc(e)}</p>`).join('')}</div>`);else toast(`已上传 ${success} 份资料`);
}
function messagesHTML(){return state.messages.map(m=>`<article class="message ${m.role}"><span class="message-avatar">${m.role==='user'?esc(state.review?'问':state.user.username.slice(-1)):icon('spark')}</span><div class="message-body"><div class="message-label">${m.role==='user'?'提问':'知页'}${m.mode==='demo'?'<span>演示摘录</span>':''}</div><div class="message-content">${esc(m.content)}</div>${(m.attachments||[]).map(a=>`<a class="attachment-chip" href="/api/attachments/${esc(a.id)}/file" target="_blank" rel="noopener">${icon('attach')}${esc(a.name)}</a>`).join('')}${m.citations?.length?`<div class="citations"><span>课程资料依据</span>${m.citations.map(c=>`<button data-document="${c.document_id}" data-page="${c.page||''}"><b>${c.number}</b><span>${esc(c.title)}<small>${esc(c.location)}</small></span>${icon('book')}</button>`).join('')}</div>`:''}</div></article>`).join('');}
function composerHTML(){return `<div class="composer-wrap">${state.review?'<div class="review-notice">'+icon('shield')+'教学查阅模式 · 只读访问，已记录访问事件</div>':`<form class="composer" id="chat-form"><div class="scope-row"><button type="button" id="choose-scope">${icon('folder')}${state.scope.length?`指定 ${state.scope.length} 份资料`:'全部课程资料'}</button>${state.scope.length?'<button type="button" id="clear-scope">清除范围</button>':''}<span>${state.status.chat_mode==='demo'?'演示模式':'课程知识问答'}</span></div><textarea id="chat-query" placeholder="说说你的问题，也可以附上图片或文件…" required maxlength="4000" rows="2" ${state.busy?'disabled':''} aria-label="输入问题">${esc(state.draft)}</textarea><div class="pending-attachments">${state.attachments.map(a=>`<span>${icon('attach')}${esc(a.name)}<button type="button" data-remove-attachment="${esc(a.id)}" aria-label="移除附件">×</button></span>`).join('')}</div><div class="composer-actions"><button type="button" class="icon-button" id="attach-button" aria-label="上传图片或文件" ${state.busy?'disabled':''}>${icon('attach')}</button><span>Enter 发送 · Shift + Enter 换行</span><button class="send-button" type="submit" ${state.busy?'disabled':''} aria-label="发送问题">${state.busy?'<span class="spinner"></span>':icon('send')}</button></div><input type="file" id="attachment-input" multiple hidden></form><p class="chat-privacy">${icon('shield')}本课程教师可查看全部对话及附件，保存至多7天。${state.status.chat_mode==='demo'?'当前回答为资料摘录。':'所选资料与附件将发送至已配置的模型服务。'}</p>`}</div>`;}
function renderChat(main){
  if(!state.course)return;
  main.innerHTML=`<div class="chat-page">${pageHeading('ASK WITH CONTEXT',state.review?'教学会话查阅':'带着问题，翻开新一页',state.review?'仅供课程教学辅导使用，请尊重学生隐私。':'从课程资料出发，每一步理解都有依据。',`<button class="secondary" id="reset-chat">${icon('plus')}新建对话</button>`)}<div class="chat-layout"><section class="chat-room"><div class="messages" id="messages">${state.messages.length?messagesHTML():`<div class="chat-empty"><span class="assistant-symbol">${icon('spark')}</span><h2>你好，我是知页。</h2><p>一个概念、一页讲义、一道难题，<br>我们一起从资料里寻找线索。</p><div>${['什么是梯度下降？','过拟合有哪些表现？'].map(q=>`<button data-question="${q}">${q}${icon('plus')}</button>`).join('')}</div></div>`}${state.busy?'<div class="thinking"><span class="spinner"></span>正在整理课程资料…</div>':''}</div>${composerHTML()}</section><aside class="chat-context"><span class="eyebrow">CONTEXT MATTERS</span><h3>答案，来自你的课程</h3><div class="context-course">${icon('book')}<b>${esc(state.course.title)}</b><small>${esc(state.course.code)}</small></div><p class="muted">${state.scope.length?`当前已选择 ${state.scope.length} 份资料，问答仅检索此范围。`:`当前可检索 ${state.resources.documents.filter(d=>d.status==='indexed').length} 份课程资料。`}</p><h4>课程资料</h4>${state.resources.documents.slice(0,5).map(d=>`<button class="context-file" data-document="${d.id}">${icon('file')}<span>${esc(d.name)}</span></button>`).join('')}<div class="context-note">${icon('shield')}<b>让辅导有边界</b><p>不确定时核对原文；答案用于辅助学习。教师可查看课程内对话，记录最多保存7天。</p></div></aside></div></div>`;
  $('#reset-chat').onclick=newChat;bindChat(main);bindDocuments(main);
  main.querySelectorAll('[data-question]').forEach(b=>b.onclick=()=>sendMessage(b.dataset.question));
  $('#messages').scrollTop=$('#messages').scrollHeight;
}
function bindChat(root){
  $('#chat-form',root)?.addEventListener('submit',e=>{e.preventDefault();const value=$('#chat-query',root).value.trim();if(value)sendMessage(value);});
  $('#chat-query',root)?.addEventListener('input',e=>{state.draft=e.target.value;});
  $('#chat-query',root)?.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('#chat-form',root).requestSubmit();}});
  $('#attach-button',root)?.addEventListener('click',()=>$('#attachment-input',root).click());
  $('#attachment-input',root)?.addEventListener('change',async event=>{state.uploading=true;try{for(const f of [...event.target.files]){if(state.attachments.length>=4){toast('每条消息最多4个附件');break;}try{const form=new FormData();form.append('file',f);const a=await api(`/courses/${state.course.id}/attachments`,{method:'POST',body:form});state.attachments.push(a);}catch(e){toast(e.message);}}}finally{state.uploading=false;refreshChat();}});
  $('#choose-scope',root)?.addEventListener('click',scopeDialog);
  $('#clear-scope',root)?.addEventListener('click',()=>{state.scope=[];refreshChat();});
  root.querySelectorAll('[data-remove-attachment]').forEach(b=>b.onclick=()=>{state.attachments=state.attachments.filter(a=>a.id!==b.dataset.removeAttachment);refreshChat();});
}
function refreshChat(){if(state.reader)renderReader();else renderView();}
async function sendMessage(query){
  if(state.busy||state.uploading||!state.course)return;
  const savedAttachments=[...state.attachments];const draftMessage={role:'user',content:query,attachments:savedAttachments};
  state.messages.push(draftMessage);state.busy=true;refreshChat();
  try{
    const result=await api(`/courses/${state.course.id}/chat`,{method:'POST',body:{query,conversation_id:state.conversation,document_ids:state.scope,attachment_ids:savedAttachments.map(a=>a.id)}});
    state.conversation=result.conversation_id;state.attachments=[];state.draft='';state.messages.push({role:'assistant',content:result.answer,citations:result.citations,mode:result.mode});
    state.conversations=await api(`/courses/${state.course.id}/conversations`);
  }catch(e){state.messages=state.messages.filter(m=>m!==draftMessage);state.draft=query;toast(e.message);}finally{state.busy=false;if(state.reader)renderReader();else render();}
}
async function openConversation(id){if(state.busy||state.uploading)return;state.draft='';try{const result=await api(`/conversations/${id}`);state.messages=result.messages;state.conversation=id;state.review=result.read_only;state.attachments=[];state.scope=result.document_ids||[];state.reader=null;state.view='chat';render();}catch(e){toast(e.message);}}
async function openDocument(id,page=null){
  if(state.busy||state.uploading){toast('请等待当前操作完成');return;}
  try{const doc=await api(`/documents/${id}`);state.reader={...doc,page};state.draft='';state.messages=[];state.conversation=null;state.attachments=[];state.review=false;state.scope=[id];renderReader();}catch(e){toast(e.message);}
}
function renderReader(){
  const doc=state.reader;if(!doc)return;
  const ext=doc.name.split('.').pop().toLowerCase();
  const preview=ext==='pdf'?`<iframe src="/api/documents/${doc.id}/file${doc.page?`#page=${doc.page}`:''}" title="${esc(doc.name)}"></iframe>`:['png','jpg','jpeg','webp'].includes(ext)?`<img class="reader-image" src="/api/documents/${doc.id}/file" alt="${esc(doc.name)}">`:doc.text?`<pre>${esc(doc.text)}</pre>`:`<div class="empty">${icon('file')}<h3>此文件提供原文件下载</h3><p>当前状态：${esc(statusNames[doc.status])}。${doc.status==='needs_ocr'?'扫描件需完成OCR后才能检索。':''}</p></div>`;
  $('#overlay').innerHTML=`<div class="reader-backdrop"><section class="reader"><header><div>${icon('file')}<b>${esc(doc.name)}</b><span class="status-badge">${esc(statusNames[doc.status])}</span></div><div><a class="secondary" href="/api/documents/${doc.id}/file?download=true">${icon('download')}下载</a><button class="icon-button" id="close-reader" aria-label="关闭阅读器">${icon('close')}</button></div></header><div class="reader-layout"><div class="reader-document">${preview}</div><aside class="reader-chat"><div class="reader-chat-title">${icon('spark')}边读边问<span>限定当前文件</span></div><div class="messages" id="reader-messages">${state.messages.length?messagesHTML():'<div class="reader-chat-empty"><b>这一页，有什么想问的？</b><p>从文件内容出发，厘清每一个知识点。</p></div>'}${state.busy?'<div class="thinking">正在整理回答…</div>':''}</div>${composerHTML()}</aside></div></section></div>`;
  $('#close-reader').onclick=()=>{if(state.busy||state.uploading){toast('请等待当前操作完成');return;}state.reader=null;$('#overlay').innerHTML='';render();};bindChat($('.reader-chat'));
  $('.reader-chat').querySelectorAll('[data-document]').forEach(b=>b.onclick=()=>toast(`引用位置：${doc.name}`));
  $('#choose-scope')?.setAttribute('disabled','');$('#clear-scope')?.remove();
  renderMath($('.reader-chat'));$('#reader-messages').scrollTop=$('#reader-messages').scrollHeight;
}
async function renderMembers(main){
  main.innerHTML=pageHeading('TEACHING TOGETHER','让每一位同学加入课堂','通过交大邮箱批量邀请，或审核学生的入课申请。',`<button class="primary" id="import-members">${icon('plus')}录入学生</button>`)+ '<div id="members-content" class="loading">正在加载成员…</div>';
  $('#import-members').onclick=memberDialog;
  try{const result=await api(`/courses/${state.course.id}/members`);if(state.view!=='members')return;
    $('#members-content').innerHTML=`<section class="panel"><div class="section-title"><h2>待审核申请</h2><span class="pill">${result.requests.length}</span></div>${result.requests.map(r=>`<div class="member-row"><span class="avatar">${esc(r.username.slice(-1))}</span><span><b>${esc(r.username)}</b><small>${esc(r.email)}</small></span><button class="secondary" data-review-request="${r.id}" data-approve="false">拒绝</button><button class="primary" data-review-request="${r.id}" data-approve="true">同意加入</button></div>`).join('')||'<p class="empty compact">所有申请已处理，课堂准备就绪。</p>'}</section><section class="panel"><div class="section-title"><h2>课程成员</h2><span class="muted">${result.members.length} 位同学</span></div>${result.members.map(m=>`<div class="member-row"><span class="avatar">${esc((m.username||'待注册').slice(-1))}</span><span><b>${esc(m.username||'已预录入 · 待注册')}</b><small>${esc(m.email)}</small></span><span class="status-badge green">已加入</span></div>`).join('')||'<p class="empty compact">录入学生邮箱，开始课程协作。</p>'}</section>`;
    main.querySelectorAll('[data-review-request]').forEach(b=>b.onclick=async()=>{try{await api(`/courses/${state.course.id}/requests/${b.dataset.reviewRequest}`,{method:'POST',body:{approve:b.dataset.approve==='true'}});renderMembers(main);toast('申请已处理');}catch(e){toast(e.message);}});
  }catch(e){toast(e.message);}
}
async function renderReview(main){
  main.innerHTML=pageHeading('TEACHING INSIGHTS','在对话中，看见学习的过程','仅查看你负责课程的对话；内容及附件至多保存7天。')+'<section class="panel" id="review-content">正在加载会话…</section>';
  try{const rows=await api(`/courses/${state.course.id}/conversations?review=true`);if(state.view!=='review')return;$('#review-content').innerHTML=rows.length?rows.map(r=>`<button class="review-row" data-review-conversation="${esc(r.id)}"><span class="avatar">${esc(r.username.slice(-1))}</span><span><b>${esc(r.title)}</b><small>${esc(r.username)} · ${esc(r.email)}</small></span><span>${r.message_count} 条消息</span><span>${date(r.updated_at)}</span>${icon('chevron')}</button>`).join(''):'<div class="empty">课程里还没有学习对话。学生开始提问后，会话会显示在这里。</div>';main.querySelectorAll('[data-review-conversation]').forEach(b=>b.onclick=()=>openConversation(b.dataset.reviewConversation));}catch(e){toast(e.message);}
}
async function renderAdmin(main){
  main.innerHTML=pageHeading('IDENTITY & ACCESS','合适的身份，清晰的权限','由管理员授予教师身份，教学资料按课程授权访问。')+'<section class="panel" id="admin-content">正在加载用户…</section>';
  try{const rows=await api('/admin/users');if(state.view!=='admin')return;$('#admin-content').innerHTML=rows.map(u=>`<div class="member-row"><span class="avatar">${esc(u.username.slice(-1))}</span><span><b>${esc(u.username)}</b><small>${esc(u.email)}</small></span>${u.role==='admin'?'<span class="pill">默认管理员</span>':`<select aria-label="${esc(u.username)}的身份" data-role-user="${u.id}"><option value="student" ${u.role==='student'?'selected':''}>学生</option><option value="teacher" ${u.role==='teacher'?'selected':''}>教师</option></select>`}</div>`).join('');main.querySelectorAll('[data-role-user]').forEach(s=>s.onchange=async()=>{try{await api(`/admin/users/${s.dataset.roleUser}/role`,{method:'PATCH',body:{role:s.value}});toast('身份已更新');}catch(e){toast(e.message);renderAdmin(main);}});}catch(e){toast(e.message);}
}
function renderIntegrations(main){
  main.innerHTML=pageHeading('CAMPUS CONNECTIONS','让课程融入校园','先用现有资料开展教学，再按授权接入校园服务。')+`<div class="integration-grid"><section class="panel">${icon('users')}<span class="status-badge">待对接</span><h2>校园身份与选课名单</h2><p>当前演示使用本地账号，尚未对接 jAccount 或校园教务系统。你可以先批量录入学生邮箱。</p><button class="secondary" id="integration-import">录入学生邮箱</button><small>接入契约：docs/campus-integration.md</small></section><section class="panel">${icon('spark')}<span class="status-badge ${state.status.model_configured?'green':''}">${state.status.chat_mode==='demo'?'演示摘录模式':state.status.model_configured?'已配置模型':'待配置模型'}</span><h2>大模型与多模态</h2><p>支持兼容 Chat Completions 协议的服务。图像理解需要单独配置支持图片输入的视觉模型。</p><div class="config-labels"><code>MODEL_BASE_URL</code><code>MODEL_NAME</code><code>VISION_MODEL_NAME</code></div><small>密钥只在服务器环境中配置。</small></section></div>`;
  $('#integration-import').onclick=()=>{if(state.course?.can_manage)memberDialog();else toast('请先创建或选择自己负责的课程');};
}
function dialog(title,body,onSubmit){
  $('#overlay').innerHTML=`<div class="modal-backdrop"><section class="modal" role="dialog" aria-modal="true" aria-label="${esc(title)}"><header><h2>${title}</h2><button class="icon-button" id="close-modal" aria-label="关闭">${icon('close')}</button></header>${onSubmit?'<form id="modal-form">':''}${body}${onSubmit?'<p class="form-error" id="modal-error" role="alert"></p><div class="modal-actions"><button type="button" class="secondary" id="cancel-modal">取消</button><button type="submit" class="primary">确认</button></div></form>':''}</section></div>`;
  const close=()=>{$('#overlay').innerHTML='';};$('#close-modal').onclick=close;$('#cancel-modal')?.addEventListener('click',close);
  if(onSubmit)$('#modal-form').onsubmit=async e=>{e.preventDefault();const b=$('button[type=submit]',e.target);b.disabled=true;try{await onSubmit(new FormData(e.target));close();}catch(error){$('#modal-error').textContent=error.message;b.disabled=false;}};
  $('input,textarea,button', $('.modal'))?.focus();
}
function confirmDialog(title,body,callback){dialog(title,`<p>${esc(body)}</p>`,callback);}
function createCourseDialog(){dialog('创建你的课程','<label>课程名称<input name="title" required minlength="2" maxlength="80" placeholder="例如：高等数学"></label><label>课程编号<input name="code" required minlength="2" maxlength="30" pattern="[A-Za-z0-9_-]+" placeholder="例如：MA1201"></label><label>课程介绍<textarea name="description" maxlength="500" placeholder="简单介绍这门课程"></textarea></label>',async data=>{const result=await api('/courses',{method:'POST',body:Object.fromEntries(data)});state.courses=await api('/courses');state.course=state.courses.find(c=>c.id===result.id);await loadCourse();state.view='resources';render();toast('课程已创建，可以开始上传资料');});}
function createFolderDialog(){dialog('新建文件夹',`<p class="muted">位置：${esc(folderPath(state.folder)||'课程根目录')}</p><label>文件夹名称<input name="name" required maxlength="80" placeholder="例如：第 03 章 · 神经网络"></label>`,async data=>{await api(`/courses/${state.course.id}/folders`,{method:'POST',body:{name:data.get('name'),parent_id:state.folder}});await refreshResources();renderView();});}
function memberDialog(){dialog('通过邮箱录入学生','<p class="muted">支持空格、逗号或换行分隔。未注册邮箱会预先获得本课程的入课资格。</p><label>学生邮箱<textarea rows="7" name="emails" required placeholder="student1@sjtu.edu.cn&#10;student2@sjtu.edu.cn"></textarea></label>',async data=>{const emails=data.get('emails').split(/[\s,;，；]+/).filter(Boolean);const result=await api(`/courses/${state.course.id}/members`,{method:'POST',body:{emails}});toast(`新增 ${result.added} 个课程成员`);if(state.view==='members')renderMembers($('#main-content'));});}
function scopeDialog(){
  const selectedBefore=state.reader;
  dialog('选择本次提问的资料范围',`<p class="muted">不选文件时检索全部课程资料，最多选择20份。</p><div class="scope-options">${state.resources.documents.map(d=>`<label><input type="checkbox" name="doc" value="${d.id}" ${state.scope.includes(d.id)?'checked':''}>${icon('file')}${esc(d.name)}</label>`).join('')}</div>`,async data=>{state.scope=data.getAll('doc').map(Number);if(state.scope.length>20)throw new Error('最多选择20份资料');});
  const form=$('#modal-form');const handler=form.onsubmit;form.onsubmit=async e=>{await handler(e);if(!$('#modal-form')){if(selectedBefore)renderReader();else renderView();}};
}
function profileDialog(){if(state.busy||state.uploading)return;dialog('你的账号',`<p class="muted">${esc(state.user.email)} · ${roles[state.user.role]}</p><label>用户名<input name="username" value="${esc(state.user.username)}" required minlength="2" maxlength="32"></label><label>当前密码<input name="current_password" type="password" required autocomplete="current-password"></label><label>新密码（留空则不修改）<input name="new_password" type="password" minlength="10" maxlength="128" autocomplete="new-password"></label><button type="button" class="text-button danger-text" id="logout-button">退出登录</button>`,async data=>{state.user=await api('/auth/me',{method:'PATCH',body:Object.fromEntries(data)});render();toast('账号信息已更新');});$('#logout-button').onclick=async()=>{await api('/auth/logout',{method:'POST'});$('#overlay').innerHTML='';state.user=null;state.course=null;state.view='home';renderLogin();};}
function searchDialog(){
  if(state.busy||state.uploading)return;
  if(!state.course){toast('请先加入课程');return;}
  dialog('搜索课程资料',`<form id="search-form" class="search-form"><input name="query" required maxlength="1000" placeholder="在 ${esc(state.course.title)} 中搜索关键词" aria-label="搜索关键词"><button class="primary" type="submit">搜索</button></form><div id="search-results"><p class="empty compact">检索记录不会保存。</p></div>`);
  $('#search-form').onsubmit=async e=>{e.preventDefault();try{const result=await api(`/courses/${state.course.id}/search`,{method:'POST',body:{query:new FormData(e.target).get('query')}});if(!$('#search-results'))return;$('#search-results').innerHTML=result.results.length?result.results.map(r=>`<button class="search-result" data-document="${r.document_id}"><b>${esc(r.title)} · ${esc(r.location)}</b><p>${esc(r.text.slice(0,230))}</p></button>`).join(''):'<p class="empty compact">没有命中资料，试试其他关键词。</p>';bindDocuments($('#search-results'));}catch(error){toast(error.message);}};
}
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='k'&&state.user){e.preventDefault();searchDialog();}if(e.key==='Escape'&&!state.busy){if(state.reader){state.reader=null;render();}$('#overlay').innerHTML='';}});
async function start(){try{state.status=await api('/status');try{state.user=await api('/auth/me');}catch{/* An anonymous visitor starts at the login page. */}if(state.user){await loadCourses();render();}else renderLogin();}catch(e){$('#app').innerHTML=`<div class="boot"><h2>暂时无法连接知页</h2><p>${esc(e.message)}</p><p>请确认后端服务已启动，然后刷新页面。</p></div>`;}}
start();
