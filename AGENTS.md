# AGENTS.md

MikuMikuDream: MikuMikuDance 的编辑、预览、烘焙管线，GUI + CLI。

## Guidelines

- 测试准则 `docs\agents\test-disciplines.md`. —— 两条硬规矩：① 每个守护检查都必须有一条**会失败的路径**（正控 + 反证：先红 → 修好 → 转绿；「自证不算证据」）；② **跳过用例必须打印**原因、它找过的**所有路径**、以及取回命令；skip 基线 0 条。
- `.dsh/` 的四类东西与「库能依赖谁」：`docs/agents/dsh-layout.md` —— 硬规矩：库只能依赖**第三方资源**与**工具链**；一次性物（worktree/日志）永不可依赖；**缓冲（采集/真值）必须被消费**（入库，或把数字/sha256/命令摘要进 ADR 或票面后再删）。
- 文档契约判据（判 `docs/**` 与 `AGENTS.md` 的说法）住在 `docs/verify/`，**默认不在全量套件里**：改过文档之后跑 `<python> docs/verify/run_all.py`（入口、0-skip 基线与「每条都要有会失败的路径」见 `docs/verify/README.md`）。

## Agent skills

### Issue tracker

Issues live as markdown files under `.scratch/<feature>/` in this repo. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: `CONTEXT.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.
