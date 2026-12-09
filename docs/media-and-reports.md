# 多媒体、聊天报告与公众号归档

这些工具从已有本地微信项目中提炼；输入全部由使用者显式提供。示例路径均为占位符，请替换为自己的仓库外私人目录。不要把真实运行结果提交到 Git。

## 图片恢复与预览

```sh
python -m pip install -e '.[media]'
python tools/media_images.py /private/input/photo.dat --output /private/output/images-01 --contact-sheet
```

支持普通 PNG/JPEG/GIF/WebP（GIF 和其他多帧输入仅取首帧）、旧版单字节 XOR `.dat`，以及 V2 AES/异或组合格式。V2 必须另传 `--key-file /private/keys/image-aes.bin --xor-key 123`。密钥文件是精确 16 字节的原始 AES 密钥；`123` 仅为参数形式示例，不是真实密钥。工具不会搜索账号目录、提取密钥或猜测凭证。

WXGF 内嵌 HEVC 需要 `--ffmpeg /absolute/path/to/ffmpeg`，只导出第一帧；不保证覆盖所有微信版本或动图内容。输出包括 PNG、来源/输出 SHA-256、解码结果清单和可选每页 12 张的缩略图。失败会留在清单并返回非零退出码，不把失败伪装成恢复成功。

## 本地语音转写

```sh
python -m pip install -e '.[asr]'
python tools/transcribe_audio.py /private/input/voice.wav --model /private/models/whisper-local --output /private/output/asr-01
```

MLX Whisper 只支持相应 Apple Silicon/macOS 环境。模型必须事先下载，目录包含 `config.json` 和 `weights.*`；运行时启用 Hugging Face 离线模式，不接受远程模型 ID，不在循环中等待下载。模型权利与下载由使用者自行核对。

接受单声道/双声道、16 位 PCM WAV，8–192 kHz，最长一小时，转换为 16 kHz 单声道。SILK 先用现有 `decode_voice.py` 转 WAV。`--language` 默认 `zh`；可显式指定 `--prompt`。结果保留时间片段，标注“机器转写，未逐字人工核听”，不作为已核实引语。

重新运行时选择新的输出目录，`--resume /private/output/asr-01/transcripts.json` 仅复用音频内容、模型内容及语言/提示词均一致的成功条目。不会仅凭文件名跳过已变化的音频。

## 聊天统计、全文检索与链接提取

```sh
python tools/chat_report.py examples/editorial/messages.json --output /private/output/chat-report-01
python tools/extract_links.py examples/editorial/messages.json --output /private/output/chat-links-01
```

报告生成 `report.json` 与可直接双击的离线 `index.html`，无 CDN 或第三方服务。包含月度、每日、小时、类型、发送者统计及按会话划分的连续时间片段。页面支持关键词、会话、发送者、类型、月份筛选及每页 50 条原文，保留来源记录和解析缺口。合并转发作者与外层发送者分开展示。

- 时间统一 UTC+08:00；无法解析的时间计入总数但不进入趋势。
- 总量包含媒体/系统记录；发送者参与量排除系统类型 10000/10002/11000。
- `--gap-minutes 30` 表示同一会话两条记录间隔严格超过 30 分钟时分段。不是对话主题，也不是谁更主动的证据。
- `--topics /private/input/topics.json` 读取 `{"阅读": ["读书", "书单"]}` 形式的关键词组。可重叠命中；不是主题占比。
- 不执行媒体 OCR/ASR，不跨设备补齐历史，不推断感情、人格、睡眠或回复义务。
- 链接提取精确 URL 去重，保留每次出现的作者、时间、会话和来源，不联网。查询参数可能包含私人令牌，导出的链接表也必须留在本地。

## 公众号原文与离线阅读

```sh
python -m pip install -e '.[archive]'
python tools/article_archive.py --html examples/article.html --output /private/output/article-01
python tools/article_archive.py --url 'https://mp.weixin.qq.com/s/ARTICLE_ID' --download-images --output /private/output/article-02
```

默认仅处理已经保存的 HTML；`--url` 才联网读取指定公开文章，`--download-images` 才下载配图。只允许明确列出的微信 HTTPS 域名，逐次检查重定向。没有代理下载服务、登录、Cookie 或验证码处理，不绕过访问限制。

保留原始字节 `original.html`、经清理的 `offline.html` 和 SHA-256 清单。正文必须存在 `js_content`，否则报错；下载失败的图片单独标注。离线版移除脚本、表单、嵌入内容及主动远程资源，仅保留阅读结构；不承诺复刻微信原版式。图片解码后重新编码 PNG。原始 HTML 可能含外链及脚本，应优先打开清理后的离线版。

保存权限和公开转载权不同。默认只供使用者自行保存获授权的资料，不把文章、配图或本地阅读结果分发到本仓库。公众号后台/微信读书历史脚本涉及会话认证、第三方接口及不同许可证，没有混入这里的 MIT 源码。


## 保留 XML 的原始导出与资源映射

有些索引只保留富文本摘要，无法靠摘要补回合并转发内容。对已经完成解密、没有待提交 WAL/journal 的静态快照，可使用：

```sh
python tools/export_raw.py /private/snapshots/message_0.db /private/snapshots/message_1.db --chat CHAT_ID --start 2026-01-01 --end 2026-02-01 --output /private/output/raw-01
python tools/editorial_workspace.py /private/output/raw-01/messages.json --output /private/output/editorial-02
python tools/media_resources.py /private/snapshots/message_resource.db --chat CHAT_ID --output /private/output/resources-01
```

原始导出读取明确指定的 `Msg_<chat-md5>` 表、解压 Zstandard 正文，保留原 XML、发送者 ID、源库/表/行与本地/服务器编号。不会按正文去重，不自动把未知发送者归为本人，不执行 XML。输出包含私人 XML，应留在本地。工具不抓取密钥、不连接运行中的微信数据源，也不宣称覆盖未同步历史。

资源工具接受具有 `ChatName2Id` 与 `MessageResourceInfo` 的已解密快照。`packed_info` 的 32 位十六进制模式仅标为候选；可能存在多个候选或没有候选，不自动认定哪个是真实图片，不将命中率当作恢复成功率。只读取指定会话。

## 二维码和 OCR

```sh
swiftc tools/make_qr.swift -o /private/tools/make_qr
/private/tools/make_qr 'https://example.com/demo' /private/output/demo-qr.png
swiftc tools/ocr.swift -o /private/tools/ocr
/private/tools/ocr /private/input/image.png
```

二维码只在本机编码显式输入的文字或链接，不联网、不验证目标内容；输出路径须新建，避免覆盖原件。二维码可以携带私人链接，不应自动公开。OCR 为每张图片输出 JSON，包含 `machine_ocr`、`mean_confidence`；识别失败保留对应路径并返回非零退出码。Vision/Core Image 在受限或无图形能力的环境中可能不可用，编译通过不等于识别成功。

转写模型验证会检查实际加载的 `weights.npz` 或 `weights.safetensors`，拒绝未完成下载。模型指纹只包含配置与实际权重，不因下载日志变化失效。此校验不能替代模型推理验收。

## 公众号署名线索与作品目录

```sh
python tools/article_evidence.py /private/input/article-01.html /private/input/reprint-02.html --name '示例作者' --output /private/output/article-evidence-01
```

仅读取显式选择的本地 HTML，不联网。默认在 `#js_content` 中查找姓名；没有该区域时明确标注整页正文回退，可用 `--selector '.article-body'` 选择已核对的转载正文容器。指定容器缺失视为失败，不悄悄扩大范围。输出 `evidence.json`、`index.html`，包含原文件 SHA-256、姓名上下文、标题和微信原文链接候选。原件保持不变；姓名命中仍需人工核对，不自动证明作者身份、公众号归属或原创首发。完整方法见 [历史方法](historical-methods.md)。

## macOS 原生语音能力检查

```sh
swiftc tools/speech_capabilities.swift -o /private/tools/speech_capabilities
/private/tools/speech_capabilities zh-CN en-US
```

这是以前使用的系统能力检查脚本，输出 JSON；不申请权限、不读取音频、不执行转写。系统当前可用性与是否支持设备端识别分别列出，供选择本地语音方案时参考。

## 已保存文章列表解析

```sh
python tools/article_index.py /private/input/list-01.json /private/input/list-02.json /private/input/index.html --output /private/output/article-index-01
```

读取已保存的 JSON 多文章列表、`publish_info` / `publish_page` / `general_msg_list` 内嵌 JSON，或 HTML 中的文章链接。输出保留原链接变体、标题、时间、文件哈希与 JSON/HTML 位置。长链接只有同时存在 `__biz`、`mid`、`idx` 时才按该三元组归并；短链接按路径归并；不会擅自把同标题当作同一文章。

如已保存的微信读书列表只提供 `reviewId`，可显式设置 `--book-id MP_WXS_123`，仅把此前缀完全匹配的记录转为文章短链。该标识为格式示例，不是真实账号。程序不获取凭据、不登录、不联网、不补读缺失页；结果只覆盖提供的文件，不代表整号历史已遍历完成。损坏 JSON 和损坏内嵌列表记录为失败，返回非零退出码。
