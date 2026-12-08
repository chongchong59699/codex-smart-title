# 故障排查

## 没有 Hook 日志

先确认安装目录中的 `var/ENABLED` 存在，`config.json` 中的 `every` 大于 `0`。

检查 `<CODEX_HOME>/hooks.json` 的脚本绝对路径，以及 `commandWindows`。Windows 使用 `py -3 -B`；Python 3 launcher 必须可用。重新加载并信任注册后，再结束一轮对话验证。

脚本路径带空格时必须正确加引号。注册示例中的 `YOUR_USER` 只是占位符，安装脚本会生成实际路径。

## 有事件日志，但没有改名

查看同一轮的 `hook_received` 后是否有 `fail`、`disabled`、`skip`、`named` 或 `refreshed`。

- `fail`：RPC、模型请求、协议或桌面桥接失败；查看脱敏后的 `why`。
- `disabled`：检测到名称偏离本工具基线，按人工改名保护停止接管。
- `skip`：模型没有返回有效的 `TITLE:` 行。
- `unchanged`：CLI 路径下标题无需改变。
- `named` / `refreshed`：后台改名或相同标题同步已完成。

标题评估是后台任务，不保证在主回答结束的同一瞬间完成。根据模型速度和首轮等待情况，可能还需要等待一段时间。

## 标题已保存，侧栏仍显示旧名称

先切换到另一个对话，再切回来。当前桌面版本可能没有及时刷新侧栏缓存。

`channel: "desktop"` 只说明桌面应用工具确认了请求，不证明侧栏已经重绘。项目当前不包含自动切换、强制注入前端或修改安装包的办法。

## Codex 可执行程序找不到

确认 Codex CLI 可从 PATH 执行，或为运行 Hook 的 Codex 进程配置 `CODEX_BIN` / `CODEX_CLI_PATH`，指向真实可执行文件。

## 桌面桥接不可用

`hook_received` 的 `desktop_bridge_available` 表明 Hook 是否继承管道环境。不要手动固定某次运行的管道地址或将令牌填进配置文件。客户端版本不兼容时可能需要调整桥接实现。

## 恢复安装前的 Hook 配置

安装脚本修改既有注册前，会把原始文件备份到 `<CODEX_HOME>/smart-title/var/backups/`。选择正确备份并比较差异后恢复；该备份可能含其他 Hook 的个人路径，不应公开提交。

## 反馈问题

提供操作系统、Python/Node/Codex 版本、事件类型与错误摘要。日志里的对话 ID、标题、个人路径和其他私密内容应先脱敏。

接口说明参考 [Codex app-server 文档](https://developers.openai.com/codex/app-server/)。桌面本地应用工具管道不能视为该文档承诺的稳定公共接口。
