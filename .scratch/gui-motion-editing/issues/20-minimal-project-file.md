# 20: 最小工程文件

**What to build:** 崩溃不再等于丢工作；工程文件只活在内部，不进交付面。

**Blocked by:** 18

**Status:** 已实施（票面五条全绿；18 条判据 + 6 条源码级反证；落地记录 / 原始输出 / 待裁决见下面的 Comments）

- [x] 存/读：场景、模型引用、动作引用、实例变换、时间轴、视口状态
- [x] 引用用相对路径；未知字段原样保留；版本比程序新时拒绝并提示
- [x] 工程文件**不出现在导出面**：删掉它，交付的 PMX + VMD 依然完整可用
- [x] 往返断言：存 → 读 → 再存，逐字节相同；读入后求值结果与存之前逐位相同
- [x] 反证：把必需字段删掉时，读入必须报错而不是静默用默认值


## 从票 32 折过来的两条交接（tech lead 记账，2026-09-29）

1. ★ **时间轴长度是派生量，工程文件必须表达"它偏离了键的最大帧"这件事** ★
   票 32 实测/裁决：编辑核心**不重算** `Motion::max_frame`（VMD 里没有这个字段，它由键算出来，`io/vmd_reader.cpp:479`）。
   后果：**删掉末帧的键之后，内存里 `max_frame` 偏高** ⇒ 会话的时间轴偏长、擦洗范围偏大。
   票 32 会为"编辑使 max_frame 陈旧"打一行点名日志，但**重算是会话的职责** —— 本票的工程文件必须能表达
   （或能可靠重算）"时间轴长度"，否则存盘/读回会与内存里的会话不一致。
2. **会话打开时应当跑一次载体自检，并把结论留在会话里**（票 32 的 §10.6）：
   否则 GUI 的保存路径没有**"只有你的编辑变了"**这条前提（票 25 的整文件逐字节往返、票 32 的
   `F' == apply_record_script(F, E)` 都建立在"源文件本来可复现"之上）。本票要决定这个前提在哪里表达/检查。


## tech lead 记账（2026-09-29）：dump schema 里一个**恒为 null** 的字段

票 19 差点读错：拖拽 op 的**种子不在顶层** —— 顶层那个 `start` **恒为 null**，真正的路径是
`result.drag.start.rotate`（= `drag_start_.rotate`，`src/gui/gizmo_session.cpp:685` 的产物），交给写回缝的是 `result.edit_request.transform.rotate`。
⇒ **下次动 dump schema 时把它删掉或填上**，不许留一个恒 null 的字段继续钓人（有意的对账字段要**点名**，见票 19 的 `start_transform`）。
（本票若不动 schema，就在文档里写明它是空字段、别读；由票 19 在它的 docs 段里先写。）


## Comments

### 落地（2026-09-29，实施者）

分支 `impl/t20-project-file`，工作树 `.dsh/wt/t20`，基线 master `7eb9e05`。

| 文件 | 状态 | 内容 |
|---|---|---|
| `src/gui/project_file.h` / `.cpp` | 新增 | 格式层：自有的文本 JSON 解析/打印（连"成员原文切片"一起留）、文档↔会话数据的映射、`*_hex` 通道、版本/必需字段/自相矛盾的点名拒绝、未知成员收集 |
| `src/gui/timeline.h` / `.cpp` | 改 | 会话是**存/读的入口**：`save_project` / `from_project` / `true_max_key_frame` …；dump 新增 `project{...}` / `live_max_frame` / `undo_top_*` |
| `src/gui/timeline_cli.cpp` | 改（**加法**，见"待裁决"） | 四个 `--project-*` 旗标 + 与"会话数据"那一组的互斥点名（rc=2） |
| `tests/test_20_project_file.py` | 新增 | 18 条判据（独立生产者 + 会失败的路） |
| `docs/build/qt-gui.md` §24 | **只追加**（+159 行） | 格式、四条硬要求的落点、适用范围登记、判据与反证的原始数字 |

### 票面五条 Checklist ⇒ 判据

| # | 票面 | 判据（独立生产者） | 实测 |
|---|---|---|---|
| 1 | 存/读：场景、模型引用、动作引用、实例变换、时间轴、视口状态 | `test_save_load_save_is_byte_identical` / `test_evaluation_is_bit_identical_after_the_round_trip` | 两份 977497 字节 sha256 `83c3e113...` 相同；三帧（0/4/7）7 条指纹 + 相机矩阵 sha 全同；引用是相对路径 |
| 2 | 相对路径 / 未知字段原样保留 / 版本比程序新就拒绝 | `test_unknown_members_are_preserved_verbatim` / `test_unknown_members_at_every_level_survive` / `test_a_newer_format_is_refused_with_the_version_named` | 带未知成员的文件读→写**逐字节相同**（两轮不动点）；六处值深相等、条数 6；`mmdm.project/7` ⇒ rc=1 点名 7 与 1 |
| 3 | 工程文件不进导出面 | `test_the_delivery_does_not_depend_on_the_project_file` | 源 PMX/VMD sha256 逐位不变；**删掉工程文件**前后 `motion_set_key` 产物 sha256 相同 |
| 4 | 存→读→再存逐字节相同 + 读入后求值逐位相同 | 同上两条 | 见上 |
| 5 | 反证：缺必需字段必须报错 | `test_missing_required_fields_are_refused_by_name` | format / ik_graph / start / motion / 一条键的 frame 五处全部 rc=1 **点名字段路径** |

### 四条硬要求

1. **动作本身内嵌**：`scene.models[0].motion` 装骨轨/形态轨/IK 轨/相机键（逐键 `file_record` /
   `raw_name_field` / `raw_interpolation`）。实测：源（数量按政策移除）条骨键 → 走**唯一写回缝**删掉末帧 518 上
   2 条 ⇒ 编辑后 2026 条；工程文件装载回来再编出来的 VMD 与编辑后产品**逐字节相同**
   （227812 字节 sha256 `0ccaff1b...`），而 `motion_source` 只是诊断引用。
2. **末帧是派生量**：文件里 `scene.timeline.end` / `end_live` 是**装载记录**；装载后从键重算活值
   （`true_max_key_frame()`）并写回 `scene_.timeline.end` / `motion.max_frame`。判据只读
   `live_end_frame` / `live_max_frame`。两个方向都测：记录 900 ⇒ 活值 518、擦 900 被点名（点名里有 900 与 518）；
   记录 12 ⇒ 活值 518、擦 518 成功。另测 `start` 是**会话选项**（文件 `start=5` ⇒ 装载后 `start_frame=5`、擦第 4 帧被拒）。
3. **字节级信息**：`*_hex` 双通道（`json::quote` 会把非法 UTF-8 换成 U+FFFD ⇒ 不许拿 JSON 字符串当逐字节容器）。
   实测 那份第三方动作见证：（比率数字按政策移除） 条插值块"非规范"、（比率数字按政策移除） 条名字段非法 CP932/（比率数字按政策移除））——
   Python 自己解析源文件算出的这两个集合与工程文件里带 raw 的集合**完全相等**，hex 逐字节相同，frame/平移/旋转逐位相同（含 `-0`）。
4. **图是不透明 blob**：`ik_graph{present,format,source,text|text_hex,bytes,sha256}`；读入侧只搬字节 + 自洽校验，
   解析/与模型对账发生在会话装载那一刻（唯一解析器）。实测：独立生产者 `ik_graph_from_model` 建图 667 字节
   sha256 `dc2fedfd...` == 会话交出来的 == blob 里的；换错模型的引用 ⇒ rc=1 点名"约束图与模型对不上
   （图是 6 根骨建的，这个模型 5 根）"；把 blob 换成一段不是图本的文本（bytes/sha256 自洽地跟着改）⇒ rc=1。

### 反证（源码级 6 条：先红 → 还原 + 重建 → 绿）

脚本 `build/tmp-t20/counter_proof.py`（临时脚本，不进仓库）；每条都是"把好的换成坏的 → 重建 → 判据必须红 →
立刻还原"，6 条跑完再构建一次回绿（`Ran 18 tests / OK / 跳过 0 条`）。

| 注入 | 红在哪条（点名） |
|---|---|
| C1 装载记录盖住活末帧（`end = live` → `= record`） | `test_a_record_larger_than_the_truth_does_not_win` |
| C2 `add_bytes_hex` 开头 `return`（raw_* 静默降级） | `test_raw_records_survive_bit_for_bit` |
| C3 `save_project` 开头 `undo_stack_.clear()` | `test_save_is_not_an_undoable_action` |
| C4 装载时 `have_graph = false`（无视文件里的图） | `ProjectGraphTest` |
| C5 `add_unknowns` 开头 `return` | `test_unknown_members_at_every_level_survive` |
| C6 版本检查改成 `false` | `test_a_newer_format_is_refused_with_the_version_named` |

**运行时注入**：`$MMDM_TIMELINE_SHRINK_LAST_FRAME=1` 做一次真实编辑（删末帧 518 上 2 条骨键）；
"存盘没动栈"这条判据带一个独立见证（同一次编辑不存盘的另一跑，栈顶 摘要值 `（摘要值按政策移除）` 相同）——
少了它，"save 不是可撤销动作"就只是自报。`--project-load` 之后栈 depth/cursor/record_calls/栈顶字节全 0。

### 适用范围登记（本票新登记的"装不下"清单）

1. **非有限浮点**：动作/变换/重力/视口里出现 NaN/Inf ⇒ `project_write` **点名拒绝**（绝不静默写 0）。
2. **动作子树的未知成员**：**点名拒绝**（`motion` 里的轨/键、`scene.objects`、`scene.physics`）——
   那些位置是 `mmdm_core` 的结构体，没有放未知成员的地方。其余（根/`scene`/`model`/`transform`/
   `timeline`/`viewport`/`session`/`ik_graph`）逐字节保留。
3. **行尾**：写出去是 LF；读入接受 CRLF ⇒ "存→读→再存逐字节相同"是对**本程序写出去的文件**说的。
4. **图 blob**：只搬字节；内容语义在装载那一刻由唯一解析器判（读入侧只校验 `bytes`/`sha256` 自洽）。
5. **只装 1 个模型**（`models.size() != 1` 拒绝）。
6. **不存**：`max_frame`（派生量）、撤销栈（票 17：栈不跨会话、不进文件）。
7. **写盘原子性 / 崩溃恢复**：**不做**（本票只保证"文件内容是正确的"，不保证崩溃时不留半个文件）。

### 全量复跑（带 Qt）

`MMDM_QT_ROOT=<...> cmd //c "tools\test.bat"` ⇒ `Ran 1138 tests in 454.412s / OK / [SKIP-CENSUS] 跳过 0 条`
（基线 master 1120 条 + 本票新增 18 条 = 1138；skip 基线仍是 0 条）。

### 没做 / 没证到

* 真窗口（`--gizmo-window`）上的存/读：判据全在 `--timeline-dump` 那条数据路径上（与票 18/40 同一条口径）。
* 版本迁移：新版本、老版本**都拒绝**，不做迁移。
* 多模型、场景对象（`scene.objects` 今天是空数组，写读都支持但没测过非空）。
* 写盘的原子性（见上）。

### 待裁决（tech lead）

1. **`src/gui/timeline_cli.cpp` 的加法改动**超出票面列的"新文件"边界。理由：票面那几条逐字节判据
   （Python 读盘算 sha256）需要一条命令行通路，否则只能靠实现自述。若不许，请裁决"这几条判据退化成什么"。
2. **图 blob 的承载成员**：`text`/`text_hex` + `bytes`/`sha256` 自洽校验（票面只说"版本写在 format 里、读入不解析"）。
   若要求单一二进制编码（例如 base64 单通道），需要一次格式改动。
3. **那条"恒为 null 的顶层 `start` "**：本票动了 dump schema（`--timeline-dump` 新增 `project{...}` /
   `live_max_frame` / `undo_top_*`），但**没有**找到那一格 —— `--timeline-dump` 里没有 `start`，
   全树 `grep` 也没有会写出 null 的 `start`（所有 `"start"` 都写成整数或拖拽的起始变换）。
   请点名它在哪条命令的 dump 里，或确认已被前面的票清掉。
4. **`motion_source` 是诊断引用**（不作为动作来源）：装载时那个文件存在就顺手跑一次载体自检
   （票 36"源文件本来可复现"的前提），不存在也不影响装载。请确认与票 32 §10.6 的口径一致。
5. **动作子树的未知成员选择"点名拒绝"而不是"保留"**（见上）。若要求全保留，需要扩展 core 结构体（另一票）。


## Comments 跟进（tech lead 裁决落地，2026-09-29）

分支 `impl/t20-followup`（工作树 `.dsh/wt/t20b`），基线 = master `82c57e6`（票 20 已合入）。

**四条裁决**：① `src/gui/timeline_cli.cpp` 的加法**批准**（形如"这是判据通路"；边界本意是"不许改既有行为"，
既有 CLI 口径不变的证据 = 上一轮全量 1138 全绿）；② 图 blob 保持 `text`/`text_hex` + `bytes`/`sha256`
双通道，**不改** base64 单通道（理由：文本里仍可读可 diff，`bytes`/`sha256` 让人**能验证**而不是只能相信）；
③ 票 32 那条"恒为 null 的顶层 `start` "**按证据关闭**（全树 grep 没有任何 dump 会写出 null 的 `start` ：
所有 `start` 都写成整数或拖拽的起始变换）；④ `motion_source` 是诊断引用、与票 32 §10.6 一致。
原"待裁决"1/2/3/4 由这一轮裁决结清；第 5 条（动作子树的未知成员点名拒绝）tech lead 已收下并登记为适用范围。

**本轮追加的两条要求（tech lead 第 2、4 条）**：

| 追加要求 | 落点 | 判据 | 反证（先红 → 还原 + 重建 → 绿） |
|---|---|---|---|
| 自洽字段**必须有判据看着** | 读入侧本来就点名拒绝（`ik_graph.bytes` 长度 / `ik_graph.sha256` 摘要，两处都写"这份文件自相矛盾，宁可不读"） | `test_a_self_inconsistent_blob_is_refused_by_name`（两处各改坏一次 + 正控不改就绿） | **C7**：`if (size != …)` / `if (digest != actual)` → `if (false)` ⇒ 红 `['test_a_self_inconsistent_blob_is_refused_by_name']`，**完全命中**（别的一条不动） |
| `motion_source` 不在时**点名** | `CarrierVerdict::unchecked_reason`（新增字段）+ dump 新增 `carrier.unchecked_reason` + 日志一行。★ 不是只有一条路：**三条"没有结论"的路都点名** —— ① 引用的文件读不到 ② 工程文件没记引用 ③ 会话根本没有动作文件（`--model` 单跑），外加 ④ `--motion` 那条路的防御分支 ★ | `test_a_missing_motion_source_is_named_not_silent`、`test_no_conclusion_is_always_named` | **C8**：把三条路的 `unchecked_reason` 全清空（静默跳过）⇒ 红 `['test_a_missing_motion_source_is_named_not_silent', 'test_no_conclusion_is_always_named']`，**完全命中** |

**窄跑**（tech lead 指定：本轮只跑窄的，全量由 tech lead 在 master 上跑）：
`--pattern "test_20_*.py"` ⇒ `Ran 21 tests in 29.084s / OK / [SKIP-CENSUS] 跳过 0 条`。

格式文档同步（`docs/build/qt-gui.md` §24，只追加/只改本票那一段）：§24.1 的 `motion_source` 那一格点名
"它是诊断引用、文件不在不影响装载、只在会话里留一句点名"；§24.6 新增第 7 条（三条"没有结论"的路都点名）
与第 8 条（自洽字段被判据看着）；§24.7 加两行判据；§24.8 加 C7/C8（各标明"完全命中"）；§24.9 记下批准与
"这是判据通路"。

**一处自查（如实登记）**：`test_a_missing_motion_source_is_named_not_silent` 第一版用 `json.dump` 回去做补丁，
结果**红在补丁上** —— Python 的 json 会把 `-0` 读成 int 0，补丁本身让动作丢了负零，产品就不再逐字节等于源文件。
改成"只改那一格的文本"（其余字节一个不动）之后绿。这不是实现的问题，但它正好证明"逐字节"那几条判据对**补丁方式**
也敏感：判据自己也要被看着。
