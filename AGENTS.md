# AGENTS.md

MikuMikuDream: MikuMikuDance 的编辑、预览、烘焙管线，GUI + CLI。

## 测试、构建与打包

使用 mise 命令，会自动处理环境变量和前置要求

```bash
mise run build
mise run test [--tier full]  # 日常不带参数执行快速档，发布与收尾 --tier full 执行全量档
mise run pack [--build-only] # 打包便携版zip，传 --build-only 只构建不打包
```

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
