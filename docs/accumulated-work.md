# 微信相关成果总目录

这个仓库用来持续积累此前做过的微信相关代码、技能、示例和工作方法。维护者确认这些工具此前在本机实际使用可用。模型是否重新下载成功、某次联网是否超时，不阻止已有成果入库；运行依赖另行准备。公开整理版的检查记录见 [本地使用与发布复核](verification-status.md)。

## 已归档的成果

“整理”表示将已有一次性脚本移除私人常量、改为显式参数，或按已有方法重新实现。不是把重新实现说成历史原件逐字复制。

| 历史工作 | 仓库入口 | 保存形式 |
|---|---|---|
| 本地聊天读取与分片索引 | [`wechat_local_reader/`](../wechat_local_reader/) | 已有读取核心快照，认证页面、已提交 WAL、稳定分页与只读查询 |
| 本地阅读器的助手用法 | [`skills/wechat-local-reader/`](../skills/wechat-local-reader/SKILL.md) | 补齐已有阅读器技能，配套命令参考，明确仅代码读取 |
| 完整会话分页导出 | [`tools/export_chat.py`](../tools/export_chat.py) | 固定快照、翻页至结束的连接脚本 |
| 保留原始转发 XML 的导出 | [`tools/export_raw.py`](../tools/export_raw.py) | 从既有原始消息导出脚本整理，保留来源与时间边界 |
| 消息类型与转发归属整理 | [`tools/normalize.py`](../tools/normalize.py)、[`tools/read_forwarded.py`](../tools/read_forwarded.py) | 旧格式解析与展开工具 |
| 改稿、约稿、补充反馈与上下文核对 | [`tools/editorial_workspace.py`](../tools/editorial_workspace.py)、[操作流程](editorial-workflow.md) | 从已有检索和交付方法整理，含证据、人工决定与素材清单 |
| 微信招聘资料提取与离线打包 | [`legacy/internships/`](../legacy/internships/) | 保留三个旧版脚本及其数据格式要求 |
| 私聊与群聊词频 | [`tools/chat_words.py`](../tools/chat_words.py) | 中文分词、私人词典入口及重复转发排除 |
| 竖版与方版聊天词云 | [`tools/wordcloud_portrait.py`](../tools/wordcloud_portrait.py)、[`tools/wordcloud_square.py`](../tools/wordcloud_square.py) | 从两套既有版式整理参数化工具 |
| 可复用词云技能 | [`skills/chat-wordcloud/`](../skills/chat-wordcloud/SKILL.md) | 完整技能、脚本、词典、停用词及样式资源 |
| 图片 DAT、缩略图与 HEVC 首帧恢复 | [`tools/media_images.py`](../tools/media_images.py) | 通用重整；显式输入文件和已持有密钥 |
| 按会话定位媒体资源候选 | [`tools/media_resources.py`](../tools/media_resources.py) | 从媒体库查询脚本整理，明确候选不等于已恢复附件 |
| 图片 OCR 与置信度 | [`tools/ocr.swift`](../tools/ocr.swift) | 合并既有本地 OCR 功能与错误定位 |
| 人像抠图 | [`tools/cutout.swift`](../tools/cutout.swift) | 已有 macOS 人像分割脚本 |
| 微信语音 SILK 解码 | [`tools/decode_voice.py`](../tools/decode_voice.py) | 已有音频解码脚本参数化 |
| 本地 MLX 语音识别与续跑 | [`tools/transcribe_audio.py`](../tools/transcribe_audio.py) | 从既有转写流程整理，模型另备 |
| macOS 原生语音能力检查 | [`tools/speech_capabilities.swift`](../tools/speech_capabilities.swift) | 补齐既有检查脚本，输出语言能力 JSON，不申请权限或读取音频 |
| 聊天描述统计与离线阅读页 | [`tools/chat_report.py`](../tools/chat_report.py) | 从既有私人报告提炼通用统计与检索，不包含私人解释性结论 |
| 从聊天提取文章与材料链接 | [`tools/extract_links.py`](../tools/extract_links.py) | 链接去重、转发归属和原文定位 |
| 公众号原文与配图离线保存 | [`tools/article_archive.py`](../tools/article_archive.py) | 从已有原版保存工作流重写，不复制第三方后台下载器 |
| 公众号作品署名核对与目录 | [`tools/article_evidence.py`](../tools/article_evidence.py) | 从既有作品归档和转载证据核对方法整理；显式本地 HTML、哈希、上下文与原文链接候选 |
| 已保存公众号／微信读书列表整理 | [`tools/article_index.py`](../tools/article_index.py) | JSON、嵌套列表和 HTML 链接，保留 URL 变体与来源；没有登录和网络采集 |
| 资料副本与多来源归档 | [`tools/collect_artifacts.py`](../tools/collect_artifacts.py) | SHA-256 内容去重、原始位置与版本保留；只复制显式输入 |
| 文章入口二维码 | [`tools/make_qr.swift`](../tools/make_qr.swift) | 已有归档辅助脚本整理，拒绝覆盖 |
| 公众号双图底板与手账拼贴 | [`tools/photo_panels.py`](../tools/photo_panels.py)、[`tools/photo_scrapbook.py`](../tools/photo_scrapbook.py) | v0.5.0 补齐制作代码；此前只有方法概述 |
| 照片／人物封面与分层源文件 | [`tools/editorial_cover.py`](../tools/editorial_cover.py)、[`tools/layered_psd.py`](../tools/layered_psd.py) | 原模板参数化，输出横方双版式、PSD 和可编辑文字 SVG |
| 压缩文本字节帧补查 | [`tools/recover_text_frames.py`](../tools/recover_text_frames.py) | 既有只读补查功能，严格标记待核实候选 |
| 猫猫拳原生微信小程序 | [`examples/miniapp-catwhack/`](../examples/miniapp-catwhack/README.md) | 既有工程的完整示例，去除账号配置 |

## 累积记录

| 版本 | 累积内容 |
|---|---|
| v0.1 / v0.2 阶段 | 阅读核心、原始整理脚本、招聘资料旧工具、改稿约稿工作台、词云及完整词云技能 |
| v0.3.0 | 图片恢复、语音转写、聊天报告、链接提取、公众号离线归档与原生小程序 |
| v0.3.1 | 原始 XML 导出、资源候选、二维码、遗漏的发布检查与模型/OCR 错误处理 |
| v0.4.0 | 阅读器技能、原生语音能力检查、公众号署名证据目录，以及本总目录和历史方法记录 |
| v0.5.0 | 配图底板、手账拼贴、封面与 PSD、压缩帧补查，以及明确区分代码与方法的来源核对表 |
| v0.6.0 | 已保存文章列表解析、文章标识归并、资料副本哈希归档与多来源记录 |

## 如何继续累积

新增一项历史成果时，保留原件，核对已有入口是否覆盖其功能；有独立功能就增加源文件或完整技能，有独立方法就保存流程和适用的数据格式。更新本目录、来源许可与 `PUBLIC_FILES.txt` 后提交，版本包使用 Git 中的公开文件生成。已有提交和版本包作为累积历史保留。

真实聊天、联系人、密钥、数据库、私人稿件、录音与照片不随工具上传。第三方完整仓库保留原许可和来源，不改标为原创；独立项目的去向见 [来源覆盖](source-coverage.md)。本目录登记已整理成果，不把机器文件数量当作已上传项目数量。

不是每份历史原件和个性化变体都已上传；原采集程序、仅方法归档和私人内容的具体区别见 [来源核对表](reconciliation.md)。
