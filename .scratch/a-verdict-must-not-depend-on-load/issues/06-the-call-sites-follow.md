# 06: 调用点跟随

**What to build:** 30+ 个判据模块跟着改：删掉读答案的时长与子进程的时长；那一批「必须在 X 秒内」改成**等事件**（等那条答案到、等那条取消真的生效、等产物完整）；判据**自己掐表**的地板改成读产品自报的计数。

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] 全仓判据模块里不再有待时长的调用，也不再有 `sleep`。
- [ ] 那批上界每一条的改写都写清「它现在等的是哪个事件」；覆盖不因此变薄（写清留下什么证明同一条性质）。
- [ ] 留下的地板一律读**产品自报**（判据自己不再掐表）。
- [ ] 每一条改写带会红的反证；快档与自检档照着跑绿（全量档按档位纪律另排一次）。

### 集成时补的射程（2026-10-16，lead 加）

- [ ] **`tests/run_all_collect.py` 里描述已删臂的冷启理由串**：`test_92_kill_and_the_control_class`、`test_92_window_follows_the_port`（「a sleeping script, and an export that pumps the nested event loop」）、`test_136_the_host_lives_once_per_data_root` 那一段 —— 票 08 把那些臂按构造改写了，理由串要跟着改成**今天**的臂（先读模块自己的臂名，别照抄我这行）。这些串只挂在冷启预算的数字旁边，不影响判决，但它们是一份**在撒谎的现场描述**。
- [ ] **票 08 报上来的残留时长型形状**：`tests/test_92_kill_and_the_control_class.py` 的 `STATUS_WITHIN_SECONDS` / `kill_seconds` 与那条长跑臂、`tests/test_92_limits_and_preferences.py` 的几处 `sleep`/deadline、`tests/test_92_window_follows_the_port.py` 空闲臂的 `time.sleep(0.6)` 与 modal 耗时下界、`tests/test_92_control_port.py` 的 `time.sleep(0.2)`、`tests/test_97_mcp_skeleton.py` 的 `run_bash_shim(timeout=300)` 与 StubPort 延迟。真属于「共用资源」的那几条按票 09 处理，其余按本票口径改。
- [ ] **票 10 报上来的**：`tests/test_122_the_beat_clock_keeps_its_schedule.py` 里剩下的取时间处（`asked()` 的 `perf_counter`、`setUpClass` 那条 5 s 暖机 deadline + `time.sleep(0.1)`、`machine_state()` 的 `timeout=300`）；`benchmarks/` 那八处 `read_timeout` 是**票 05 漂移的调用点**（票 10 顺手删了，往后这类扫面要含 `benchmarks/`）。