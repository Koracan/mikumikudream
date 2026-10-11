# AGENTS.md

MikuMikuDream: MikuMikuDance 的编辑、预览、烘焙管线，GUI + CLI。

## 测试、构建与打包

使用 mise 命令，会自动处理环境变量和前置要求

```bash
mise run build              # 配置 + 构建开发版 -> build/mmdm.exe
mise run test [--tier full|--no-build] # 日常不带参数执行快速档，发布与收尾 --tier full 执行全量档
mise run test --tier self-test          # 只跑对仓库里非产品那一半（测试机器 + 读数机器）的测试，改动涉及它们时使用
mise run bench              # 跑一次 bench 并留下读数；跑之前先声明 MMDM_TEST_LOAD -> build/bench-results/（一跑一份，人读 + 同名机读孪生）
mise run pack               # 便携构建 + 判据 + zip
mise run portable-build     # 只构建便携版，不打包
mise run clean              # 清理 .dsh/ 与 build/ 下的临时文件（白名单之外全删；默认只打印计划）
```

- `test` 默认自动构建测试所需产物：快速档与自检档 `build`，全量档 `build` + `portable-build`。如果使用 `--no-build` 跳过自动构建，请提前手动构建所需产物。
- `bench` 与 `test` 同级，但**不进任何一档**（快档 / 全量档 / 自检档都不收它）：被它守护的契约一改就**必须**跑一次，跑之前先声明 `load=`（`MMDM_TEST_LOAD`，与测试那一侧同一个变量名），运行纪律见 `docs/agents/test-disciplines.md`。默认先 `build`，`--no-build` / `--mmdm` 与 `test` 同形。
- `bench` 的读数是一跑一份：`build/bench-results/<UTC>-<label>.txt`（人读）+ 同名 `.jsonl`（机读孪生，两份同源）。bench 自己那台机器的判据住在自检档 `tests/test_run_all_bench_machine_face.py`。
- `clean` 加 `--apply` 才会真执行删除，`--keep` / `--purge` 用来保留一条 / 点名删一条（即使在白名单内）。
- 任务的声明与全部环境变量默认值在 `mise.toml`；需要分支与退出码的入口逻辑在 `mise-tasks/`（mise 的 file task）。

## Guidelines

- 哲学，与用户要求同等效力: `PHILOSOPHY.md`.
- 架构决策记录的目录 `docs/adr/summary.md`.
- 测试准则 `docs/agents/test-disciplines.md`.
- 如何使用临时文件夹 `.dsh/`：`docs/agents/dsh-layout.md`
- Windows 平台相关陷阱 `docs/agents/windows-pitfalls.md`.
- 无人值守驱动真实 MikuMikuDance 取观测：`docs/agents/mmd-harness.md`
- 需要了解构建系统: `docs/build/`.
- 除必要情况外，代码中的字符串字面量一律使用英文；注释、docstring 不做要求。
- 保持 docs 整洁且极简，不要在其中记录历史

## Agent skills

### Issue tracker

Issues live as markdown files under `.scratch/<feature>/` in this repo. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: `CONTEXT.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.
