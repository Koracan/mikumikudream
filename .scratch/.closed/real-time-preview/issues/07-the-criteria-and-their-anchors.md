# 07: 判据与它们的锚点

**What to build:** 把这一族的保证变成会红的东西，并给真窗口那几条既有判据重新锚定：**它们显式声明自己要看哪一份**，不依赖缺省值。

**Blocked by:** 04, 06

**Status:** done（2026-10-11，分支 rtp/07-criteria-and-anchors；main 已合进来 —— 票 05 的"切到导出 = 同步重建 + 从起始帧跑到你站的那一帧"是下面第 2 条行为臂的另一半，见 §与票 05 的接缝）

- [x] 快档判据读**读数**（点名的视口指纹 / 移交计数 / 相位 / 世界帧号 / 会话状态 / 点名证据）；读**像素**那条进全量档，并且知道像素落后一个事件循环回合。
- [x] 产物与模式无关，两条：**结构**上产物那条路读不到模式这一格（文本判据 + 两条反证）；**行为**上同一份脚本跑两遍（一遍开场实时、中途切回导出；一遍全程导出）在导出态点名到的证据（evidence() 三格 **+** appearance() 两格）逐位相同。
- [x] "实时真的在走"一条：两张点名的读数不同，而帧号不变。
- [x] "世界帧号与游标的关系"一条：实时下世界就在游标那一帧上继续走；导出下可以与游标不同（如实报出）。
- [x] 真窗口那几条判据**显式声明**"我要导出那一份"：能开场声明的用入口参数，路已经开着的用那条会话命令；缺省值不参与（清单见 §真窗口判据的锚点扫描）。
- [x] 三条重建判定各有一条判据，且在公共结构分家之后仍然会红（清单见 §三条重建判定；本票复核 + 真跑过，一条都不缺、一条都没放松）。
- [x] 收尾读数：同一份 268 条命令的脚本在两种模式下各跑一遍，与上一个族留下的数对账（§268 两臂与相位表；"改动前"参照点 = 家族起点提交 `426558b` ＋ 抢救出来的基线二进制）。
- [x] 新判据模块号在开工前占掉，避免并行车道撞号（`tests/test_117`，占位文件填上，号与名没改）。

## 落地形状

* **`tests/test_117_the_real_time_criteria_and_their_anchors.py`**（新，15 条；起窗口进程 **3** 次）：
  * `TheRealWindowInTheRealTimePreviewTest` —— **一台真显示的控制端口窗口**（缺省值不参与：装载、站到第 6 帧
    与 `set_preview('real-time')` 落在**同一条请求**里，世界由那一次点名要外观驱动到第 6 帧上）：
    * **实时真的在走**：静置 0.90 s，两张点名的读数在涨（`appearance().upload_fingerprint` 与
      `widgets.handovers`），而**帧号一个字不变**（`state.frame` / `widgets.viewport.frame` /
      `state.world_frame` 三处），而且世界就站在游标那一帧上；相位那一格按**它自己的名字**
      `real_time_world_advance` 读（`op=phases`，按名字减）。票 04 的 `test_114` 判的是同一件事的
      另一组读数（视口指纹 + 相位记账），本票按**这一族点名的读数**再锚一条，两条不打架。
    * **世界帧号与游标的关系**：实时下两格相等且都不动；切到导出预览之后**只挪游标**（`set_frame(8)`），
      这一读只读状态 ⇒ `frame=8 / world_frame=6`，两格如实分开（点名的外观会把世界跑到游标那一帧上，
      所以那一读里不点名）。
  * `TheProductDoesNotDependOnTheCopyTest` —— **同一份脚本、两条脚本入口臂**（只差 `--preview` 一个字）：
    开场实时（中途 `set_preview('export')`）与全程导出。脚本把自己的读数印成 JSON 行（`T117-ARM …`），
    判据读的就是产品自己交出来的那几格。
  * `TheProductPathCannotReadTheModeCellTest` —— **文本判据**：产物那条路（那**一个**编码器
    `src/eval/vmd_draft.*`、点名要产物那两处 `src/gui/edit_seam.*`、交付算子
    `src/bake/bake_operator.cpp`、另一条导出 `src/export/abc_file.* / export_abc_operator.cpp /
    abc_selftest_operator.cpp`，外加两个**函数体**：`TimelineSession::write_motion_bytes` 与
    `AppSession::do_export_baked_vmd`）的源码里一个模式名 / 模式值都不许出现（`kPreviewExport` /
    `kPreviewRealTime` / `preview` / `WorldStartPoint` / `world_start` / `world_policy` /
    `starts_over`，读之前先把 `//` 之后切掉）。
* **`tests/run_all_collect.py`**：只加 `test_117…` 那一行冷启预算 = **3**（worker 自己的计数器量出来的：
  结果文件那一行 `window_cold_starts=3 window_cold_start_budget=3`）。与票 05 的 `test_115` 那一行
  在合并时**两边都留**（那只是预算表，不是判据）。
* **`tests/test_15_packaged_acceptance_extended.py`**（**全量档、要打包**）：`drive()` 里
  `open_motion` 之后加一条 `set_preview('export')` 会话命令（排在 `set_frame` **之前**，于是
  `steps[-1]` 仍是那次擦洗）。它那两条"同一个状态按两次快门逐字节相同"的判据要的是**没人**在中间把会话
  交给窗口，而真窗口缺省实时预览下世界每按一次节拍就交给窗口一次 ⇒ 这一族显式声明它读的是导出那一份。
  **本机没有打包，只做了静态对账**（这一步的验证属于全量档）。

## 实测读数

### 快档判据（`tests/test_117`，这一棵树上的读数）

* **一台真显示窗口，静置一个括号**（代表性地跑）：外观 `a11bf162…` → `51a6e156…`、
  移交 `7 → 36`、视口指纹 `72bf1bee… → 5ea0ae9e…`、`real_time_world_advance` 7 拍 /
  0.75 ms、**`frame 6` 与 `world_frame 6` 两次读数都不动**。
* **切到导出预览 + 只挪游标**（同一台窗口）：`set_preview('export')` ok、`set_frame(8)` 之后
  `frame=8`、`world_frame=6`（两格分开报）。
* **同一份脚本的两条入口臂**：
  | 臂（`--preview`） | 自己那一份的外观 | evidence() edit_digest / product_bytes / product_sha256 | 导出态的外观 |
  |---|---|---|---|
  | 开场实时（中途切回导出） | `b490ce21…` | `44d2b2e5…` / 1718259 / `83d705a8…` | `fe5ce3e4…`（frame 6） |
  | 全程导出 | `fe5ce3e4…` | 同上（**逐位相同**） | `fe5ce3e4…`（frame 6，**逐位相同**） |

  两条臂"自己那一份"的外观**不同**（`b490ce21…` vs `fe5ce3e4…`）—— 这是这条判据的**控制组**：两份世界
  真的是两份世界（ADR-0036 第 4 条），所以"导出态那五格逐位相同"不是"什么都没发生"。

### 逐条跑过的验收线（本棵树，rc=0）

| 命令 | 结果 |
|---|---|
| `mise run build` | rc=0 |
| `python tests/test_117_the_real_time_criteria_and_their_anchors.py` | **15 passed** / 0 failed（9 s） |
| `python tests/test_103_world_start_points.py` | 11 passed / 0 failed（12 s） |
| `python tests/test_107_nothing_replays_unless_someone_names_it.py` | 10 passed / 0 failed（19 s） |
| `python tests/test_111_one_world_machinery_two_policies.py` | 15 passed / 0 failed（16 s） |
| `python tests/test_110_first_press_shows_the_session.py` | 7 passed / 0 failed（5 s） |
| `python tests/test_114_the_world_keeps_running.py` | 25 passed / 0 failed（21 s） |
| `python tests/test_116_edits_read_the_pose_before_physics.py` | 20 passed / 0 failed（11 s） |
| `python tests/test_64_window_input_parity.py` | 23 passed / 0 failed（18 s） |
| `mise run test --pattern "test_117_*"` | passed 15 / failed 0 / errored 0 / skipped 0 / unknown 0，结果文件 `build/test-results/20261010T151016Z-pattern-j8.txt`（`[MODULE] … window_cold_starts=3 window_cold_start_budget=3`） |

八条命令逐条跑过（原始输出 `build/test-tmp/t117-acceptance.log`），合计 126 条用例全绿；**票 08 合进 main 之后又整跑了一遍**
（`build/test-tmp/t117-acceptance2.log`，逐条同样全绿；那一次的 `mise run test --pattern "test_117_*"` 结果文件是
`build/test-results/20261010T153021Z-pattern-j8.txt`，同样是 `passed 15 / failed 0 / unknown 0` 与
`window_cold_starts=3`）；

### 268 两臂与相位表（收尾读数，不是快档判据；交给票 09）

同一份脚本 `C:/Users/korac/.playground/complex_edits_268_current_api.py`（sha256
`3fa16fac31cb43c1dfd41561c48436f1779f8d28b2aa029ae41a92e873ac0f3e`）、真资产
`.dsh/tda/miku.pmx`（1799172 字节）与 `.dsh/lamb/lamb-long.vmd`（1718144 字节）、
本分支的 `build/mmdm_gui.exe`（sha256 `50a97a6b9d015e1d6e5b0e2f9e7edc66cd61c9bc1f30d6ecc716e9739ba196f4`）：

| 臂 | 进程墙钟 s | 脚本自己 perf_counter s | 会话收尾（state） |
|---|---|---|---|
| `python --script <268 条> --preview export` | 164.467 | **162.930** | commands=269、frame=1000、world_frame=1000、undo_depth=131、preview=export |
| `python --script <268 条> --preview real-time` | 83.860 | **81.974** | commands=269、frame=1000、world_frame=1000、undo_depth=131、preview=real-time |

比例 `162.930 / 81.974 = 1.988`。**与上一个族留下的数对账**：那两行是脚本入口同形状的
**146.568**（export）/ **63.719**（real-time），比例 2.301；本跑绝对值各高 **+11.2% / +28.6%**，方向不变。
相位表（控制端口 `--once`，整段脚本作为**一条** `run_script` 请求，离屏窗口）：

| 相 | calls | ms |
|---|---|---|
| `evaluation_replay` | 398 | 126527.429 |
| `edit_digest` | 366 | 45235.031 |
| `viewport_assembly` | 366 | 7816.744 |
| `outline_and_live_range` | 132 | 12.567 |
| `state_and_log` | 1080 | 4.944 |
| `real_time_world_advance` | 0 | 0.000 |
| `motion_encode` | 0 | 0.000 |

（`--once` 那一跑：wall 180.337 s、`duration_ms` 180213、`ok=True`、state.commands=273；
读数 `build/test-tmp/t117-arms/port-export/one-request-baseline.json`。）

`--preview real-time` 那一臂的控制端口相位表（同一份 268 条命令、同样**一条** `run_script` 请求；脚本是同一份
文本前面加一条 `set_preview('real-time')`，sha256 `9a8bec915dd3593236d28d3c414a28a3935686c6ccfb837b8477fa323c0544d3`）：

| 相 | calls | ms |
|---|---|---|
| `evaluation_replay` | 1080 | 22953.387 |
| `edit_digest` | 366 | 43248.803 |
| `viewport_assembly` | 368 | 9902.118 |
| `real_time_world_advance` | 2 | 13.044 |
| `outline_and_live_range` | 132 | 7.271 |
| `state_and_log` | 1084 | 5.296 |

（那一跑：wall 73.733 s、`duration_ms` 73671、`ok=True`、state.commands=274；离屏那台窗口上常驻那一拍真的走了
2 次，而且**记在自己的名字下**，没有被记成重放。）

**这一行就是票 09 要的对账**：同一份 268 条命令、同一个入口，`evaluation_replay` 从 **126527 ms / 398 次**
（导出）掉到 **22953 ms / 1080 次**（实时）—— 重放到你站的那一帧那一笔在实时预览下不再是每条命令的固定开销，
而 `edit_digest` 两臂基本不动（45235 → 43249 ms，差在负载）。

**"改动前"的参照点**：家族起点提交 `426558b` ＋ 抢救出来的基线二进制
`C:/Users/korac/.playground/real-time-preview-scratch/pre-pcc-mmdm_gui.exe`（推进这一族之前那一版）。**同机、
同脚本、同一形状（控制端口 `--once`）本跑一次**：wall **218.874 s**、`duration_ms` **218811**、`ok=True`、
state.commands=273、state.undo_depth=**127**（与票 01 表里那一行逐格相同：那一版的前一族读数就是它）；它的
`phases` 这一条 op 不存在，照原样记成具名拒绝（读不到就说读不到，不拿 0 冒充）。⇒ 今天这台机器上，
**基线 218.811 s / 本分支 180.213 s**（票 01 当时是 202.328 / 148.083），所以上面那两行脚本入口读数比上一个族高的
那一段里，**有一部分是这一跑机器的状态**（基线那一臂自己也高了 8%），不是这一族的账；票 09 做闸时请以同一次跑里
的两臂为准。

## 反证（每条判据都有一条会红的路径）

1. **实时真的在走**（`running_problems`）：喂给"两张点名的读数一个都没动"的读数 ⇒ 红并点名
   `appearance` 与 hand-over；喂给"游标被世界推走了"⇒ 红并点名 `cursor`；喂给"世界走开了"
   （`world_frame` 动了一格）⇒ 红并点名 `world frame moved`；喂给"一拍都没走"⇒ 红并点名
   `real_time_world_advance`。控制臂先自证真读数本来是绿的。
2. **世界帧号与游标的关系**（`relation_problems`）：实时的读数喂成 `world_frame = frame + 3` ⇒ 红；
   导出的读数喂成 `world_frame = frame` ⇒ 红并点名"两格必须分开报"；喂成"世界自己走开了"⇒ 红并点名那一格。
3. **产物与模式无关**（`product_identity_problems`）：把一臂的 `product_sha256` 换成另一串 ⇒ 红并点名
   `product_sha256` 与那两个值；把 `edit_digest` / `product_bytes` 抹成空 ⇒ 红（"两臂都没有读数"不许
   当成相同）；把两臂的起点合成同一个 `preview` ⇒ 红（那就不是"两种模式"的比较了）；把导出态的外观换成
   实时那一份 ⇒ 红并点名 `appearance_in_the_export_state`。
4. **控制组**（`two_worlds_problems`）：两臂交出来的字节相同 ⇒ 红并点名那一串指纹（"两份世界真的是两份"
   这条挡着"证据相同 = 什么都没发生"）。
5. **产物那条路读不到模式**（文本判据）：往 `product_evidence` 的实体里插一行读
   `session.meta().preview` ⇒ 红并点名 `src/gui/edit_seam.cpp:行号` 与那个词；往
   `write_motion_bytes` 的实体里插一行读 `world_policy_.starts_over()` ⇒ 红并点名
   `src/gui/timeline.cpp [ … ]`。两条都先自证未改动的源码是绿的（否则这条判据没有分辨力）。
6. **三条重建判定的反证**由 `test_111` 自带并真跑过（下面 §三条重建判定 那一节点名那三行读数）。

## 三条重建判定（票面第 6 条）

**每一条都有判据，而且在票 01 把公共结构分家之后仍然会红** —— 本票复核过、一条都没缺、一条都没放松，
并在本棵树上真跑了一遍（`test_111` = 15 passed，`test_103` = 11 passed）：

| 判定 | 判据（锚点） | 反证（同一个声明式开关 `$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT`） |
|---|---|---|
| 帧号倒回 | `test_111` 的 `TheFrameRewoundJudgmentTest` | 只关这一条 ⇒ 理由全 `none`、`rewinds=0`、末帧与直接擦**不同**（实测 `[T111] frame-rewound: export rewinds=1 evaluations_delta=4 fingerprint=309217421f660c05 \| weakened ['none','none']`） |
| 世界输入水印换了 | `test_111` 的 `TheWorldInputsChangedJudgmentTest`（注入缝） | 只关这一条 ⇒ 注入那一帧的理由变 `none`、整条曲线与对照臂**逐位相同**（实测 `[T111] world-inputs-changed: at frame 8 control=none injected=world-inputs-changed weakened=none`） |
| 同一帧重跑 | `test_111` 的 `TheSameFrameRerunJudgmentTest`（三台臂）；`test_103` 的 `TheEditTest`（两条预览互为反证） | 只关这一条 ⇒ 实时那一臂不再在那一帧上重新播种，与"起始帧 = 那一帧"那一臂**不同**（实测 `[T111] same-frame-rerun: rt 644cc93b95f04c55 \| export 21fe17e11d508a53 \| start-at-frame 644cc93b95f04c55 \| weakened 5fd8974bac324a0b`） |

而那三条判定**一条都不在公共结构里**（票 01 的文本判据钉着 `src/physics/**` 与
`src/core/physics_stepper.h`），所以要红它们只能走那条开关 —— 这正是"分家之后仍然会红"的可判形式。

## 真窗口判据的锚点扫描（票面第 5 条）

起点是 `grep -rl '"windows"' tests/*.py`（九处）。逐条说清**它读的是哪一份**、**怎么显式声明**：

| 模块 | 那一处 | 读的是哪一份 | 怎么显式声明 |
|---|---|---|---|
| `test_110` | `Port(QT_QPA_PLATFORM=windows)` | 导出那一份（同一个状态按两次快门逐字节相同） | 装载与 `set_preview('export')` 落在**同一条请求**里（票 04 落的；本票复核仍是这样） |
| `test_64` | `run_probe(platform="windows", …)` 那三处 | **没有世界**那一档（拾取像素与窗口跑在同一档下） | `--profile none`（`NO_WORLD`，票 04 落的） |
| `test_112` | `Port(QT_QPA_PLATFORM=windows)` | **缺省那一份**——它的判据就是"真窗口缺省实时预览"这条规则本身 | 不声明：缺省正是被测对象（它断言那一格读到 `real-time`） |
| `test_114` | `Port(QT_QPA_PLATFORM=windows)` | **实时那一份**（常驻循环） | 不声明：这一档判的就是实时预览那一份，装载之后它显式断言那一格是 `real-time`（缺省变了会当场红，不会静默换一份） |
| `test_15`（全量档） | shim 驱动那个**真窗口** | 导出那一份（同一个状态按两次快门逐字节相同 / 两条导出逐位相同） | **本票加上**：`drive()` 里 `open_motion` 之后一条 `set_preview('export')`（排在 `set_frame` 之前） |
| `test_28` | `SessionScreenshotTest`（`platform="windows"`） | **窗口自己的像素与布局**（产物那几格：路径 / 字节数 / sha256 / 尺寸） | 不需要声明：它判的是窗口的几何 / 布局与产物字节，没有一条判据把"世界在不在走"当读数（本机单跑 8 passed） |
| `test_62` | `RealWindowUploadTest`（`platform="windows"`） | **没有世界**那一档 | `run_probe` 的缺省就是 `--profile none`（票 04 记过；本机单跑 2 passed） |
| `test_66` | `RealWindowTest`（`platform="windows"`） | 窗口的几何 / 鼠标投递与相机（装配指纹只在同一次探针里逐 op 比） | 不需要声明：探针那一跑在两次 op 之间不跑事件循环（常驻那一拍要事件循环才走），本机单跑 3 passed；这一条属于探针那条路，不是会话那一格 |
| `test_98` | `_DISPLAY`（`QT_QPA_PLATFORM=windows`） | **窗口自己的像素**（截图那条动词） | 不需要声明：一条判据一次快门，没有"同一个状态按两次"那种比法 |

## 与票 05 的接缝（已收口）

票面第 2 条的行为臂本来有一个半边**要票 05 才买得到**：这棵树上（票 05 之前）`set_preview('export')`
只改那一格、不重建世界，所以"导出态点名要的外观"两臂不同（实测 `b490ce21…` vs `fe5ce3e4…`）。
本票当时把它**如实打印、不写成断言**（写成断言会在票 05 落地那一刻反过来红），并把它记在这里。
票 05 合进 main 之后（`073e2f2` / 收尾 `664db5f`），那两格**逐位相同**（`fe5ce3e4…`，frame 6），
断言已经并进 `TheProductDoesNotDependOnTheCopyTest`（证据三格 + 外观两格，外加一条"外观不同 ⇒ 红"的反证）。

## 边界与接缝（如实记下）

* **"产物那条路读不到模式这一格"是文本判据，不是类型上不可达**：今天那条路真的没有读它（一个模式名 /
  模式值都没有），而 `product_evidence(const TimelineSession &)` 手里那个会话在**类型上**够得着
  `world_policy_` / `meta().preview`。把它变成类型上不可达要动 `src/gui/app_session.cpp` 那一处
  调用点（**票 05 的文件**），本票按票面"别自己动手"的规矩没有动，改用文本判据 + 两条反证钉住它。
* **像素那条判据不在本模块**：全量档那条（`test_15` 的真窗口驱动 + 截图 / `test_110` 的快门）
  才是读像素的落点；像素**落后一个事件循环回合**，交付那条会话命令自己先把事件抽一遍再抓
  （提交 `766d720`）—— 快档里拿像素当读数只会拿到上一拍，所以 `test_117` 一条像素都不读。
* **268 两臂是读数、不是快档判据**：268 条命令跑一遍是分钟级，预算与比例闸是票 09 的事（票面第 7 条）。
  本票只把两臂、相位表与"改动前"的参照点写在这里。
* **`test_15` 那一条只做了静态对账**：它在全量档、要打包（`mise run pack`），本机没有那一格。
* **本票不改产品代码**（除了无）：判据全在新的 `tests/test_117` 与 `tests/run_all_collect.py` 的一行预算，
  加上 `test_15` 里那一条会话命令。

## §10 独立复核（tech lead，合并进 main 之后）

* **源码复核**：本票**不改产品代码**（只在 `tests/test_117` 新模块、`tests/run_all_collect.py` 一行预算、
  `tests/test_15` 一条会话命令）。`test_15` 那一步形状对：**每一次装载都会把那一格翻回缺省**，所以在
  `open_motion` 之后、`set_frame` **之前**点上 `set_preview('export')` —— 缺省值不参与，
  而下面那两条"同一个状态按两次快门逐字节相同"的判据在实时预览下前提不成立（世界每按一次节拍就交给窗口一次）。
* **我自己跑过的**（车道工作树里，`mise run test --no-build --pattern` 八个模块）：
  `test_103 / 107 / 110 / 111 / 114 / 116 / 117 / 64` ⇒ **131 cases / 131 pass / 0 fail / 0 error**
  （`build/test-results/20261010T153157Z-pattern-j8.txt`；`test_117` 15 条自带窗口冷启 3/3）。
* **读数复核**：268 两臂（导出 `162.930 s` / 实时 `81.974 s`，比例 1.988）与相位表
  （导出 `evaluation_replay 398 / 126527.4 ms`、实时 `1080 / 22953.4 ms`）是**读数不是闸**；
  我按票面自己那一句收下：**绝对值留票 09 对账**（基线那一臂同机同脚本这次也高 8%，说明机器状态在里面）。
  "实时那一条的重放那一笔从 126.5 s 掉到 23.0 s"正是票 09 要量的事。
* **一条小出入（不挡合并）**：票面验收表写 `test_111` 15 条，整跑里是 **20 条**（模块全绿）——
  数字以整跑为准；票 09 收尾那一轮会再量一遍。
* **合并**：`ec63d56`。整档与票 09 的收尾同批跑。

### §10.1 tech lead 补的一处锚点（真窗口扫描漏掉的那一条）

* **症状**：整条快速档绿、整条全量档里 `test_66_viewport_navigation.RealWindowTest` **红**（先是
  "the bytes to upload in the widget (0caae47b…) and the ones in the verdict (ec1b0af6…) are not the same batch"，
  后来同一串 op 又换成 "Qt did not deliver the synthesized mouse/wheel event"）。
* **定位（我自己的 A/B，不是猜）**：同一串 `window_probe --op` 命令
  * 基线二进制 `pre-pcc-mmdm_gui.exe`（家族起点那一份）：**两次都绿**；
  * 当前二进制：**两次都红**，而且红在**实时预览**上（真窗口的缺省）。
  机制：真窗口缺省跑实时预览 ⇒ 世界按节拍自己把场景交给窗口，于是"op 判词里该上传的那一批"与
  "窗口此刻真的攥着的那一批"可以在一拍之间错开，而这条判据要的正是"同一批字节"。
  这一条**不是**测导航的那几条断言：那几条读的是相机/来源读数，与模式无关。
* **修法**（照票面第 5 条的规矩，**只动判据**）：`RealWindowTest` 在装载之后显式点一条
  `set_preview("export")`（声明排在装载**之后** —— 每一次装载都会把那一格翻回缺省；这正是 `test_15`
  那一步的同一个理由），并把那一串 op 的下标写成具名的（`OPEN_MOTION / DECLARE / PRESS / MOVE …`），
  免得下次谁再插一笔就得重数。修完 `test_66` 连跑 **3 次全绿**；`test_28 / 62 / 98` 我各跑一遍也都绿
  （那三条不需要声明）。
* **诚实的记录**：这是票面第 5 条那条扫描漏掉的一格（"`test_28 / 62 / 66 / 98` 不需要声明"），
  由 tech lead 在收尾时补上；提交 `0731ce0`。
