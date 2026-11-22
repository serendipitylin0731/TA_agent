# 知页 · 课程助教

面向交大师生的网页课程助教原型。教师创建课程、维护嵌套资料目录、录入学生并审批申请；学生在课程内检索、指定文件提问、上传图片或文件、边读边问。回答可回到资料原文，授课教师可只读查看课程会话。消息和附件最多保存7天，检索不保存历史。

这是“交我创”初赛版本。默认是标明“未调用大模型”的摘录演示；真实文本/视觉问答需配置服务。校园统一认证、教务接口及OCR尚未接入。

## 快速运行

Python 3.11以上，无需Git LFS、Node构建或旧教材数据。

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

访问 `http://127.0.0.1:8000`。首次启动创建原创样例课程，数据位于 `storage/`。已有 `.env` 可保留；旧 `DEEPSEEK_*` 配置不会触发新版本模型调用。请按 `.env.example` 添加新的配置，不要把真实密钥提交到Git。

## 三个测试账号

| 身份 | 邮箱 | 密码 |
| --- | --- | --- |
| 管理员 | manager@sjtu.edu.cn | ZhiyeDemo2026! |
| 教师 | teacher_demo@sjtu.edu.cn | ZhiyeDemo2026! |
| 学生 | student_demo@sjtu.edu.cn | ZhiyeDemo2026! |

登录页提供快捷入口。演示注册仅检查交大邮箱格式，不证明邮箱归属。管理员可授予教师身份，用户可在账号设置中修改用户名和密码。修改后的密码不会在重启时被重置。

## 当前能力

- 教师建课、嵌套文件夹、批量文件/文件夹上传、原文件下载与资料删除。
- 邮箱名单批量导入、未注册学生预录入、入课申请及审批。
- 按课程和选定文件执行FTS5/BM25检索，回答显示资料位置与引用。
- PDF、DOCX、PPTX、XLSX、开放文档、文本和代码解析；图片预览及视觉模型输入。
- 阅读器侧栏问答、服务器会话、多轮文本、附件和教学只读查阅。
- 课程权限、密码散列、HttpOnly会话、跨站写入防护和7天清理。

单文件上限20MB。扫描PDF需OCR；旧版Office、音视频和ZIP只存原文件。此原型尚未执行生产压测、真实模型效果评测或正式校园接入。详情见[运行与部署](docs/deployment.md)。

## 初赛材料与代码包

[报名信息](submission/01-报名信息.md)、[智能体设计书](submission/02-智能体设计书.md)、[原型说明与演示路线](submission/03-原型使用与演示.md)可直接阅读。设计书说明背景、场景、架构、技术路线、资源、预期效果与伦理风险。

[使用与演示PDF](submission/03-原型使用与演示.pdf)包含关键界面截图、操作框选和与步骤对应的编号。需要重新生成时执行 `python scripts/build_demo_pdf.py --chrome /path/to/chrome`；更新截图及标注位置时，先运行 `node scripts/browser_check.mjs`。原始截图与标注数据均随源码提供。

```bash
python scripts/build_submission_docs.py
python scripts/package_submission.py
```

生成设计书HTML、DOCX及 `dist/zhiye-campus-ta-source.zip`，后者严格检查小于1GB。代码包采用白名单，排除 `.env`、Git历史、虚拟环境、数据库、用户上传和旧教材。若本机配置浏览器打印，还可生成PDF；本工作区已生成的PDF和截图随包提供。

## 验证

```bash
python -m pytest -q
node --check web/app.js
```

可选真实浏览器检查：另行安装Playwright与Chromium后执行 `node scripts/browser_check.mjs`。可通过 `TA_PLAYWRIGHT_PATH` 和 `TA_CHROME_PATH` 指向已有安装，检查会自动启动临时服务、使用隔离数据并退出。验证结果见[评测记录](docs/evaluation.md)。

## 真实模型与校园部署

将 `TA_CHAT_MODE=model`，设置 `MODEL_API_KEY`、`MODEL_BASE_URL`、`MODEL_NAME` 后重启；图片输入另设 `VISION_MODEL_NAME`。密钥仅在服务器使用。校园统一认证、课程与名单的申请项见[校园接入契约](docs/campus-integration.md)。

生产需新数据目录、`TA_DEMO_MODE=false`、至少12位的 `TA_ADMIN_PASSWORD`、HTTPS与Secure Cookie；生产模式关闭公开注册，并拒绝演示密码数据库。管理员核实身份后可用 `python -m scripts.manage_user` 建立本地账号。详细限制见部署说明。

## 仓库与来源

本次从静态中学教材库改为高校课程平台，已清理约7.06GiB旧教材运行文件。改造前README及说明保存在 `docs/legacy/`，其中的113册覆盖率和旧评测不适用于本版本。新项目不再依赖旧教材或LFS。

保留的第三方前端文件及许可证见[第三方说明](THIRD_PARTY_NOTICES.md)。演示课程资料由项目原创，不包含真实师生信息。
