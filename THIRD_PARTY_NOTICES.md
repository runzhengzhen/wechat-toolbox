# 来源与许可

本仓库整理自个人已有微信本地项目；通用连接脚本在整理时新增。没有把第三方仓库整体当作原创成果。

`tools/editorial_workspace.py`、相关测试、流程文档与合成示例由个人原有改稿／约稿工作的检索、溯源、素材核对与哈希留档方法重新实现。未复制包含真实联系人、聊天正文或本机路径的一次性任务脚本，也未引入公众号历史采集器代码。许可沿用本仓库 MIT。

`wechat_local_reader/` 与读取器测试来自 MIT 项目 https://github.com/runzhengzhen/wechat-local-reader ，原项目版权见 LICENSE。

读取核心的认证页面布局与快照工作流参考 MIT 项目 https://github.com/liuhuipingliuhuiping383537-coder/wechat-chatlog-export-mac ，原项目记录的参考版本为 `75ec0b0b3d44f3e6cf8320dce7f43f24e9f82924`，版权 Copyright (c) 2026 liuhuipingliuhuiping383537-coder；许可证完整保留于 `licenses/wechat-chatlog-export-mac.txt`。本仓库不包含其密钥采集和进程注入脚本。

运行依赖通过包管理器另行安装，不分发其源码、模型或字体。依赖包括 PyCryptodome、python-zstandard、jieba、NumPy、Pillow、wordcloud、fonttools、可选 pilk。请以相应软件包附带许可证为准。思源黑体使用 SIL Open Font License；字体未打包。macOS Vision 和 AppKit 属于系统 SDK。
