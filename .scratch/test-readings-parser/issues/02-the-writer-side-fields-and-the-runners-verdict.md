# 02: 写入端那四件字段 + runner 收尾印 verdict（后置，未派）

**What to build:** 需求书 `../spec.md` §一 的四件（**提案**，解析器造不出来）：

1. `header` 从散文变结构化：`run_id / checkout / branch / head / dirty / exe_sha256 / exe_mtime / stale(bool) / cpu_count`。
2. `module` 记录补 `passed / failed / errored / skipped / unknown / elapsed`（今天只有 cases/blocks/冷启/status ⇒ 想知道「哪个模块红了几条」得自己 join 三千多条 case）。
3. `block` 记录补现场：`log_path`（或尾巴几百字节的 `tail`）。
4. `header.compare` 结构化（它是「怎么比两趟」的中心定义）。

**外加**（同一票，因为都是「一处来源」）：runner 收尾时调解析器印 `verdict`（2–6 行）—— 这正是 `§四` 表里那一行，也是唯一让跑档位依赖解析器的地方，所以它与上面四件**同一票、同一棵树**。

**Blocked by:** 01（先把解析器的库与 CLI 做出来）+ 「判据不读负载」那一族的 runner 票（01/02/03）落地 —— 它们正在改同一个写入端。

**Status:** proposed（等用户发话再派）

**候选（可能同票、可能要另立）**：一条 ADR 把读数的词汇（run / tier / block / case / 未跑 / 形状事实）钉下来，并更新 `docs/adr/summary.md`。需求书 §七 说「读数格式算架构决定」。

**验收（草稿，派的时候按当时的主干收紧）**：写端四件各有一条会红的反证（拿坏字段喂解析器 / 喂判据）；`tests/test_run_all_result_file.py` 与 `tests/test_readings_report.py` 两向对账；快档 + 自检档各一趟 0/0/0；`docs/agents/test-disciplines.md` 那一行跟着更新。

## 消费者（后加的，来自解析器那一族）

`tools/test_readings.py`（票 readings/01 已落地）现在只能问**那份读数那棵树今天**的 HEAD，并在 `verdict` 里带一行 note 明说这件事 —— 因为文件里没有 `head` / `dirty` 格。**这两格落地之后，解析器那条 note 必须消失**（读数自带身份，不让读的人去猜时点）。这就是本票第 1 条那两格的第一个具体消费者。