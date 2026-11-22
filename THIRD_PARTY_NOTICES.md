# 第三方依赖说明

本项目保留第三方组件的原许可证；原项目的原创代码授权由项目所有者及参赛团队决定，本说明不擅自为其变更许可证。

| 组件 | 用途 | 授权与说明 |
| --- | --- | --- |
| FastAPI | API与输入验证 | MIT；使用发行包自带许可证 |
| Starlette、Pydantic、AnyIO | Web与验证依赖 | 由FastAPI依赖安装，保留发行包许可证 |
| Uvicorn | ASGI运行服务 | BSD-3-Clause |
| HTTPX | 模型HTTP请求 | BSD-3-Clause |
| PyMuPDF | PDF文字提取 | AGPL-3.0或商业授权，见[官方许可说明](https://pymupdf.readthedocs.io/en/latest/about.html#license) |
| jieba | 中文分词 | MIT |
| python-dotenv | 本地配置读取 | BSD-3-Clause |
| python-multipart | 文件上传解析 | Apache-2.0 |
| pytest | 开发验证 | MIT |
| KaTeX | 前端数学排版 | MIT，见 `web/vendor/katex/LICENSE`；字库保留随附许可证 |
| Playwright | 可选浏览器检查，不是运行时依赖 | Apache-2.0，需单独安装 |

软件包的完整许可证以所安装发行版本为准。比赛原型不包含模型权重或外部API凭证，不替模型服务方授予使用授权。正式分发或商业化前，应核对包括PyMuPDF在内的依赖许可与项目发布方式。
