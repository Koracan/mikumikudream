# AGENTS.md

MikuMikuDream: MikuMikuDance 的编辑、预览、烘焙管线，GUI + CLI。

## 测试、构建与打包

使用 mise 命令，会自动处理环境变量和前置要求

```bash
mise run build              # 配置 + 构建开发版 -> build/mmdm.exe
mise run test [--tier full|--no-build] # 不带参数：建开发版 + 快速档；--tier full：再便携版 + 全量档；--no-build：一份都不建
mise run pack               # 便携构建 + 判据 + zip
mise run portable-build     # 只构建便携版，不打包（mise run test --tier full 的第二份构建）
```

任务的声明与全部环境变量默认值在 `mise.toml`；需要分支与退出码的入口逻辑在 `mise-tasks/`（mise 的 file task）。

## Guidelines

- 架构决策记录的目录 `docs\adr\summary.md`.
- 测试准则 `docs\agents\test-disciplines.md`.
- 如何使用临时文件夹 `.dsh\`：`docs/agents/dsh-layout.md`
- Windows 平台相关陷阱 `docs\agents\windows-pitfalls.md`.
- 无人值守驱动真实 MikuMikuDance 取观测：`docs/agents/mmd-harness.md`
- 需要了解构建系统: `docs\build\`.
- 保持 docs 整洁且极简，不要在其中记录历史

## Agent skills

### Issue tracker

Issues live as markdown files under `.scratch/<feature>/` in this repo. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: `CONTEXT.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.
