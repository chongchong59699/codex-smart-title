# 工作原理

## 标题任务流程

```text
UserPromptSubmit → 保存首轮名称基线
Stop → 检查频率、去重与启用状态 → 后台标题任务
后台任务 → app-server → 只读 ephemeral fork → 提取 TITLE
写入前 → 重查当前名称与任务是否有效
写入 → 桌面应用工具 / CLI thread/name/set → 保存本工具状态
```

`on-stop.py` 是 Hook 入口。事件处理快速返回，耗时的标题请求由隐藏后台进程完成。

`codex_rpc.py` 启动独立 app-server，读取来源对话，并从对应轮次创建临时 fork。fork 禁用 Hook、工具、插件和外部工作区写权限，标题任务只生成一行文字。RPC 客户端校验 fork 身份与只读 sandbox；验证不通过时不继续命名。

写入前再次检查名称，避免覆盖期间发生的人工改名。每个对话有状态锁和标题写入锁；旧任务失效时不会继续接管新任务。

## 桌面与 CLI

如果环境包含 `CODEX_APP_TOOLS_PIPE_PATH`，`codex_desktop.py` 启动 Node 辅助程序 `desktop_title.mjs`，通过桌面应用工具调用 `set_thread_title`。Node 路径优先来自 `CODEX_MCP_NODE_PATH`，可选管道令牌仅从进程环境读取，不写入磁盘。

该桥接沿用了特定桌面版本的本地协议，属于兼容性敏感实现。它不会注入前端或修改安装包，也不能保证侧栏即时重绘。

无桌面管道时，CLI 使用独立 app-server 的 `thread/name/set`。有桌面通道但调用失败时不会静默改走独立服务器，以免掩盖同步问题。

## 文件职责

| 文件 | 职责 |
| --- | --- |
| `on-stop.py` | Hook、状态迁移、任务调度、人工改名保护与日志 |
| `codex_rpc.py` | JSON-RPC、临时 fork、生成与命名路由 |
| `codex_desktop.py` | 有超时的 Node 子进程封装 |
| `desktop_title.mjs` | 本地桌面管道帧解析与改名确认 |
| `codex_state.py` | 只读首轮名称线索；当前读取 `state_5.sqlite` 与索引文件 |
| `title_runtime.py` | 本工具的进程锁和原子状态写入 |

本工具不直接修改 Codex 内部数据库。内部数据库名称、字段或协议改变时，版本兼容性需重新验证。
