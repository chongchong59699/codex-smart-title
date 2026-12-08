# codex-smart-title

[![License: MIT](https://img.shields.io/badge/License-MIT-27855B?style=flat-square)](LICENSE)
[![LINUX DO](https://img.shields.io/badge/Community-LINUX_DO-2563EB?style=flat-square)](https://linux.do/)

Automatically maintain concise Chinese Codex chat titles and task status.

一个社区维护的 Codex 自动标题 Hook：根据每轮对话内容维护中文标题与任务进度，方便在侧栏识别正在处理的工作。本项目不是 OpenAI 官方项目。

```text
(进行中) BUG-排查接口超时
(待验证) 优化-调整查询性能
(已完成) 调研-整理部署方案
```

## 功能

- 在 `Stop` 后评估标题，默认首轮与每轮结束都检查。
- 区分 Codex 自动生成的首轮名称与后续人工改名；人工改名后停止接管该对话。
- 从临时只读 fork 生成标题，禁用该 fork 的工具，不向原对话追加起名消息。
- 桌面环境通过应用工具桥接改名；CLI 使用 `thread/name/set`。
- 使用进程锁、原子状态写入与日志，便于定位首轮、并发与写入失败的问题。
- 安装脚本合并已有 Hook 注册，保留其他 Hook 和已有自定义配置。

**已知限制：后台改名成功后，桌面侧栏可能仍需切换对话才显示新标题。当前版本不保证侧栏即时刷新。**

## 环境与兼容性

| 项目 | 要求 / 已验证范围 |
| --- | --- |
| Python | 3.10+；运行代码与工具只使用标准库，本地验证版本为 3.12 |
| Node.js | 18+，桌面桥接使用；优先使用 Codex 传入的 Node 路径，找不到时使用 PATH |
| Codex | 必须支持 Hook、app-server、只读 ephemeral fork 和相关标题接口 |
| Windows | 主要验证平台；文档中的 PowerShell 命令使用 PowerShell 7 |
| macOS / Linux | 安装与基础逻辑有跨平台设计；实际 Codex 会话集成尚未验证 |

人工集成验证使用 Codex Desktop `26.1201.5006.0`、核心 `0.174.0-alpha.17`。桌面应用工具管道与部分 fork 参数依赖具体客户端实现，不能保证所有版本兼容。离线 CI 不代表每个系统都完成了真实 Codex 集成验证。

## 安装

### 方式一：一句话让 Codex 自动安装（推荐）

直接复制下面这段话发给你的 Codex（桌面端或 CLI 均可）：

```text
请帮我安装 codex-smart-title：从 https://github.com/chongchong59699/codex-smart-title.git 克隆代码到本地临时目录，先运行 `py -3 scripts/install.py --dry-run`（macOS/Linux 用 `python3`）查看安装计划，确认无误后执行 `py -3 scripts/install.py` 完成安装，并在结束后告诉我下一步如何在 Codex 中重载并信任 Hook。
```

> 安装完成后，请在 Codex 的 Hook 设置中重新加载并审核、信任新注册的 `UserPromptSubmit` 和 `Stop`（或重开客户端加载配置）。安装脚本不会替你自动授予信任。

### 方式二：命令行安装

下载源码或解压发布包，在项目根目录使用 PowerShell 7 执行：

```powershell
# 只查看安装计划，不改本机配置。
py -3 scripts/install.py --dry-run

# 安装到当前用户的 Codex 目录。
py -3 scripts/install.py
```

安装脚本按 `--codex-home`、环境变量 `CODEX_HOME`、当前用户 `~/.codex` 的顺序确定目标目录：

```text
<CODEX_HOME>/
├── hooks.json                # 合并 UserPromptSubmit / Stop 注册
└── smart-title/
    ├── config.json           # 首次复制默认值，重复安装保留自定义值
    ├── hooks/                # 6 个运行文件
    └── var/
        ├── ENABLED           # 启用标记
        ├── backups/          # 修改既有 hooks.json 前的备份
        ├── state/            # 每个对话的运行状态，运行时生成
        └── log.jsonl         # 执行日志，运行时生成
```

指定独立配置目录时，该目录必须也是目标 Codex 实例使用的 `CODEX_HOME`：

```powershell
py -3 scripts/install.py --codex-home 'D:\CodexProfile'
```

安装后，在 Codex 的 Hook 设置中重新加载，并审核、信任新注册的 `UserPromptSubmit` 和 `Stop`。若当前客户端没有重新加载入口，重新打开客户端以加载配置。安装脚本不会替你授予信任。

macOS / Linux 可使用 `python3 scripts/install.py`，但真实会话兼容性请自行验证。

### 手动安装

将 `hooks/` 放到 `<CODEX_HOME>/smart-title/hooks/`，将 `config.example.json` 复制为 `<CODEX_HOME>/smart-title/config.json`，创建空文件 `<CODEX_HOME>/smart-title/var/ENABLED`。

Windows 注册参考 [examples/hooks.windows.json](examples/hooks.windows.json)。把 `YOUR_USER` 替换为实际用户名，或填写真实的绝对路径；如有其他 Hook，仅合并两个事件下的新条目，不覆盖完整 `hooks.json`。`commandWindows` 和 `command` 中的路径都要正确。

## 配置

编辑安装目录中的 `config.json`。仓库仅提供可公开分享的 [config.example.json](config.example.json)。

| 字段 | 默认值 | 含义 |
| --- | --- | --- |
| `every` | `1` | 每隔多少轮评估；`0` 关闭评估，`2` 降低请求频率 |
| `first_turn` | `true` | 是否评估第一轮结束后的标题 |
| `first_turn_wait_sec` | `35` | 初始标题尚未落盘时等待内置命名的最长秒数 |
| `title_model` | `null` | 沿用当前对话模型，或填写本机模型提供方支持的模型标识 |
| `title_effort` | `low` | 标题请求的推理强度 |
| `max_title_chars` | `40` | 输出字符上限；提示词默认建议标题长 10–28 字符 |
| `statuses` | 进行中 / 待验证 / 已完成 / 持续优化 | 状态枚举 |
| `categories` | 需求 / BUG / 排查 / 调研 / 优化 / SQL / 运维 | 标题类型 |
| `custom_prompt` | `null` | 自定义标题提示词；必须要求返回单行 `TITLE: <标题>` |

状态是模型对对话进展的判断，仍可能判断不准确。需要固定名称时直接人工重命名，Hook 检测到后会停止接管该对话。

每次评估会产生额外模型请求，使用当前配置的模型提供方、认证和计费方式；提高 `every` 可以减少请求。不应把它理解为完全本地、无需模型服务的命名器。

## 暂停、升级与卸载

- 暂停：移除安装目录中的 `var/ENABLED`，或将 `every` 改为 `0`。
- 恢复：重新创建空的 `var/ENABLED`，并保证 `every` 大于 `0`。
- 升级：在新版源码目录重新运行安装命令；更新运行代码，保留现有 `config.json`。安装命令会重新启用 Hook。
- 卸载：运行以下命令，只移除本项目的注册并禁用 Hook，保留运行文件、自定义配置、日志和备份。

```powershell
py -3 scripts/install.py --uninstall --dry-run
py -3 scripts/install.py --uninstall
```

随后在 Codex 中重新加载 Hook。保留下来的本地文件由用户自行决定是否清理。

## 排查与隐私

- [故障排查与兼容性说明](docs/TROUBLESHOOTING.md)
- [工作原理与数据流](docs/ARCHITECTURE.md)
- [隐私与发布包内容](docs/PRIVACY.md)

`named` / `refreshed` 的 `channel: "desktop"` 表示桌面通道确认调用成功，**不代表用户界面已经重绘**。

## 开发与发布

```powershell
py -3 -B -m unittest discover -s tests -v
node --test tests/desktop_title.test.mjs
py -3 scripts/package.py
```

发布包生成在 `dist/codex-smart-title-v<版本>.zip`，按固定清单选择文件，不包含运行数据、个人配置和 Git 元数据。相同目标压缩包已存在时拒绝覆盖。

目录布局：

```text
hooks/                    运行代码
scripts/                  安装、卸载与发布打包
examples/                 Hook 注册配置示例
tests/                    离线回归检查
docs/                     原理、排查、隐私和 GitHub 发布说明
.github/                  CI 与 Issue 模板
config.example.json       默认配置
LICENSE                   MIT 许可证
```

提交与发布步骤见 [CONTRIBUTING.md](CONTRIBUTING.md) 和 [docs/PUBLISHING.md](docs/PUBLISHING.md)。

## 社区

本项目已在 [LINUX DO](https://linux.do/) 社区分享与交流，欢迎各位佬友提 Issue / PR 一起完善。

## 许可证

[MIT](LICENSE)。
