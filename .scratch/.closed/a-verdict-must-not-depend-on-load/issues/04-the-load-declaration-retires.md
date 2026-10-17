# 04: 负载声明退场

**What to build:** 跑档位不再需要任何人回答「这台机器当时忙不忙」：测试结果文件头那一格与那个变量名一起删掉。

读数机器（bench）的前提**不删但改成测出来的**（平台、CPU、频率、电源策略、机器醒着、可执行文件身份与摘要，加上它自己的标定读数）：那条**人手写的自由文本**格去掉，缺前提时的拒绝路径改由「某一格测不出来」触发；机器面那条判据的现场跟着改。

**Blocked by:** None (can start immediately)

**Status:** landed（ef9b3463）

- [ ] 测试侧不再有那一格、全仓不再有那个变量名的读点（bench 那侧被替代的部分不算）。
- [ ] bench 的每一格前提都是**测出来的**；没有人手写的自由文本格。
- [ ] 缺一格 ⇒ 拒绝开跑并点名**那一格**（不写结果文件）。
- [ ] 机器面那条判据按新现场触发同一条拒绝，并带会红的反证。

## tech lead 复核与收账（landed）

**Status: landed** —— main 上一笔 `ef9b3463`（开工先 rebase 到当时 main `83e3b30f`；原分支尖 `8cca335b`，工作树 `../mmdm-wt-load-04` 退休）。集成用 `--ff-only`。

- **我独立复核的**：①12 个文件的 diff 逐段读过 —— 拒绝路径（`missing()` / `header()` / 退出码 10 那一段）一个字没动，新加的那一格由**它自己的生产者**回答"量没量到"；②`MMDM_TEST_LOAD` 在测试侧 0 处（`git grep` 剩下的只有本票自己那条**不许它回来**的守卫 `HEADER_KEYS_NOBODY_HANDS_IN` 与无关的 project-load 用法）；③**集成读数**：自检档 `267/0/0/0/0`（`build/test-results/20261016T140548Z-self-test-j8.txt`，在 landed 的 main 上跑的）。
- **AGENTS.md 撞车由我裁决**：用户在同一时间改了那一条 bullet（把「不进任何一档 + 必须跑一次 + 声明 `load=`」那一长句换成两句短句，并新加「优先快档与 `--pattern`、迭代中禁跑全量档」）⇒ rebase 冲突。我取**用户那份**，只保留本票在代码块那一行去掉 `MMDM_TEST_LOAD` 的改动。
- **两处越界的一行改动：算这一票的** —— `benchmarks/beat_clock_three_hundred_frames.py` 的 docstring 指的正是被删掉的那一格（留着就是指向不存在的一格）；`tests/test_79_physics_long_range.py` 那条注释是「测试侧不许再有那个变量名」这句验收的字面（那个模块的 120 s 预算与"负载前提"那两句仍归票 10）。
- **calibration 只记不判（没有门槛）我认**：它是一把尺而不是判决；那 5 轮散布 22.9–43.8 ms 正是当时同机有整跑在飞的现场，正好说明为什么它不许带门槛。
- **一处我补的一行**：`benchmarks/run_bench.py` 里那句注释还点着已被票 01 删掉的 `WORKER_TIMEOUT_ENV`，我改成 `STALL_TIMEOUT_ENV / PERF_TARGET_ENV`（指路不许指向不存在的常量）。
- **还欠一次真 `mise run bench`**（纪律：它要安静机器，由 lead 安排）—— 由 lead 在安静时跑一次，读数记进本票与票 10。

### 一次真 bench 的读数（lead，2026-10-16）

票 04 改了 bench 的前提契约 ⇒ 按纪律跑了真 `mise run bench --no-build`，跑了**两趟**：

- 第一趟 `build/bench-results/20261016T142155Z-bench.txt`：`[RUN] items=8 measured=7 void=1 invalid=1 elapsed=135.350s`。**前提那一半全绿**：文件头有 `calibration = 27.336 ms fastest of 5 …`、**没有** `load =` 那一格、`premises = complete …`。红的是待测项 `segment_ratio_of_the_catch_up`（"只补那一段"花了 1077 ms，而第一次从起始帧走完花了 1982 ms ⇒ 比 0.543，闸是 1/3）。
- 第二趟（机器闲下来之后）`20261016T142502Z-bench.txt`：`items=8 measured=7 void=1 invalid=1 elapsed=94.378s`，红的是**另一条** `the_replay_account_in_the_two_previews`（控制臂 real-time-does-not-pay 红：同一笔编辑在第 6 帧花 9.2521 ms、在第 600 帧花 28.5722 ms）。
- **两条各自单独跑都是绿的**：`python benchmarks/run_bench.py --_item <模块>:<名字>` 各跑三遍，六遍全 `rc=0`。
- 对照历史读数（2026-10-12 那一趟，`load = idle`）：`items=8 measured=8 void=0 invalid=0`，这两条都在（`segment_ratio` 当时 0.153、`the_replay_account` measured）。
- **结论（我判的）**：这是 **bench 那一族自己的欠账**（同一趟里总有且只有一条计时项红、换一条、单跑不红），**不是本票引入的** —— 本票只动了前提那一格与拒绝路径，产品侧一个字没动。spec 的 Out of Scope 里已经写着「`bench` 里那几项真读数自己的正控/反证今天没有任何档位跑它们（独立欠账）」⇒ 记在这里、报给用户，不由本族收。
