# 12: 导出的进度与响应（烘焙很慢，要看得见的进度）

**What to build:** 导出烘焙 VMD 的时候，界面**不冻结**、有一条**跟着真实进度走**的进度反馈（帧数 / 总帧数）；产物仍然与 CLI 逐字节相同。

**Blocked by:** 09（把物理默认打开之后烘焙只会更慢 —— 这条从"体验问题"升级成"必要件"）

**Status:** done（实现 + 票面都在 `impl/gui12-export-progress`；点名的东西与"没做到的"见下面 Comments）

## 为什么

用户报："烘焙 VMD 导出缓慢，应该加个进度条"。现在的导出是**在 UI 线程上的一次长算子调用**：整个窗口在烘焙期间不响应、没有任何反馈（7192 帧 + 物理 = 分钟级）。

## 交付物

| 文件 | 作用 |
|---|---|
| src/bake/*（可能改） | 若算子没有进度出口，就加**一个**（例如每 N 帧回调一次，报"已烘焙帧数 / 总帧数"）；CLI 的行为与退出码**一个字都不许变** |
| src/gui/app_session.{h,cpp} / src/gui/shell.{h,cpp} | 导出在**不冻结界面**的路径上跑（工作线程 / 事件循环泵二者之一 —— 票面写清选哪个、为什么、线程安全怎么保证），进度进控件的**唯一**一处 |
| src/gui/main.cpp | 探针出口：导出过程中**事件循环真的转过**（tick 计数）+ 进度序列（起止与采样） |
| tests/test_68_export_progress.py（新） | 正控 + 失败路径 + 反证 |
| docs/build/qt-gui.md | 导出期间界面在做什么、进度从哪来、取消有没有承诺 |

## 验收清单

- [ ] **界面不冻结（有牙的判据）**：导出期间事件循环的 tick 数 **大于 0**（用一个够长的烘焙量它；tick=0 ⇒ 红）。
- [ ] **进度是真的**：单调不减、**最后到 100%**、至少出现 3 个不同值，且**与真实帧数对得上**（例如中途那个值 ≈ 已烘焙帧 / 总帧）。★ 反证：把进度改成常量 / 假增长 ⇒ 必须红（"画一根假进度条"正是本条要防的形状）。
- [ ] **产物不受影响**：开了进度之后导出的字节与不开时**逐字节相同**，并且仍与 CLI 那条命令逐字节相同（票 05 的判据继续）。
- [ ] **失败路径**：算子拒绝（没有会话 / 没有动作 / 目标目录不存在）⇒ 进度关闭 + 点名 + 不留半个产物；进度回调抛异常不许把窗口卡住。
- [ ] **取消：必须做出决定并写出来** —— 要么明说"本票不提供取消"（界面与文档都这么写），要么提供并判"取消之后不留半个产物、会话状态未变"。不许含糊。
- [ ] 真资产：miku + lamb-long 真的跑一次（用例可以用较短区间，但**响应性**那条要用够长的量它；把用的区间写进票面）。
- [ ] 反证（真做，至少两条）：A 假进度（常量）⇒ 红；B 回到 UI 线程同步跑 ⇒ tick 那条红。
- [ ] 契约：CLI 的 bake 行为 / 退出码 / 产物**不变**（既有用例继续绿）；不许新增 skip；key widgets 若变就记账。
- [ ] 全量 ⇒ OK + [SKIP-CENSUS] 跳过 0 条；票面写计数账 + 实测耗时（开 / 关进度各一次）。

## 纪律

1. **一份烘焙**：CLI 与 GUI 仍走同一条算子路径（ADR-0007）；进度是**旁听**，不是第二条实现。
2. 进度不许进产物（不许引入时间戳 / 不确定性；逐字节可复现那条继续成立）。
3. 线程安全要**面对**：嵌入的 CPython / 算子在多线程下能不能被这样调 —— 票面里写清结论与依据；不许拿"试了没崩"当证据。
4. 需要 miku / lamb 的用例缺了就**红**（不 skip、不提交）。

## Comments（实现轮；分支 `impl/gui12-export-progress`；worktree `.dsh/wt/t-gui12`）

**基线**：`master` @ `821c0d8`（worktree 从它开出来；**主检出的 HEAD 全程没动**）
**实现 commit**：`1053a21`（全 sha `1053a2148601882dceade70c6b5cf3277ff071e4`；本文件之外的全部改动）
**票面 commit**：本文件的那一个提交（票面装不下它自己的 sha —— 回报里给出）

★ 如实登记一条**基线偏离**：派单里写的基线是 `master @ c464ec5`（票 11 的合并），但本仓 master 此后又往前
走了两步（`3147013`/`87cf8be` 票 11、`821c0d8` 票 15 的**票面**）—— 本票 `Blocked by: 09`（已合入），
从**当时的 master** `821c0d8` 开出来才判得准。

**做法（一句话）**：导出的**算子调用搬进工作线程**（`std::thread`，理由见 §0），UI 线程在等它的时候**泵事件
循环**（嵌套 `QEventLoop` + 5ms 单次定时器）并**抽干进度**；算子自己多了一个**进度旁听出口**（新文件
`src/operators/progress.h`：每帧一条「已烘焙帧 / 总帧数」+ 阶段事件），窗口把它写进**一个**控件（状态栏
`mmdm_progress`），探针把**同一条事件**自己记下来当判据。产物一个字节都没变（旁听不走产物）。

### 0. 两个选择的理由（票面要的：选哪个、为什么、线程安全怎么保证）

**选工作线程**（另一个做法是「UI 线程上跑算子 + 在进度回调里泵事件循环」）。
泵那一条看着更小，但它让**任意用户代码在算子的调用栈里重入**（回调与事件循环都在算子那一帧上，用户点一下菜单
就会有第二份烘焙在同一个栈上跑起来）；工作线程把算子的状态整个关在另一条线程里，UI 线程只是**等**它，并且只碰
自己的东西。代价如实记：跨线程的数据要**点名**（下面第 4 条那一坨就是全部）、算子必须在非 UI 线程上是安全的
（下面四条）、进程里多一条线程（Qt 的 UI 对象一律仍然只在 UI 线程上被碰）。

**线程安全的结论与依据**（不许拿「试了没崩」当证据 —— 依据是**审计**出来的）：

1. **算子这条路不碰 Qt**：`grep -rn "#include <Q|#include <Qt" src/bake src/eval src/io src/physics src/report src/core | wc -l` ⇒ `0`
   （bake 与它调的每一个模块里没有一行 Qt：它碰不到 UI 对象，也就没有线程亲和的问题）。
2. **不碰 CPython**：`grep -rn "Py_|PyGILState|#include <Python" src/bake src/eval src/io src/physics src/report src/core | wc -l` ⇒ `0`；
   全仓**唯一**的解释器初始化点是 `src/cli/embedded_python.cpp:514`（`Py_InitializeFromConfig`），而它只在
   `--python` 那条路上被调到（窗口探针与 `--python` 互斥）。⇒ **GIL 与「非主线程没有 attach 解释器」这件事
   在这条路上不适用**：工作线程从头到尾不调 Python C API。
3. **没有可变全局状态**：全仓 `thread_local` 只有本票新加的那一处（`src/operators/progress.h` 的进度出口，
   每线程一份，见第 4 条）；bake 这条路用的模块里没有非 `const` 的文件级变量（用一条 grep 逐处看过，
   命中的每一处都落在函数体内 / `struct` 定义里）；算子注册表是 `Registry::instance()` 的**函数局部
   静态**，**静态初始化期**装好、之后**只读**。
4. **跨线程只过两样东西**：交给算子的 `Params`（按值拷进 lambda）与一个 `mutex` 保护的队列（`ExportJob`）。
   UI 线程的会话状态（`session_` / `model_path_` / …）在工作线程跑的时候**一个都不读** —— 起线程之前把要用的
   值都拷成局部量（`export_model_path` / 元数据 / 参数），这不是防御性拷贝，而是「**导出读的是开始那一刻的
   会话快照**」这条语义本身（窗口在导出期间**还能继续用**）。进度回调**只在 UI 线程上**被调（drain 在泵的间隙里
   做），控件也只有 UI 线程碰。

★ **边界（不吹）**：这条结论只针对**这一条路**（bake 算子 + 上面那批模块）。别的算子要上工作线程，得**各自**审
一遍 —— 「算子在多线程下能不能调」是**每个算子**的事实，不是注册表发的一张通行证。

### 1. 交付物

| 文件 | 状态 | 作用 |
|---|---|---|
| `src/operators/progress.h` | 新 | 算子的**进度旁听出口**（thread_local：每线程一份；没人装 = 一个字节的行为都不变）。Frames / Stage 两种事件 |
| `src/bake/bake_operator.cpp` | 改 | `evaluate_range` 多一个 `report_progress` 形参：**烘焙那一趟**每帧报一次「已烘焙帧 / 总帧数」；自洽核对与最终核对报**阶段事件**（Stage，不混进帧序列，混进去会让「每帧 +1」这条判据失去意义） |
| `src/gui/app_session.{h,cpp}` | 改 | 导出那一段改成**工作线程 + 泵 + 抽干**；两个钩子（`set_export_progress_callback` / `set_event_loop_pump`，由窗口装）；`export_in_progress()` 拦住**重入的导出**；结论里多一笔**进度账** |
| `src/gui/shell.{h,cpp}` | 改 | 状态栏里的进度条 `mmdm_progress` + **进度进控件的那唯一一处** `on_export_progress`（≈1% 节流，首条/末条必写）+ 泵的安装 + 探针观察者的转发 |
| `src/gui/main.cpp` | 改 | 探针出口：**自己的** 1ms QTimer（tick 计数）+ **自己的**进度观察者（逐条记录）+ 每条 op 一行 `[PROGRESS]` |
| `src/gui/usage_text.cpp` | 改 | `--help` 里写清导出的进度 / 不冻结 / 两个注入 / **不提供取消**（「界面」那一份文本） |
| `tests/test_68_export_progress.py` | 新（17 条） | 下面那些判据 + 四个**共用**的判据函数（`assert_responsive` / `assert_frame_progress` / `assert_the_widget_followed` / `assert_progress_closed`） |
| `src/gui/main.cpp` 里的 tick 计时器 | —— | 它是**探针**的仪器（不属于被测实现）：被测实现碰不到它，所以「窗口冻没冻住」有一个**不是自报**的数 |

★ **票面交付物表里的 `docs/build/qt-gui.md`（追加一节）没有做** —— 本轮的工作纪律是 **ADR-0018**（docs 只讲环境与
构建，本票的一切说明写票面 Comments）：`docs/**` 一个字节都没动。要给人看的「界面那一份文本」写在了
**代码**里（`src/gui/usage_text.cpp` 的 `--help`：进度、不冻结、两个注入、**不提供取消**），判据读的是它
与活控件，不是 docs。

**我没有改任何一条别人的用例**（「我改了谁、为什么」这一节的答案是：**没有**）—— 只**新增**了一个模块；
既有的 `test_59/60/61/62/63/64/65/66/67` 一条都没动，它们继续绿（见 §8）。

### 2. 判据①：界面不冻结（有牙：**探针自己的** timer 滴答数 > 0）

判据函数 `assert_responsive(test, proc, min_op_ms)`（正控与反证 B 共用它）：
`ticks > 0`（探针自己的 1ms QTimer —— 被测实现碰不到它）+ `op_ms >= min_op_ms`（这一次烘焙**够长**吗）
+ `session_pumps > 0`（会话真的请窗口转过事件循环，自报的账，与 ticks 并排看）。

**夹具那一条（便宜的那一条；判据下限 1 ms）**——原始行（`[PROGRESS] window op 2`，下同）：
```
[T68] 响应性：op_ms=58 ticks=9 pumps=2（够长的烘焙：1 ms 下限）
```

**真资产 0..7191 帧（7192 帧，miku 206 根骨 + lamb-long，physics off）——「够长的烘焙」那一条**（判据下限 30000 ms）：
```
[T68] 响应性：op_ms=149185 ticks=143792 pumps=26967（够长的烘焙：30000 ms 下限）
```
**真窗口**（`QT_QPA_PLATFORM=windows`，viewport 750x643，RHI 真的上传了 3 次）也是同一条路：
```
[PROGRESS] window op 2 ticks=4 op_ms=19 events=44 frames=41 frame_first=1 frame_last=41 frame_total=41 per_frame=1 monotone=1 stages=3 stage=final-check stage_step=1/1 first_event_ms=9 last_event_ms=9 seq=1,2,...,41 widget_seen=1 widget_visible_during=1 widget_ahead_max=0 widget_behind_max=0 widget_low=1 widget_high=41 widget_during_value=41 widget_during_max=41 widget_during_text='导出烘焙 VMD：41/41 帧已烘完 · 最终核对 第 1/1 轮（本票不提供取消）' … feedback_wired=1 feedback_mode=on feedback_callbacks=44 feedback_widget_writes=44 feedback_thrown=0 session_frames=41 session_first=1 session_last=41 session_total=41 session_per_frame=1 session_monotone=1 session_stages=3 session_stage=final-check session_pumps=2 session_callback_errors=0 session_callback_error='-'
```

### 3. 判据②：进度是真的（探针自己记的那一串）

判据函数 `assert_frame_progress`：帧数**不取被测实现自报的数**，取自 `[STEP]` 那一行的 `state=`
里**会话的活范围**（start/end）；再加 `assert_the_widget_followed`（控件的 ahead/behind/区间/末值）。

夹具（41 帧）原始行（**全序列**都在里面 —— 条数 <= 64 时探针全打）：
```
[PROGRESS] window op 2 ticks=5 op_ms=76 events=44 frames=41 frame_first=1 frame_last=41 frame_total=41 per_frame=1 monotone=1 stages=3 stage=final-check stage_step=1/1 first_event_ms=13 last_event_ms=69 seq=1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41 widget_seen=1 widget_visible_during=1 widget_ahead_max=0 widget_behind_max=0 widget_low=1 widget_high=41 widget_during_value=41 widget_during_max=41 widget_during_text='导出烘焙 VMD：41/41 帧已烘完 · 最终核对 第 1/1 轮（本票不提供取消）' widget_found=1 widget_value=41 widget_max=41 widget_visible=0 widget_text='导出烘焙 VMD：41/41 帧已烘完 · 最终核对 第 1/1 轮（本票不提供取消）' feedback_wired=1 feedback_mode=on feedback_callbacks=44 feedback_widget_writes=44 feedback_thrown=0 session_frames=41 session_first=1 session_last=41 session_total=41 session_per_frame=1 session_monotone=1 session_stages=3 session_stage=final-check session_pumps=2 session_callback_errors=0 session_callback_error='-'
```
测试自己的判词（原始输出）：
```
[T68] 夹具：帧进度 41 条（1..41，每帧 +1=1，单调=1）；阶段事件 3 条（最后 final-check）
[T68] 夹具：控件 41/41（区间 1..41，ahead=0 behind=0，文字 '导出烘焙 VMD：41/41 帧已烘完 · 最终核对 第 1/1 轮（本票不提供取消）'）
```

真资产（7192 帧）原始行（`/usr/bin/time` 的那一次手工跑，见 §9；seq 被采样打印）：
```
[PROGRESS] window op 2 ticks=145144 op_ms=154158 events=7195 frames=7192 frame_first=1 frame_last=7192 frame_total=7192 per_frame=1 monotone=1 stages=3 stage=final-check stage_step=1/1 first_event_ms=185 last_event_ms=105034 seq=1,2,3,4,900,1799,2698,3597,4496,5395,6294,7189,7190,7191,7192,…(7192条) widget_seen=1 widget_visible_during=1 widget_ahead_max=0 widget_behind_max=70 widget_low=1 widget_high=7192 … session_frames=7192 session_first=1 session_last=7192 session_total=7192 session_per_frame=1 session_monotone=1 session_stages=3 session_stage=final-check
```
- **帧数与活范围对得上**：`frames=7192 == 7191-0+1`（判据自己从 `state=` 算的，不是抄实现）；
- **每帧 +1**（`per_frame=1`）⇒ 值两两不同 ⇒ 「至少 3 个不同值」= `frames` 条；
- **最后到 100%**：`frame_last=frame_total=7192`；控件里也是 100%（`widget_during_value=7192`）；
- **控件不许跑到进度前面**：`widget_ahead_max=0`；落后不超过节流步长（`widget_behind_max=70 <= 7192/100+1`）。

### 4. 判据③：产物不受影响（开进度 / 关进度 / 与 CLI 逐字节相同）

- 夹具：`26bce40f68bee1bb…` —— **开进度 == 关进度 == CLI 那条命令**（`$MMDM_EXPORT_PROGRESS=off`
  那一次的原始判词：`[T68] 开进度 26bce40f68bee1bb == 关进度 26bce40f68bee1bb == CLI 26bce40f68bee1bb（关进度那次 events=0 / 控件写入 0 次）`）；
  逐字节对账用的仍是**票 05 的判据函数** `assert_exported_product`（一条都没松：产物在盘上、字节数非零、
  自报的 sha256 与盘上相同、与 CLI 的期望值相同、源 PMX/VMD 逐位不变、产物目录里只多产物那一个文件）。
- 真资产：手工跑了**开/关各一次**（§9），两份产物 sha256 都是 `13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62`
  （83098461 字节）—— 这正是**票 09 记下的那份「物理关」产物**的 sha256（票 05/09 的钉子），也就是说：
  **加了进度之后，真资产的产物还是原来那一个字节序列**。
- **进度不进产物**是构造上的：进度事件不进 VMD、不进 manifest、不进 `OperatorResult::log`（新出口只被 make
  出来的 sink 接收；没人装就是一句线程局部变量的判断）。
- **关进度那一次必须真的关掉**（否则上面两条是空转）：`events=0 / feedback_wired=0 / feedback_widget_writes=0`，
  而 `session_frames=41（或 7192）` —— **烘焙照样跑完**（旁听关掉不影响算子）。

### 5. 判据④：失败路径（进度一次都没动）+ 回调抛异常（不许卡住窗口）

判据函数 `assert_progress_closed`（四条一起判：探针 0 条事件 / 自报 0 条帧事件 / 控件 0 次写入 / 控件没亮过）：
```
test_without_a_session_is_refused_and_the_progress_never_moved ... ok
test_without_a_motion_is_refused_and_the_progress_never_moved ... ok
test_a_missing_target_directory_is_refused_and_the_progress_never_moved ... ok
```
三条都是「点名 + rc 非零 + 不留半个产物」，而且**进度条一格都没动**（被拒绝时连控件都没被写）。

**进度回调抛异常**（`$MMDM_EXPORT_PROGRESS=throw`：第 5 条事件从回调里抛出去）原始行：
```
[PROGRESS] window op 2 ticks=6 op_ms=67 events=43 frames=40 frame_first=1 frame_last=41 frame_total=41 per_frame=0 monotone=1 … feedback_wired=1 feedback_mode=throw feedback_callbacks=44 feedback_widget_writes=43 feedback_thrown=1 session_frames=41 … session_callback_errors=1 session_callback_error='进度回调抛了异常：进度回调故意抛异常（$MMDM_EXPORT_PROGRESS=throw）：第 5 条进度事件'
```
```
[T68] 回调抛异常：兜住并点名（进度回调抛了异常：进度回调故意抛异常（$MMDM_EXPORT_PROGRESS），导出照样跑完、产物 26bce40f68bee1bb == CLI 26bce40f68bee1bb
```
⇒ **兜住 + 点名 + 导出照样跑完**：rc=0、`ok=1`、产物与 CLI 逐字节相同（`26bce40f…`）、stderr 里没有
`[FAIL]`。如实记：被抛掉的那一条事件**确实丢了**（`events=43 / frames=40 / per_frame=0`）—— 异常发生在
「写控件之前」，所以那一条既没进控件也没到探针；这正是「回调坏了 = 那一条反馈没了，但烘焙不受影响」的形状。

### 6. 判据⑤：取消 —— **本票不提供取消**（决定做出来了，写在两处）

决定：**不提供取消**。理由：算子（`bake`）自己没有取消入口，硬做就得在算子内部插一个"看到标志就中断"的
路径 —— 那是**引擎的行为变更**（半途而废的物理状态、半写的产物），票面没给它边界；而本票要做的是**看得见 +
不冻结**，不是可中断。所以界面上**没有**取消按钮，而且**明说**：
- **界面**（活控件，判据读它）：进度条文字与 tooltip 都写着「（**本票不提供取消**）」，`--help` 里也写着；
- **结论**（每条导出的 message）：`★ 本票**不提供取消**（导出一旦开始就跑完：界面上没有取消按钮，中途关窗口
  也不会留下半个产物）★`；
- 判据：`test_the_no_cancel_decision_is_written_on_the_interface_and_in_the_outcome`（原始判词：
  `[T68] 取消：界面与结论都写着 '不提供取消'`）。

### 7. 反证（**真做**：改源码 → 重建 → 红 → 还原 → 再建 → 绿）

四条反证的**判据函数与正控共用同一批**（§2/§3 那两个函数），红在哪一条一眼看得见。

**反证 A1：把进度改成常量**（`bake_operator.cpp` 里把每帧报的 done 换成 `total_frames`）⇒ 重建 → 红：
```
FAIL: test_the_progress_is_the_real_frame_sequence (...)  AssertionError: 41 != 1 : 第一条帧进度不是 1：{'index': '2', ... 'frames': '41', 'frame_first': '41', 'frame_last': '41', 'frame_total': '41' ...
FAIL: test_the_widget_really_followed_the_progress (...)    AssertionError: 41 not less than 41 : 控件一直停在同一个值上（low=41 high=41）
Ran 8 tests in 1.742s / FAILED (failures=2)
```
（「画一根假进度条」的两种形状都当场现形：**第一条不是 1**、**控件停在 100% 不动**。）

**反证 A2：假增长**（每 1/4 才报一次，不跟帧走）⇒ 重建 → 红：
```
FAIL: test_the_progress_is_the_real_frame_sequence (...)  AssertionError: 5 != 41 : 进度事件的条数（5）与会话的活范围帧数（0..40 = 41）对不上
FAIL: test_the_bytes_are_the_same_with_and_without_the_progress_feedback (...) AssertionError: 5 != 41 : 关进度之后烘焙**没有**照样跑完（自报的帧事件条数不对）
Ran 8 tests in 1.606s / FAILED (failures=2)
```

**反证 B：回到 UI 线程同步跑算子**（不起工作线程、不泵事件循环；进度照样抽干 ⇒ 反馈有、窗口冻）
—— 直接在**真资产 0..7191 帧那一条**上跑（**够长**的那一条）：
```
FAIL: test_the_event_loop_really_turned_during_the_long_bake (...)
AssertionError: 0 not greater than 0 : 导出期间事件循环**一次都没转过**（ticks=0）⇒ 窗口在烘焙期间是冻住的：真资产 0..7191 帧（分钟级）
Ran 1 test in 159.683s / FAILED (failures=1)
```
（如实记：同步那一版**进度判据仍然是绿的** —— 反馈有、窗口冻，这正是用户报的那个形状；只有 tick 那条抓得住它。）

**还原 + 重建 + 绿**（同一批判据函数，同一个模块）：
```
Ran 17 tests in 155.695s / OK
[SKIP-CENSUS] 跳过 0 条
```

### 8. 契约 / 计数账

- **CLI 一个字都没变**：新出口默认什么都不做（没人装 sink ⇒ 一句线程局部变量的判断），bake 的参数、日志、
  产物、退出码没有一处改动；`test_06_bake.py` 等既有 bake 用例继续绿（§10）。
- **动作清单**：一个字没动（16 项，含票 09/10 那两项）；`key widgets=13/13` 一个字没动（探针原始行：
  `[INFO] gui window probe: platform=offscreen window=1280x800 viewport=718x662 key widgets=13/13`）。
- **新控件进不进 key_widgets()**：**不进** —— 那张表是**启动时**的骨架契约、且 `KeyKind::Widget` 要求"可见"，
  而进度条**只在导出期间亮**（与票 11 的帮助面板同一个理由：默认隐藏的控件塞进那张表自相矛盾）。它的判据比
  「找得到」强：探针在**每一条**进度事件之后读**活控件**的 value/max/text（`widget_*` 那几格），并判
  「不许跑到进度前面 / 落后不超过节流步长 / 真的走过 / 末值 == 总帧数」。
- **命令日志**：导出仍然**恰好一行**（`log_delta=1`；进度**不是命令**）——夹具与真资产两条都判了。
- **新注入两个**（都写在 `--help` 里）：`$MMDM_EXPORT_PROGRESS=off`（关掉进度**反馈**那一层：判"开了与不开
  产物逐字节相同"的现场）与 `=throw`（进度回调抛异常）。它们**不**动"不冻结"那条路（那是本票的主体，
  不是开关）：关进度那一次的 `ticks=8` 仍然 > 0。
- **计数账（本模块）**：17 条（夹具 8 + 真资产 5 + 失败路径 4）；**0 条 skip**；没有新增任何 skip。
- **我改了谁**：**没有改任何别人的用例**（只新增了 `tests/test_68_export_progress.py`）。相邻的
  `test_59/60/61/62/64/66/67` 单独跑过一遍（原始输出）：
```
test_59_window_wiring rc=0 :: Ran 31 tests in 10.019s OK
test_60_file_actions rc=0 :: Ran 27 tests in 20.804s OK
test_61_outliner_and_properties rc=0 :: Ran 35 tests in 17.886s OK
test_62_viewport_timeline_binding rc=0 :: Ran 23 tests in 25.416s OK
test_64_window_input_parity rc=0 :: Ran 23 tests in 11.038s OK
test_66_viewport_navigation rc=0 :: Ran 35 tests in 12.823s OK
test_67_help_is_visible rc=0 :: Ran 27 tests in 4.587s OK
```

### 9. 实测耗时（开 / 关进度各一次）

| 现场 | 开进度 | 关进度（$MMDM_EXPORT_PROGRESS=off） |
|---|---|---|
| 夹具 41 帧（op_ms，探针量的**这一次 op**） | 76 / 72 / 58 ms（三次） | 22 ms |
| 真资产 0..7191 帧（op_ms） | 154158 ms（手工那次）/ 149185 / 147872 ms（测试三次） | 151743 ms |
| 真资产整进程（WALL） | 156 s | 154 s |

- 真资产那一条的**帧烘焙那一段**：`first_event_ms=185…last_event_ms=105034`（7192 条事件走完用 ~105 s），
  这一次 op 共 ~154 s ⇒ 后面那一段（自洽核对 + 最终核对）约 **49 s**（§12 如实登记这件事）。
- 夹具那一次开/关的差（76ms vs 22ms）是**控件写入**的价钱（41 帧、每条都写 ≈1ms/次；真资产那一条按 ≈1% 节流，
  7192 帧只写 ~100 次）。这是有意的取舍：**画多勤**节流，**事件本身**一条不丢。

### 10. 全量

★ 如实记一条过程：这一轮之前还有一次全量也是绿的（1576 条、0 skip），但那一次的 `mmdm_gui.exe` 比两处
**注释**改动早了几分钟（行为零差异，`build.bat` 只重编了那两个 .cpp）—— 为了让证据落在**与 HEAD 一致的**
二进制上，我重编 + 重跑了全量，下面这一份是**后一次**（先 `tools\build.bat`，再 `tools\pack.bat --build-only`
给便携构建，最后 `tools\test.bat`）：

```
[INFO] 陈旧检查通过：… mmdm.exe mtime=2026-10-01 16:29:26，mmdm_gui.exe（foreign：不在这套构建图里，**未判**） mtime=2026-10-01 16:57:48，…
Ran 1576 tests in 1300.235s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1576 个用例全部通过
TEST_RC=0

（同一轮里：BUILD_RC=0 / PACK_RC=0。★ 那条陈旧检查把 mmdm_gui.exe 记成 foreign/未判 —— 但它的 mtime
（16:57:48）比 src/ 下**每一个**文件都新：它就是我这一轮用 tools\build.bat 从 HEAD 的源码重编出来的那一个。）
```

### 11. 线程安全：结论与依据（汇总一句话）

**结论**：在这一条路上（bake 算子 + 它调的模块）把算子放到工作线程上跑是**安全的**，依据是 §0 的四条审计
（不碰 Qt / 不碰 CPython / 无可变全局状态 / 跨线程只过 Params 与一个 mutex 队列），**不是**"跑了没崩"。
**没有做到/没有主张**：这条结论**不**推广到别的算子；也没有做压力/竞态检测工具（TSan 之类）—— 依据是结构审计
+ 产物逐字节相同的旁证（真资产 83098461 字节两次都等于票 05/09 的钉子）。

### 12. 没做成的事 / 没手工看到的东西（如实登记）

1. **自洽核对那一段没有百分比**：进度量的单位是「**已烘焙帧 / 总帧数**」（票面要的那个量），帧烘完之后还有
   自洽核对与最终核对（它们重放的是**同一批帧号**，报出来会让帧序列回退）。所以那一段里进度条**停在 100%**，
   由**阶段文字**说明（`导出烘焙 VMD：7192/7192 帧已烘完 · 最终核对 第 1/1 轮（本票不提供取消）`），
   探针也把阶段事件单独打出来（`stages=3 / stage=final-check`）。实测量到的占比：**49 s / 154 s ≈ 32%**
   （physics off 那一档；physics on 时帧烘焙那一段会更长，这个占比应当更小 —— 但我**没有**量 physics on 那一档，
   那要十几分钟）。要更漂亮得给那一段造一个"权重"，那是**假进度**，本票不做。
2. **重入的导出被拒**（`已经在导出`那条点名拒绝）实现了，但**没有为它单列判据**：要驱动它得在进度回调里
   再触发一次导出，那会让这一次 op 的命令日志长两行、并多打一条 `[FAIL]`，把"每条 trigger 恰好一行"那条
   现场搅浑。它在本票里是**防御性**的（不判），理由写在这里。
3. **真窗口下没有人手工点过导出**：真窗口那条路只跑了**无头探针**（`--window-probe`）与一次
   `QT_QPA_PLATFORM=windows` 的探针（§2 第三块），**没有人**用鼠标点过菜单、没有看过真窗口里进度条的样子
   （探针读的是活控件的 value/max/text，不是像素）。
4. **physics on 那一档的耗时没量**（本票所有真资产烘焙都是 `--profile none`，与票 05 量过的代价同一档；
   physics on 是窗口的**默认**，它只会更慢、帧烘焙那一段的占比更大）。
5. 一个**已知的取舍**：进度条的写入按 ≈1% 节流（真资产 ≈100 次），所以控件**不会**逐帧刷新（落后最多一个步长，
   `widget_behind_max=70`）—— 事件本身一条不丢（探针收到 7192 条）。
6. 一条**观测**（票 15 关心的那个方向）：把烘焙挪进线程之后，本票的真资产跑（7192 帧、physics off）**没有**再看到
   那种偶发失败（`[FAIL] bake: internal error` 之类）；测试里 3 次 + 手工 2 次，全绿。次数太少，**不构成结论**，
   只把观测记在这里（票 15 的取证归票 15）。

### 12. 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 821c0d8 —— 它报的基线偏离我核过：派单写 c464ec5，实际从 821c0d8 开出，主检出的 17ad3f7 是别的 agent 的活）。

**我核过的三件事**：① 新文件 `src/operators/progress.h` 是**旁听出口**（没人装 ⇒ 一句线程局部判断；不进产物、不进日志、不改退出码）—— "产物逐字节相同"因此是**构造上**的，不是事后对账；② `src/bake/bake_operator.cpp` 只多了报数那几行（CLI 那条路不装出口 ⇒ 一个字节都不变）；③ `src/gui/usage_text.cpp` 只多了关于进度/不提供取消的那几句（没有引用文档路径）。

★ **它问的裁决（注释与 ADR-0019 相撞）我这样定**：**不在本分支补一轮**（那会让它已经验过的二进制与全量证据作废）—— **票 17 的清扫覆盖它**（17 的规则本来就是"删历史/指向，只在看不出来处留一句为什么"）。
但我在 17 的派工里点名一条：`src/operators/progress.h` 那种"为什么用 thread_local / 为什么进度不许进产物"属于**真的看不出来**，**留一句 why**（去掉"票 12"与叙述），不是一并删光。

★ **一处我要提醒用户的**（不在我的范围里）：它往 `--help` 文本里加的那几句带着 **`★ 票 12 ★`** —— 票号印在**用户看得见的字符串**里。用户说 `--help` 之后要整体重构，所以**现在不动**；那一次重构时请把这几个字去掉。

**我接受的披露**：真资产那一段的耗时是在 `--profile none` 下量的（`op_ms≈150 s`、整进程 156 s），**physics on 那一档没量** —— 而用户默认那一档会更慢（票 09 把物理默认打开了）；取消不提供（界面与结论文本都写着）；"重入的导出被拒"实现了但没有单列判据（为不搅浑"每条 trigger 恰好一行"的现场）；真窗口下没人手工点过导出。
### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：d462dc2（no-ff；基线 821c0d8）。全量在**主检出**上自己跑了一遍（日志 build/logs/gui12-accept.log）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1576 tests in 1252.915s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1576 个用例全部通过
TEST_RC=0
```

**计数账**：1559（票 11 收口后的实测）+ 17（本票新模块）= **1576 实测** ⇒ 与票面一致。

**我自己重做头号判据**（夹具，0..40 帧）：

```text
导出那一条 op 的探针读数：
  [PROGRESS] op 2 ticks=6 op_ms=61 events=44 frames=41 frame_first=1 frame_last=41 frame_total=41 per_frame=1 monotone=1 stages=3
  ⇒ 事件 44 = 41 条帧进度（第 1..41 帧、每帧 +1、单调）+ 3 条阶段；ticks=6 ⇒ 事件循环真的转过（没冻）
产物：开进度 2c9d822eedd9250e… == 关进度 2c9d822eedd9250e…（MMDM_EXPORT_PROGRESS=off）⇒ 逐字节相同
```

（细节：我第一次打印只看前两行 `[PROGRESS]` —— 那是 open-model / open-motion 两条 op，`events=0` 是对的；导出是第 3 条 op。读数要按 **op 序号**取，不能按"前几行"。）

**我接受的披露**：① 真资产的耗时是 `--profile none` 下量的（`op_ms≈150 s`、整进程 156 s），**physics on 那一档没量** —— 而票 09 之后默认就是 physics on，用户实际会更慢（这正是本票存在的理由）；② 取消**不提供**（界面与结论文本都写着，并有判据）；③ 真窗口下没人手工点过导出；④ "重入被拒"实现了但没单列判据；⑤ 自洽核对那一段**不给假权重**（进度单位是帧，阶段文字另说）。

**它问的裁决**：不在该分支补一轮注释清理（会让它验过的二进制与全量证据作废）⇒ 由票 17 的清扫覆盖，并要求 17 在 `src/operators/progress.h` 那种"真的看不出来"处**留一句 why**（去掉票号与叙述）。已写进 17 的票面。