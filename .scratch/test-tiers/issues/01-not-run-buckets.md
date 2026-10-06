# 01: 未跑桶泛化（让第三条档的改动变小）

**What to build:** 把「未跑射程」那一句从今天硬编码的**一档**（全量档）泛化成**一张桶列表**：收集集里没收集到的、**声明过的**档，按固定顺序 fast → full → self-test 各一句，单位一律 cases；三个使用点（汇总行 `[RESULT]` 的从句、结果文件头部的 `not-run` 键、`--list` 的 `[INFO]` 行）都由这同一份列表产出，不再各自硬编码档名。

**一处刻意的可见变化**：全量档跑今天会印一句退化的 `full tier 0 cases`（它是「hidden 硬编码成空」的产物，不是信息），泛化之后**它消失**——列表为空时那一句整体不出现。快档跑的那一句与 `--list` 的快档两行**逐字不变**。

**Blocked by:** None (can start immediately)

**Status:** 已实施（分支 impl/tiers-01，worktree .dsh/wt/tiers-01，实现 sha c9c7edc；实现者死在写票面之前 —— 落地记录与判官复验由 tech lead 补记，见下面的 Comments）

- [x] 三个使用点读的是同一份桶列表（同一份数据、同一处拼字符串），不再各自硬编码档名
- [x] 快档跑的 `[RESULT]` 从句、头部 `not-run` 键、`--list` 的两行 `[INFO]` **逐字不变**（贴出改动前后的两份文本对照）
- [x] 全量档跑不再出现 `full tier 0 cases`；钉它的那条既有断言改成钉「没有」并写明为什么（旧断言钉的是噪声）
- [x] 桶列表为空时三处都不出现（同一条规则，不是三个特例）
- [x] 反证：在假仓库夹具里塞进一张假登记表（一个假档、一条假模块）⇒ 那一句出现在三处，且顺序在 full 之后；把它拿掉 ⇒ 那句消失
- [x] 报告里贴出改动前后两次整跑的 stdout 与结果文件头部（原始输出）
## Comments

**落地（实现者提交 c9c7edc；实现者在写票面之前就死了，这份落地记录与复验由 tech lead 补记）**

实现：`TIER_SCOPE`（唯一一份档声明，顺序 = 射程自报的顺序；每项 = 档名 / 这一档**额外**收集的移出表（表对象本身）/ 跑到它的命令）→ `uncollected_buckets(pattern, tier)` → `buckets_text(pattern, tier, counts, with_modules)`：

* 三个使用点同源：`[RESULT]` 从句与头部 `not-run` 键是同一份文本的两个变体（`with_modules`），`--list` 逐桶一行也读同一份桶列表；用例数由调用点在 `whole_run` 里**一次** `count_worker(桶里所有模块的并集)` 数好交给三处（不再各数一遍）。
* 桶 = 排在本次档**之后**的档所收集的（按 pattern 过滤）减去本次收集的（按 pattern 过滤）；空桶不进结果。
* `whole_run` 顶上的名单判据改成「`TIER_SCOPE` 里出现过的每一张不重复的表各跑一次 `registry_problems`」（全量档那张被自动覆盖；票 02 往表里加东西也自动进判据）。
* 判据：新增 `tests/test_run_all_tiers.py` 的 `NotRunBucketsComeFromOneListTest`（假档注入的三处同源 + 顺序在 full 之后 + 两条对照臂：拿掉假档那句就消失、桶列表为空时三处都不出现）；`FastTierIsACollectionLayerTest.test_the_full_tier_collects_it` 与 `tests/test_run_all_foreign_binary.py` 里那两条旧断言改成钉「没有」，并写明旧断言钉的是噪声。

**逐字不变（真仓快档 `--list` 的桶行，改动前后逐字相同）**

主检出的 base runner 与本分支各跑一次 `mise run test --no-build --list`，那一行逐字相同（22 个模块、同一句命令）：

    [INFO] 22 more modules belong to the full tier (not collected this time): test_03_qt_whitelist, ..., test_tools_mise_test; run them with: mise run test --tier full

快档的 `[RESULT]` 从句与头部 `not-run` 键由 `test_run_all_tiers.py` 的两条既有判据逐字钉住（那两条断言一个字都没改）。

**那句退化的 `full tier 0 cases` 消失**

改动前（真仓全量档 `build/test-results/20261006T042349Z-full-j8.txt` 的头部）：

    not-run = full tier 0 cases (run them with: mise run test --tier full); foreign build 0 cases

改动后（假仓库全量档，`test_the_full_tier_collects_it` 现在钉的就是这一条）：`[RESULT] ... ; not run foreign build 0 cases; prestage not run (...)`，头部 `not-run = foreign build 0 cases; prestage not run (...)` —— 桶句整体消失，foreign / prestage 两段照旧。

**判官复验（tech lead，在本分支上跑）**

* 8 个受影响的判据模块 94 条全绿：tiers 11 / foreign_binary 3 / result_file 13 / prestage 4 / parallel 11 / lock 4 / perf 8 / cold_start_budget 9 / blocks 31。两条需要一份不陈旧的 `build/mmdm.exe` 的真仓用例（stale_guard 那条、skip_path 那条）在没 build 的工作树里跑不了，留到合入后主检出的整跑。
* 独立反证一次（不用实现者那套）：把 `uncollected_buckets()` 强制 `return []` ⇒ `NotRunBucketsComeFromOneListTest` 红、点名它判的那句：

      AssertionError: 'full tier 3 cases (run them with: mise run test --tier full)' not found in '[RESULT] passed 2, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)'
      Ran 3 tests in 4.626s
      FAILED (failures=1)

  还原 ⇒ `Ran 3 tests in 5.546s / OK`。
* 实现者死的时候工作树里躺着的是它最后一条反证换进来的**基准版** `run_all.py`（它还没来得及还原）；它的提交 c9c7edc 是完好的。判官 `git checkout -- tests/run_all.py` 还原后复验并补记本票面。

**真仓两次快档整跑的原话（票面第 6 条，判官在合入后于主检出量）**

改动后（`mise run test`，结果文件 `build/test-results/20261006T073244Z-fast-j8.txt`）stdout：

    [RESULT] passed 1900, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 464 cases (run them with: mise run test --tier full); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)

改动前（`build/test-results/20261006T055439Z-fast-j8.txt`）头部：

    not-run = full tier 457 cases (modules: test_03_qt_whitelist, ..., test_tools_mise_test) (run them with: mise run test --tier full); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)

改动后头部同一格：

    not-run = full tier 464 cases (modules: test_03_qt_whitelist, ..., test_tools_mise_test) (run them with: mise run test --tier full); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)

两句的**模块名单 22 个逐字相同**、句子形状逐字相同；快档收集到的 `passed 1900` 也逐字相同。

那句里的用例数 457 → 464（+7）**不是这次改动带来的漂**，逐模块归因得出来：`test_run_all_tiers` 8 → 11（本票新加的三条）、`test_tools_mise_test` 28 → 32（票 02 入口点那一半新加的四条），其余 20 个全量档模块的条数在 `aa6e997` 与现在**逐个相同**（判官在 `aa6e997` 的工作树与主检出上各跑一次 `python tests/run_all.py --_count <那 22 个模块>` 量的，原始 `[COUNTS]` json 见那份测量记录）。

那句退化的 `full tier 0 cases`：真仓改动前的原文在全量档 `build/test-results/20261006T042349Z-full-j8.txt` 的头部（`not-run = full tier 0 cases (run them with: mise run test --tier full); foreign build 0 cases`）。合入票 02 的 runner 那一半之后，真仓全量档的同一格会变成 `self-test tier N cases (...)`（`full tier` 那半再也不出现）—— 这是 spec 要的形状；而「桶句整体消失、只剩下 foreign / prestage 两段」这个中间形态由 `test_the_full_tier_collects_it` 在假仓库上逐字钉住（它的原始输出见上面那一节）。
