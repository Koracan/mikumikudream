# 万物皆算子：落地顺序与现场

base 提交：`0b00159b`（main，工作树干净）。文档已先行（PHILOSOPHY、ADR 0047、词汇表、spec），本批只写代码。
票面：`.scratch/all-things-are-operators/issues/`（票面为准）。

## 顺序（expand → migrate → contract）

| 波次 | 票 | 前置 |
| --- | --- | --- |
| 1 | 01 读数交回类型化的答案、03 `ask_path` 成算子、07 输入与播放走算子、08 常驻拍归宿主 | 无 |
| 2 | 02 补三格读数（01）、04 第二个模块消失（03）、05 脚本是文件（03）、06 落点只剩两种（05）、09/10 控件改读读数（01、02） | 见左 |
| 3 | 11 窗口不持会话（05、07、09、10）、12 没有全局窗口指针（08、11）、13 只读借条没有可写的一半（11）、14 声明表少四格（05、13）、15 入口表消失（05、07、11） | 见左 |

11 是收口：它要等 07、09、10 全部把直读直写搬走才编得过，不许提前删访问器。

## 每票的验收口径

- 一票一 commit，英文小写祈使句前缀：`readings:` / `ask:` / `input:` / `beat:` / `scripts:` / `landings:` / `refresh:` / `window:` / `borrow:` / `declarations:` / `entries:`。
- 一票一工作树 `.dsh/wt/opNN`，分支 `op/NN`，base 是当时的 main；主检出归 lead（集成档在主树跑）。
- 实现者报自己那趟 `mise run build` 与 `mise run test --tier fast` 的读数与结果文件路径；动到测试机器或构建入口时追加 `--tier self-test`。
- 全量档整跑只在收尾由 lead 跑一次；只收在全量档的模块用 `--tier full --pattern` 窄跑练到。
- 不新增判据（spec「判据决定」）；既有判据按行为改名/改落点，期望值只有"性质变了"才改，并在票面报告里写清换了哪几条。
- 票面由 lead 收账（标 landed、记 lead 那趟读数与前提），实现者不改 `.scratch/`。

## 进度

- **波次 1 派单**（base `0b00159b`）：01 → `.dsh/wt/op01`（4 核）、03 → `.dsh/wt/op03`（4 核）、07 → `.dsh/wt/op07`（3 核）、08 → `.dsh/wt/op08`（3 核）。
