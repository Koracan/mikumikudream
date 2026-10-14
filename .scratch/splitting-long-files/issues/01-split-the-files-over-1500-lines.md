# 01: 把超过 1500 行的文件拆开

**What to build:** 工作里遇到的长文件（"看一眼读不完"的那种）拆成多个文件：按**概念**切，不是按行数切 —— 一个文件一个概念，拆完每个文件都 ≤1500 行。这一票**独立**：不并进任何 feature，也不改任何行为。

**Blocked by:** None (can start immediately) —— 但有一条**并行约束**（见下），开工前先问 tech lead。

**Status:** ready-for-agent

## 为什么要做

超过 1500 行的文件读不完：改一处要在几千行里找落点，评审时看不出改动的边界，也长得下第二个概念。（用户 2026-10-14 在 `.scratch/cli-session-host/` 进行中提的。）

## 登记表（2026-10-14 在 main `cc2e6288` 上量的；开工时**当场重量一次**，以实测为准）

测量命令（唯一一份）：

```
git ls-files | grep -vE '^(third_party|i18n|assets|licenses)/' > /tmp/files.txt
xargs wc -l < /tmp/files.txt | awk '$1 > 1500 && $2 != "total"' | sort -rn
```

| 行数 | 文件 | 备注 |
|---|---|---|
| 3662 | `tests/test_92_control_port.py` | 端口契约主判据（23 个 TestCase）；cli-session-host 的 02/04/06 正在动 |
| 3446 | `src/session/app_session.cpp` | 会话本体；cli-session-host 的 05 正在动 |
| 2888 | `src/session/timeline.cpp` | 时间轴；05 会动 |
| 2766 | `src/fixtures/fixture_specs.cpp` | 手写的样机生成器（`make_*` 一族），按样机族切得开 |
| 2679 | `src/gui/control_port.cpp` | **这个数会变**：cli-session-host 的 02 落地后它只剩界面层那一半（核心那 2338 行搬去 `src/control/control_port.cpp`） |
| 2463 | `tests/test_77_physics_invariants.py` | 物理不变量（判据重模块） |
| 2283 | `src/session/gizmo_session.cpp` | 编辑会话（手柄 / 姿态） |
| 2003 | `tests/test_84_api_json_exit.py` | 机读出口判据 |
| 1983 | `tools/check_portable.py` | 包验收判据（一整本） |
| 1708 | `src/gui/main.cpp` | 窗口那一跑的入口 + 入口声明表 |
| 1619 | `src/physics/bullet_physics_stepper.cpp` | |
| 1599 | `src/physics/physics_probe_operator.cpp` | |
| 1534 | `src/session/project_file.cpp` | |
| 1509 | `src/cli/embedded_python.cpp` | 执行器（唯一那一份）+ 它的模块声明表 |
| 1501 | `tests/test_115_switching_and_resetting.py` | |

量到了但**不算**进这一票（不是我们手写的代码）：`.scratch/physics-preroll/evidence/trajectories.json`（2520 行，数据 / 现场）、`.scratch/*/issues/*.md`（票面；例如 `.scratch/gui-wiring/issues/17-*.md` 1503 行）。

## 范围

- **算**：我们手写的代码 —— `src/`（产品）、`tests/`（判据）、`tools/` `benchmarks/` `mcp/` `scripts/` `mise-tasks/`（机器）。
- **不算**：vendored（`third_party/`）、生成物（`docs/PYTHON-API.md` 那几份是渲染出来的、`i18n/catalog.tsv`）、数据与现场（`.scratch/*/evidence/*`）、票面、构建产物。生成物太长 ⇒ 改**生成器**，不改产物。

## 纪律（每一条都要在报账里有读数）

1. **逐字搬家，行为一个字节不变**：拆分 = 把声明与实现原样挪位置 + 跟着改 include 路径；不许顺手改逻辑，不许改判据的期望值或口径。既有判据全绿（快档；动到测试机器那一半就加自检档；收尾那一笔在全量档上）。
2. **按概念切**：一个文件一个概念（"夹具样机生成器"按样机族切、"端口的线"与"端口的队列"分开、判据按它判的那一族切）。不许按"前 1500 行 / 后 1500 行"切。
3. **不制造第二条来源**：拆分不许把一处事实（声明表、唯一序列化点、唯一写回点、唯一入口）变成两处 —— 拆的是**文件的边界**，不是职责的边界。
4. **构建图与判据机器跟着走**：新目录要登记（`tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS`）；判据模块自己拆时，它第 1-3 行那些 `# WINDOW-MODULE:` / `# BLOCK-MODULE:` 声明跟着模块走，冷启预算条目（`tests/run_all_collect.py`）按实际启动数重锚（ADR-0027 / 0028 的那两半由自检档判）。新文件的行尾按邻居（ADR-0016）。
5. **一次一个文件一笔 commit**（一个文件拆成几笔也行）：评审要看得见边界；不要一个大 commit 拆十个文件。
6. **不许因为拆分新增依赖边**：不链 Qt 的库里不许因此混进 Qt；库的 include 面不许因此长出界面层。

## 并行约束（重要）

- 与本仓**在飞的**票不要同时改同一个文件。今天正被 `.scratch/cli-session-host/` 那批票动着的长文件：`src/session/app_session.cpp`、`src/session/timeline.cpp`、`src/gui/control_port.cpp`（→ `src/control/control_port.cpp`）、`src/gui/main.cpp`、`src/cli/embedded_python.cpp`、`tools/check_portable.py`、`tests/test_92_control_port.py`。开工前问 tech lead 哪几个文件此刻没人动，或者整票排在那批之后。
- "现在多少行"是会变的：拆之前当场量一次，票面这张表只是登记，不是账。

## 验收

- [ ] 登记表里每一个文件拆完 **≤1500 行**（当场量的数 + 命令 + 每个碎片各多少行）。
- [ ] 既有判据全绿：快档 + 自检档（动到测试机器那两半时）+ 收尾那一笔的全量档；读数与结果文件路径贴回票面。
- [ ] 每一笔 commit 只动一个文件（或一个概念）的边界 —— 逐笔可读。
- [ ] 没有一处事实变成两处（点名你核实过的那几处：声明表 / 唯一序列化点 / 唯一入口）。
- [ ] 登记表更新成"拆完"的形状：哪个文件拆成了哪几个、各多少行。

## Comments

- tech lead 记（2026-10-14）：这一票是用户在 `.scratch/cli-session-host/` 进行中加的；它**不进**那个 feature 的依赖链，也不阻塞它。放自己的目录（`.scratch/<feature-slug>/` 一个 effort 一个目录，见 `docs/agents/issue-tracker.md`）；若希望它挂在别的名下，改目录即可，票面内容不受影响。
