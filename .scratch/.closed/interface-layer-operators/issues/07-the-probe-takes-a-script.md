# 07: 探针收一份脚本（旧路照旧）

**What to build:** 窗口探针多收一个 `--script <path>`：脚本经 Python 出口驱动窗口，探针在绑定的调用点上观测每一次调用，继续印它那几行事实。旧的 `--op` 与那套方言**原样留着**，两条输入都跑得通，同一份操作两条路的输出逐字节相同。

**Blocked by:** 03, 04, 05, 06.

**Status:** done

- [x] `--script` 与 `--op` 可以各跑一次，同一串操作在两条路上印出的 [STEP] 与那一族事实行逐字节相同（这是后面每一批迁移的对照臂）
- [x] 脚本走真窗口那条出口（`invoke_operator`），不是另开一条旁路；脚本里的一条调用若被拒绝，探针如实报出来并点名
- [x] 只收文件，不收内联源码；路径读不到时拒绝并说清"什么都没有跑"
- [x] 脚本里的异常不会让探针半途无声地停：逃逸出来的错误被印出来并计入结论
- [x] 反证：把两条路各自的一行事实改得不一样，逐字节对账红并点名第一处不同

## Comments

落账：分支 `il/07-the-probe-takes-a-script`，实现提交 `521721ac`（基于 `45fbdd61`）。判据 `tests/test_186_the_probe_takes_a_script.py` 共 14 条用例：对 HEAD 的产品先红（13 failed + 1 errored，red 那一跑读的就是这一份判据）→ 修好 → 全绿；整档快档 `mise run test -j 14` = 3230/3230，自检档的窗口冷启预算那一条 16/16。三条原始读数都在 `build/test-results/` 下（`20261022T183403Z-pattern-j8` 红、`20261022T185049Z-pattern-j8` 绿、`20261022T185032Z-fast-j14` 整档）。

实现面：观测口只有一处 —— `WindowSessionAccess::set_call_observer`，在最外层、判词与同步缝之后回调（`session_executor.{h,cpp}` 只追加这一处，判词与缝的先后未改）。探针用 `fold_the_answer` 把答案折成与菜单/探针同一条路的 `AppOutcome`，并在脚本那一条路上照 `run_the_operator_call` 的规矩只抄变了的那两份记录（携带证据 / 写回），所以两条输入读的是同一批格。

两条输入的边界：`--op` 与 `--script` 都收，一起给就跑完操作再跑脚本（步骤号接着数）；只收文件、不收内联源码，路径读不到时在入口参数那一步就具名拒绝（一个 `[STEP]` 都不印、一扇窗都不建）；脚本里逃逸的异常印进 stderr 并计入结论，探针后面的收尾行照旧印。

补齐（票 10 落地时发现）：script 臂原先无条件把"自己 fold 出来的答案"交给窗口，而 `--op` 那条路对组合型算子（点一行 `outline_row`、按一个菜单项 `trigger_action`、按一个键 `viewport_key`、视口鼠标 `gizmo_mouse`）读的是**内层那条命令交出来的答案**（`run_the_windows_own_operator` 只在 status != Ran / 没落答案 / 判词拒了 时才自己折一份）。于是同一串操作在两条路上印出的 `[STEP]` 有两格不同：`action=`（哪张前台在问）与 `command=`（哪条命令跑的）。补齐方式：观测口多交一格 `WindowCallObservation::the_inner_answer_landed`（最外层调用开始之前先清掉这一格，量的是"这一次"），script 臂据此照 `run_the_windows_own_operator` 的规矩读内层那一份，不再自己折一份把它盖掉。判据一个字没改 —— 那两格说的就是"做了什么 / 哪张前台在问"。

落地时动到的既有判据两处（都是期望值的更新，判法一个字没改）：`tests/test_59_window_wiring.py` 那张"入口表就 op / profile / shot"的清单（多了第二条输入 `script`），`tests/test_87_gui_entries.py` 的样本值表与"其余参数"的构造（只收文件的参数得给一个真在盘上的文件，两条判据读同一张表）。

