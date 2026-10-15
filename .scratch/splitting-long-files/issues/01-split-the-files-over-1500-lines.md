# 01: 把超过 1500 行的文件拆开

**What to build:** 工作里遇到的长文件（"看一眼读不完"的那种）拆成多个文件：按**概念**切，不是按行数切 —— 一个文件一个概念，拆完每个文件都 ≤1500 行。这一票**独立**：不并进任何 feature，也不改任何行为。

**Blocked by:** None (can start immediately) —— 但有一条**并行约束**（见下），开工前先问 tech lead。

**Status:** landed（八批全部落地；登记表清空 —— 代码侧 0 份 >1500 行；逐批复核与读数记在下面 `进度` 一节）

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

## 进度（tech lead 记）

### 批 1 —— 已落地 main（`c3766613` 步进器 / `7eeaedbe` 探针 / `9d9909c4` 样机；一笔一个原文件）

| 原文件（拆前） | 拆成（行数） | 最大碎片 |
|---|---|---|
| `src/physics/bullet_physics_stepper.cpp` 1619 | `bullet_physics_stepper.cpp` 442（本体）+ `…_assembly.cpp` 694（把世界装出来）+ `…_preroll.cpp` 211（世界从哪份姿态种下去）+ `…_internal.h` 351（三份共用的内部件） | 694 |
| `src/physics/physics_probe_operator.cpp` 1599 | `physics_probe_operator.cpp` 1182（算子本体 + 参数表）+ `physics_probe_scenes.cpp` 242（六个内建场景）+ `physics_probe_internal.h` 238（内部件） | 1182 |
| `src/fixtures/fixture_specs.cpp` 2766 | `fixture_specs.cpp` 195（模块面 + 目录）+ `…_builders.cpp` 237 / `…_builders.h` 27（建造原语）+ `…_texts.h` 24 + 五个样机族（`_basic` 650 / `_semantics` 522 / `_reach` 386 / `_content` 568 / `_chain` 379）+ `…_makers.h` 39（27 口 `make_*` 的声明） | 650 |

**lead 独立复核**（不看实现者的话）：

- **逐字搬家**：我按"归一化（去 `inline`、去命名空间限定、压空白）后，原文件每一行的出现次数 ≤ 新文件集合里的次数"逐行核 —— 探针那组与样机那组**缺 0 行**；步进器那组只"缺" 4 行，逐行看全是匿名 namespace 的包裹行（`namespace {` / `}  // namespace` ×2），拆分把它们重排了，**没有一行代码丢失或改写**。
- **行数**我自己 `wc -l` 量过：这批最大 1182（`physics_probe_operator.cpp`），全部 ≤1500（三条旧文件已经从 >1500 那张表里消失）。
- **CJK 白名单**：591 条 → 620 条，但按 `(kind, text)` 把 `count` 求和的总额**一个都没变**（我比过：changed=0）—— 条数变多只是同一段文本现在分散在几份文件里。
- **判据机器只跟着文件搬，没有一条期望值或口径被改**：`test_77` 的 `IMPL_ALLOWED` 加进步进器自己那三份新文件（判的还是"具体类只许出现在它自己的文件里"）；`AUDIT_FILES` 加 `…_assembly.cpp` —— 我核过事实：`format_text` 计数 assembly 7 / stepper 6 / probe 17，而 `_preroll.cpp` 与 `_scenes.cpp` 各 **0**，那两个确实不在审计路径上；`test_81` 的反证锚点 `kTilt30Deg`、`test_24/72/73/78/77` 的注释路径跟着搬。
- **读数**：`mise run build` 绿；快档（我重跑）`2620 / 0 fail / 0 error / 0 unknown`（241.0s）；自检档 `260 / 0`（99.9s）；**集成全量档** `3022 / 0 / 0 / 0 / 0`（`build/test-results/20261014T175626Z-full-j8.txt`）—— `test_65`（只在全量档里）由它看着。
- 一处事实仍一处：物理世界水印的唯一算法、样机目录 `make_fixtures()` 的唯一顺序出处、探针参数表 / `kProbeOutputSchema` / `op.flag_scope_error`、CJK 登记清单 —— 都各自只有一处（我按 `grep` 核过命名与调用点）。

### 批 2 —— 已落地 main（`595d08b6`，一笔）

| 原文件（拆前） | 拆成 | 最大碎片 |
|---|---|---|
| `tests/test_77_physics_invariants.py` 2466 | 9 份判据模块 + 1 份共用仪器（`tests/physics_invariants_support.py` 228，非 `test_*` 名 ⇒ 不进任何档） | 434 |

九份（每份 = 一族，正控与"会红的反证"同族）：`test_77_world_advance` 420（世界的推进与重建）/ `test_77_rewind_and_the_layer` 255（rewind 是标志不是散文 + 跨层只传标志 + 物理开/关共用接口）/ `test_77_non_finite_readings` 376（非有限值在读数里可见）/ `test_77_non_finite_adjacent_holes` 230（相邻的洞）/ `test_77_audit_text` 145（审计正文不许被静默截断）/ `test_77_step_inputs_one_source` 251（dt 与 N 各自只有一个来源）/ `test_77_mode2_writeback` 225（mode-2 写回位置围栏，真资产）/ `test_77_implicit_ground` 296（隐式地面）/ `test_77_probe_world_and_identity` 434（探针那一个入口的三条不变量）。

**lead 独立复核**：

- **逐行核对**：缺的只有散文（2 行小节横幅、各模块自己重写的解说、以及批 1 已改过的那两行 allowlist），**代码行 0 缺失**；用例数 68 → 68。
- **行数**我自己量的：最大 434，全部 ≤1500，旧的 `test_77_physics_invariants.py` 已经不在了。
- **判据机器**：窗口冷启预算表旧一行 `7` → 三行 `3 + 2 + 2`（只有声明了 `WINDOW-MODULE` 的那三份登记；另六份一个窗口都不起，双向对账干净）；`test_80` 的两张名单按事实变大（`PHYSICS_MODULES` 三行各点**自己那条**资产臂入口、`ONE_OFF_SCENE_CONSUMERS` 列上那三份）—— 这是"名单按事实变大"，不是把判的东西改小。
- **读数**：快档 2620/0（245.5s）+ 自检档 260/0（96.6s）+ 集成全量档 3046/0（`20261014T184835Z-full-j8.txt` 那一趟与票 03 一起量的）。
- 另记：`test_80` 那两条资产臂用例的方法名里还写着 "seven"（拆之前就与 docstring 的八不一致）—— **不改名**（改名会动结果账本里的用例名），留作将来的小事。

### 批 3 —— 已落地 main（`446504f8` ADR 指针 / `b2d82602` test_84 / `a1dc7949` test_115 / `094d3383` 跟着走一笔）

**3a. ADR 指针跟着搬**：`docs/adr/0007 / 0017 / 0021 / 0022` 里 14 处指向 `tests/test_77_physics_invariants.py` 的指针改到它现在真正住的那一份（连带行号一起重算）。我核过 `git diff --stat`：**四份一共 11 行**、正文一个字没动、行尾仍是 CRLF。

顺手证伪了两处**本来就漂了**的指针（搬迁之前就漂）：一处 `:1462` 指的类在搬迁前住在 `:1914`；另一处 `:1353` 指的类其实住在 `tests/test_111_one_world_machinery_two_policies.py:625`（**从来不在** test_77 里）。顺带发现一个缺口：**仓里没有判 `docs/**` 指针的机器** —— tech lead 已另开一票收口：`.scratch/docs-pointers-are-checked/issues/01-make-docs-pointers-machine-judged.md`。

**3b. 两份判据模块按族切开**

| 原文件（拆前） | 拆成 | 最大碎片 | 用例数 |
|---|---|---|---|
| `tests/test_84_api_json_exit.py` 2010 | 5 份判据模块 + `tests/api_json_support.py` 253（共用仪器） | 638 | 117 → 117 |
| `tests/test_115_switching_and_resetting.py` 1502 | 4 份判据模块 + `tests/switch_reset_support.py` 356（共用仪器） | 824 | 27 → 27 |

两份都**保留原名**给"主"那一份（`test_84_api_json_exit.py` 是 `tests/run_all_tiers.py` 那条 glob 夹具的样板，改名会连带把两条既有判据的夹具一起换掉）。

**lead 独立复核**：

- **逐行核对**：`test_84` 缺 24 行、`test_115` 缺 40 行 —— 逐行看**全是散文**（原模块 docstring、`# -*- coding: utf-8 -*-`、原来那些窗口声明），**代码行 0 缺失**；用例数 117 → 117、27 → 27。
- **行数**我自己量的：最大 824，全部 ≤1500。
- **窗口冷启预算**：`test_115` 那一族旧一行 `8` → 四行 `menu_face 1 / seed_transient 4 / start_frame_hint 3 / switching_and_resetting 2` = **10**（比拆前多 2：`SAME_COMMAND` 的 memo 是**按进程**的 —— 原先同一次跑里被别的臂挡住的几台，拆开后各自起；数来自拆完后那一趟实测，不是把 8 摊开）；四份各自带 `# WINDOW-MODULE` 声明；`test_84` 那五份一个窗口都不起 ⇒ 不登记（双向对账干净）。
- **两处机器改动**我逐行读了：`tests/run_all_tiers.py` 那条 glob 从 `test_84_*` 收窄成 `test_84_api_json_exit*`（判的东西"后缀不影响收集集"一个字没变，夹具模块名也没换）；`tests/run_all_collect.py` 只改了那一族的预算行。
- **读数**：快档 2644/0（252.3s）+ 自检档 260/0（126.5s）+ 集成全量档（见本节末那一趟）。

### 批 4a —— 已落地 main（`b03d4c1c`，一笔）

| 原文件（拆前） | 拆成 | 最大碎片 |
|---|---|---|
| `src/gui/main.cpp` 1708 | 4 份 + 1 份内部头 | 1168 |

- `main.cpp` 246（进程入口分派 + `--help` 的两段式解析）；
- `entry_commands.cpp` 239（不是"开窗口"的那几条入口：版本 / 自检 / 冒烟 / Python 脚本 / 截图，以及它们要的那点环境）；
- `window_probe.cpp` 1168（窗口探针那一跑：把入口参数解析成请求 / 按 op 逐条判 / 把每条的读数打成人读的证据行 / 在离屏窗口里跑完）；
- `window_launch.cpp` 235（窗口怎么被建起来 + 入口声明表怎么渲染帮助、怎么按 switch 分派）；
- `main_internal.h` 55（跨文件用到的那 15 个助手 + 探针的请求结构）。

唯一一处 linkage 改动：那 15 个名字从"同一个编译单元的匿名命名空间"搬进 `mmdm::gui::main_detail`（**定义仍各自只有一处**），四个 `.cpp` 各带一句 `using namespace`，所以**调用点一个字没动**；`src/gui/CMakeLists.txt` 是 `file(GLOB … CONFIGURE_DEPENDS)` ⇒ 新 `.cpp` 自动进目标，构建配方没动。

**lead 独立复核**：逐行多集比 —— 原 1709 行**缺 0 行**（连那个匿名命名空间的尾括号都算上了）；行数我自己量的，最大 1168，全部 ≤1500；两条跟着走的机器逐行读过（`test_59` 的指针跟着 `window_probe_request_from` 搬到 `window_probe.cpp`；`test_82` 的 `SCAN_FILES` 那一行按它自己算出来的 `gui_files_with_sites()` 换 —— 那张表是**双向**判，所以没放松）。

**两处拍板**（实现者报上来的）：① `window_probe.cpp` 1168 **不再切**（已满足 ≤1500；再切要把十来处证据打印函数塞进内部头，耦合变多，而"逐 op 检查 + 证据打印"与"那一跑"本来就是同一件事的两半）；② `main_detail` + `using namespace` **维持**（这一票最值钱的属性就是"调用点没动"，那个名字空间是文件局部的、声明就摆在 `main_internal.h`；批 1 用显式限定是因为 `mmdm` 里会撞名，性质不同，不必强求一致）。

**读数**：快档 2644/0（311.0s）+ 自检档 260/0（124.3s）+ 集成全量档 **3046/0**（`20261014T200036Z-full-j8.txt`，596.5s）。窗口冷启一处没变（拆的是 C++ 的装法不是行为）：`test_59` 26 / `test_82` 19 / `test_87` 532 / `test_90` 197 / `test_28` 28 / `test_91` 31 —— 预算不用重锚。

### 批 4b —— 已落地 main（`62f974f1`，一笔）

| 原文件（拆前） | 拆成 | 最大碎片 |
|---|---|---|
| `src/control/control_port.cpp` 2543 | 4 份 + 1 份内部头 | 665 |

- `control_port.cpp` 398（服务本体：宿主那条线程那一侧的执行与响应组装 + 对外那几个口）；
- `control_port_wire.cpp` 665（端口线程那一侧：监听 / accept / 收 / 队列 / 写 / 收摊 / 超时）；
- `control_port_dispatch.cpp` 583（控制类 `status` / `quit` / `kill` 与派发 `run_operator` / `run_script`）；
- `control_port_envelope.cpp` 555（请求信封的读法与答案组装：状态位 / 队列读数 / 按需块 / 两种信封）；
- `control_port_internal.h` 617（`struct ControlPort::Impl` 的定义 + 跨文件助手与结构）。

拆开必须的一步：`Impl` 的定义搬进内部头，成员体按族**逐字保留**（签名行加 `ControlPort::Impl::` 限定）；跨文件助手搬进 `mmdm::control_port_detail`（定义仍各自只有一处），各 `.cpp` 一句 `using namespace` ⇒ **调用点一个字没动**。

**lead 独立复核**：逐行多集比 —— 原 2544 行，缺的只有 **7 行 / 3 种**：`namespace {` ×3 与 `} // namespace` ×3（两行结构包装），加上 `static void set_non_blocking(SOCKET socket)` 少了那个 `static`（搬进具名名字空间后语言要求，定义仍只有一处）。四份 + 内部头行数我自己量的，最大 665，全部 ≤1500。**`control_port_declaration.{h,cpp}` 与 `control_port_interface.h` 一个字没动** —— 那是"声明只有一处"这条性质的证据；"两半走同一条派发路"（核心只读组合表 `control_port_ops()`，不再问"这是界面层那一条吗"）我按代码确认没动。三条判据（`test_59` / `test_91` / `test_92` 的结构那一族）逐行读过：只改"读哪份文件 + 签名加类限定"。

**两处拍板**：① 信封那一层 10 个只被自己用的助手跟着进 `control_port_detail`（不再是文件私有 linkage）**认** —— 保精确 linkage 要在那一份里插 10 组 `namespace { }`（20 行噪声）只换来形式，而"定义各自只有一处"这条真正重要的性质还在；② `control_port_internal.h` 617 行**不切**（头文件、远在票面那条线之内，切它只是搬家）。

**读数**：快档 2674/0（318.8s）+ 自检档 260/0（126.6s）+ 集成全量档 **3076/0**（554.8s，`build/test-results/20261014T211421Z-full-j8.txt` 那一趟）。

### 批 5（在跑）—— `src/session/` 那四份，一份一笔 commit

**5a —— 已落地 main（`1f1bb032` project_file + `b0b57e87` gizmo）**

| 原文件（拆前） | 拆成 | 最大碎片 |
|---|---|---|
| `src/session/project_file.cpp` 1535 | `project_file.cpp` 417（工程那一半：write/read + 十六进制 + 引用路径解析与相对化）+ `project_file_json.cpp` 686（读法那一半：JSON 树 / 解析器 / 逐字段读取器 + 相机与动作两族的 to/from JSON）+ `project_file_internal.h` 544 | 686 |
| `src/session/gizmo_session.cpp` 2284 | `gizmo_session.cpp` 813（会话本体）+ `gizmo_session_ops.cpp` 1051（操作那一族：press / drag / hit / grab / run_op 与各 op 处理器）+ `gizmo_run.cpp` 483（那一跑与它的两种自述）+ `gizmo_session_internal.h` 48 | 1051 |

- **lead 独立复核**：逐行多集比 —— `project_file` 原 1535 行**缺 3 行**（匿名命名空间两行包装 + 那半句**产品**指针句，它必须"缺"因为它换了住址）、`gizmo_session` 原 2284 行**缺 2 行**（匿名命名空间包装），**两份的代码行 0 缺失**；行数我自己量的，最大 1051，全部 ≤1500。
- **跟着走的机器**（我逐行读过）：`test_69_strings_point_at_real_things.py` 那句"话里的代码指针必须指到真东西" + 那半句**产品句子**里的源码位置（**我批准**：那句话自己在说"闸门住在哪份文件"，闸门搬了它就得跟着走）；`test_116_edits_read_the_pose_before_physics.py` 那一族改成"读这一族那两份"（三条反证的 source 键跟着被改写的函数搬到 ops 那份，八个宿主函数名与切段针**一字未动**）。
- **读数**：快档 2700/0（290.0s）+ 自检档 260/0（157.0s）+ 集成全量档 **3102/0**（592.0s，`build/test-results/20261014T23*-full-j8.txt` 那一趟）。
- 这一批的教训（记下来给后来的人）：执行者**两次静默退出**（没写收尾消息就断），第二次它自己把现场交代清楚了 —— "三份文件都写完、只差构建/核对/提交"，并且在产品目录里留了一个 `src/session/gizmo_session.cpp.tmpbody` 中间文件。我用"`git status` + `wc -l` 看现场 → 据实选'接着做完'或'撤回重做' → 删残留"这套办法处理掉了，**没有白丢进度**。后来换了一位新执行者做剩下两份，并在派工单里把"做不动了也要报"和"不许在产品目录留中间文件"写成硬条款。

**5b —— 已落地 main（`161d171a` timeline + `e5df5fa6` app_session）**

| 原文件（拆前） | 拆成 | 最大碎片 |
|---|---|---|
| `src/session/timeline.cpp` 2888 | 本体 `timeline.cpp` 973 + `timeline_world.cpp` 512（世界起点那两值 + `ExportWorldPolicy` 三条重建判定 + 预滚 + 注入 + 重置/续走/定位）+ `timeline_edit.cpp` 503（undo/redo + 真末帧重算 + 活范围刷新 + 工程存读）+ `timeline_digest.cpp` 558（Digest 机器 + scene_edit_digest + ik 图 + 帧身份/摘要）+ `timeline_run.cpp` 504（`run_timeline` + 机读出口）+ `timeline_internal.h` 26 | 973 |
| `src/session/app_session.cpp` 3487 | 本体 `app_session.cpp` 1074 + `app_session_load.cpp` 1022（装载 / 工程 / 导出）+ `app_session_view.cpp` 620（预览装配与播放 + 相机导航）+ `app_session_edit.cpp` 489（编辑与撤销 + 姿态读数）+ `app_session_readings.cpp` 472（physics/evidence/digest 那条算子 + profile 与预览切换 + reset_physics + dump_bones）+ `app_session_internal.h` 79 | 1074 |

- **lead 独立复核**：逐行多集比 —— `timeline` 原 2889 行**缺 0 行**；`app_session` 原 3488 行**缺 2 行**（就是匿名命名空间那一对包装行）；行数我自己量的，最大 1074，全部 ≤1500。
- 机制与前几批同形：`timeline_detail` / `app_session_detail`（声明在内部头、**定义仍各自只有一处**）+ 各 .cpp 一句 `using namespace` ⇒ 调用点一字未动；没有新增依赖边。`timeline` 那一族跨文件只需要 `write_binary_file` 一个名字。
- **跟着走的机器**（我逐行读过，都是"指针跟着**函数**走"）：`switch_reset_support.py` 的 `TIMELINE_SOURCE`、`test_111` 的 `POLICY_SOURCE`、`test_117` 的 `PRODUCT_BODIES` 两格（第二格的终点锚点换成同一份里紧随其后的那个函数，取出的文本 **23127 == 23127 字节**逐字相同）、`test_77_rewind_and_the_layer.py` 的 `CONSUMER_FILES`（只指 `timeline_world.cpp`，因为只有它读 `world_rewound`）、`test_77_step_inputs_one_source.py` 的 `DT_ENTRY_FILES`（**按事实变大**到那一族五份，实测 13/13 读得到、0 命中）、`test_94_cjk_literals.py` 的界面文案落点集合（**按事实**多一份 `app_session_load.cpp`，因为"未命名.project.json"跟着 `suggested_project_name` 搬过去了）、`tools/cjk_literal_allowlist.jsonl` 里那一条的 `path`（**这是最容易漏的一处**：那张白名单逐条钉"这句话住在哪一份文件里"，36 条里只有 1 条要动，其余逐条核过）、`test_129`、以及几处源码里的散文指针（`physics_stepper.h` / `physics_stepper_factory.h` / `timeline.h` / `pose_components.h` / `tools/check_portable.py`）。
- **读数**：快档 2700/0（274.5s 与 273.8s 两趟）+ 自检档 260/0（113.5s）+ 集成全量档 **3102/0**（599.6s）。
- **一处它据实没做、我认**：`docs/adr/**` 里指向这两份文件的 11 处指针它**没动** —— 逐处核过，那些指针在这一票**之前就已经漂了**（`0017` 说 `frame_state` 的实现住 `timeline.cpp:1267`，实际在今天 `:1886`；`0006/0021` 说"会话把有效重力/两个值交给 bake"住 `app_session.cpp:1412-1421`，而那一带其实是 `load_project`）。机械重算行号会把"本来就漂"盖成"看着对"，所以我把这 11 处的清单转给了 `.scratch/docs-pointers-are-checked/` 那一票（有机器判、先扫现状再立判据）。

### 队列（按"文件空出来才拆"）

- **全仓只剩 1 份长文件（是代码，且还在别的票手里）**：`src/cli/embedded_python.cpp`（1509，归**票 13** 那条线 —— 13 只在里面加了 24 行一处实现，拆它排在 13 之后）。每空出一份，tech lead 直接喊；
- 量法（与票面开头那条同一个命令）：`git ls-files` 去掉 `third_party/i18n/assets/licenses` 后 `xargs wc -l`，>1500 且不是 `.scratch` 里那两份不手写的产物（`physics-preroll/evidence/trajectories.json` 2520 与一张 1503 行的票面）；
- 到此为止已经拆掉：`src/physics/` 两份、`src/fixtures/fixture_specs.cpp`（批 1）；`tests/test_77_physics_invariants.py`（批 2）；`tests/test_84_api_json_exit.py` + `tests/test_115_switching_and_resetting.py`（批 3）；`src/gui/main.cpp`（批 4a）；`src/control/control_port.cpp`（批 4b）。
- 之后依次：05 之后的 `src/session/` 那四份（app_session 3446 / timeline 2888 / gizmo_session 2283 / project_file 1534）；06 之后的 `tests/test_92_control_port.py`（3662）；07 之后的 `tools/check_portable.py`（1983）；10 之后的 `src/cli/embedded_python.cpp`（1509）。

### 批 6 —— 已落地 main（`009e4014`，一笔）

| 原文件（拆前） | 拆成 | 最大碎片 |
|---|---|---|
| `tools/check_portable.py` 2398 | 入口 `check_portable.py` 392 + `check_portable_window.py` 739（窗口那一跑与它的读数）/ `check_portable_host.py` 735（两族净化环境跑：控制端口那一族 + 票 07 的无窗口宿主那一节）/ `check_portable_tree.py` 248（文件集合 / 版本 / 哈希 / 内容表）/ `check_portable_docs.py` 247（随包文本与那几份文档）/ `check_portable_readme.py` 213（README 那一族） | 739 |

- **这一批的过程值得记一笔**：前一位执行者（做了 5 批之后）上下文用尽、**据实报停并交出勘察**（机器读处、骨架分区、三维概念边界）；我据此**换了新执行者**接着做，它写到了 `866a3ace` 就被"用户关机器"打断、**没有报账**。所以我在恢复后自己把这一批的验收补齐了（见下）。
- **这一族的硬边**（我在派工单里写死的）：判据与打包入口读的是**`check_portable` 这个名字下面的那些名字**，不是文件 ⇒ 必须保住"**随包判据只有一份入口**"。**证据（我跑的，不是人看）**：把 `tests/test_03_qt_whitelist.py`（2 个名字）、`tests/test_06_portable_package.py`（12 个）、`tools/pack_portable.py`（2 个）里出现的 `check_portable.<名字>` 全抓出来，逐个 `hasattr(模块, 名字)` ⇒ **16 个名字全部可达**（12 个是函数、`PORT_PUBLISHED_FILE` 是那个字符串常量 `'control-port.json'`），`python tools/check_portable.py --help` rc=0。
- **lead 独立复核**：逐行多集比 —— 原 2398 行**只差 4 行**（三条搬进入口的 `import … # noqa: E402` + 一行 `sys.exit(main())`）；行数我自己量的，最大 739，全部 ≤1500。
- **读数**：快档 2720/0（333.3s）+ 自检档 260/0（179.5s）+ **`mise run pack` 绿**（"the zip is built"，368.24s）。
- **主树集成全量档**：`3123 pass / 1 fail`（`build/test-results/20261015T103939Z-full-j8.txt`，8 路）—— 唯一那条红是 `test_98_mcp_can_act` **已知的负载型假红**（判词 `… --data-dir answered rc=0 without a config directory line`，与 `.scratch/the-mcp-stub-loses-requests/` 那张票记的第 1 次同类；当时同机还有三条票的树在构建/跑档位）。**单独重跑两次都绿**（35/0 ×2）；按纪律**不放宽任何东西**，安静时整档重跑一次取干净读数。
- **判据跟着走**：这一批**没有**改任何判据模块（`tests/*.py` 里读 `check_portable.<名字>` 的地方全都不用动 —— 这正是"把入口保住"那条硬边的价值），所以 `tools/cjk_literal_allowlist.jsonl` 与那几张名单也没动。

### 批 7 —— 已落地 main（`a20f55c6`，一笔）

| 原文件（拆前） | 拆成 | 最大碎片 |
|---|---|---|
| `tests/test_92_control_port.py` 3891 | 入口 `test_92_control_port.py` 617 + 共用件 `control_port_support.py` 610（不起窗口、不进任何档）+ `test_92_kill_and_the_control_class.py` 1034 + `test_92_window_follows_the_port.py` 796 + `test_92_limits_and_preferences.py` 640 + `test_92_what_the_port_runs.py` 483 | 1034 |

- **lead 独立复核**（我自己量的）：六份行数如上，**全部 ≤1500**；**逐行多集比 `missing non-blank lines: 0`**；**用例 160 = 25+23+40+44+28**（与拆前相同）；`window_cold_starts` 五份 **4+3+4+4+7 = 22**，与拆前那一行的 **22** 一个数不差（我逐行读过它的结果文件）。
- **入口那条硬边我另写脚本验过**：仓里 46 处读 `test_92_control_port` 的地方只读七个名字（`Port` / `run_cli` / `sha256_file` / `set_problems` / `NOTICE_IDS` / `control_class_problems` / `running_problems`），逐个 `hasattr` ⇒ **七个全部仍从入口可达**（定义仍各自只有一处，都在 `control_port_support.py`），起窗口那条缝只有一份实现。
- **读数**：快档第一趟复核撞上一次 `worker 85 died with rc=1`、那一块报 0 例 ⇒ 按纪律**原样重跑**得 `2741/0/0/0/0`（单独重跑 `test_17_undo` 也 20/0 —— 已单独立票 `.scratch/the-runner-worker-dies-under-load/`）+ 自检档 `266/0`；主树集成档见本节末。
- **主树集成档**：快档 **2762/0/0/0/0**（510.9s）+ 集成全量档 **3167/0/0/0/0**（974.4s，0 条非 pass）+ 自检档 **266/0/0/0/0**（同一批）。
- **一处跨票交互（集成才显形，我补的）**：票 13 新加的 `tests/test_138` 从**入口**读 `bypass_problems`，而入口的再导出名单是按**拆分前那批读点**定的快照 ⇒ 批 7 与 13 各自绿、合到一起 `ImportError`。按入口自己的口径把名字加进再导出（`main` `76a270c2`），`test_138` 21/0 转绿。**这一批的机制要说清**：入口的再导出**是快照**，新读法要么从 `control_port_support` import、要么把名字加进名单并注明读它的是谁。
- **机器账一并改对**：`WINDOW_COLD_START_BUDGETS` 那一行拆成五行（各带非空理由）、`WINDOW_HOST_REASONS` 那一条拆成五条（都仍 `[window-run]`，逐条说清要窗口的哪一样）；不起窗口的共用件**不声明、不进表**。
- **它问的四件我全按「留着」拍**：① 拆分与机器账**合成一笔**（`cold_start_budget_problems()` 在每次整跑开头就判，只有拆分没有表的那一刻树就是红的）✓；② 约 24 处 docstring 写着「是 `tests/test_92_control_port.py` 那个 Port」——**留着**（名字仍从入口可达、指的是同一个对象；改它们是 24 个文件的无判据改稿）；③ 入口保留的 `# WINDOW-MODULE:` 与 test_13/14… 那批老模块同形——**留着**（统一比顺手改一处重要）；④ 原文 4 个没人用的 import 原样留在共用件里——**留着**（换来的是 missing = 0 这条干净的账）。

### 批 8 —— 已落地 main（`cbd1f82f`，一笔），**登记表到此清空**

| 原文件（拆前） | 拆成 | 最大碎片 |
|---|---|---|
| `src/cli/embedded_python.cpp` 1531 | 执行器 `embedded_python.cpp` 476（那一次执行印出来的东西 + 崩了/拒绝了的分类 + `ScriptInterpreter`（含票 13 新加的 `script_record_line`）+ 打断 + 「这一段代码看得见哪个会话」那一格与它唯一的绑定入口）+ 两个出口那一面 `embedded_python_module.cpp` 683 + 解释器那一半 `embedded_python_host.cpp` 421 + 跨文件三条声明的 `embedded_python_internal.h` 25 | 683 |

- **lead 独立复核**（我自己重算的）：`missing non-blank lines: 0`（原 1405 条非空行，一条不缺）；`ScriptInterpreter::run(` / `script_record_line` / `set_session_access(` **各自只有一处定义**，且都在执行器那一份（票 13 那处没被搬散）；`PyInit_mmdm` 1 处定义 + 1 处 inittab 登记；`kRefusalTypes` 4 处在模块那一份。三份 .cpp + 内部头合计 1605 行（原 1531；差 = 新增的 30 条非空行 + 被复制到多份的 include / namespace 包装行 + 空行）。
- **它报的唯一一处机制改动我核过**：`g_session_access` / `g_refusal_types` / `PyInit_mmdm` 从那个编译单元的**匿名名字空间**搬进 `mmdm`（声明住内部头，定义仍各自一处），于是**调用点一个字没动**；没有新增依赖边（mmdm.exe 仍不链 Qt）。
- **它越了我在派工单里划的界（动了 `tests/` 三个文件）—— 我认**：那三处是**被判据按路径 / 标识符钉住的**（`test_27_invalid_params_exit_code` 那四个拒绝类与四个 raise 点、`test_137` 那句回落的载体、`test_84_api_json_exit` 的 `SOURCES` 与哨兵 0 的豁免名单）。不改它们只有两种结果：**要么当场红、要么把判的东西改小**（`test_84` 若不加新两份，`run_python_script` 那条报进程码的路就不再被扫到）—— 后者更坏。它**如实报了这一处**（`tools/` 一字节未动），我按「越界要报、报了我拍」处理 ⇒ **认**。
- **它留下的那处漂的副本我顺手处置了**（lead 自己动的手，一笔 `docs:`）：`docs/adr/0013` 里「见 `src/cli/embedded_python.cpp` 的 `prepare_python_config()`」—— 那个函数现在住在 `embedded_python_host.cpp`。按本票与 `.scratch/docs-lose-the-pointers/` 同一条口径：**删掉位置、留符号** ⇒ 「见 `prepare_python_config()`（嵌入式解释器那一半）」。**不是**把路径改新（那才是给副本续命）。
- **读数**：它那棵树上 `mise run build` 绿、快档 **2762/0/0/0/0**、自检档 **266/0/0/0/0**；**我在同一棵树上重跑**同样是 2762/0 与 266/0；主树集成全量档 **3167 / 0 / 0 / 0 / 0**（880.8s，0 条非 pass，`build/test-results/20261015T174250Z-full-j8.txt`）。
- **登记表清空（我当场重量过）**：`git ls-files | grep -vE '^(third_party|i18n|assets|licenses)/'` + `wc -l` 之后，全仓 >1500 行的只剩两份，**都是本票定义里不算的**：`.scratch/physics-preroll/evidence/trajectories.json`（2520，现场数据）与 `.scratch/gui-wiring/issues/17-…md`（1503，票面）。**代码侧 0 份**。

## Comments

- tech lead 记（2026-10-15，**口径更正**）：本票批 3 的 3a（`docs/adr/0007 / 0017 / 0021 / 0022` 那 14 处指针**连同行号一起重算**到新家）与批 5 把 11 处已漂指针**交给"让 docs 指针由机器判"那一票** —— 这两处方向**都被用户否掉了**：**"文档会过期"是自然规律，哲学承认并接受**；处置是**删掉副本**（那些 `path:line` 指针），不是把副本改新、更不是给副本加判据（`PHILOSOPHY.md` §「代码是事实，文档是副本」：*"文本一旦成为副本，正确的处置是删掉副本，不是给副本加一条判据"*）。
  - 因此 `.scratch/docs-pointers-are-checked/` **连目录一起撤了**（那是我立票时没照哲学办）；接手的是 `.scratch/docs-lose-the-pointers/issues/01-delete-the-pointers-in-docs.md`：把 `docs/**` 里全部 `path:line` 的**行号删掉**（今天 130 条），那 11 处与批 3 的 14 处都在它的输入清单里。
  - 本票"跟着走的机器"那一节（`test_69` 的产品句子指针、`tools/cjk_literal_allowlist.jsonl` 的 `path` 等）**不受影响**：它们钉的是**产品/判据**里的落点，不是 `docs/` 的副本。

- tech lead 记（2026-10-14）：这一票是用户在 `.scratch/cli-session-host/` 进行中加的；它**不进**那个 feature 的依赖链，也不阻塞它。放自己的目录（`.scratch/<feature-slug>/` 一个 effort 一个目录，见 `docs/agents/issue-tracker.md`）；若希望它挂在别的名下，改目录即可，票面内容不受影响。
