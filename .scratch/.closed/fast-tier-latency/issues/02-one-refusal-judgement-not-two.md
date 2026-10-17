# 02: 两条重复判决合一

**What to build:** `test_87_gui_entries` 里"要真窗口的入口在无头下判否时不留半份产物"这条用例，不再重跑另一条用例刚刚跑过的同样两条命令（`gizmo_window` 与 `viewport_render` 带各自声明的全部参数，只有产物路径不同）；把更强的那条断言并过去，让两条用例的断言合并后仍是原来的**超集**。

**Blocked by:** None（可立即开始）

**Status:** resolved

- [x] `test_the_declared_parameters_really_run_the_entry` 跳过两个 `EXPECTED_RUN_EXIT` 入口；`test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses` 承接"退出码**恰为** `EXPECTED_RUN_EXIT`"这条更强的断言（它今天只断言"非 0"）
      —— 做完，但**前提有一处更正**：后者本来就逐字断言 `assertEqual(proc.returncode, EXPECTED_RUN_EXIT[name])`，"今天只断言非 0"与这棵树不符（追到 `fb68b2c^` 也一样）。所以实际做的是"**同一句断言只留一份**"，合并后仍是超集。依据见 Comments §0 与 §2。
- [x] 逐条对照：合并后的断言集合 ⊇ 合并前两条各自断言集合的并集（把对照表贴进票面）
      —— 12 行对照表在 Comments §2；按 (入口, 检查) 计的实例数 57 → 55，少掉的那 2 个是**重复抄写**的同一判决，判据一条没少。
- [x] 每个入口仍然带着**它自己声明的全部参数**真跑一遍这条覆盖不丢
      —— `viewport_render` / `gizmo_window` 由留下那条用例各跑一遍（参数表从 `src/gui/entries.cpp` 读），见 Comments §1。
- [x] 该模块的冷启次数 510 → 508；那条用例的耗时从 37.6s 掉到"提前判否"之后的量级（若票 01 已落地）
      —— 冷启 **510 → 508**（实测，§3）；后半句的前提**未满足**：票 01 没在本工作树落地，所以那条用例仍是 36.05s → 36.08s（不变），掉到秒级是票 01 的账。
- [x] 反证：把"退出码恰为 `EXPECTED_RUN_EXIT`"这条断言摘掉 ⇒ 必须红并点名
      —— 见 Comments §4。"删掉一条断言"本身只能减少失败、不可能制造失败（测试准则 §1.1 第 1 问），所以交付的是有牙齿的那一半：**产品改坏 ⇒ 红并点名**（rc 1→2，点名 `gizmo_window` / `viewport_render` 与 `2 != 1`），**同一坏法在弱档（`assertNotEqual(rc, 0)`）下绿** —— 这就是这一句判决在合并后仍在承重的证据。
- [x] 反证：让留下那条用例不再检查"不留产物" ⇒ 必须红并点名
      —— 同上形状：种下产物 ⇒ 红并点名到路径与入口；把那条检查摘掉 ⇒ 同一个坏法转绿（Comments §4）。
- [x] 票面记：只做本票时快档 282s → ~245s；与票 01 叠加后本票的价值是**卫生**（去掉一条重复判决与 37.6s 工作），不再声称墙钟收益
      —— Comments §5：本机整跑实测 185.2s → 158.9s（−26.3s），spec 的重放值 282 → 246 只作方向引用（不同源）。

## 为什么

那 37.6s 付的是**两笔固定超时**（15.58 + 20.62），而这两条命令在同一个模块里已经被另一条用例跑过一遍；后一条用例的断言是前一条的超集，唯一的例外是前一条对退出码的断言更强。把这条更强的并过去之后，两条用例就不再各跑一遍。

这也是"快档的账里 37.6s 花在重复上"这一条发现的直接处置；发现它的过程（一次认错用例的更正）记在 spec 的 Further Notes 里。

## Comments

（票 02 落地记录。分支 `ftl02-dedupe`，从 `53f5f11` 建；工作树 `.dsh/wt/wt-ftl02`；日期 2026-10-05。
改动的源码**只有** `tests/test_87_gui_entries.py`（+21 / −7）。**`tests/run_all.py` 的预算表一字未动**：`test_87_gui_entries` 那一笔仍是 `(510, ...)`，实测 508 在预算之内（预算这一格留给票 04）。

### §0 一处更正：前提"后者今天只断言『非 0』"与这棵树不符

票面第 1 条、spec.md:111 与本文 `## 为什么` 都写着"留下那条用例今天只断言非 0 / 前一条对退出码的断言更强"。**实测不是**。在 HEAD 上它逐字断言的是：

```python
self.assertEqual(proc.returncode, EXPECTED_RUN_EXIT[name],
                 "the exit code of %r headless is not the one it should have: %s" % (name, blob))
```

（`tests/test_87_gui_entries.py:630`@HEAD。）往上一代 `fb68b2c^` 仍是同一句 —— 那时消息还是中文：
`self.assertEqual(proc.returncode, EXPECTED_RUN_EXIT[name], "%r 在无头下的退出码不是它该有的那一档：%s" % (name, blob))`。
而 `EXPECTED_RUN_EXIT = {"viewport_render": 1, "gizmo_window": 1}`，所以它判的就是**恰为 1**，与另一条一样强。

**结论不变**（合并后仍然是超集），但"把更强的那条并过去"这个说法要改成"**同一句断言只留一份**"。验收第 4 条因此改成"证明这一句判决在合并后仍在承重"（§4）。

### §1 判定分工与被跳过的入口

`EXPECTED_RUN_EXIT` 那张表现在就是这个模块的**分工表**，两边互为补集：

| 入口 | 归谁判 | 带什么跑 |
|---|---|---|
| `viewport_render` | `test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses` | `run_entry_with_declared(name, declared[name], product)`，参数表从 `src/gui/entries.cpp` 读（`read_declaration()`），不抄第二份 |
| `gizmo_window` | 同上 | 同上 |
| 其余 13 个入口 | `test_the_declared_parameters_really_run_the_entry` | 同一条 `run_entry_with_declared` |

- **"每个入口带自己声明的全部参数真跑一遍"没有丢**：被跳过的这两个入口仍然各真跑一遍，参数来自声明表本身。
- 两处跑的命令行**逐字相同，只有产物路径不同**（`runs-<name>.png` vs `real-window-<name>.png`；两者都只经 `PRODUCT_PARAMETERS` 替换 `output/shot/shot-before`）。这正是重复判决的根据。
- 分工表是**双向**的：表里多一个声明表没有的入口 ⇒ 留下那条的 `assertIn(name, declared)` 红并点名；表外漏判 ⇒ 跳过那条的 `assertEqual(rc, 0)` 红并点名。所以不存在"没人跑"的那一格。

### §2 断言逐条对照（合并后 ⊇ 合并前的并集）

A = `test_the_declared_parameters_really_run_the_entry`；B = `test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses`。

| # | 合并前在哪 | 判什么 | 覆盖对象 | 合并后在哪 | 丢没丢 |
|---|---|---|---|---|---|
| 1 | A | `assertEqual(rc, EXPECTED_RUN_EXIT.get(name, 0))`，期望 0 | 13 个非 `EXPECTED_RUN_EXIT` 入口 | A（同一行，写作 `assertEqual(rc, 0)`） | 不丢 |
| 2 | A | 同上，期望 **1** | `viewport_render`、`gizmo_window` | B（`assertEqual(rc, EXPECTED_RUN_EXIT[name])`，逐字同形，值同为 1） | 不丢 |
| 3 | A | `assertNotIn("[FAIL]", stdout)` | 那 13 个 | A（同一行） | 不丢 |
| 4 | A | `assertTrue(stdout.strip())` | 那 13 个 | A（同一行） | 不丢 |
| 5 | A | screenshot：`assertTrue(isfile(product))` | screenshot | A | 不丢 |
| 6 | A | screenshot：`assertEqual(png_ihdr(product)[:2], (320, 240))` | screenshot | A | 不丢 |
| 7 | A | viewport_dump：`assertTrue(isfile(product))` | viewport_dump | A | 不丢 |
| 8 | A | viewport_dump：`assertEqual(json.load(...)["schema"], "mmdm_gui.viewport.dump/1")` | viewport_dump | A | 不丢 |
| 9 | B | `assertIn(name, declared)` | 那 2 个 | B（同一行） | 不丢 |
| 10 | B | `assertEqual(rc, EXPECTED_RUN_EXIT[name])` | 那 2 个 | B（同一行，一字未改） | 不丢 |
| 11 | B | `assertTrue(blob.strip())`（stdout+stderr 折行） | 那 2 个 | B | 不丢 |
| 12 | B | `assertFalse(os.path.exists(path))`，3 个遗留路径（`X.png` / `X.png.shot.png` / `X.png.shot-before.png`） | 那 2 个 × 3 | B | 不丢 |

- 按 **(入口, 检查)** 计的实例数：合并前 45（A）+ 12（B）= **57**；合并后 43（A）+ 12（B）= **55**。少掉的那 2 个实例正是第 2 行与第 10 行 —— **同一个检查的两份抄写**，判据本身一条没少。
- 唯一被改掉的**措辞**：第 1 行原来那句 `the exit code expected for this entry on this machine is %d, the reason is in EXPECTED_RUN_EXIT` 换成了指向承接方的那句括号从句（同一行内）。解释"为什么是那个码"的文字本来就在 `EXPECTED_RUN_EXIT` 上方的注释里，一字未动。

### §3 读数

**(a) 单模块** `python tests/run_all.py --pattern "test_87_gui_entries.py"`（本机 j=1；单模块 pattern 会把并发夹到 1，所以这两个数给形状与账，**不给**饱和并发墙钟 —— spec 的「两条工具事实」）：

改前 `build/test-results/20261005T173606Z-fast-j8.txt`：

```
[RUN] tier=fast jobs=1 elapsed=125.8s cases=35 pass=35 fail=0 error=0 skip=0 unknown=0
[MODULE] module=test_87_gui_entries cases=35 elapsed=125.8s window_cold_starts=510 window_cold_start_budget=510
[CASE] ...test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses status=pass elapsed=36.054s
[CASE] ...test_the_declared_parameters_really_run_the_entry status=pass elapsed=40.519s
```

改后 `build/test-results/20261005T175859Z-fast-j8.txt`（这是提交字节上的最后一次绿）：

```
[RUN] tier=fast jobs=1 elapsed=81.8s cases=35 pass=35 fail=0 error=0 skip=0 unknown=0
[MODULE] module=test_87_gui_entries cases=35 elapsed=81.8s window_cold_starts=508 window_cold_start_budget=510
[CASE] ...test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses status=pass elapsed=36.077s
[CASE] ...test_the_declared_parameters_really_run_the_entry status=pass elapsed=4.021s
```

- **冷启 510 → 508**（−2，正是被跳掉的那两次进程启动），仍在 510 的预算之内 ⇒ 无 `[OVER-BUDGET]`。
- 被跳掉的那条用例 **40.519s → 4.021s**。40.519 − 4.021 = 36.498s ≈ spec 记的两笔固定超时 15.58 + 20.62 = 36.2s ⇒ 减掉的**就是**那两笔等待预算本身，别的一秒没少（13 个入口的其余运行时间 40.519 − 36.2 = 4.3s 与改后 4.021s 吻合）。
- 留下那条 **36.054s → 36.077s（不变）**：票 01 没在本工作树落地，所以"提前判否"还没发生，它现在仍然实打实付两笔等待预算。票面第 4 条括号里的那半句因此**没有**发生（那是票 01 的账）。

**(b) 整跑** `python tests/run_all.py`（j=8，`$MMDM_TEST_LOAD` 声明的前提：跑这一对之前 10 秒内 5 次 `Win32_Processor.LoadPercentage` = 41 / 0 / 4 / 0 / 6（14 个逻辑核），无 python / mmdm / cmake / ninja 进程，空闲内存 15.5 GB；这一对两次运行在同一 checkout 里**先后**跑）：

| | 改后 | 改前 |
|---|---:|---:|
| 结果文件 | `build/test-results/20261005T175208Z-fast-j8.txt` | `build/test-results/20261005T175515Z-fast-j8.txt` |
| `[RESULT]` | `passed 1883, failed 0, errored 0, skipped 0, unknown 0` | 同左 |
| 整跑墙钟 | **158.9s** | **185.2s** |
| test_87 模块行 | `elapsed=87.8s window_cold_starts=508` | `elapsed=117.9s window_cold_starts=510` |

另一次干净的改后读数 `build/test-results/20261005T174526Z-fast-j8.txt`：`elapsed=156.0s`，1883/0/0/0，test_87 `window_cold_starts=508`。

⇒ 本机这一对买到 **−26.3s**（用另一次读数算是 −29.2s）。前提写在这里：同一台机器、同一份二进制、同一份声明，只有 `tests/test_87_gui_entries.py` 一个文件不同。

一条要点的坦白：改后那次整跑期间，**同一 checkout 里有一份不是我起的整跑**（`--tier full --pattern test_03_qt_whitelist.py`，1 模块 8 用例、1.5s、无窗口冷启，见 `build/test-results/20261005T175341Z-full-j1.txt`；另有两份在 17:44:26 / 17:51:03）。它用的是自己的 tmp 目录、没有起窗口，本次读数未受影响（1883 全绿、冷启 508 正确），但这一条违反 spec Further Notes 那条"同一 checkout 不许同时跑两份整跑"，已报给上级。改前那次（17:55:15 起）没有重叠。

### §4 反证（两对，各两臂）

坏法是在测试侧那条缝（模块内的 `run_gui`）上做的 —— `src/**` 不归本票，也不许改；驱动器落在 gitignore 的 `build/ce/` 下，不提交。

**先说形状**：验收第 4/5 条写的是"把断言摘掉 ⇒ 必须红"。删掉一条断言**只能减少失败、不可能制造失败**（测试准则 §1.1 第 1 问：在判据上不制造变化的改动 = 空反证），所以那一半照字面做只能是空跑。交付的是有牙齿的那一半，两个方向都量：

**反证一（退出码恰为 `EXPECTED_RUN_EXIT`）**

坏法 = 产品在无头下给的不是"跑了但判定否"（rc=1）而是"什么都没做"的解析期拒绝（rc=2）—— 正是这份代码注释里点名的两档。

臂 1（断言在，红并点名）`python build/ce/ce_exitcode.py`：

```
[CE] the seam hands back rc=2 for ['gizmo_window', 'viewport_render']
FAIL: test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses (entry='gizmo_window')
    self.assertEqual(proc.returncode, EXPECTED_RUN_EXIT[name],
AssertionError: 2 != 1 : the exit code of 'gizmo_window' headless is not the one it should have: QFontDatabase: ...
FAIL: test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses (entry='viewport_render')
    self.assertEqual(proc.returncode, EXPECTED_RUN_EXIT[name],
AssertionError: 2 != 1 : the exit code of 'viewport_render' headless is not the one it should have: [INFO] viewport: ...
Ran 1 test in 36.490s
FAILED (failures=2)
[CE] failures=2 errors=0
```

臂 2（把"恰为"那一半换成弱档 `assertNotEqual(rc, 0)`，同一个坏法 ⇒ **绿**）：

```
[CE] the seam hands back rc=2 for ['gizmo_window', 'viewport_render']
test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses ... ok
Ran 1 test in 36.258s
OK
[CE] failures=0 errors=0
```

⇒ 承重的是那半句"恰为"：它在，坏法红并点名入口与两个码；换成"非 0"，同一个坏法照样绿。临时弱档已逐字还原（`diff` 与快照相同，文件里 `CE-TEMP` 计数 0）。

**反证二（判否就不许留产物）**

坏法 = 判否之后顺手落下半份产物（缝在真跑之后按命令行给出的产物路径把文件种回去 —— 这是产品侧"写了半份产物"的等价物）。

臂 1（有那条检查，红并点名）`python build/ce/ce_leftover.py`：

```
[CE] the seam plants the product again after the refusal for ['gizmo_window', 'viewport_render']
[CE] planted ...\build\test-tmp\t87-gui-entries\real-window-gizmo_window.png
[CE] planted ...\build\test-tmp\t87-gui-entries\real-window-viewport_render.png
FAIL: ... (entry='gizmo_window')
    self.assertFalse(os.path.exists(path), "%r left a product behind although it judged no: %s" % (name, path))
AssertionError: True is not false : 'gizmo_window' left a product behind although it judged no: ...\real-window-gizmo_window.png
FAIL: ... (entry='viewport_render')
AssertionError: True is not false : 'viewport_render' left a product behind although it judged no: ...\real-window-viewport_render.png
Ran 1 test in 36.344s
FAILED (failures=2)
[CE] failures=2 errors=0
```

臂 2（把那条检查摘掉，同一个坏法 ⇒ **绿**）：

```
[CE] planted ...\real-window-gizmo_window.png
[CE] planted ...\real-window-viewport_render.png
ok
Ran 1 test in 36.505s
OK
[CE] failures=0 errors=0
```

⇒ 合并后"不留产物"只剩这一份，而它抓得住那个坏法。同样已逐字还原。

### §5 账

- **只做本票**：spec 的调度重放给的是 282s → ~246s（−36s，spec.md:38/149）；本机整跑这一对实测 **185.2s → 158.9s（−26.3s）**。两者不同源（spec 的 282s 出自 `20261005T034921Z-fast-j8` 那次的前提），所以这里只把本机这一对当数字，spec 那个值只作方向引用。
- **与票 01 叠加后**：本票的价值是**卫生** —— 去掉一条重复判决，以及那条判决付的 `viewport_render` 15.58s + `gizmo_window` 20.62s。票 01 落地后那 36.2s 的等待预算本来就不复存在，届时本票省下的是**两次窗口进程启动**（冷启 508 vs 510）与一份重复判决，**不再声称墙钟收益**。
- 一个留给票 04 的提醒：票 01 落地后 `test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses` 会掉到秒级，"37.6s 花在重复上"这个读数本身过期 —— 划块时要重新取数，不要引用 37.6s。

### §6 没做的 / 越界的

- `tests/run_all.py` 的预算表**没动**（508 仍在 510 内；预算与理由留给票 04）。
- `src/**`、`docs/**`、spec.md、别的票文件：没动。
- 没有跑全量档（本票只碰快档的测试代码；全量档墙钟按 spec 是 Out of Scope）。
- 反证驱动器 `build/ce/*.py` 留在 gitignore 的 `build/` 下，**没有**提交；它们只包装测试侧那条缝，不改产品。

