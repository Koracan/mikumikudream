# AGENTS.md

MikuMikuDream: MikuMikuDance 的编辑、预览、烘焙管线，GUI + CLI。

## Guidelines

- 架构决策记录的目录 `docs\adr\summary.md`.
- 测试准则 `docs\agents\test-disciplines.md`.
- 如何使用临时文件夹 `.dsh\`：`docs/agents/dsh-layout.md`
- Windows 平台相关陷阱 `docs\agents\windows-pitfalls.md`.
- 构建与打包相关: `docs\build\`.
- 保持 docs 整洁且极简，不要在其中记录历史

## Agent skills

### Issue tracker

Issues live as markdown files under `.scratch/<feature>/` in this repo. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: `CONTEXT.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.
