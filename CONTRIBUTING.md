# 参与贡献

本项目使用 Python 和 Node.js 标准库，开发时无需安装 pip 或 npm 依赖。

## 本地检查

```powershell
py -3 -B -m unittest discover -s tests -v
node --test tests/desktop_title.test.mjs
py -3 scripts/install.py --dry-run
```

macOS / Linux 将 `py -3` 换成 `python3`。离线检查不需要连接真实模型服务，也不会改名任何真实对话。

对安装脚本的测试必须使用临时 `CODEX_HOME`；不要用个人的真实 Codex 配置目录做写入测试。

## 修改要求

- 保留首轮默认标题与人工改名的区分。
- 保留只读临时 fork 以及标题任务的禁工具设置。
- 保留状态锁、任务失效检查和写入失败日志。
- 不将桌面后台确认等同于界面重绘。
- 不引入固定用户名、个人路径、API Key、真实对话 ID 或运行日志。
- 新增需要发布的文件时，同步更新 `scripts/package.py` 的发布清单。
- 调整行为、安装方式或兼容性时同步更新公共文档；版本发布时更新 `VERSION`、RPC 客户端版本和 `CHANGELOG.md`。

Issue 和 PR 请描述触发场景、预期行为、实际行为、Python/Node/Codex 版本，以及可公开的脱敏证据。无需粘贴完整会话或个人配置文件。
