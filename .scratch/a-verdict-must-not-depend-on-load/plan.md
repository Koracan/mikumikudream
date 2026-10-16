# a-verdict-must-not-depend-on-load：落地编排与现场

口径、清点、票面全在 `spec.md` / `census/` / `issues/`（上一棒已提交 `ff9a52d2`）。本文件只记**这一棒怎么派、落在哪、到哪了**。

## base 与工作树

- base 提交：`3fc58636`（我自己那一笔 `plan:`；它坐在 cli-session-host 收尾的 `b3eb6e50` 之上）。之后 main 又被 cli-session-host 推进到 `83e3b30f`，各票**开工前 rebase 到当时 main**，集成用 `--ff-only`（快进）。
- 一票一工作树：`git worktree add -b load/NN ../mmdm-wt-load-NN main`；一票一 commit，前缀 `load:`。
- 集成在主树（跑档位）；工作树做完就退休。

## 波次（编号即依赖序，票面里写 Blocked by）

1. **01 / 04 / 07** —— 已全部 landed。**这一波在 main 上的集成读数**：快档 `2772/0/0/0/0`（`20261016T141325Z-fast-j8.txt`，260.7 s）+ 自检档 `270/0/0/0/0`（`20261016T141656Z-self-test-j8.txt`，198.5 s）。
2. **02 / 05**（← 01；05 是「等待原语」，02 是「死得看得见」）。**并行的理由**：一个在 runner 侧、一个在 support 模块侧；两边的接口只在一处（`tests/run_all_harness.py` 归 02，别的 support 模块归 05）。
3. **03 / 08 / 10**（← 02、05+07、04）：03 在 runner/report/入口码表，08 在 test_92*/136 那几条抢时间窗的臂，10 在 benchmarks + test_106/79/122 + 块间那条。**10 排在 02/05 之后**（它要改 `tests/test_run_all_blocks.py` 的 B1 与 support 侧的读数形状）。
4. **06**（← 05）：30+ 模块的语义扫尾，**单独一棵树**（它要改的模块正是 03/08/09/10 改过的那些，并行会打架）。
5. **09**（← 08）：`free_port` 契约 + 400 条连接，落在 test_133/136/92_limits 上 —— 与 06 的扫描面重叠，所以排在 06 之后。
6. **11**（← 05/06/07/08/09/10）：自检档那条结构判据，排在所有转换之后，不放豁免名单。
7. **12**（← 11）：新 ADR + ADR-0037 上的指针 + 测试准则两节 + 集成读数 + 同机两棵树并行的读数。

## 临时纪律（随本族落地退场）

- **整跑使用权只有一份**，由 lead 分配；在飞期间各工作树只用窄 `--pattern`。
- `mise run bench` 要在**安静**的时候跑（它自己就是那个安静括号）；由 lead 安排。
- 工作树的 `mise run build` 是各树自己的 `build/`；整跑锁按 checkout 分，两棵树互不挡。

## 进度

| 票 | 状态 | 分支/commit | lead 读数与拍板 |
| --- | --- | --- | --- |
| 01 停滞检测成为唯一那道界 | **landed** | `load/01` = `bc8af9fe` | 快档 2772/0 + 自检档 270/0；我自己的卡死探针现场见票面 |
| 04 负载声明退场 | **landed** | `load/04` = `ef9b3463` | 自检档 267/0 → 合并后 270/0；**欠一次真 bench**（lead 安排） |
| 07 产品侧一条具名的按住缝 | **landed** | `load/07` = 合并 `78dca41a` | `[T139]` 逐字读数见票面 |
| 02 死得看得见 | **landed**（回归已收） | `load/02` = `6edfd3a6`（含收尾那一笔） | 自检档在 landed 的 main 上**红**：`write_report` 的原子替换在高并发下抛 `PermissionError: [WinError 5]`（窄跑 56/0 两趟不复现 ⇒ 负载/并行下才现的 race）。 快档（02 landed 后）也红：`build/test-results/20261016T145521Z-fast-j8.txt` = `passed 2728, failed 0, errored 0, skipped 0, unknown 44`，44 条**全在一个整模块块**（`test_92_kill_and_the_control_class`，worker 172）—— 同一个 `os.replace`。 已退回原作者：不许重试、不许设界，把「原子替换」这个形状改掉，并在**并行上下文**里证明 |
| 05 等待原语去掉数字 | **landed** | `load/05` = `9145d18c` | 快档 2772/0（`20261016T144113Z-fast-j8.txt`）；四份原语模块里 0 处时钟 / sleep / 时长（我 grep 过） |
| 03 未判定 ≠ 判定为否 | **landed** | `load/03` = `2ba05cf5` | 码表 0/1/2/**3** + 入口 **7**；头部多一格 `verdict`；丢清单记账闭合；图问不到 = 具名未判定。我已复核过形状与「没加时钟」；一笔收尾在飞（打包短路那一跑也归 3 + `tests/test_run_all_prestage.py:108` 跟着改） |
| 06 调用点跟随 | **next** | | 射程含**借来的 helper**（05 报上来三份：`tests/portable_support.py`、`tests/test_13_gui_shell.py`、`tests/test_59_window_wiring.py`）—— 它不另开票，判给 06 |
| 08 抢时间窗的那几条按构造改写 | **landed** | `load/08` = `4786564e` | 用 07 那条 `$MMDM_EXPORT_HOLD` 缝；含 05 交过来的两处（`queue.polls`、C6） |
| 09 共享资源每臂独占 | ready | | 射程加了「进程号 / 尸体存活时长」（集成时快档抓到的那条真红，见 census 补记） |
| 10 计时读数住进 bench | **landed** | `load/10` = `62bb8670` | 含 B1（`tests/test_run_all_blocks.py` 那条两块墙钟之差）改成判「同时活着的块数」 |
| 11 自检档那条结构判据 | blocked (05-10) | | |
| 12 口径与纪律落纸 | blocked (11) | | |

## 记下待办 / 边界（不另开票，除非用户发话）

- **第一个块启动之前没有界**：前置打包阶段、规划子进程、数未跑桶子进程现在都没有超时（01 按「只剩一道界」的字面执行）。打包阶段挂住 ⇒ 整跑会一直等（那时还没有块可判）。这是 01 报上来的边界，留待下一棒或用户裁。
- **`tests/run_all_harness.py` 的 `timeout=900`**：01 说它在 05/06/11 的射程里 —— 我把那个文件判给 **02**（它本来就要改这个 harness）。
- **窗口冷启预算表不是负载判据**（spec 已记）；**秒数常量不重估**（ADR-0037 第 6 条）。

## 集成账（2026-10-16 晚，lead）

- **当前 main**：`bd4c7caf`（08 + readings 的拆分/写入端认识 + 我那一笔冷启理由修正）。
- **最新集成读数（我跑的，main 上）**：自检档 `330/0/0/0/0`（`build/test-results/20261016T160547Z-self-test-j8.txt`）+ 快档 `2778/0/0/0/0`（`build/test-results/20261016T161059Z-fast-j8.txt`）。
- **已 landed**：01 / 02（含回归收尾）/ 03（含收尾）/ 04 / 05 / 07 / 08 / 10。**还差**：06（调用点语义清扫，**下一票**，射程已加厚）、09（端口号 + 400 条 + **进程号/尸体存活时长**这条新加的）、11（自检档那条结构判据 —— 判 **AST** 不是 grep 文本；「借来的资源」要带理由的具名豁免）、12（ADR + 纪律重写 + 全量档 + 两树并行读数 + 安静时的一趟 bench）。
- **一条作业纪律（我踩过）**：**整档跑动期间不许改 `tests/` 里的文件**。我在一趟自检档跑的中途就地改了 `tests/run_all_collect.py`，那一趟自己报了出来 —— `the plans do not line up: the parent says 31 block(s) in total, this process computed 19 (did somebody change the modules in tests/ while the run was in progress?)`，外加那几条 `SyntaxError`，61 条用例记成未判定。**那 61 条是我的，不是代码的**；重跑（干净树）是 `330/0`。
- **集成时抓到的两件事**：①快档一条真红（`test_133` 的「第二次收」那条臂，见 census 补记 ⇒ 归票 09）；②08 自己抓到自己两处形状问题（C6 基线、C7 字据键）—— 都在它的提交里。