# 一批：线上只剩两条请求，包装程序只剩三条动词 —— 收尾报告

状态: done。十二张票全部落进 main，三档读数同时绿。

## 一、读数对照（同一档、同一台机器、同一个 runner）

基线是开工时在 `85fc4a4c` 上跑的那一趟快档，收尾是 `6791e072` 上的同一档：

| 读数 | 树 | 用例 | 结果 |
|---|---|---|---|
| `20261031T154706Z-fast-j14`（基线） | `85fc4a4c` | 2480 | 绿 |
| `20261031T213124Z-fast-j8`（收尾·快档） | `6791e072` | 2405 | 绿 |
| `20261031T212701Z-self-test-j8`（收尾·自检档） | `6791e072` | 401 | 绿 |
| `20261031T212505Z-full-j8`（收尾·全量档） | `6791e072` | 2579 | 绿 |

快档净减 75 条：删掉五个主题已不存在的模块，新增四份判据与一份从「限额与偏好」里分出来的模块。

| 只在基线里的模块 | 只在收尾里的模块 |
|---|---|
| test_134_the_port_declares_what_this_host_serves | test_380_the_python_side_grows_three_cells |
| test_92_kill_and_the_control_class | test_381_the_wire_runs_one_request |
| test_92_limits_and_preferences | test_382_the_phase_table_is_a_reading_operator |
| test_92_what_the_port_runs | test_383_the_kill_reaches_a_stuck_host |
| test_92_window_follows_the_port | test_92_the_preference_switch |

删掉的每一条理由都是「主题本身不存在了」：端口不再按宿主长相声明它服务哪些请求（134）、不再有两类答案（kill_and_the_control_class）、不再有自己的十七格账（what_the_port_runs、window_follows_the_port）、限额与偏好的那一份判据分家后偏好那一半原地留下（the_preference_switch）。没有一条是「判不动了所以删」。

## 二、这一批发现的真问题

### 1. 旧门搬进新门时只搬了半件事（产品）

三张脸，一个病根：`run_operator` 那一支替算子做过三件事，`run_script` 那一支一件都没做。

- 跑完写键之后不刷新会话的派生格（时间轴末尾不跟着动）；
- 脚本里的编辑落不进撤销栈（`EditStack::record` 记成 dangling 丢掉）；
- 两者合起来还有一个接缝后果：一次什么都没做的拒绝会把会话标脏（`dirty` 由 `edit_version` 与存盘点比较得出，而刷新会推 `edit_version`）。

修法是收紧事实而不是加开关：`ScriptReport` 只记「这一跑里真有一条声明写编辑数据的算子 Ran 了」，且只在 `invoke` 且 `result.changed_edit_data` 时成立；模块入口在同样的判据下用 RAII 开一层 `EditGesture`。旧两条路一个字节没动。

### 2. 判据在迁移中变成空转，仍然报绿（测试）

三处，形状一致：判据失去了对象，但断言照样通过。

- `test_15` 的 `call_operator` 把 `result = mmdm.invoke_operator(...)` 写成纯表达式，于是每一次读数都是 `{}`，连它上一行 `assertNotIn("has_window", state)` 也一直空转；
- `test_122` 两条「往返比占住短」比的是同一条请求的两个度量，端口自报 `duration_ms` 一消失，只剩一个度量，它们空转；
- `test_140` 的「计数形状比较不许被误报」那条前提指向 `control_port_support.py` 里一族已删的 helper。

这三处都只在整跑（全量档 / 自检档）里露出来，快档看不见。

### 3. bench 上两条产品的红（既有，不属这一批）

- `the_replay_account_in_the_two_previews`：export 预览里 `evaluation_replay` 不随光标所在帧增长（frame 6 与 frame 600 都是 `calls=0 ms=0.0`）；
- `segment_ratio_of_the_catch_up`：第二次访问 frame 900 没有重放，前提不成立。

两趟对照（迁移前 / 迁移后同一份二进制）一字不差，迁移没碰它们。产品的重放记账需要单开一张票。

## 三、射程之外在仓库里的现状

| 项 | 现状 | 证据 |
|---|---|---|
| 客户端怎么叫停宿主（不新增算子） | 成立 | 本批只新增 `phases` 一条读数算子（票 01 明写的那一条） |
| 包装程序仍不是 MCP 协议 | 成立 | `mcp/mmdm-mcp.py` 仍是命令面，三个动词，无 JSON-RPC |
| 鉴权、加密、非环回监听 | 未动 | `address = control_port_loopback_address()` |
| `result` 与两个流不封顶 | 未动 | 全树只有请求侧 `max_request_bytes = 1 MiB` |
| stdout 顺带转发给窗口控制台 | 保留 | `script_stdout_was_forwarded()` 仍在 |
| 相位表读数形状 | 沿用 | 算子 data 就是原来那份 `phase_totals_json()` |

## 四、建议单开的票

1. 产品的重放记账：上面第三节那两条 bench 红（`evaluation_replay` 不再随光标前进而增长）。
2. 旧客户端那一行话：发 `{"op":"status"}` 得到的是 「no request type named '(nothing)'」——准确但对拿旧协议来的人略拗口，可改成点名它看见的那个字段。
3. 端口那条线自己的形状判据与器械的边界：`tests/test_92_control_port.py` 现在只剩器械（39 个模块 import 它），名字与职能已经不一致。

## 五、流程账（调度者自己犯的）

1. 派单时统一写了「不要跑 `--tier self-test`」，但票 02（新增链接边）与票 08（判据里读钟）恰好是自检档会咬的两类。结果是 7 条自检红留到合并后才现形。正确的写法：凡新增 CMake 目标、或改动读钟/超时/上界的判据，验收里带一条 `--tier self-test --pattern`。
2. 同时跑了两趟整跑（runner 当场拒绝并点名锁文件），以及在一趟整跑进行中改了树（那一趟被记成「什么也没判定」）。合并与整跑必须串行，且只许一趟。
3. 第一次做读数对照时拿基线的快档去比收尾的全量档，工具照实报差异，但那 171 / 270 条差异里一大截来自档位不同。对照必须同档。
