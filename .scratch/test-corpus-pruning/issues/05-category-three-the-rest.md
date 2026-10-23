# 05: 类目三之二：其余措辞与实现细节锚点

**What to build:** 措辞与内部形状的 pin：帮助文本逐字、错误与日志句子的英文措辞、精确行数 / 步骤顺序、内部键集合的布局，以及那几个扫描器自己的单元测试。每处"这句话是唯一的可观测"按换形次序换掉（产品已有的读数 → 器械自报 → 闭集标记），不新开隐藏开关。

**Blocked by:** 02.

**Status:** ready-for-agent

- [ ] 措辞与内部形状 pin 消失（文档族与机器族不在本票，它们各有自己的票）
- [ ] 换形的每一处都留下"它现在读的是哪一份读数 / 哪一个退出码"，且仍能红
- [ ] i18n 完整性、答案里的格子名、算子名、退出码这几类结构事实仍在
- [ ] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档绿，贴一次读数路径

## Comments

### 量出来的东西（与票面 435 的差异）

口径：`tests/test_*.py` 的 `ast` 走查；`assert*` 只取**被判的那几个参数**（`assertIn`/`assertEqual` 取前两个，`assertTrue`/`assertFalse` 这类只取第一个 —— 第三个及以后的字符串是 fail message，不是 pin）。目标表达式落在 `stdout|stderr|text|blob|help|usage|output|lines|read()` 上，字面量是三词以上的散文句子（摘掉 `[MARKER]`、`--flag`、`name=value`、`Traceback`、全大写标记、以 `[`/`--` 开头的行）。

- 实测严格族：**128 条用例 / 168 条句子断言**；加上 scan.md 判删的 68 条（栏目标题 `operators:`、`--flag takes no arguments` 一类拼法）与判换形的 7 条拒因码，落在 **75 个模块**。
- 与 435 的差异：上一程把「断言里的所有字符串常量」都算候选，于是 fail message 也被算进去（同一口径实测 400 条用例 / 506 条断言，摘掉 message 后是 168）。另一个没进本轮的口径是 helper 收片段表（`self._refuse(..., [fragments])`）：片段里既有句子也有人给的数据名（骨骼名、帧号、数值），要按 helper 逐条判，归 07~15 的域票。
- 这一刀的数：**删 68 条用例（整条）**、**删 483 条断言**（含随用例一起走的）、**换形 7 条拒因码断言**、留下 1533 条用例。

### 分模块（用例数：原来 → 现在）

37 个模块用例数变了：

- test_01_cli 28 → 26
- test_01_python_home 8 → 7
- test_04c_camera 19 → 17
- test_05_physics 30 → 29
- test_05_profile 28 → 26
- test_08_h1 30 → 28
- test_08_h2 23 → 21
- test_08b_fk_to_ik_snapshot 33 → 29
- test_09_oracle_vertices 7 → 5
- test_10_whole_motion_fold 26 → 22
- test_121_the_digest_operator 10 → 9
- test_128_two_python_exports 30 → 28
- test_129_one_name_two_paths 27 → 26
- test_130_quit_with_save_prompt 28 → 27
- test_133_the_first_windowless_host 33 → 31
- test_13_gui_shell 9 → 8
- test_141_a_run_keeps_no_window 44 → 43
- test_141_the_flag_matrix_of_the_plain_commands 22 → 17
- test_173_the_two_arms_on_one_state 8 → 7
- test_184_the_window_takes_input_and_acts 18 → 17
- test_18_keyframing_loop 22 → 20
- test_20_project_file 22 → 21
- test_23_report_flag_scope 9 → 8
- test_23_vmd_key_order 10 → 7
- test_25_interleaved_tracks 10 → 9
- test_27_collect_semantics 24 → 20
- test_27_invalid_params_exit_code 18 → 17
- test_31_fold_boundary 6 → 1（剩的那条是新旧对照，归 03）
- test_40_ik_derive_fold 8 → 6
- test_40_ik_graph_from_model 7 → 6
- test_41_fold_agrees_with_the_session 9 → 7
- test_59_window_wiring 45 → 44
- test_73_vmd_physics_byte 10 → 9
- test_75_preroll 20 → 19
- test_77_probe_world_and_identity 4 → 3
- test_83_operator_declarations 11 → 10
- test_87_gui_entries 53 → 51

其余 38 个模块用例数不变（只减断言）。

### 读数

- 删前：`D:\Koracan\source\cpp\mikumikudream\build\test-results\20261023T070108Z-fast-j6.txt` — `cases=3244` / 221 模块 / head=5ee39d68 / dirty=no（票面基线）。
- 删后：`build/test-results/20261023T122528Z-fast-j4.txt` — `cases=3176` / 221 模块 / verdict=green / failed=0 errored=0 skipped=0 unknown=0。
- 中间那一跑 `20261023T120211Z-fast-j4`（2996/221、unknown=13）作废：我在它跑的时候改了 `tests/`，13 个模块被记成未判定。这条纪律我自己犯了，记在这里。

### 换形的 7 处（2A）

`collapse.source_not_reproducible`（test_08b、test_10、test_23）、`internal_ik.invalid_constraint`、`collapse.selfcheck.bone`（两处）、`collapse.selfcheck_failed`：这些算子只吐 `[FAIL] 句子` 与退出码，答案里没有 code 格；按 2A 只判**退出码非零 + 盘上没有产物 / 没有 .partial**，那一条断言删掉，模块 docstring 写着「产品把这句话变成 code 格时，理由那一半可以重新立」。

### 注入表

故障注入在 `src/operators/registry.cpp`（产品侧），还原用 `build/prune05/inj/registry.cpp` 副本，没有用 `git checkout --`；还原后重建的 exe sha256 回到 `94a3361ae3…`。

- INJ-1 标记：`log_line()` 的 `LogLevel::Fail` 分支 `tag = "FAIL"` → `tag = "BAD_INJECTED"`。跑 `--pattern` 的 30 个模块：678 条用例里 18 failed + 1 error。
  - 判什么：拒因行带的是 `[FAIL]` 这个闭集标记；期望：`[FAIL]` 在 stdout/stderr 里；实际拿到：`[BAD_INJECTED]`。
  - 原始输出：`AssertionError: '[FAIL]' not found in '[BAD_INJECTED] physics profile path does not exist: no/such.json …'`（test_07_export_abc）；`'[FAIL]' not found in "… [BAD_INJECTED] manifest '…\\manifest.json': 1 of 2 entries failed verification …"`（test_08_manifest）；`[BAD_INJECTED] physics_probe: … at least one check FAILED (see the [FAIL] lines above)`（test_78_physics_fences）。
  - 覆盖：test_01_cli、test_07_abc、test_07_export_abc、test_08_manifest、test_141_the_flag_matrix_of_the_plain_commands、test_27_invalid_params_exit_code、test_59_window_wiring、test_61_outliner_and_properties、test_75_preroll、test_77_probe_world_and_identity、test_78_physics_fences（11 个模块里红了 11 个以外的同族断言见读数）。
- INJ-2 退出码：`exit_code_refused() { return kExitRefused; }` → `return kExitJudgedYes;`（拒因的 2 变成 0）。跑 31 个模块：753 条用例里 122 failed + 53 errored。
  - 判什么：拒绝要以非零退出码收场；期望：rc=2；实际拿到：rc=0。
  - 原始输出：`AssertionError: the command line did not refuse 'no_such_operator_at_all' the way it used to (rc=0): [FAIL] unknown operator: no_such_operator_at_all`（test_98_mcp_can_act 一族）。
  - 覆盖 29 个模块（见 `build/prune05/inj_red.json`）。

没被这两条注入打红的 38 个模块：它们的剩下事实是盘上字节、窗口读数、计数格，注入要改的是那一域的计算而不是这两处；这些模块这一刀只抽了句子断言，句子以外的事实没有在本票里做注入证据（做不到就说做不到，不编）。

### 结构事实四条

- i18n 完整性（`test_82_i18n_catalog`）：只删了一条句子断言，键表/孤儿判据未动，快档绿。
- 答案里的格子名 / 算子名 / 退出码：一处没删（`--` 旗子名、`name=value` 单元、`[MARKER]` 行、`key widgets=15/15` 这类格都在）。
- 判据不读源码、三档双向覆盖、分块全且不重、scratch 单落点：四条结构判据一条没动；只把 `test_133`、`test_87` 的 `block_partition()` 里被删的两条用例各去掉一行，块仍然全覆盖。
