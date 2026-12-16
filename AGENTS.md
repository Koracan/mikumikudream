# AGENTS.md

MikuMikuDream: MikuMikuDance 的编辑、预览、烘焙管线，GUI + CLI。

## 构建

使用 mise 命令，会自动处理环境变量和前置要求

```bash
mise run build              # 配置 + 构建开发版 -> build/mmdm.exe（Windows）/ build/mmdm（Linux）
mise run portable-build     # 只构建便携版，不打包
mise run pack               # 便携构建 + 归档（Windows: .zip / Linux: .tar.gz）
mise run minimal-pack       # 开发版（MMDM_PORTABLE_BUILD=OFF）+ 最小包归档（Windows: .zip / Linux: .tar.gz）
```

任务的声明与全部环境变量默认值在 `mise.toml`；需要分支与退出码的入口逻辑在 `mise-tasks/`（mise 的 file task）。
手动运行 `build/mmdm_gui.exe` 需要先把 Qt (`.local/qt/6.12.1/msvc2022_64/bin`) 放入 `PATH`。

## Guidelines

### 任何修改必读

- 哲学，与用户要求同等效力: `PHILOSOPHY.md`.
- 代码中的字符串字面量一律使用英文，CJK集中放在 `src/mmd/names.h`；注释中不准引用文档。
- 少些或不写注释，每处注释或 docstring 都要上报必须写的理由。
- 源文件长度限制：代码文件一律 ≤1500 行，超了就按概念拆；文档（`docs/**`、`*.md`）不受这条约束。
- 禁止在非 `.md` 文件中使用 MarkDown 语法。在 `.md` 文件中对 MarkDown 语法保持克制，不要每个专有名词都用粗体。
- 禁止在 `src/` 实现功能前读 `tests/` 的内容。不以现存测试为理由约束更改。测试红了，优先考虑把测试适配到产品。如果测试的主语已不存在，则直接删除。
- 保持 docs 整洁且极简，不要在其中记录历史
- 验收读数不进产物：截图、JSON、日志被 .gitignore

### 按需查看

- 加新功能 `docs/agents/adding-feature.md`.
- 跑测试、看测试读数 `docs/agents/test-running.md`.
- 写测试的准则 `docs/agents/test-disciplines.md`.
- 需要了解构建系统: `docs/build/`.
- 架构决策记录的目录 `docs/adr/summary.md`.
- 本机目录（`.local/`、`.tmp/`、`.agents/`）的用法：`docs/agents/workspace-layout.md`
- 无人值守驱动真实 MikuMikuDance 取观测：`docs/agents/mmd-harness.md`
- 调算子、取某个可执行文件的算子表、`--api-json` 的格式：`docs/agents/operator-usage.md`
- 写性能敏感的实现、拼文本、改不可变值：`docs/agents/performance.md`

## Agent skills

### Issue tracker

Issues live as markdown files in this repo. See `docs/agents/issue-tracker.md`.

### Domain docs

Multi-context: `GLOSSARY-MAP.md` routes to one glossary per context under `docs/glossary/`, and every decision lives in `docs/adr/`. See `docs/agents/domain.md`.
