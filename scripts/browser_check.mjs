// Optional browser QA. Install Playwright separately, or set TA_PLAYWRIGHT_PATH.
import {createRequire} from 'node:module';
import {spawn} from 'node:child_process';
import {mkdtemp, mkdir, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';
import net from 'node:net';
import {fileURLToPath} from 'node:url';

const require=createRequire(import.meta.url);
const {chromium}=require(process.env.TA_PLAYWRIGHT_PATH||'playwright');
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const runtime=await mkdtemp(path.join(tmpdir(),'zhiye-browser-'));
const output=path.join(root,'submission','screenshots');
await mkdir(output,{recursive:true});
const port=await new Promise(resolve=>{const server=net.createServer();server.listen(0,'127.0.0.1',()=>{const p=server.address().port;server.close(()=>resolve(p));});});
const origin=`http://127.0.0.1:${port}`;
const server=spawn(process.env.TA_PYTHON||path.join(root,'.venv','bin','python'),['-m','uvicorn','app.main:app','--host','127.0.0.1','--port',String(port)],{cwd:root,env:{...process.env,TA_DATA_DIR:runtime,TA_DEMO_MODE:'true',TA_CHAT_MODE:'demo',TA_PUBLIC_ORIGIN:origin,TA_SECURE_COOKIE:'false'},stdio:['ignore','pipe','pipe']});
let log='';server.stderr.on('data',chunk=>{log+=chunk.toString();});
let browser;
const errors=[];
const annotations={};
try{
  let ready=false;
  for(let attempt=0;attempt<60;attempt++){
    try{if((await fetch(`${origin}/api/status`)).ok){ready=true;break;}}catch{}
    await new Promise(resolve=>setTimeout(resolve,150));
  }
  if(!ready)throw new Error(`Server failed to start: ${log}`);
  browser=await chromium.launch({headless:true,executablePath:process.env.TA_CHROME_PATH||undefined});
  const page=await browser.newPage({viewport:{width:1440,height:1100},deviceScaleFactor:1});
  page.on('pageerror',error=>errors.push(error.message));
  const shot=async(name,marks=[],contextSelectors=[])=>{
    await page.locator('#toast').evaluate(el=>{el.style.transition='none';el.classList.remove('show');});
    const captured=[];
    for(const {selector,step,label} of marks){
      const box=await page.locator(selector).first().boundingBox();
      if(!box)throw new Error(`Missing annotation target: ${selector}`);
      captured.push({step,label,...box});
    }
    const context=[];
    for(const selector of contextSelectors){
      const box=await page.locator(selector).first().boundingBox();
      if(!box)throw new Error(`Missing screenshot context: ${selector}`);
      context.push(box);
    }
    const png=await page.screenshot({path:path.join(output,`${name}.png`),fullPage:true});
    const width=png.readUInt32BE(16),height=png.readUInt32BE(20);
    for(const box of captured){if(box.x+box.width<0||box.y+box.height<0||box.x>width||box.y>height)throw new Error(`Annotation outside screenshot: ${name} ${box.step}`);}
    let crop={x:0,y:0,width,height};
    if(captured.length){
      const boxes=[...captured,...context];
      const padding=Math.max(36,(Math.max(...boxes.map(b=>b.x+b.width))-Math.min(...boxes.map(b=>b.x)))*.035);
      const x=Math.max(0,Math.min(...boxes.map(b=>b.x))-padding);
      const y=Math.max(0,Math.min(...boxes.map(b=>b.y))-padding);
      crop={x,y,width:Math.min(width,Math.max(...boxes.map(b=>b.x+b.width))+padding)-x,height:Math.min(height,Math.max(...boxes.map(b=>b.y+b.height))+padding)-y};
    }
    annotations[`${name}.png`]={width,height,crop,marks:captured};
  };
  const check=async(condition,label)=>{if(!await condition())throw new Error(label);};
  const fits=()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth);
  const logout=async()=>{await page.locator('[data-action="profile"]').click();await page.locator('#logout-button').click();await page.locator('[data-demo="student"]').waitFor();};
  await page.goto(origin);
  await page.locator('[data-demo="student"]').waitFor();
  await shot('01-login',[
    {selector:'[data-demo="student"]',step:'1',label:'学生快捷登录'},
    {selector:'[data-demo="teacher"]',step:'7',label:'切换教师账号'},
    {selector:'[data-demo="admin"]',step:'10',label:'切换管理员账号'},
  ]);
  await page.locator('[data-demo="student"]').click();
  await page.locator('#start-chat').waitFor();
  await check(fits,'Desktop dashboard overflows');
  await shot('02-student-home',[
    {selector:'#course-select',step:'1',label:'确认当前课程'},
    {selector:'[data-question]',step:'2',label:'点击示例问题'},
    {selector:'[data-action="search"]',step:'5',label:'搜索课程资料'},
    {selector:'[data-nav="discover"]',step:'6',label:'发现其他课程'},
  ],['.hero','.question-starters']);
  await page.locator('[data-question]').first().click();
  await page.locator('.citations button').first().waitFor();
  await page.locator('.citations button').first().scrollIntoViewIfNeeded();
  await shot('03-chat-citations',[
    {selector:'.citations button',step:'2',label:'点击引用核对原文'},
    {selector:'#choose-scope',step:'4A',label:'选择问答资料范围'},
    {selector:'#attach-button',step:'4B',label:'上传图片或文件'},
    {selector:'.send-button',step:'4C',label:'发送问题'},
  ],['.chat-room']);
  await page.locator('.citations button').first().click();
  await page.locator('.reader').waitFor();
  await page.locator('.reader #chat-query').fill('解释学习率与梯度下降的关系');
  await page.locator('.reader #chat-query').press('Enter');
  await page.locator('.reader .assistant').waitFor();
  await shot('04-reading-chat',[
    {selector:'.reader-document pre',step:'3A',label:'阅读资料原文'},
    {selector:'.reader #chat-query',step:'3B',label:'围绕当前文件提问'},
    {selector:'#close-reader',step:'3C',label:'关闭后返回问答'},
  ],['.reader-chat-title']);
  await page.locator('#close-reader').click();
  await page.locator('[data-nav="resources"]').click();
  await page.locator('.file-row').first().waitFor();
  await shot('05-course-library');
  await page.locator('[data-action="search"]').click();
  await page.locator('#search-form input').fill('学习率');
  await page.locator('#search-form button').click();
  await page.locator('.search-result').first().waitFor();
  await page.locator('#close-modal').click();
  await page.locator('[data-nav="discover"]').click();
  await shot('11-student-discover',[
    {selector:'[data-enter="2"]',step:'6',label:'申请加入课程'},
  ],['.page-heading','.course-grid']);
  await page.locator('[data-enter="2"]').click();
  await page.waitForFunction(()=>document.querySelector('[data-enter="2"]')?.disabled);
  await logout();
  await page.locator('[data-demo="teacher"]').click();
  await page.locator('#start-chat').waitFor();
  await page.locator('[data-nav="review"]').click();
  await page.locator('[data-review-conversation]').first().waitFor();
  await shot('06-teacher-conversations',[
    {selector:'[data-nav="review"]',step:'9A',label:'打开教学会话'},
    {selector:'[data-review-conversation]',step:'9B',label:'点击会话只读查阅'},
  ],['.page-heading']);
  await page.locator('[data-review-conversation]').first().click();
  await page.locator('.review-notice').waitFor();
  await check(async()=>await page.locator('#chat-form').count()===0,'Teacher can edit student conversation');
  await page.locator('#course-select').selectOption('2');
  await page.locator('#start-chat').waitFor();
  await page.locator('[data-nav="members"]').click();
  await page.locator('[data-review-request][data-approve="true"]').waitFor();
  await shot('12-teacher-members',[
    {selector:'#import-members',step:'7A',label:'批量录入学生邮箱'},
    {selector:'[data-review-request][data-approve="true"]',step:'7B',label:'同意入课申请'},
    {selector:'[data-review-request][data-approve="false"]',step:'7C',label:'拒绝入课申请'},
  ],['#members-content .panel']);
  await page.locator('[data-review-request][data-approve="true"]').click();
  await page.waitForFunction(()=>document.querySelector('#members-content')?.textContent.includes('student_demo@sjtu.edu.cn')&&!document.querySelector('[data-review-request]'));
  await page.locator('#course-select').selectOption('1');
  await page.locator('#start-chat').waitFor();
  await page.locator('[data-nav="resources"]').click();
  await shot('10-teacher-library',[
    {selector:'#new-folder',step:'8A',label:'创建嵌套文件夹'},
    {selector:'#upload-directory',step:'8B',label:'保留结构上传文件夹'},
    {selector:'#upload-documents',step:'8C',label:'批量上传资料'},
    {selector:'.folder-tree',step:'8D',label:'选择资料所在目录'},
  ],['.page-heading','.file-row']);
  await logout();
  await page.locator('[data-demo="admin"]').click();
  await page.locator('[data-nav="admin"]').click();
  await page.locator('[data-role-user]').first().waitFor();
  await check(async()=>await page.locator('#admin-content').textContent().then(text=>text.includes('manager@sjtu.edu.cn')),'Administrator demo account is not manager');
  await shot('07-admin-roles',[
    {selector:'[data-nav="admin"]',step:'10A',label:'打开身份管理'},
    {selector:'[data-role-user]',step:'10B',label:'设置教师或学生身份'},
  ],['.page-heading','#admin-content']);
  await logout();
  await page.setViewportSize({width:390,height:844});
  await page.locator('[data-demo="student"]').click();
  await page.locator('#start-chat').waitFor();
  await check(fits,'Mobile dashboard overflows');
  await shot('08-mobile-home');
  await page.locator('#start-chat').click();
  await check(fits,'Mobile chat overflows');
  await shot('09-mobile-chat');
  await writeFile(path.join(output,'guide-annotations.json'),JSON.stringify(annotations,null,2)+'\n');
  if(errors.length)throw new Error(`Browser errors: ${errors.join('; ')}`);
  console.log(JSON.stringify({result:'passed',checks:['student login','cited chat','reading chat','course files','search','join request','teacher review','approval','admin roles','mobile overflow'],screenshots:output},null,2));
}finally{
  if(browser)await browser.close();
  server.kill('SIGTERM');
  await new Promise(resolve=>{if(server.exitCode!==null)resolve();else{server.once('exit',resolve);setTimeout(()=>{server.kill('SIGKILL');resolve();},3000).unref();}});
  await rm(runtime,{recursive:true,force:true});
}
