# 运行、模型与生产接入

## 本地演示

使用Python 3.11以上，安装 `requirements.txt`，从 `.env.example` 建立配置并运行 `uvicorn app.main:app`。运行数据位于 `TA_DATA_DIR`，默认 `storage/`，启动自动生成原创样例。旧项目 `.env` 中的 `DEEPSEEK_*` 不再启用模型；本版本使用新的 `MODEL_*`，避免无意消耗原服务额度。

`TA_CHAT_MODE=demo` 为摘录演示，`model` 为真实模型。密钥从服务器环境读取，不会经状态接口或网页发送给客户端。视觉地址或密钥为空时继承文本模型配置，视觉模型名必须明确指定。

## 初步生产配置

生产仍需校园认证、网关与运维完善，不能直接将默认演示库对公网开放。

```dotenv
TA_DEMO_MODE=false
TA_CHAT_MODE=model
TA_DATA_DIR=/srv/zhiye/private-data
TA_SECURE_COOKIE=true
TA_PUBLIC_ORIGIN=https://your-approved-domain.example
TA_ADMIN_PASSWORD=请替换为至少12位的随机私密口令
MODEL_BASE_URL=由服务方提供
MODEL_NAME=由服务方提供
MODEL_API_KEY=由服务方提供
```

必须使用全新数据目录；生产启动会拒绝演示账号密码，关闭自助注册。首次创建 `manager@sjtu.edu.cn` 管理员，并使用配置的私密口令。管理员本地核实用户身份后，可通过 `python -m scripts.manage_user --email ... --username ... --role student` 创建账号，密码交互输入，不经命令行传递。该脚本不能替代真实邮箱验证或校园认证。

部署到受学校批准的Linux主机，使用单个Uvicorn进程服务初期试点，SQLite与上传目录使用持久卷和适当文件权限。反向代理配置TLS、受信Host、请求体上限、上传连接超时及访问频率限制。设置规范化 `TA_PUBLIC_ORIGIN`，校准代理转发头和Secure Cookie。跨站写请求会被后端拒绝。

原型的登录频控和模型请求锁在单进程内。多进程部署须改用共享限流/锁，并评估SQLite写入负载；更多课程可迁移到PostgreSQL与对象存储。当前没有完整并发压测结果。

## 保留期

消息、附件和访问审计最多保留7天，空闲7天的会话删除。认证请求前清理，后台每小时清理，启动补清理。也可执行 `python -m scripts.cleanup`，供外部定时器调用。查看不会刷新会话时间。

源文件属于教师维护的课程资料，不跟随聊天的7天周期删除。学生发送的独立附件按上传时间过期。课程资料被教师删除后，已保存回答中的引用文本会随对应消息最多保留7天；原文件链接可能不可用。

不记录搜索历史；部署时也应避免在反向代理、请求追踪或模型日志中记录请求正文。备份、WAL、存储快照和第三方模型的保留策略需要独立设置，不能因应用已删记录就推定所有副本已消失。

## 格式与限制

| 输入 | 当前处理 |
| --- | --- |
| PDF | 提取文字并记录PDF页序；扫描件提示OCR；最多1500页 |
| DOCX/PPTX/XLSX、ODT/ODS/ODP | 限制展开体积的XML解析，PPTX记录幻灯片位置 |
| TXT/MD/CSV/JSON/HTML/Notebook/代码等 | UTF-8优先，兼容GB18030；HTML按文本处理，不作为可执行网页返回 |
| PNG/JPEG/WebP | 预览、附件与指定资料的视觉模型输入；不自动OCR或建文字索引 |
| DOC/PPT/XLS、音视频、ZIP | 原文件存储下载；不支持直接语义问答 |

每文件20MB；Office展开总大小40MB、最多2000条目；单文件提取至多60万字符。每条问答最多4个附件、20份选定资料；图片合计最多4张、20MB。应在生产网关进一步设置用户与课程总配额、病毒扫描及解析隔离。原型没有音视频转录、嵌入对象理解或Office版式还原。
