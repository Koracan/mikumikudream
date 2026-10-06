# 02: 第三条档 self-test 与 pattern 覆盖档位

**What to build:** 端到端让「判测试机器的那批用例」有自己的档，并让显式 pattern 越过档位：

* `mise run test --tier self-test` 只收集那 14 个自检模块，只建开发版（绝不建便携版），一次 configure；
* 显式 `--pattern` 取消档位、收集所有匹配模块（跨三档），结果文件头部写 `tier = pattern` + `tier-requested = <档>`（只在覆盖时出现）；
* 显式写默认那个 pattern 串（`test_*.py`）在**建之前**被拒（rc=2，判词说明这是默认 pattern、收集集由档位决定）；
* 射程自报：快档跑报 full + self-test 两个桶、全量档跑报 self-test 一个桶（单位 cases、顺序固定）；`self-test` 与 pattern 两种模式**三处都不报**（`[RESULT]` 从句、头部 `not-run` 键、`--list` 的 `[INFO]` 行）；
* 「哪些模块算自检」由模块源码里的 `# SELF-TEST-MODULE: <被测入口>` 标记自报，登记表与标记双向判。

**Blocked by:** 01

**Status:** 进行中（入口点那一半已实施，runner 那一半在别的工作树；分支 impl/tiers-02-entry，worktree .dsh/wt/tiers-02-entry，实现 sha 4bea55a）

- [ ] `--tier self-test` 收集恰好 14 个模块（`--list` 可查），且入口点只 configure 一次、不建便携版
- [ ] 三档集合：快档 = 全集 −(FULL ∪ SELF)、全量档 = 全集 − SELF、自检档 = SELF；两表不相交；三档并集恰好覆盖 `tests/test_*.py`（双向，多出来/漏掉的都点名）
- [ ] 标记 ↔ 登记表双向判：漏登记 ⇒ 红；多登记（表里有、源码无标记）⇒ 红；标记里被测入口为空 ⇒ 红；每条理由非空且说出被测对象
- [ ] pattern 覆盖：显式 pattern 能收到全量档模块（正控）；头部有 `tier = pattern` 与 `tier-requested`；不给 pattern 时**没有** `tier-requested`（反证）
- [ ] 默认 pattern 串被拒（rc=2，判词点名它、并说清收集集由档位决定），且**在建之前**判；窄一点的 pattern 不被拒（反证）；命中不存在的名字仍 rc=0（既有断言必须仍绿）
- [ ] 射程句按模式出现/消失，双向钉：快档两句、全量档一句（都带 cases 与「用哪条命令跑到」）、self-test 与 pattern 三处都没有
- [ ] 入口点 usage 与判词列出三个档名；非法档名仍在建之前被拒（既有那条加粗标记的判法照用）
- [ ] 14 个模块源码各加一句标记；三份同源的「清空登记表」夹具函数都多清一张表
- [ ] ADR-0028 写好（第三条档、full 不含自检、每档建什么、pattern 覆盖、两种模式不报射程的理由），ADR-0020 加指针，ADR 索引 / AGENTS.md 命令列表 / 测试准则 §4（只写一句方向性建议，不写文件清单）/ 构建文档的两行命令 / `mise.toml` 注释与 `portable-build` 描述 同步
- [ ] 三次整跑绿并各贴结果文件路径：`mise run test`、`mise run test --tier full`、`mise run test --tier self-test`
- [ ] 每条新判据都有正控 + 反证（准则 §1：反证要能让那条判据真的红，并贴红/绿原始输出）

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

