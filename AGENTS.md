# AGENTS.md

MikuMikuDream: MikuMikuDance 的编辑、预览、烘焙管线，GUI + CLI。

## Guidelines

- 测试准则 `docs\agents\test-disciplines.md`. —— 两条硬规矩：① 每个守护检查都必须有一条**会失败的路径**（正控 + 反证：先红 → 修好 → 转绿；「自证不算证据」）；② **跳过用例必须打印**原因、它找过的**所有路径**、以及取回命令；skip 基线 0 条。

## Agent skills

### Issue tracker

Issues live as markdown files under `.scratch/<feature>/` in this repo. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: `CONTEXT.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.
