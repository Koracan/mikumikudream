# 53: 真值现场守卫**不许**被"被测的解析逻辑一坏就静默跳过"（两个独立判定必须一致，不一致 ⇒ 红）

**Status:** proposed

**由来**：合并票 48 与票 49 时撞车 —— 同一条 `RequiredTruthFilesTest` 的 marker，两种修法：
* 票 49（已合）：marker **委托**给唯一实现 `gt.site()`（候选表演进时自动跟随，不分叉）；
* 票 48（已合）：marker **故意不调用**被测的解析逻辑，自己按位置字面量走祖先链；它的理由 ——「解析一被改坏，标记也跟着消失 ⇒ 守卫自己也静默 skip ⇒ 又成了『看起来绿』」。

★ **两个忧虑都成立，而两种修法各有一个洞** ★：
* **委托版**：`gt.site()` 若因回归而报"没现场" ⇒ marker 也消失 ⇒ 这条守卫**静默 skip**（除 `[SKIP-CENSUS]` 的响声外无人察觉）；
* **自走版**：**票 47 已把 `<主检出>/.dsh/ground` 加成第一自动候选** ⇒ 仓库外工作树里 `gt.site()` 判得到、而"从 anchor 走祖先链"判不到 ⇒ 那种布局下会**假 skip**（现场在，守卫却跳过）。

## 裁决（tech lead）：不要二选一，用 ★ **两个独立判定 + 不一致即红** ★

1. **主判定**：`gt.site()`（唯一实现，候选表演进自动跟随）；
2. **副判定**：一份**钉住的位置字面量表**（与 `tests/test_02_dsh_root.py` 钉住的候选位置**同源**）；
3. ★ **规则** ★：主判定说"没现场"，但副判定在**任一钉住位置上确实存在** ⇒ **红**，消息点名"**现场在 X，但定位器看不见它**" ——
   这既不是 skip，也不是"环境坏了"，而是**判据自己坏了**（与"自证不算证据"同族：**一条能被被测对象的回归静默废掉的守卫，不是守卫**）；
4. 反向：主判定说"有现场"而 `require()` 抛 ⇒ 既有行为已覆盖（红）✓。

## 判据

* **正控**：正常布局 ⇒ 主副一致 ⇒ 既有 11 条**全绿**（不许少）；
* **反证 ①**：把 `gt.site()` 单点 patch 成"找不到"（monkeypatch，只动这一处）⇒ ★ **必须红** ★（因为钉住的位置上现场确实在），贴原始输出；
* **反证 ②**：把钉住位置表整表 patce 成空 ⇒ **不许**因此改变正常布局的结论（证明红只由"两个判定冲突"触发）；若表空本身有问题，就把它判成红并说明；
* ★ **只许新增/收紧，不许放宽任何既有断言** ★；要改既有期望文本 ⇒ 逐条报 tech lead 旧→新。

## 边界

拥有：`tests/test_ground_truth_location.py`、若要则 `tests/test_02_dsh_root.py` 的**新增**只读导出、票面。
不许碰：`tests/ground_truth.py` 的**行为**（若你认为必须动 ⇒ **停下来报我**）、`tools/dsh_root.py` 的候选顺序、`src/**`、`assets/**`、`docs/adr/**`、`tests/run_all.py`、别人的票面。**不要 merge/push。**

## Comments

**实现完成，待审**（分支 `impl/site-guard-independence`，worktree `.dsh/wt/guard`，基线 `589ff15`）。
只动 `tests/test_ground_truth_location.py`（`git diff 589ff15 HEAD --numstat` = +268 / −10）；**没碰** `tests/ground_truth.py`、`tools/dsh_root.py`、
`tests/test_02_dsh_root.py`、`src/**`、`tests/run_all.py`。

### 改了什么（两个独立判定 + 不一致即红）

* **主判定**（不变）：`site_marker()` 仍然走**唯一实现** `gt.site()`（候选表演进时自动跟随）；
* ★ **副判定（新）** ★ `pinned_site_positions()`：一份**钉住的位置字面量表**（与 `tests/test_02_dsh_root.py`
  钉住的候选位置**同源**）—— `<anchor>/.dsh/ground` / 往上 `PINNED_ANCESTOR_LOOKUPS=6` 级 /
  `<主检出>/.dsh/ground`（第一自动候选，票 47）/ 旧布局 `gt.legacy_ground_dir()`。它**不经过**被测的解析循环
  （既不走 `gt.site()` 的存在性循环，也不走 `dsh_root.candidates()` 的候选表），而且**不给任何人路径**
  （取文件仍然只有 `gt.require()` 一条路）。唯一借用的现成件是 `dsh_root.main_checkout()` —— `.dsh/` 寻址的
  唯一实现里"主检出根在哪"那一步（连 git 那一步都不许有第二份）；它**不**回答"现场在不在"。
  旧布局的形状**只**从 `gt.legacy_ground_dir()` 拿：tests/ 下不许再手写 `dirname(dirname(...))/ground`
  （`NoHandRolledGroundLocatorTest` 静态判红，票 01）—— 这条守卫在本支仍然绿。
* ★ **规则** ★ 主判定说"没现场"、而副判定在任一钉住位置上**确实存在** ⇒ `SiteGuardDisagreement`
  （`AssertionError` 子类 ⇒ **红**，[SKIP-CENSUS] 不会把它数成跳过），消息点名
  "**真值现场在 X，但定位器看不见它**"（既不是 skip，也不是"环境坏了"，而是**判据自己坏了**）；
* 反向（主判定说"有"而 `require()` 抛）⇒ 既有行为已覆盖（`RequiredTruthFilesTest` 收集 problems ⇒ 红）✓。
* ★ 表空的位置 ★：**红只由"两个判定冲突"触发** —— 把表整表 patch 成空，不改任何既有结论（见反证②）；
  "表空 / 漏条本身就是缺陷"由新增的**钉住**用例判红并说明（空表 = 副判定被静默关掉）。

### 正控：既有 11 条全绿（一条都没少）+ 新增 5 条 = 16 条，[SKIP-CENSUS] 0 条

```
$ <python> tests/run_all.py --pattern "test_ground_truth_location.py" --allow-stale-binary \
      --mmdm D:\Koracan\source\cpp\mikumikudream\build\mmdm.exe
[WARN] 陈旧二进制：… --allow-stale-binary 已显式放行；下面的结论**不是**当前源码的结论。
[INFO] mmdm = D:\Koracan\source\cpp\mikumikudream\build\mmdm.exe
test_the_canonical_site_wins_over_the_legacy_depth_expression … ok
test_the_legacy_expression_alone_misses_a_repo_root_shaped_tree … ok
test_no_test_module_hand_rolls_the_ground_site_path … ok
test_every_required_truth_file_exists_when_the_site_marker_is_present … ok      <-- 既是那 11 条之一，也是本票的守卫
test_a_dsh_dir_without_ground_is_not_a_site_marker … ok
test_an_explicit_ground_dir_keeps_the_marker_present_even_when_it_is_empty … ok
test_a_missing_site_skips_and_prints_every_candidate … ok
test_an_empty_ground_dir_is_red_not_a_silent_skip … ok
test_an_explicit_file_override_that_is_missing_is_red … ok
test_explicit_ground_dir_that_does_not_exist_is_red … ok
test_pointing_at_the_real_site_is_green … ok
--- 新增 5 条 ---
test_the_positive_control_the_two_judgements_agree_on_the_normal_layout … ok
test_counterproof_a_a_single_point_patch_of_the_resolver_turns_the_guard_red … ok
test_counterproof_a_holds_on_a_built_tree_not_only_on_this_machine … ok
test_counterproof_b_an_empty_pinned_table_does_not_change_the_normal_conclusion … ok
test_the_pinned_table_is_the_same_positions_as_the_addressing_contract … ok
----------------------------------------------------------------------
Ran 16 tests in 6.215s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 16 个用例全部通过
```

### 反证①：**只**把 `gt.site()` 单点 patch 成"找不到" ⇒ 必须红

```
$ <python> -c "import sys,unittest; sys.path.insert(0, r'<worktree>\tests'); import ground_truth as gt, \
              test_ground_truth_location as t; \
              gt.site = lambda anchor=gt.REPO_ROOT: gt.GroundSite(None, gt.candidates(anchor), main_why='patch'); \
              unittest.TextTestRunner(verbosity=2).run(unittest.TestLoader().loadTestsFromName('RequiredTruthFilesTest', t))"
[counterproof-1] only gt.site was patched; t.gt.site is sees_nothing -> True
test_every_required_truth_file_exists_when_the_site_marker_is_present … FAIL
test_ground_truth_location.SiteGuardDisagreement: ★ 判据自己坏了 ★ 真值现场在
  D:\Koracan\source\cpp\mikumikudream\.dsh\ground，但定位器看不见它 —— 两个独立判定不一致 ⇒ **红**
  （这既不是 skip，也不是「环境坏了」）。
  · 主判定（唯一实现 `gt.site()`）：真值现场**没找到**；找过的候选（按查找顺序）：<主检出>/.dsh/ground（…；
    第一自动候选） -> …\.dsh\ground(存在); <anchor>/.dsh/ground … ; 祖先 … ; 旧布局 … （共 9 条，见下面的全表）
  · 副判定（钉住的位置**字面量**表；与 tests/test_02_dsh_root.py 钉住的候选位置同源）：主检出/.dsh/ground … ;
    <anchor>/.dsh/ground … ; 祖先 … ; 旧布局 …
  · 钉住的位置全表（9 条，逐条标存在/不存在）：…（其中 3 条命中同一个现场）
  含义：现场明明在这些钉住的位置上，主判定却报「没现场」⇒ 定位器（tests/ground_truth.py 的 site()/candidates()）
    或它依赖的候选表（tools/dsh_root.py）**回归了**。
  修法：查 site()/candidates() 的候选表与存在性检查；★ 不许把这条守卫改成「主判定说没有就 skip」★ ——
    一条能被被测对象的回归静默废掉的守卫不是守卫（静默 skip 看起来像通过）。
----------------------------------------------------------------------
Ran 1 test in 0.238s

FAILED (failures=1)
[counterproof-1] red = True (the counterproof holds iff this is True)
```

（上面按行宽折了长行；原始输出是一行一条的完整诊断，未删任何内容，只把 9 条候选的中间段写成"…"。）

### 反证②：把钉住的位置表**整表** patch 成空

```
$ <python> -c "… t.pinned_site_positions = lambda anchor=None: [] …"     # 见文末"跑法"
[counterproof-2] whole pinned table patched empty -> []

=== [2a] conclusions that do NOT come from the secondary must be UNCHANGED ===
（11 条既有 + 正控 + 反证② 共 13 条）
Ran 13 tests in 5.034s

OK
[counterproof-2a] all-unchanged = True | ran = 13 | failures+errors = 0

=== [2b] an empty table switches the CROSS-CHECK off => counterproof(1) can no longer fire ===
AssertionError: SiteGuardDisagreement not raised        <-- 两条反证①
Ran 2 tests in 0.375s

FAILED (failures=2)
[counterproof-2b] red = 2 of 2 -> the table is load-bearing (no table = no red)

=== [2c] so an EMPTY table is itself a defect => the table-pin judges it red, out loud ===
AssertionError: Lists differ: [] != [9 条候选的路径] : 副判定的位置表必须与主判定的候选表**逐条同位置同顺序**（同源）；
  **表空 / 漏条本身就是缺陷**（副判定被静默关掉 ⇒ 主判定一坏就没人复核了）：
  表   = []
  候选表 = [('<主检出>/.dsh/ground（<git-common-dir>/..；第一自动候选）', '…\ground'), …]
----------------------------------------------------------------------
Ran 1 test in 0.231s

FAILED (failures=1)
[counterproof-2c] red = 1 of 1
```

读法：`[2a]` = 表被整表清空**也不改变任何既有结论**（红只由"两个判定冲突"触发）；`[2b]` = 空表的确会**把副判定
这道闸关掉**（反证①立刻失效 = 表是承重的）；所以 `[2c]` **表空本身**判红并说明（票面第二句），而不是让
"表空"在别处偷偷变成红把反证②的判据搅浑。

### 自检：反证①不是空转（去掉副判定 ⇒ 它必须红）

```
$ <python> -c "… t._judge_the_missing_site = lambda anchor, resolved: None …"   # = 回到票 49 的"主判定说没有就 skip"
[self-check] secondary judgement removed (_judge_the_missing_site -> None)
test_counterproof_a_a_single_point_patch_of_the_resolver_turns_the_guard_red … FAIL
test_counterproof_a_holds_on_a_built_tree_not_only_on_this_machine … FAIL     （AssertionError: SiteGuardDisagreement not raised）
test_counterproof_b_an_empty_pinned_table_does_not_change_the_normal_conclusion … ok
test_the_pinned_table_is_the_same_positions_as_the_addressing_contract … ok
test_the_positive_control_the_two_judgements_agree_on_the_normal_layout … ok
Ran 5 tests in 1.780s

FAILED (failures=2)
[self-check] failures+errors = 2
```

### 窄跑（两条都 0 skip）+ 为什么用 `--allow-stale-binary`

```
$ <python> tests/run_all.py --pattern "test_ground_truth_location.py" --allow-stale-binary --mmdm <主检出>/build/mmdm.exe
  → Ran 16 tests … OK；[SKIP-CENSUS] 跳过 0 条
$ <python> tests/run_all.py --pattern "test_02_dsh_root.py" --allow-stale-binary --mmdm <主检出>/build/mmdm.exe
  → Ran 22 tests … OK；[SKIP-CENSUS] 跳过 0 条
```

**为什么 `--allow-stale-binary`**：本支**不碰 `src/**`**（只改 `tests/` 一个文件），所以工作树里的 src 文件
（检出时间）比主检出的 exe 新 ⇒ 保守陈旧判定会拒跑，而被测二进制与本改动**无关**。**全量由 tech lead 跑。**

### 既有期望文本：**一条都没改**（0 条 旧→新）

`git diff` 里的删除行只有三处，**都不是断言**：

1. 模块 docstring 里"本文件不再自己写一份祖先链"那句散文（票 53 的副判定按位置字面量走了一遍，
   所以说清"它不给任何人路径、只在主判定说没有时回答一个布尔问题"）；
2. `site_marker()` docstring 里票 49 的"这里走唯一实现、不自己再写一份祖先链"那段散文
   （改为"票 53 加的第二道"）；
3. `site_marker()` 末尾 `return resolved.root if resolved.found else None` → 拆成"found 就返回；否则交给
   副判定复核"（**收紧**）。

所有既有断言的**期望值/期望文本逐字未动**（`assertEqual`/`assertIn`/`assertRaises` 的实参一个没改），
新增的 5 条全是新增断言 ⇒ "只许新增/收紧"成立。

### 没做到的 / 留给 tech lead

* 全量套件由 tech lead 跑（本支只窄跑了上面两条 pattern）；
* 没有 merge/push；
* 本支基线 = `589ff15`；实现期间 `master` 前进到 `77ba859`（票 52 已合）—— 我改的两个文件与票 52 改的文件
  **不重叠**，但**合并要在 `77ba859`（或更新的 master）上做**，由 tech lead 决定；
* `tests/ground_truth.py`、`tools/dsh_root.py`、`tests/test_02_dsh_root.py` **都没动**（不需要：主判定的唯一实现与
  `main_checkout()` 测试缝都是现成的）；
* 一次性物（反证驱动脚本）写在 `%TEMP%` 下，**没有入库**，票面里给了可粘贴的跑法。

### 跑法（反证的机器版，可粘贴）

```
# 反证①：只 patch gt.site 这一处（其余一概不动）
<python> -c "import sys,unittest; sys.path.insert(0, r'<worktree>\tests'); import ground_truth as gt, test_ground_truth_location as t;
  gt.site = lambda anchor=gt.REPO_ROOT: gt.GroundSite(None, gt.candidates(anchor), main_why='patch');
  unittest.TextTestRunner(verbosity=2).run(unittest.TestLoader().loadTestsFromName('RequiredTruthFilesTest', t))"

# 反证②：把钉住的位置表整表 patch 成空（2a 结论不变 / 2b 反证①失效 / 2c 空表本身判红）
<python> -c "import sys,unittest; sys.path.insert(0, r'<worktree>\tests'); import test_ground_truth_location as t;
  t.pinned_site_positions = lambda anchor=None: []; L = unittest.TestLoader();
  groups = [ ['GroundSiteResolutionTest','SkipVersusRedTest','RequiredTruthFilesTest','SiteMarkerJudgesTheSiteNotTheDshDirTest',
              'NoHandRolledGroundLocatorTest','TheTwoJudgementsMustAgreeTest.test_the_positive_control_the_two_judgements_agree_on_the_normal_layout',
              'TheTwoJudgementsMustAgreeTest.test_counterproof_b_an_empty_pinned_table_does_not_change_the_normal_conclusion'],
             ['TheTwoJudgementsMustAgreeTest.test_counterproof_a_a_single_point_patch_of_the_resolver_turns_the_guard_red',
              'TheTwoJudgementsMustAgreeTest.test_counterproof_a_holds_on_a_built_tree_not_only_on_this_machine'],
             ['TheTwoJudgementsMustAgreeTest.test_the_pinned_table_is_the_same_positions_as_the_addressing_contract'] ];
  [unittest.TextTestRunner(verbosity=1).run(unittest.TestSuite(L.loadTestsFromNames(g, t))) for g in groups]"
```

## Comments 追记（全量红之后的修订：`impl/site-guard-pin-fix`）

**state**：基线 master `d337cc9`（全量红 `AssertionError: 7 != 9`，`tests/test_ground_truth_location.py:524`）；
分支 `impl/site-guard-pin-fix`，HEAD `0902dcd`（`e9ea0fd` 修订 + `0902dcd` 补丁）；`git diff d337cc9 HEAD --numstat` =
`tests/test_ground_truth_location.py` **+35 / −7**；**只动我这一处**（那条钉住用例 + 反证①里加一条去重断言）+ 票面。

### 病根（比"去重"更准）

手算的 `len(positions) == 2 + PINNED_ANCESTOR_LOOKUPS + 1`（= 9）**只在够深的锚点下成立**：祖先链往上走会在
**盘根截断** ⇒ 锚点越浅，④ 那一段越短。

| 布局 | ②主检出 | ③anchor | ④祖先 | ⑤旧布局 | 表 |
|---|---|---|---|---|---|
| `.dsh/wt/guardfix`（深） | 1 | 1 | **6**（满级） | 1 | **9** |
| 主检出（anchor == 主检出） | 1 | 1（**同一个路径**） | **4**（`cpp`/`source`/`Koracan`/`D:\`） | 1 | **7** |
| 仓库外 `..\verify-t53-pin` | 1 | 1 | **4** | 1 | **7** |

★ 一条**能被未声明参数（"你在哪棵树里跑"）翻转**的判决不是判决 ★。表里**没有**去重（②③只在**路径**相同时
各占一条；去重只出现在红的话的正文里），所以 7 不是"去重"来的，是**祖先链在盘根截断**。

### 旧 → 新（就一行）

旧：`        self.assertEqual(len(positions), 2 + PINNED_ANCESTOR_LOOKUPS + 1)`

新（**一根手指都不写死条数**）：
1. 位置**逐条相等（含顺序）** = 原有的"表 == 主判定候选表"断言（消息里补了"次序不对也是缺陷"）；
2. 顺序契约：`positions[0]` == `<主检出>/.dsh/ground`（②）、`positions[1]` == `<anchor>/.dsh/ground`（③）、
   `positions[-1]` == `gt.legacy_ground_dir(anchor)`（⑤）；
3. ④ 那一段：每条的父目录都必须是 anchor 的**祖先**（前缀检查用 `os.path.join(parent, "")`；**盘根**上不能写
   `parent + os.sep` —— `D:\` + `\` = `D:\\` 永远不匹配，这条是主检出布局当场抓出来的）；
4. ★ 去重规则（**显式**）★：`anchor == 主检出` ⇒ ②③**指同一个路径但两条都要在**；否则 ②③必须是**两个不同**的路径；
5. 保留 `PINNED_ANCESTOR_LOOKUPS == dsh_root.ANCESTOR_LOOKUPS`（契约值那一条**不是**算术）。

**没有放宽任何别的断言**（其余 15 条一个字没动）。

### 三种布局的绿（原始输出，都在 `0902dcd`）

① 主检出布局（`anchor = <主检出>` ⇒ ②③同路径 + 祖先 4 级 = **7 条**）：
```
[layout] anchor (REPO_ROOT) = D:\Koracan\source\cpp\mikumikudream
[layout] main_checkout    = D:\Koracan\source\cpp\mikumikudream
[layout] anchor == main   = True
[layout] pinned table (7 entries) =        （② 主检出/.dsh/ground 与 ③ <anchor>/.dsh/ground 指同一个路径）
[layout] primary candidates (7 entries)
Ran 1 test in 0.390s

OK
[layout] green = True
```
（同一条驱动拿 **master 的文件**跑 ⇒ `AssertionError: 7 != 9`，与你全量那条**逐字相同** ⇒ 驱动忠实。）

② 仓库外工作树 `D:\Koracan\source\cpp\verify-t53-pin`（②③**不同**路径，祖先 4 级 = 7 条）：
```
[anchor] D:\Koracan\source\cpp\verify-t53-pin
Ran 1 test in 1.686s

OK
```

③ `.dsh/wt/guardfix`（祖先 6 级满 = 9 条）：
```
Ran 1 test in 0.434s

OK
```

### 这条 pin 自己的反证（把表弄坏 ⇒ 必须红）

```
[pin-mangle] mode = swap        | ③ 与第一个祖先换位   | AssertionError: Lists differ ... | FAILED (failures=1) | red = True
[pin-mangle] mode = drop_anchor | 删掉 ③anchor 那条     | AssertionError: Lists differ ... | FAILED (failures=1) | red = True
[pin-mangle] mode = drop_legacy | 删掉 ⑤旧布局那条     | AssertionError: Lists differ ... | FAILED (failures=1) | red = True
```

### 承重的反证（复跑）

* **反证①**：**单点** patch `gt.site()` ⇒ 红（`FAILED (failures=1)`），消息仍是
  "真值现场在 D:\Koracan\source\cpp\mikumikudream\.dsh\ground，但定位器看不见它"；
* **反证②** 表整表清空：
```
=== [2a] 表空**不许**改任何结论：patch 前 / patch 后，失败集合逐条相同 ===
[2a-before] ran = 13 | red = 2 | skipped = 0 | [test_every_required_truth_file_exists_..., test_pointing_at_the_real_site_is_green]
[counterproof-2] whole pinned table patched empty -> []
[2a-after ] ran = 13 | red = 2 | skipped = 0 | [test_every_required_truth_file_exists_..., test_pointing_at_the_real_site_is_green]
[counterproof-2a] 失败集合完全相同 = True
=== [2b] 空表把副判定关掉 ⇒ 反证① 再也点不着（2/2 红）===
[2b] ran = 2 | red = 2 | skipped = 0 | [test_counterproof_a_a_single_point_patch_..., test_counterproof_a_holds_on_a_built_tree_...]
=== [2c] 所以「表空」本身是缺陷 ⇒ 钉住用例判红（1/1）===
[2c] ran = 1 | red = 1 | skipped = 0 | [test_the_pinned_table_is_the_same_positions_as_the_addressing_contract]
=== [对照] 表还原（未 patch）⇒ 钉住用例与反证① 都是绿的 ===
[ctrl-C] ran = 1 | red = 0 | skipped = 0 | []
[ctrl-B] ran = 2 | red = 0 | skipped = 0 | []
```
（[2a] 用"patch 前 / 后**失败集合逐条相同**"来判，是因为现场正在被票 51 清掉 ⇒ 那 2 条**本来就红**，
但它们在 patch 前后**一模一样** ⇒ "表空不改任何既有结论"这个判据不受影响。）

### ★ 环境观察（不是本支的红，但你全量会看到）★

票 51 的清理**正在跑**：真值现场里 `tok.vmd` / `tok-baked-hutao.vmd` / `hutao/` / `_recon/` / `oracle/` 已被改名成
`*.t51moved` ⇒ 本支（master 的 `REQUIRED_TRUTH_FILES`）里
`test_every_required_truth_file_exists_when_the_site_marker_is_present` 与 `test_pointing_at_the_real_site_is_green`
**在哪种布局下都红**（话是"真值现场在（…\.dsh\ground），但这次要用的文件不在：…\tok.vmd"）。

```
$ ls <主检出>/.dsh/ground/
_recon.t51moved   candidates   collect   collect2   collect3   hutao.t51moved   old-fixtures   oracle.t51moved
t02c_blender_reexport.py   t02c_list_ops.py   tok-baked-hutao.vmd.t51moved   tok.vmd.t51moved
$ <py> tests/run_all.py --pattern "test_ground_truth_location.py" ...   # 主检出 = master d337cc9
FAIL: test_every_required_truth_file_exists_when_the_site_marker_is_present ...
FAIL: test_pointing_at_the_real_site_is_green ...
FAIL: test_the_pinned_table_is_the_same_positions_as_the_addressing_contract ...  AssertionError: 7 != 9
Ran 16 tests ... FAILED (failures=3)
```

⇒ master 自己也带着那两条红（票 51 的地盘）；我**没有**动真值现场、也没动 `REQUIRED_TRUTH_FILES`。
合并本支之后，票 53 的那一条（`7 != 9`）就消失了。