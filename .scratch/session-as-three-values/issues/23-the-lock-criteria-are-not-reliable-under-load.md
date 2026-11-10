# 23: 锁那一条判据在负载下不可靠

**What to build:** `test_run_all_lock` 这一族在机器有负载时会红，而红的不是产品。最近三次目击：①两次整跑并发时 `test_a_second_independent_whole_run_is_refused_before_it_runs_a_single_module` 拿到 `- 549932`；②一次与另一趟自检并发时整段 `unknown=76`（守卫先报的是这一族）；③票 04 收尾跑里 `StaleLockTest.test_a_lock_whose_pid_is_gone_is_taken_over_and_the_run_is_green` 抛 `FileNotFoundError: …/lock-holder/lock-seen.json`。三次都不是产品问题，三次都要重跑。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 先量：这一族里每个用例依赖什么（同一 checkout 的第二趟、一个被杀掉的持锁进程、一个写好的 seen 文件），哪些依赖是"等一个可判事件"、哪些其实是"等一段时间"
- [ ] 按测试准则改：不取钟、不 sleep、不等时长；要么等一个可判事件（锁文件出现 / 进程从进程表消失 / 一行自报），要么把这一族从并发路径上摘出来
- [ ] 判据自己不许依赖"我跑得快"：把三次目击的现场写进票面，改完之后在有负载时连跑若干次都不红（同一台机器、同一时刻只跑一趟整档之外，另起一条并发的整跑来制造压力）
- [ ] 不许为了让它绿把并发那一趟改成串行（那会掩盖它要判的事：第二趟必须在跑第一个模块之前就被拒绝）

## Comments

来源：票 04 与票 03 的收尾读数。它挡在收尾票（整档）前面——整档里它再红一次，就要重跑整档，而整档是这一轮唯一能说"绿"的地方。

