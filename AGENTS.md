# AGENTS.md

MikuMikuDream: MikuMikuDance 的编辑、预览、烘焙管线，GUI + CLI。

## 测试、构建与打包

使用 mise 命令，会自动处理环境变量和前置要求

```bash
mise run build              # 配置 + 构建开发版 -> build/mmdm.exe
mise run test [--tier full|--no-build] # 日常不带参数执行快速档，发布与收尾 --tier full 执行全量档
mise run test --tier self-test          # 只跑对仓库里非产品那一半（测试机器 + 读数机器）的测试，改动涉及它们时使用
mise run readings -- verdict <一份读数>  # 读一份已经存在的测试读数（build/test-results/*.jsonl|*.txt）
mise run bench              # 跑一次 bench 并留下读数 -> build/bench-results/（一跑一份，人读 + 同名机读孪生）
mise run pack               # 便携构建 + 判据 + zip
mise run portable-build     # 只构建便携版，不打包
mise run clean              # 清理 .dsh/ 与 build/ 下的临时文件（白名单之外全删；默认只打印计划）
```

- `test` 默认自动构建测试所需产物：快速档与自检档 `build`，全量档 `build` + `portable-build`。如果使用 `--no-build` 跳过自动构建，请提前手动构建所需产物。
- 快速档是全量档的子集。优先使用快速档和 `--pattern`，禁止在迭代过程中、对全绿无把握时运行全量档。反复运行全量档非常昂贵。
- 本机有 14 个逻辑核心；runner 默认 `-j 8`。确认没有别人也在这台机器上跑东西时，用 `-j 14` 运行测试。
- `bench` 默认先 `build`，`--no-build` / `--mmdm` 与 `test` 同形。
- `readings` 常用动词 `verdict <读数>`（身份、计数、退出码）、`failures <读数>`（失败用例与理由）、`compare <读数A> <读数B>`（比较两次测试的变化）。完整用法读 `tools/test_readings.py` 的头注释。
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
- 少些或不写注释，每处注释或 docstring 都要上报必须写的理由。
- 源文件长度限制：代码文件（`.py` / `.cpp` / `.h` 等）一律 ≤1500 行，超了就按概念拆；文档（`docs/**`、`*.md`）不受这条约束。
- 禁止在非 `.md` 文件（注释, 字符串字面量，`.txt`，etc）中使用 MarkDown 语法。在 `.md` 文件中对 MarkDown 语法保持克制，不要每个专有名词都用粗体。
- 保持 docs 整洁且极简，不要在其中记录历史
- 被钉的文本文件（字节被 sha256 记账、或被逐字节比对：`tools/saba_harness/` 的六份配方、`profiles/stable.json`、`scripts/mmd_oracle_collect.py`）不许有注释与字符串散文，说明写进旁边的 `.md`；纯散文（`*.md`）不许被钉。改了被钉的字节就在同一个提交里重钉它记下的 sha。

## Agent skills

### Issue tracker

Issues live as markdown files in this repo. See `docs/agents/issue-tracker.md`.

### Domain docs

Multi-context: `GLOSSARY-MAP.md` routes to one glossary per context under `docs/glossary/`, and every decision lives in `docs/adr/`. See `docs/agents/domain.md`.
