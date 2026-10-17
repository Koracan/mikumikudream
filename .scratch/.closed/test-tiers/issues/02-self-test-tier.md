# 02: 第三条档 self-test 与 pattern 覆盖档位

**What to build:** 端到端让「判测试机器的那批用例」有自己的档，并让显式 pattern 越过档位：

* `mise run test --tier self-test` 只收集那 14 个自检模块，只建开发版（绝不建便携版），一次 configure；
* 显式 `--pattern` 取消档位、收集所有匹配模块（跨三档），结果文件头部写 `tier = pattern` + `tier-requested = <档>`（只在覆盖时出现）；
* 显式写默认那个 pattern 串（`test_*.py`）在**建之前**被拒（rc=2，判词说明这是默认 pattern、收集集由档位决定）；
* 射程自报：快档跑报 full + self-test 两个桶、全量档跑报 self-test 一个桶（单位 cases、顺序固定）；`self-test` 与 pattern 两种模式**三处都不报**（`[RESULT]` 从句、头部 `not-run` 键、`--list` 的 `[INFO]` 行）；
* 「哪些模块算自检」由模块源码里的 `# SELF-TEST-MODULE: <被测入口>` 标记自报，登记表与标记双向判。

**Blocked by:** 01

**Status:** 两半都已实施（runner：分支 impl/tiers-02-runner，worktree .dsh/wt/tiers-02-runner，实现 sha 5bee855 + 判据 sha ede7d08；入口点：sha 4bea55a；文档那一半已合入 master）。只剩三次真仓整跑的收尾记录。

- [x] `--tier self-test` 收集恰好 14 个模块（`--list` 可查），且入口点只 configure 一次、不建便携版
- [x] 三档集合：快档 = 全集 −(FULL ∪ SELF)、全量档 = 全集 − SELF、自检档 = SELF；两表不相交；三档并集恰好覆盖 `tests/test_*.py`（双向，多出来/漏掉的都点名）
- [x] 标记 ↔ 登记表双向判：漏登记 ⇒ 红；多登记（表里有、源码无标记）⇒ 红；标记里被测入口为空 ⇒ 红；每条理由非空且说出被测对象
- [x] pattern 覆盖：显式 pattern 能收到全量档模块（正控）；头部有 `tier = pattern` 与 `tier-requested`；不给 pattern 时**没有** `tier-requested`（反证）
- [x] 默认 pattern 串被拒（rc=2，判词点名它、并说清收集集由档位决定），且**在建之前**判；窄一点的 pattern 不被拒（反证）；命中不存在的名字仍 rc=0（既有断言必须仍绿）
- [x] 射程句按模式出现/消失，双向钉：快档两句、全量档一句（都带 cases 与「用哪条命令跑到」）、self-test 与 pattern 三处都没有
- [x] 入口点 usage 与判词列出三个档名；非法档名仍在建之前被拒（既有那条加粗标记的判法照用）
- [x] 14 个模块源码各加一句标记；三份同源的「清空登记表」夹具函数都多清一张表
- [x] ADR-0028 写好（第三条档、full 不含自检、每档建什么、pattern 覆盖、两种模式不报射程的理由），ADR-0020 加指针，ADR 索引 / AGENTS.md 命令列表 / 测试准则 §4（只写一句方向性建议，不写文件清单）/ 构建文档的两行命令 / `mise.toml` 注释与 `portable-build` 描述 同步
- [x] 三次整跑绿并各贴结果文件路径：`mise run test`、`mise run test --tier full`、`mise run test --tier self-test`
- [x] 每条新判据都有正控 + 反证（准则 §1：反证要能让那条判据真的红，并贴红/绿原始输出）

## Comments

### 我负责的 checklist 条目（入口点那一半，已落地）

- 「`--tier self-test` …入口点只 configure 一次、不建便携版」：入口点那一半已落地（`TIERS` 加第三档、`build_plan()` 给 self-test 只排 `mise run build`、自报行点名 self-test 档）；「收集恰好 14 个模块」由 runner 那一半的登记表决定。
- 「默认 pattern 串被拒…且在建之前判；窄一点的 pattern 不被拒（反证）；命中不存在的名字仍 rc=0」：已落地（`DEFAULT_PATTERN` 常量 + `refuse_default_pattern()`，在建之前判、任何模式都拒，含 `--list`）。
- 「入口点 usage 与判词列出三个档名；非法档名仍在建之前被拒」：已落地（`RUNNER_FLAG_LIST` / `USAGE` / `refuse_tier()` 三处同步成三档；非法档在建之前拒这条纪律未动）。
- 「mise.toml 注释与 portable-build 描述 同步」：已落地（注释块补 self-test 档；portable-build 描述写明只由全量档追加）。
- 「每条新判据都有正控 + 反证」：已落地（下面逐条贴原始输出）。

不属于我、未勾的条目：三档集合与登记表、标记双向判、pattern 覆盖的头部键、射程句、14 个模块源码标记、`without_registries` 名单循环（票面明确那是 runner 那一半）、ADR-0028 与 AGENTS.md / 测试准则 §4 / 构建文档同步、三次真仓整跑 —— 前七条是 runner 那一半（别的工作树），文档同步与整跑不在我这个工作树的边界内（不许动 docs/**、AGENTS.md，且这棵树没有 build/）。

### 每条判据的正控与反证（原始输出）

命令都在 worktree 根跑：`mise exec -- python tests/test_tools_mise_test.py -v <选择子>`。

**1. 自检档只 configure 一次、绝不建便携版** — `TestTaskCompositionTest.test_the_self_test_tier_configures_once_and_never_builds_the_portable_one`

正控（实现后）：
```
test_the_self_test_tier_configures_once_and_never_builds_the_portable_one ... ok
```
反证（把 `TIERS` 临时改回两档，跑同一条）：
```
FAIL: test_the_self_test_tier_configures_once_and_never_builds_the_portable_one
AssertionError: 6 != 0 : ... [FAIL] --tier self-test is not a tier: pick fast or full
[FAIL]   the tier is checked here, before anything is built
```
还原后转绿：`ok`。

**2. 默认 pattern 在建之前被拒** — `TestEntryPointArgumentRoutingTest.test_the_default_pattern_is_refused_before_anything_is_built`

正控（实现后）：`ok`（rc=6、判词点名 `test_*.py` 与「decided by the tier」、`configure_args(repo,"build") == ""`、marker 不存在、没有 `[stub] run_all`；配 `--list` 也一样拒）。
反证（把新增的拒绝整段临时去掉，跑同一条）：
```
FAIL: test_the_default_pattern_is_refused_before_anything_is_built
AssertionError: 0 != 6 : ... [INFO] tier fast: mise run build (dev -> ...\build-default-pattern\build)
... [fake cmake] configure / [fake cmake] build ...
[stub] run_all ran with ['--mmdm', '...\build\mmdm.exe', '--pattern', 'test_*.py']
[OK] tests
```
—— 拒绝去掉之后它真的建了一次、把 `test_*.py` 原样交给了 runner（正是那条隐蔽的「跑一切」）。还原后转绿：`ok`。

**3. 三档名** — `test_help_prints_the_usage_without_building_or_running`（另两条既有断言 `--tier fast|full|self-test` / `fast or full or self-test` 同步更新）

正控（实现后）：`ok`。
反证（把 usage 里那行临时改回两档，跑同一条）：
```
FAIL: test_help_prints_the_usage_without_building_or_running
AssertionError: '--tier fast|full|self-test' not found in "... --tier fast|full      fast (default) = the fast tier; ..."
```
还原后转绿：`ok`。

**4. 对照臂（同一条判据的另一半，不许省）**

- `test_a_narrower_pattern_is_let_through_to_the_runner`：`run_driver(repo, args=("--pattern", "test_zzz_*.py"))` ⇒ rc=0 且 `stub_argv` 里有 `--pattern` 与 `test_zzz_*.py` —— 实现前后都绿。
- `test_a_pattern_matching_nothing_is_still_let_through`：`--pattern test_zzz_nothing.py` ⇒ rc=0 —— 实现前后都绿。

### 跑过的命令与结果

- `mise exec -- python tests/test_tools_mise_test.py -v <7 条选择子>`（只改测试、未改入口点）：`FAILED (failures=5)` —— 5 条新/更新判据红（每条红里都点名它判的东西），2 条对照臂绿。
- 同命令（实现后）：`OK`（7 条全绿）。
- 反证三次：各跑单条选择子，红 → 还原 → 绿（原始输出见上）。
- `mise exec -- python tests/test_tools_mise_test.py -v`（全模块）：`Ran 32 tests in 129.191s` / `OK`。
- 提交：`4bea55a`（分支 impl/tiers-02-entry，3 个文件：mise-tasks/test.py、mise.toml、tests/test_tools_mise_test.py）。

### 报上去的决定（spec 没覆盖，没悄悄改 spec）

- 票面写默认 pattern 拒绝是 **rc=2**，但冻结契约与 spec 的 Implementation Decisions 都写明入口点这条是 **rc=6**（入口点的 2 是「构建失败」，参数拒绝一律 6）。我按冻结契约实现（rc=6）；票面那处 rc=2 是旧写法，请判官知悉。
- 默认 pattern 的匹配按**逐字精确匹配**（`test_*.py`），不做大小写折叠：契约写的是「显式写出这个串」。
- 除票面点名的判据外，我按冻结契约「在任何模式下都拒（包括配 `--list`），一条规则」加了一条 `--list` 配默认 pattern 也拒的子判据（在同一条用例里，不另起一条）。
### runner 那一半（已落地；实现者第二次死在提交前，判官补完并补记这一节）

**实现**（分支 impl/tiers-02-runner）

- 提交 `5bee855`（16 个文件）：`TIER_SCOPE` 加 self-test 档；`SELF_TEST_ONLY` 14 条（6 条从 `FULL_TIER_ONLY` 搬来并按「说出被测对象」改写，8 条新写）；`SELF-TEST-MODULE:` 标记 + 与登记表双向判（`self_test_registry_problems()`，进 `whole_run()` 开头 rc=2，只认注释 token）；显式 `--pattern` 覆盖档位（跨三档收集，`--_pattern-override` 隐藏参数让父子算同一份收集集）；头部 `tier = pattern` + `tier-requested`（只在覆盖时出现，结果文件名/`[RUN]`/`[INFO]` 同标签）；默认 pattern 串建之前拒（rc=2 三行判词）；射程自报按模式分（self-test 与 pattern **三处都不报**：`[RESULT]` 从句整段不出现、头部 `not-run` 那一格不出现、`--list` 没有桶行）；14 个模块各加一句标记；三份同源 `without_registries` 各多清一张表。
- 提交 `ede7d08`（判据，3 个文件）：`tests/test_run_all_tiers.py`（三档集合双向、快档两个桶的顺序与命令、自检/pattern 不报射程 + 正控、标记双向三条反证、默认 pattern 被拒 + 窄 pattern 反证、`DEFAULT_PATTERN` 与 `mise-tasks/test.py` 两边不漂）；`tests/test_run_all_result_file.py` 新增 `RunLabelAndScopePerModeTest`（tier/tier-requested、两种模式没有 `not-run` 那一格、正控留一条普通跑）；`tests/test_run_all_parallel.py` 的隐藏参数名单加 `--_pattern-override`。

**判官替实现者补的两件事**

1. **修了一个真 bug**：实现者原来的 `tier_modules()` 是「rest ∪ 自己那几张表」，加进第三条档之后自检档收的是**全集 − FULL**（129 个模块）而不是 SELF。改成 `REST_GROUP怂0哨兵（快档 = rest、全量档 = rest + 重的、自检档 = **只**自己那一张表），`whole_run()` 的名单循环跳过 rest（它不是一张表）。
2. **补完它死时缺的接线**：`whole_run()` 开头的默认 pattern 拒绝 + `self_test_registry_problems()`；`reports_scope(args)` 短路（不报射程时桶列表为空、`not_run_text` 返回空串、头部那一格不出现、`[RESULT]` 的 `; not run …` 整段不出现）；`result_path` / 头部 `collected` 行 / `[RUN]` / `[INFO]` 全部用跑标签；短路路径（prestage 失败）同样处理。

**判官复验的原始输出（都在 runner 工作树上跑，逐模块）**

    test_run_all_tiers.py              Ran 22 tests   OK     （11 → 22：判据都是新加的）
    test_run_all_result_file.py        Ran 18 tests   OK     （13 → 18）
    test_run_all_parallel.py           Ran 11 tests   OK
    test_run_all_foreign_binary.py     Ran  3 tests   OK
    test_run_all_prestage.py           Ran  4 tests   OK
    test_run_all_perf.py               Ran  8 tests   OK
    test_run_all_cold_start_budget.py  Ran  9 tests   OK
    test_run_all_lock.py               Ran  4 tests   OK
    test_run_all_blocks.py             Ran 31 tests   OK  (73s)
    test_tools_mise_test.py            Ran 32 tests   OK  (131s)
    mise run test --no-build --list                 → 快档两个桶（full 16 模块、self-test 14 模块，顺序对）
    mise exec -- python tests/run_all.py --list --tier self-test  → [INFO] 180 cases (tier=self-test; 14 modules)，无桶行

三处**环境性**红（这棵树没有 `build/`，与本改动无关；主检出上整跑会覆盖）：`test_run_all_stale_guard.py` 的 `test_the_real_graph_attributes_sources_and_headers_per_binary` 与 `test_the_real_test_entry_still_passes_its_own_guard`（后者正是票面第 19 条里那条「命中不存在的名字仍 rc=0」）、`test_run_all_skip_path.py` 的 `test_a_missing_portable_build_skips_with_a_reason_and_a_retrieve_command` —— 三条都红在 `[FAIL] mmdm not found … build/mmdm.exe`。

**为什么三档集合那条判据比「模块集」而不是绝对条数**

实现者死前在查的「一个模块 `unittest` 出现在了 fast 列表里」就是这条：一份**没有 build/**` 的树里 `test_29_silent_flags` import 不进来，`--list` 只留下一行 `_FailedTest`（括号里是 `unittest.loader…`）。那是既有的环境性质（在 base 上一样），与本次改动无关 —— 所以新判据比模块集（`--list` 的用例 id 括号里取模块名 × 进程内 discovery），并把这份环境 import 不进来的模块两边都跳过、按条数抵掉；主检出上那种模块一个也没有，比较退化成精确相等。
### 三条验收整跑（判官在主检出上跑，原始输出）

    mise run test                     EXIT=0
      [RESULT] passed 1850, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 334 cases (run them with: mise run test --tier full); self-test tier 196 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
      build/test-results/20261006T083531Z-fast-j8.txt    （115 modules；头部 not-run 两桶、句子形状与改动前逐字相同、无 tier-requested）
    mise run test --tier self-test    EXIT=0
      [RESULT] passed 196, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
      build/test-results/20261006T083833Z-self-test-j8.txt （恰好 14 个模块；头部**没有** not-run 那一格、[RESULT] 从句里**没有** not run 尾句）
    mise run test --tier full         EXIT=0
      [RESULT] passed 2184, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run self-test tier 196 cases (run them with: mise run test --tier self-test); foreign build 0 cases
      build/test-results/20261006T085046Z-full-j8.txt    （131 modules；跑在 build/mmdm.exe 上，前置阶段喂的是这一轮刚建的 build/portable-build）

三档**恰好划分**同一份 2380 条：1850（快）+ 334（只属于全量档）+ 196（自检）= 2380，且三处互相印证 —— 快档跑报的 self-test 桶 196 == 自检档真的收集到的 196 == 全量档跑报的 self-test 桶 196。那句退化的 `full tier 0 cases` 在全量档跑的头部被 `self-test tier 196 cases (modules: …)` 取代（`full tier` 从此不再作为「没收集到的档」出现）。

第 19 条里那条「命中不存在的名字仍 rc=0」的既有断言（`tests/test_run_all_stale_guard.py` 的真仓用例，需要一份不陈旧的 exe）在自检档整跑里跑到了 —— 196 条里 failed/errored/skipped 都是 0。
