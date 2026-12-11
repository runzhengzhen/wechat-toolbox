# 微信本地代码工具集

从个人本地项目持续累积的源码归档：**本地历史读取 → 指定会话导出 → 文字统计／词云／改稿约稿证据整理**，以及消息归一化、合并转发解析、图片恢复、OCR、本地语音转写、互动统计、公众号离线归档、配图封面与原生微信小程序示例。创建日期：2026-12-09；当前版本：**v0.7.0**。

**允许个人非商业使用；商用、再分发需事先书面授权。** 作者持有版权的代码、文档、示例和配图工具统一采用 [LICENSE](LICENSE)，第三方署名及许可集中见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

从 [微信相关成果总目录](docs/accumulated-work.md) 查找以前做过的工具、技能和示例；[历史工作方法](docs/historical-methods.md) 保存作品核对、资料来源、版本差异和公众号交付方法。已有成果先整理入库，模型下载或联网复核的环境问题单独备注，不阻止归档。

[历史来源核对表](docs/reconciliation.md) 区分具体代码、通用模板、仅方法归档及尚未入库的采集程序；公开文件数不代表所有历史原件均已上传，不承诺零遗漏。

仓库只有代码、文档和虚构测试。不含真实聊天、联系人、数据库、密钥、录音、照片、个人报告或机器环境。输出写入仓库外的私人目录。

## 已有项目与本次内容

| 组件 | 作用 | 来源/状态 |
|---|---|---|
| `wechat_local_reader/` | 认证快照、已提交 WAL、SQLite 索引、分页查询、只读 MCP | [wechat-local-reader](https://github.com/runzhengzhen/wechat-local-reader) 的读取核心快照 |
| `tools/export_raw.py` | 从显式解密快照导出指定会话、保留原始 XML 和压缩正文、来源与时间边界 | 补齐私人导出脚本中尚未公开的连接环节 |
| `tools/media_resources.py` | 指定媒体资源快照按会话提取哈希候选 | 仅候选映射，不等于已找回附件 |
| `tools/make_qr.swift` | 本地生成二维码、拒绝覆盖已有文件 | 从公众号归档辅助脚本整理；不联网 |
| `tools/photo_panels.py`、`tools/photo_scrapbook.py` | 双图底板、纯图案手账拼贴、纸飞机分隔图 | 从既有公众号配图代码整理；[用法](docs/editorial-assets.md) |
| `tools/editorial_cover.py`、`tools/layered_psd.py` | 横方双版式照片／人物封面、分层 PSD 与可编辑文字 SVG | 保留原模板主色与结构，不含私人图像和姓名 |
| `tools/recover_text_frames.py` | 静态解密快照的 Zstandard 文本字节帧补查 | 仅待核对线索，不推断消息时间和发送者 |
| `tools/export_chat.py` | 固定快照并翻完全部分页，只导出指定会话 | 新增连接脚本 |
| `tools/editorial_workspace.py` | 关键词与同会话上下文检索、转发溯源、需求候选、人工确认、素材哈希、离线证据页 | 从本地改稿／约稿工作方法整理的通用工具；[完整流程](docs/editorial-workflow.md) |
| `tools/chat_words.py` | 中文分词，排除重复引用、转发原文和媒体 | 从本地两套词频脚本整理通用流程 |
| `tools/wordcloud_portrait.py` | 竖版词云、消息统计、SVG 轮廓、透明 PNG | 原本地双人聊天词云布局，标题与统计参数化 |
| `tools/wordcloud_square.py` | 方版群聊词云、SVG 轮廓、透明 PNG | 原本地群聊词云布局，标题参数化 |
| `tools/normalize.py` | 消息类型与 XML 归一化，保留来源和转发归属 | 原本地聊天整理脚本，改为显式输入路径 |
| `tools/read_forwarded.py` | 查看已经导出的合并转发项目 | 原本地转发解析脚本，移除硬编码路径 |
| `tools/ocr.swift` | macOS Vision 中文/英文 OCR | 原本地图片识别脚本 |
| `tools/cutout.swift` | macOS 人像分割 | 原本地图片整理脚本 |
| `legacy/internships/` | 旧版招聘关键词提取、去重、图片/OCR 结果整合与离线阅读页打包 | 原桌面项目的三个脚本；仅配置了外部私人数据目录，保留旧数据结构 |
| `tools/decode_voice.py` | 本地 SILK 转 PCM/WAV | 原本地音频脚本，改为显式输入路径 |
| `tools/media_images.py` | 普通图片、旧版 XOR/V2 DAT 解码、WXGF/HEVC 首帧、拼图与哈希清单 | 从本地恢复流程提炼；密钥仅显式输入 |
| `tools/transcribe_audio.py` | WAV 重采样、本地 MLX Whisper 转写、按内容指纹续跑 | 从本地语音流程提炼；需自行准备模型 |
| `tools/speech_capabilities.swift` | 检查指定语言的 macOS 原生语音能力与当前权限状态 | 补齐已有检查脚本，不申请权限、不读取音频 |
| `tools/chat_report.py` | 月/日/小时、发送者与类型统计、时间分段、离线分页检索 | 从私人互动报告提炼；没有私人解释性结论 |
| `tools/extract_links.py` | 链接精确去重、转发作者与来源定位 | 从历史材料归档流程提炼；不访问链接 |
| `tools/article_archive.py` | 指定公众号 HTML/公开 URL 的原始保存、配图与安全离线阅读版 | 通用重写；不含第三方下载代理或登录代码 |
| `tools/article_evidence.py` | 本地文章姓名线索、上下文、原文链接候选与离线目录 | 从既有作品归档、转载署名证据核对方法整理 |
| `tools/article_index.py` | 解析已保存的公众号/微信读书列表与 HTML，合并文章标识并保留 URL 变体和来源 | 从历史列表整理逻辑重写，不联网或登录 |
| `tools/collect_artifacts.py` | 显式文件按内容哈希复制去重，保留全部来源位置和原件 | 从已有本地资料库收集方法整理；输出仅放私人目录 |
| `skills/wechat-local-reader/` | 本地阅读器的查询、分页、来源和缺失记录处理技能 | 补齐既有技能，配套命令参考 |
| `examples/miniapp-catwhack/` | 猫猫拳原生微信小程序：5 关、皮肤、存档与触控玩法 | 完整示例；AppID 留空，未宣称已上架 |

阅读器代码引用的密钥采集、进程注入和调试副本工具不在这个归档中。本工具集接受用户已经持有的本地密钥或已导出的消息；不会收集登录凭证。

本次未把其他本地项目整库上传。政策图谱、研究、简历、出版文章、视频、像塑与点单技能仍是独立项目。见 [补充来源与范围](docs/source-coverage.md)；本库仅保留适合复用的微信工具与示例。

## 安装

Python 3.10+，中文图形需要自行安装思源黑体 OTF 字体（未打包字体）。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[visual]'
```

## 从虚构示例跑通

以下所有输出都写到仓库外；`demo` 只生成 3 条虚构消息，目标目录必须尚无同名 demo 账号。

```sh
.venv/bin/python -m wechat_local_reader --data-dir "$HOME/.local/share/wechat-toolbox-demo" demo
.venv/bin/python tools/export_chat.py --data-dir "$HOME/.local/share/wechat-toolbox-demo" --account wxid_demo --chat wxid_friend --output "$HOME/.local/share/wechat-toolbox-demo/chat.json"
.venv/bin/python tools/chat_words.py "$HOME/.local/share/wechat-toolbox-demo/chat.json" --min-count 1 --output "$HOME/.local/share/wechat-toolbox-demo/words.json"
.venv/bin/python tools/wordcloud_portrait.py "$HOME/.local/share/wechat-toolbox-demo/words.json" --output "$HOME/.local/share/wechat-toolbox-demo/portrait" --fonts /path/to/SourceHanSansSC-fonts --title '我们的词语收藏'
```

图形输出包括 `wordcloud.svg`（字体转轮廓）、`wordcloud.png`（透明底词云）、`frequencies.csv`、`layout.json` 和 `method.json`。方版用 `wordcloud_square.py`。字体目录需有 `SourceHanSansSC-Regular.otf`、`Medium.otf`、`Bold.otf`、`Heavy.otf`。

词频输入兼容直接 JSON 数组、阅读器 `items` 数组。直接文字字段支持 `raw`、`message_content`、`content`。引用回复只统计新写标题；转发及引用原文不重复统计。可用 `--dictionary` 和 `--stopwords` 指定私人词典，词典留在本地。

## 自己的本地记录

```sh
.venv/bin/python -m wechat_local_reader inspect
.venv/bin/python -m wechat_local_reader sync --account ACCOUNT_DIRECTORY --keys /absolute/private/path/all_keys.json
.venv/bin/python -m wechat_local_reader chats --account ACCOUNT_DIRECTORY
.venv/bin/python tools/export_chat.py --account ACCOUNT_DIRECTORY --chat CHAT_ID --output /absolute/private/path/chat.json
```

只读取当前电脑已有的记录；手机未同步历史不在覆盖范围内。日期查询使用北京时间，终点不包含。MCP 只提供 `list_chats`、`read_messages`、`search_messages`，不包含发送或删除工具。

`normalize.py PRIVATE_WORK_DIR` 接受该私人目录中的 `messages_raw.json`，数据字段需包含 `local_type`、`message_content`、`ref`、`time`、`speaker`、`source`、`table`、`_rid`、`local_id`、`server_id`；生成 `messages.json` 和 `clean_reading.txt`。这是原导出器的 schema，和阅读器 `items` schema 不同。

`read_forwarded.py PRIVATE_EXPORT_DIR` 读取 `message_*/target.json` 并向终端输出内容，使用时避免共享终端日志。`decode_voice.py PRIVATE_WORK_DIR` 在 `audio/` 读取 SILK（需安装 `.[audio]`）。Swift 脚本需 macOS SDK；OCR 接受图片路径，人像脚本接受一个 `*_source.png` 的路径并处理同目录匹配图片。

生成的统计和图形也可能透露隐私。仓库默认不收录运行输出；把图分享给别人前，应由使用者核对内容和参与者意愿。词频、消息条数和时间分布不能说明感情、人格或关系质量。

## 改稿与约稿工作台

把“找相关聊天 → 追溯转发作者 → 核对需求版本 → 清点素材 → 留存证据”整理成可重复的方法。阅读 [改稿／约稿流程](docs/editorial-workflow.md)，或先跑虚构示例：

```sh
python3 tools/editorial_workspace.py examples/editorial/messages.json --output "$HOME/.local/share/wechat-editorial/demo-01"
```

生成离线 HTML、证据 JSON、候选台账 CSV、人工确认模板与哈希清单。仅处理指定本地文件，不自动确认截止时间，不发送或发布内容。运行目录必须新建在 Git 工作树之外。当前阅读器已丢弃的原始转发 XML 不能凭摘要恢复，缺口会明确标注。

## 多媒体、统计报告与公众号归档

见 [完整使用方法](docs/media-and-reports.md)。所有报告均由本地输入生成，真实输出应留在仓库外。例如：

```sh
python tools/chat_report.py examples/editorial/messages.json --output "$HOME/.local/share/wechat-toolbox/report-demo-01"
python tools/extract_links.py examples/editorial/messages.json --output "$HOME/.local/share/wechat-toolbox/links-demo-01"
python -m pip install -e '.[archive]'
python tools/article_archive.py --html examples/article.html --output "$HOME/.local/share/wechat-toolbox/article-demo-01"
```

[猫猫拳原生微信小程序](examples/miniapp-catwhack/README.md) 可单独导入微信开发者工具，不依赖 Python；使用者自行设置 AppID 并完成真机验证。

## 再核查结果

v0.6.0 核对本地阅读器核心七个文件与仓库一致，补入已保存文章列表解析、链接身份归并，以及资料副本与来源清单工具。完整登录／网络采集仍与离线解析明确区分。

v0.5.0 发现并补齐以前只在方法中概括、没有相应制作代码的配图底板、手账拼贴、封面与 PSD，以及压缩帧补查。核对表同时明确原采集程序和私人任务脚本未入库，不把功能归纳等同于原代码全部上传。

v0.4.0 继续累积遗漏的阅读器技能、macOS 语音能力检查、公众号署名线索与目录工具；同时补入成果总目录与历史方法，不把某次环境复核作为旧成果入库的前提。

维护者已确认这些工具此前均在自己的本机实际使用，功能可用。v0.3.1 补齐原始 XML 导出、媒体索引候选、二维码工具与遗漏的发布边界测试。转写现在会在导入 MLX 前拒绝不完整模型及截断 WAV，OCR 输出增加机器标识、置信度及正确失败退出码。详见 [本地使用确认与发布复核记录](docs/verification-status.md)，其中分别记录维护者实际使用结果和助手对公开整理版独立执行的检查；助手未重跑的环节不作为功能失败。

查阅微信聊天仅通过本地代码、CLI、内部无界面接口和只读快照；不使用 Computer Use 或可视化微信界面读取，不因记录不全而回退界面。

## 验证与再发布

```sh
.venv/bin/python -m pip install -e '.[test]'
.venv/bin/python -m unittest discover -s tests -v
node --test tests/test_miniapp.cjs
.venv/bin/python tools/check_public_tree.py --staged
.venv/bin/python tools/check_public_tree.py --history
```

发布只允许 `PUBLIC_FILES.txt` 中的文本文件。`.gitignore` 默认拒绝其他路径，不能靠忽略规则代替实际内容检查。图形测试只使用虚构词语；不会启动真实微信读取。见 [SECURITY.md](SECURITY.md) 和 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 旧版实习资料整理脚本

`legacy/internships/` 是已有工程的代码快照，保留旧的 `消息索引.sqlite`、`完整导出/_解密库/` 和招聘结果目录结构，不兼容新读取器的快照目录。使用前设置 `WCHAT_LEGACY_DATA` 为仓库外的旧版私人数据根目录，然后运行 `extract_internships.py --account ACCOUNT_DIRECTORY` 或 `package_internships.py --account ACCOUNT_DIRECTORY`。`package_internships.py` 还要求已有图片/OCR JSON 结果。这里不提供密钥获取和媒体凭证提取脚本。此部分完成语法和发布内容检查，未对真实私人数据库运行；主读取器和通用工具的测试独立进行。

## 可安装技能：chat-wordcloud

完整技能位于 [`skills/chat-wordcloud/`](skills/chat-wordcloud/SKILL.md)，包含 `SKILL.md`、三个脚本、词典、停用词表、样式配置和 `agents/openai.yaml`，与本地技能原件逐文件一致。

将整个 `skills/chat-wordcloud` 目录复制到目标机器的 `~/.codex/skills/` 后，可使用 `$chat-wordcloud`。不要只复制 `SKILL.md`，其相对路径依赖同目录脚本和资源。环境、字体及输入格式要求见技能说明；配置中的本机 Python 路径需按目标机器调整。默认采用仅标题与词云的简洁方版，不含聊天采集、访谈分析或语音转写。

本目录只含技能代码与配置，不含聊天原文、真实词频、私人参考图、数据库或密钥。技能说明保留原有案例名称；仓库已公开，示例与测试不包含这些案例的真实记录。实际运行输出应放在仓库外。

## 可安装技能：wechat-local-reader

将完整 [`skills/wechat-local-reader/`](skills/wechat-local-reader/SKILL.md) 复制到目标机器的 `~/.codex/skills/`，安装本仓库 CLI 后可用 `$wechat-local-reader`。包含配套命令参考，强调仅通过本地代码和只读快照读取，完整分页并保留证据定位，不发送或删除消息。
