# 来源与第三方许可

当前版本中作者持有版权的代码、说明、示例与配图工具统一适用根目录的个人非商业许可；商用和再分发需授权。以下带版本号的来源记录描述历史发布，不为作者自己的当前文件另设 MIT 例外。许可变更不追溯撤销已授予的权利。

本仓库整理自个人已有微信本地项目；通用连接脚本在整理时新增。没有把第三方仓库整体当作原创成果。

`tools/editorial_workspace.py`、相关测试、流程文档与合成示例由个人原有改稿／约稿工作的检索、溯源、素材核对与哈希留档方法重新实现。未复制包含真实联系人、聊天正文或本机路径的一次性任务脚本，也未引入公众号历史采集器代码。当前版本采用根目录个人非商业许可。

`wechat_local_reader/` 与 `tests/test_reader.py` 来自含第三方参考实现的 MIT 阅读器项目 https://github.com/runzhengzhen/wechat-local-reader 。这部分保持 MIT，原版权与完整许可见 `licenses/wechat-local-reader.txt`。

读取核心的认证页面布局与快照工作流参考 MIT 项目 https://github.com/liuhuipingliuhuiping383537-coder/wechat-chatlog-export-mac ，原项目记录的参考版本为 `75ec0b0b3d44f3e6cf8320dce7f43f24e9f82924`，版权 Copyright (c) 2026 liuhuipingliuhuiping383537-coder；许可证完整保留于 `licenses/wechat-chatlog-export-mac.txt`。本仓库不包含其密钥采集和进程注入脚本。

运行依赖通过包管理器另行安装，不分发其源码、模型或字体。依赖包括 PyCryptodome、python-zstandard、jieba、NumPy、Pillow、wordcloud、fonttools、可选 pilk。请以相应软件包附带许可证为准。思源黑体使用 SIL Open Font License；字体未打包。macOS Vision 和 AppKit 属于系统 SDK。

## v0.3.0 补充来源

图片恢复、语音转写、聊天统计与链接提取由个人本地一次性脚本的功能重新整理为通用工具；未复制密钥发现、账号路径、人物名单、真实素材定位或私人报告正文。原生猫猫拳小程序来自个人已有工程，保留原生交互与本地存储，移除机器配置，AppID 留空。该历史版本发布时采用 MIT。

公众号归档工具依据已有原文保存工作流重新实现，不复制公众号后台/微信读书会话脚本、不嵌入第三方下载服务，也未复制 AGPL 下载器。第三方后台下载器、WechatVibe、MediaCrawler 等完整项目未重新分发。

新增运行依赖包括 Beautiful Soup、SciPy、可选 mlx-whisper、外置 FFmpeg；不在仓库分发依赖、模型权重、字体或 FFmpeg 二进制。使用者须另行遵守所安装版本及模型的许可证。测试仅使用虚构消息与程序生成媒体。


v0.3.1 的原始快照导出、媒体资源候选及二维码工具，来自个人已存在的本地导出/归档功能，移除私人常量后重新整理。OCR 补充了同一桌面项目批处理脚本中的机器标识、置信度与逐文件错误定位。发布边界回归测试补自同作者 `wechat-local-reader` 本地工程（MIT）。所有运行数据与完整第三方下载器仍未分发。

v0.4.0 补齐同作者 MIT 阅读器工程的技能，适配本工具箱命令并加入已确认的无界面读取约束。`speech_capabilities.swift` 来自已有本地语音能力探测脚本，改为结构化输出；`article_evidence.py` 按已有公众号作品目录与转载署名核对方法重新实现，未复制私人作品条目和第三方抓取器。该历史版本的成果总目录与方法记录以 MIT 发布；原始私人文件保留在本地。

v0.5.0 的双图底板、手账图案、照片／人物拼贴封面与 PSD 写入器整理自同作者既有公众号配图脚本，该历史版本以 MIT 发布；删除私人常量并改为显式输入，不包含人物图像、专用轮廓蒙版、私人标题和头部尺寸表。压缩帧补查依据原本地只读补查脚本整理，不包含解密或密钥采集步骤。

历史公众号后台采集包装程序注明适配自 `tmwgsicp/wechat-download-api`（AGPL-3.0）；该程序及微信读书会话适配未作为本库 MIT 源码分发。单篇归档与本地署名核对工具不等同于这些历史采集程序，具体去向见 `docs/reconciliation.md`。

v0.6.0 的 `article_index.py` 按历史保存列表的数据格式重新实现离线字段解析和文章标识归并，不复制第三方登录、Cookie、令牌和网络协议代码。`collect_artifacts.py` 按同作者本地资料库的内容哈希、多来源副本方法重新实现，不复制私人身份、简历筛选名单和档案内容。两者在该历史版本中以 MIT 发布。
