# 08: 抢时间窗的那几条按构造改写

**What to build:** 今天靠「抢一个 0.28 s / 2 s 的窗」才成立的那几条**前提**，改成按构造开出来或读产品自报：那条「取消必须在执行中途生效」、那条「第二条请求必须落在第一条飞行期间」、那条「退出时清队列」（长活还在飞、后面真排着两条）、以及那条「两个 start 撞在一起」——**赌时间差的那一臂删掉**，只留按构造那一臂。

两条靠「观测一小段」回答「客户端有没有半关」的（假绿方向）改成读产品自报或读到对端关闭这一事实；采样型前提（「至少有一次采样看见两个并存」）改成读产物/自报。

**Blocked by:** 05, 07

**Status:** landed（4786564e）

- [ ] 那几条的**前提**不再随机器忙闲变化（按构造或读自报）。
- [ ] 赌时间差的那一臂删掉；写清留下什么证明同一条性质（覆盖不变薄）。
- [ ] 两条观测窗判据：忙的时候不再可能假绿（「窗」这个形状消失）。
- [ ] 每一条带会红的反证；红了要能点名「前提没满足」而不是「产品坏了」。

## tech lead 复核与收账（landed）

**Status: landed** —— main 上一笔 `4786564e`（rebase 到 `4e3c2f71` 之后快进）。

- **我独立复核的**：①那条缝的读法集中在新加的一处（`tests/control_port_support.py` 的 `a_hold_dir / hold_marked / open_the_hold / rearm_the_hold / queue_facts / park_the_flight / parked_problems`…）三个模块共用；②C6 的基线改成「先等到 `control.running` 点名那段脚本，再发那两条排队的请求」（它自己抓到的那个整块挂住：基线取自 `>=` 读数时 `depth` 可能是 3，「基线+1」永远等不到）；③C7 的字据键 `answer` 与 `park_the_flight` 读的一致（它自己抓到的第二处）；④它改过的环境剥名清单里补了 `MMDM_EXPORT_HOLD`。
- **我拍的**：
  1. **C15 的口径**：**认**。「客户端有没有半关」在**对端**只表现成一个 FIN，与请求字节同一条流、到达时刻由系统定 ⇒ 不是可判事件（留着就是那个会假绿的观察窗）。改成：进程内读**系统调用顺序**（`RecordingSocket` 的 `sendall/close/recv/shutdown` 留痕 —— 这是真行为），子进程那一侧读**包装程序自己的源码**（`shutdown at line(s) [272]` —— 这是关于那份产物的**静态事实**，判词也这么写）。两条都有反证（把 `shutdown(SHUT_WR)` 注回去 ⇒ 各自红并点名）。这是**选定的替代形状**，不是顺带留着。
  2. **`tests/run_all_collect.py` 里描述已删臂的那几句理由串**（`test_92_kill` / `test_92_window` 的「a sleeping script…」、`test_136` 那段的「两轮（一轮撞时间差…）」）：**归票 06**。这几行只挂在冷启预算的数字旁边，不影响任何判决，但它们是一份在撒谎的现场描述。
  3. **它碰过的模块里残留的时间上界型老形状**（`test_92_kill` 的 `STATUS_WITHIN_SECONDS`/`kill_seconds`、`test_92_limits` 的几处 sleep/deadline、`test_92_window` 空闲臂的 `time.sleep(0.6)` 与 modal 耗时下界、`test_92_control_port` 的 `time.sleep(0.2)`、`test_97` 的 `run_bash_shim(timeout=300)`）：**归票 06**（全仓判据模块的清扫），其中真属于「共用资源」的按 09 处理。
- **集成读数（landed 的 main `4786564e` + 我那一笔散文修正 `bd4c7caf` 上，我跑的）**：自检档 `330/0/0/0/0`（`build/test-results/20261016T160547Z-self-test-j8.txt`）+ 快档 `2778/0/0/0/0`（`build/test-results/20261016T161059Z-fast-j8.txt`）。