# 课程助教架构

`app/main.py` 提供同源网页和API，`app/db.py` 处理身份数据与生命周期，`app/files.py` 处理解析及全文检索，`app/model.py` 处理演示摘录和模型服务。`web/` 为不需要前端构建的HTML/CSS/JavaScript，浏览器不保存搜索与聊天内容。

## 数据关系

用户具有管理员、教师或学生身份。课程绑定任课用户；成员以规范化邮箱绑定课程，允许预先录入后注册。入课申请具有待审核、同意或拒绝状态。

文件夹具有课程和父文件夹，文件具有课程和所在文件夹；文本片段保存文档、课程与位置，并在FTS5建立分词索引。所有按文档ID访问的接口会回到课程检查资格，避免通过猜测ID绕过授权。

会话具有课程和发起用户，消息与发送附件关联会话。附件最初仅上传者可见，发送后授课教师可在相应课程中查阅。模型不能直接调用账户或课程管理功能。

## 主要接口

| 功能 | 接口 |
| --- | --- |
| 登录/注册/个人信息 | `/api/auth/login`、`/api/auth/register`、`/api/auth/me` |
| 身份管理 | `/api/admin/users`、`/api/admin/users/{id}/role` |
| 课程/申请 | `/api/courses`、`/api/courses/{id}/join` |
| 名单/审核 | `/api/courses/{id}/members`、`/api/courses/{id}/requests/{id}` |
| 目录/上传 | `/api/courses/{id}/resources`、`/folders`、`/documents` |
| 内容/原文件 | `/api/documents/{id}`、`/api/documents/{id}/file` |
| 搜索/问答 | `/api/courses/{id}/search`、`/api/courses/{id}/chat` |
| 附件 | `/api/courses/{id}/attachments`、`/api/attachments/{id}/file` |
| 会话/查阅 | `/api/courses/{id}/conversations?review=true`、`/api/conversations/{id}` |

完整输入模型见启动后 `/docs`。课程目录可被已登录用户发现，资料内容和会话需入课资格。管理员可管理全部课程，教师仅管理自己的课程。

## 检索和问答

服务器将检索范围固定为当前课程和可选文件集合，使用分词后的FTS5/BM25检索。模型只接收服务器筛选的证据、近期文本和本次附件，密钥留在服务器。返回后过滤无效引用编号；这不是事实正确性的自动证明。

当前没有向量库、OCR、自主外部工具调用或校园同步。演示路径不依赖任何模型API，页面清楚标注摘录模式。真实模型的协议结构已用模拟响应测试，实际效果待持有服务凭证后验证。

## 生命周期

每条消息以创建时间执行7天硬上限；会话以最后一次新消息时间执行7天过期；附件以上传时间执行7天硬上限。后台与认证请求触发清理，所有查询都在清理之后读取。会话访问审计不含消息正文，保留至多7天。

原项目说明保存在 `docs/legacy/`，仅用于保留改造前记录，不代表本版本具备原教材规模或评测结果。
