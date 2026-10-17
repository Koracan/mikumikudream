# 02: 控制端口的声明只住一处，并能被机器读出来

**What to build:** 控制端口的词汇表与那句协议号搬进一个不链 Qt 的单元，并新长出一张逐 op 表；机器可读出口多一块，把协议号、逐 op 表、请求字段表、响应字段表、五张块表、三条限额的数与两个额外常量（同时在挂的连接上限、轮询间隔）一次报出来；出口的形状号升一位。这一步之后，「控制端口能收什么」第一次可以不读实现就读到。

**Blocked by:** None (can start immediately)

**Status:** done（2026-10-08 实施并合入 master；分支 pkgdocs/control-port，提交 0f18174，验收证据见文末 ## Comments）

## 验收清单

- [x] 六张既有声明表与协议号住在不链 Qt 的单元里；窗口那一侧只留线（监听 / 队列 / 线程 / 回信）并 include 新头
- [x] 命令行那个可执行程序仍然不是 Qt 程序（既有判据绿），它也没有因此多长一条执行路径
- [x] 除新块外，出口的正文逐字节不变（这一票是搬表 + 加表，不改行为）
- [x] 出口里有一张逐 op 表，每条：op 名 / 一句接口文本 / 它收哪几个请求字段 / 是不是控制类 / 为什么必须在那一类
- [x] op 字段那句说明里手抄的 op 名单、以及既有的「控制类请求」那张表，都从逐 op 表派生 —— 同一批名字只住一处
- [x] 出口里还报：请求字段表、响应字段表、控件 / 状态位 / 限额 / 控制类缺席 / 控制类多出 五张块表、三条限额的数、连接上限与轮询间隔两个常量
- [x] 形状号升一位，且包内那份文档里印的那个号跟着变（它是渲染出来的，没有人手改）
- [x] 出口仍然只读：不执行算子、不写文件、跑两次逐字节相同

## Comments

**2026-10-08 收账（tech lead）。** 实施分支 `pkgdocs/control-port`，提交 `0f18174`，合入 master `0f18174`（工作树 `.dsh/wt/pkgdocs-control-port`）。

整个计划在收账那一天的整跑读数：全量档 `mise run test --tier full` = **passed 2486 / failed 0 / errored 0 / skipped 0**（elapsed 429.2s；含包判据、净化环境那几族与 `test_86` 的重复链接）；自检档 `mise run test --tier self-test` = **passed 217 / failed 0**。

**落地**：新模块库 `src/control/`（`mmdm_register_module(control)`，不链 Qt）装六张既有声明表、协议号、那两个文件名、绑定地址、三条限额与那两个常量；逐 op 表（op / summary / takes / control / why）是新的唯一一份 op 名单 —— `control_port_control_requests()` 从它过滤派生，请求字段里 `op` 那一格说明中手抄的名单从它生成。窗口那一侧只留线（监听 / accept / 队列 / 线程 / 回信组装 / 偏好开关 / 报告行）。出口多出 `control_port` 一块，`schema` `mmdm.api/1` → `mmdm.api/2`。

**我复验的读数**：
- 出口正文逐字节：剥掉新块（71 行）并把 schema 字面量换回旧号之后，与改前那份 `--api-json`（`.dsh/api.json`，525 行）逐行相等；新出口 596 行。
- `tools/deploy_qt.cli_is_qt_free(build/mmdm.exe, <Qt>)` → rc=0；自己解析 PE 导入表：16 个 DLL，以 `Qt` 开头的 0 个。
- `python tests/run_all.py --pattern "test_84_api_json_exit.py"` → 83 passed（与票 05 合流之后）。

**本票漏了一条、2026-10-08 已补**：`src/control/` 是新的 `src/` 目录 ⇒ 自检档的目录普查（`tests/test_run_all_stale_guard.py` 的 `test_directory_census_forces_a_decision`）要求它在 `tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS` 里登记。`0f18174` 之后自检档是 passed 216 / failed 1；补上 `"control": ("mmdm.exe", "mmdm_gui.exe")`（只有 `mmdm` 与 `mmdm_gui` 链 `${MMDM_MODULE_LIBS}`）之后 217 / 0。那一行单独一次提交（`4e7f1b0`），值由那条判据自己按真构建图复核。
