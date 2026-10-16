# 02: 死得看得见

**What to build:** 一个块非零退出（或被杀）时，结果文件里留下**能查的现场**：退出码、**捕获到的输出**（今天只留最后一行 stderr、`stdout` 从来没用）、**死在哪一例**、以及那一块的转录。转录的落点改成唯一那个 scratch 根（今天落在临时目录里、finally 里被删掉）。

含今天**零覆盖**的那条路：块在第一次交账之前就死（丢了用例清单 ⇒ 今天只剩 `pid=None cases=0`）。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] 非零退出/被杀 ⇒ 人读与机读孪生两份结果文件里同时有：退出码、捕获到输出的尾部、死在哪一例、那一块的转录。
- [ ] 「块在交账之前就死」这条路的反证存在，并且它能点名「没有清单」这件事。
- [ ] 转录不再落在会被清理掉的临时目录里（落点与既有的唯一那处 scratch 根一致）。
- [ ] 反证按**构造的死法**做（正常退出 / 未捕获异常 / 硬杀 / 自杀 / 丢清单各一种），**不靠造负载**。

## tech lead 复核与收账（landed）

**Status: landed** —— main 上一笔 `90570644`（开工先 rebase 到当时 main `9145d18c`，无冲突后快进；原分支尖 `5ae947a6`）。工作树 `../mmdm-wt-load-02` 退休。

- **我独立复核的**：①7 份文件的 diff 与新增的形状读过 —— 落点走**唯一那处实现**（`tmp_root.tmp_dir(SCENE_DIRNAME)`，`build/test-tmp/run-all/`），父进程**不再** `mkdtemp`+`finally rmtree`；②两块产物同源：`[BLOCK-DEATH]` 那一行与机读那份那四格（`dead` / `died_on` / `output` / `transcript`）出自**同一批 `record()`**；③新判据模块里 **0 处** `time.` / `sleep(` / `timeout=`（grep 无命中）；④它踩过的那个坑值得记：第一轮它在判据里自己拼了 `build/test-tmp` 路径，被 `test_scratch_files_have_one_root` 当场点名，改成从唯一那处实现取名 —— **那条守卫是活的**。
- **集成读数（landed 的 main 上）**：**自检档红**（`build/test-results/20261016T144459Z-self-test-j8.txt`）—— 两处 `PermissionError: [WinError 5]` 落在它新加的那条路上：`write_report` 的 `tmp → os.replace` 现在**每条用例开始**重写一次现场，而这个环境在高并发下会把目标文件短暂按住（本仓自己就记着 `ReplaceFileW EIO (Win32 1175)` 这条 Windows 坑；我这一轮写 markdown 也撞过一次）。那两条模块窄跑 56/0 两趟不复现 ⇒ 是负载/并行下才现的 race。 快档（02 landed 后）也红：`build/test-results/20261016T145521Z-fast-j8.txt` = `passed 2728, failed 0, errored 0, skipped 0, unknown 44`，44 条**全在一个整模块块**（`test_92_kill_and_the_control_class`，worker 172）—— 同一个 `os.replace`。**已退回原作者修**（要求：不许重试、不许设界，把「原子替换」这个形状改掉，并在并行上下文里证明这种改法站得住），修好之后这一节补一笔。
- 快档 `2772/0/0/0/0`（`build/test-results/20261016T144113Z-fast-j8.txt`）是**在 02 之前**（`9145d18c`，票 05 那一笔）跑的 ⇒ 它的快档集成读数也待修复后补。
- **我拍的**：
  1. **`[BLOCK-DEATH]` 对所有非零退出的块都出**（含 `rc=2` 的划分漂移）：认 —— 它说的是「它**怎么**停下的」，原因仍由那一块自己的 `[DRIFT]` / `[UNKNOWN]` 行点名；两件事分开写更诚实。
  2. **`died_on` 的语义**（`<用例名>` / `-` / `none`，`-`=死在一例之外、`none`=连清单都没交）：认，并把它的三种取值当作契约（判据里钉住了）。
  3. **每一块每一趟落 2 个小文件到 `build/test-tmp/run-all/`**：认 —— 那是唯一那个 scratch 根，`mise run clean` 收得走；真要长期留现场的人自己拷出去（与 `.dsh/` 那条口径一致）。
  4. **它在判据里只要求 `returncode != 0`**（码表归票 03）：认；票 03 要动的是**既有**那两条写死 `rc == 1` 的臂（crash / stall），已写进它的 dispatch。
  5. **`tests/run_all_harness.py` 的 per-call 超时**：它按票面去掉了（一个卡住的假跑交给停滞检测 + `$MMDM_TEST_STALL_TIMEOUT`）—— 这正是 01 报上来的那个口子，收在 02 这一笔里。
  6. **`docs/` 是禁区**：`[BLOCK-DEATH]` 这一行的形状只写在代码与判据里 ⇒ **票 12 落纸时带一句**（已写进它的 dispatch）。
