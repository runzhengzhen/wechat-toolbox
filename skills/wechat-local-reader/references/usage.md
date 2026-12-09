# 本地阅读器命令与数据入口

本技能配合本仓库安装的 `wechat-local-reader` 命令使用。在源码仓库中也可用 `python -m wechat_local_reader` 替代命令名。所有运行目录放在仓库外。

```sh
wechat-local-reader inspect
wechat-local-reader sync --account ACCOUNT_DIRECTORY --keys /absolute/private/keys.json
wechat-local-reader chats --account ACCOUNT_DIRECTORY --query '联系人关键词'
wechat-local-reader messages --account ACCOUNT_DIRECTORY --chat CHAT_ID --since 2026-12-01 --until 2026-12-03 --timezone Asia/Shanghai --limit 100
wechat-local-reader search --account ACCOUNT_DIRECTORY --chat CHAT_ID --query '修改' --limit 100
```

列表返回 `items`、`snapshot`、`next_offset`。下一页沿用原查询条件，添加 `--snapshot SNAPSHOT_ID --offset NEXT_OFFSET`，不要把返回的前 100 条说成完整历史。完整导出可直接使用本仓库 `tools/export_chat.py`。

首次同步的密钥 JSON 是 salt 十六进制到 32 字节 AES 密钥的映射，也兼容上游 `{key, mode, dbs}` 记录。本仓库不附带真实密钥；不要把密钥粘贴到聊天或终端共享日志。

如需指定外部目录，全局选项放在子命令之前：

```sh
wechat-local-reader --data-dir /absolute/private/reader-data --source-dir /absolute/local/wechat-source inspect
wechat-local-reader --data-dir /absolute/private/reader-data mcp --account ACCOUNT_DIRECTORY
```

MCP 工具为 `list_chats`、`read_messages`、`search_messages`，没有发送或删除能力。仅覆盖当前电脑已有历史；跨数据库为逐库快照，不是所有微信库同一瞬间的全局事务。

在没有私人数据时，可用 `wechat-local-reader --data-dir /absolute/private/new-demo demo` 创建虚构账号，再以 `wxid_demo`、`wxid_friend` 练习分页；目标 demo 账号目录必须尚不存在。
