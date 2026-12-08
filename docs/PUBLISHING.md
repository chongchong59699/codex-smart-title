# 发布到 GitHub

项目已具备本地源码、许可证、安装工具、离线测试和 CI。创建 GitHub 仓库与推送由仓库所有者执行。

## 首次提交

使用 PowerShell 7，在项目根目录执行：

```powershell
git status --short
py -3 -B -m unittest discover -s tests -v
node --test tests/desktop_title.test.mjs

git add .
git diff --cached --stat
git commit -m "feat: 整理 Codex 自动标题 Hook 开源项目"
```

`PROJECT_MEMORY.md` 和其他个人 Markdown 默认忽略；README、变更记录、贡献说明、安全说明和 `docs/` 下的公共文档显式保留。

发布前确认 MIT 许可证与版权信息符合仓库所有者的选择；需要其他许可证时先调整 `LICENSE` 和 README。

## 创建远程仓库并推送

在 GitHub 创建 `codex-smart-title` 空仓库，不再自动生成 README 或许可证。将下面的 `YOUR_ACCOUNT` 替换成真实账号：

```powershell
git remote add origin https://github.com/YOUR_ACCOUNT/codex-smart-title.git
git push -u origin main
```

建议仓库简介：`Codex 中文自动标题与任务状态 Hook，支持首轮命名保护和桌面后台标题同步。`

建议 Topics：`codex`、`hooks`、`python`、`automation`、`chat-title`。

## 发布压缩包

```powershell
py -3 scripts/package.py
```

检查输出 ZIP 的文件清单，将压缩包作为 GitHub Release 附件上传。`dist/` 已忽略，不需要提交压缩包到源码仓库。

若该版本 ZIP 已存在，打包脚本拒绝覆盖；可以更换 `--output-dir`，或更新版本后打包。更新版本时也同步 `CHANGELOG.md` 和 RPC 客户端版本。

## 仓库设置

推送后查看 GitHub Actions 检查结果。需要接收敏感问题时，可在 GitHub Security 设置中启用私密漏洞报告；文件模板本身不会自动启用该功能。
