# 17. 默认窗口就是编辑器：窗口持有会话，菜单是薄接线

**状态：** 已接受（2026-10-01）

## 背景

阶段二把每一块逻辑都做成了"无头可调用"的接缝与探针：会话（`TimelineSession`）、拾取与拖拽
（`GizmoSession`）、写回缝（`apply_edit_request()`）、工程文件（`ProjectFile`）、视口
（`Viewport`）、时间轴（`TimelinePanel`）。每一块都真，验收走的也是无头冒烟与探针模式
（`--smoke-test` / `--timeline-window` / `--gizmo-window` / `--viewport-render`）。

然后用户拿到便携包，**点菜单什么都不发生**：`File → 新建工程`、`导入 PMX / VMD` 是
`menu->addAction(文本)` 出来的**死项**，整个 `src/gui/**` 里只有**一处** `connect()`（退出）；
属性面板写着"属性占位"。便携包的验收判了"控件树建得起来 + 真的渲染出图 + CLI 能烘焙"三件事，
三条都真 —— 但它**没有一条看着"点得动"**，于是"菜单是死项"从包验收底下走了过去。

一句话：**"每块逻辑都能被无头调用"不等于"那个能用的东西存在"**。后者需要一个**持有会话的窗口**。
这条决定不是"再修一个 defect"，而是**产品的形状**：窗口是编辑器，探针是它的判据。

## 决定

1. **默认窗口（无参数双击）自己持有一个会话**：`MainWindow` 持有 `AppSession` —— 模型、动作、
   图、撤销栈、选择、当前帧的**唯一**所有者；面板 / 视口 / 时间轴显示的是会话**此刻**的状态
   （现读，不缓存第二份）。
2. **菜单项是一层薄接线**：每一项接到 `AppSession` 的一条**命令**上，命令自己无头可调
   （ADR-0007 的具体形态：窗口里不许有"只有点了菜单才会跑"的逻辑）。
3. **唯一写回点不变**：窗口里的编辑仍然只能经 `session/edit_seam.h` 的 `apply_edit_request()`；
   GUI 里直接改 Scene / Motion 是缺陷。
4. **控件与探针读同一份结论**：每条命令返回一个 `AppOutcome`（ok + 点名文本 + 可判据的量 +
   **恰好一行**命令日志）；状态栏 / 面板 / 探针读的就是它。文件对话框是**薄壳**：交互路弹真
   `QFileDialog`、无头路走注入队列（`$MMDM_FILE_DIALOG_ANSWERS`），两条路走**同一条**命令。
5. **探针也走菜单**：`--window-probe` 用 `QAction::trigger()` **真的**触发菜单项（不是直接调命令），
   判会话状态与"**要上传的那批字节**"的 sha256。验收仍然无头、**不看像素**。
6. **"窗口路径"进便携包的判据集**：解压出来的那个 exe 在**净化环境**里真的走一遍
   导入 PMX → 导入 VMD → 擦洗 → 存工程 → 读工程 → 新建；这条判据在
   `tools/check_portable.py` 的 `check_window_path()` 里，**打 zip 之前就跑** ——
   菜单没接上 ⇒ **打不出包**（不是"打出来再等测试发现"）。

### 补记（票 09，2026-10-02）：会话**默认跑物理**，而且开关看得见

上面第 1 条"窗口持有会话"落地时，会话的 profile 被钉成常数 `none`（没有物理步进器 ⇒ 预览纯 FK/IK），
导出那一段又写着"会话 profile 是 none ⇒ `--physics off`" ⇒ 产物**忠实再现了一个没有物理的会话**
（用户报"预览与导出几乎无物理，只有发梢轻微晃动"；引擎没坏，18586 个位置键的差别在票 09 的实测里）。
补记这条口径（它不改第 1–6 条，也不改 ADR-0004/0009）：

* **会话的 profile 默认就是物理那一份**（`kAppSessionProfileDefault`，与 CLI 的默认同一份：经唯一的
  `resolve_physics_profile()` 解析，找不到文件才用内置等价物 + 那条 `[WARN]`）。"窗口里不跑物理"
  从此不是默认，而是**一个选择**；
* 那个选择**看得见**：`View → 物理预览`（可勾 + 状态栏 / 关于里的 `profile=` / `physics=` 现读）。
  切它就是**用新 profile 重建会话**（`TimelineSession::open()`）—— 没有"只影响预览的影子开关"；
* 因此**导出的就是窗口里跑过的那一份**：导出按**会话的** profile / substeps 传参（`physics=on` 那条
  支路），`tests/test_65_physics_in_the_window.py` 用"默认会话说 vs `--profile none` 的同一帧同一批骨"
  与"导出 == CLI `--physics on --profile stable --substeps N` 的逐字节"两条判据钉着它。

## 考虑过的其他选项

* **保持"骨架 + 探针"当交付**（现状）：三条既有验收都真、都绿，而用户拿到的东西点不动 ——
  这正是这条决定要否掉的形状。"每块能无头调用"是**必要条件**，不是交付。
* **把业务逻辑写在菜单回调里**（面板 / 视口直接改 Scene、直接调物理）：会让"点了才会跑"的代码
  永远不被判据执行，而且与本仓的 ADR-0007（算子才是 API）、"唯一写回点"直接冲突。
* **靠"人点一遍 + 截图"当验收**：不可复现、换机器就假红；本仓的纪律是判会话状态与字节摘要
  （判据 = `--smoke-test` + `--window-probe`，截图只给眼睛）。
* **只把便携包验收扩到"跑 `--window-probe`，但直接调命令"**（用 `open-model:` 这种 op 绕开菜单）：
  那样"菜单有没有接上"仍然没人判 —— 死项可以继续藏在包验收底下（它就是上一轮的形状）。

## 后果

* 窗口那条路有了一条**会红**的判据：注掉一处 `connect` ⇒ 探针点名**那个菜单项**、rc=1
  （反证 A）；把它接到空 lambda ⇒ 红得逐字相同（反证 B）；而便携包**打不出来**。
* 包内 `README.txt` 的"怎么把一个模型和一段动作装上（照着做）"那一节按**那个二进制自己**报的
  `app_actions()` 生成、并按它逐字判 —— 用户看到的名字与文档里的名字不可能漂成两份。
* 代价如实记：GUI 的验收与**打包**都要真的把那个 exe 跑起来（无头 offscreen 平台插件因此是
  包里的必需项）；探针多了一层"窗口里的每一个动作都必须能在无头下被触发与断言"的要求。
* 菜单项的显示文本成了**用户可见的接口**（文档与它逐字对账），改一个名字要连着改
  `i18n/catalog.tsv` 里那一条（键是稳定名 `mmdm_action_*`，不是显示文本；README 那一族的 key 也住
  在那个目录里）。

## 修订（2026-10-03）：两条跨层纪律 —— 只读查询不推进世界、跨层只传标志不传散文

**一、只读的状态查询不许推进世界。** 「关于」框 / 帮助输出 / 窗口探针的 `[PHYSICS]` 行都是**读**物理状态：`AppSession::physics()` 改读 `TimelineSession::frame_state()`（`src/session/timeline.h:58` 的 `TimelineFrameState`、`:268` 的声明，实现 `src/session/timeline.cpp:1267`），这条路上**不求解、不重建、不移帧号**（`src/session/app_session.cpp:1995-2021`）。旧写法在查询里再走一次 `go_to()`，会把「这一帧推进过 substep 没有」这个会话**已经算出来**的结论冲掉（命中缓存时那一格留在默认的 false 上）。判据在 `tests/test_77_physics_invariants.py` 的 `TheStateQueryIsReadOnlyTest`（`:548`）。

**如实记它今天证伪到哪一步**：「查询前后 `frame` 与那几批 sha256 不变」那一半是**结构性正控** —— `frame_state()` 是只读的 `const` 路径，而会话的命令路本来就把世界停在 display 帧，所以它自己红不了（用例的文件头写着「这一半在结构上成立，所以它还需要一条**会红**的半条」）。**会红的那一半**锚在「这一帧推进过没有」上：`advanced` 被读成 `false` 就红（`test_the_query_does_not_overwrite_the_frames_physics_conclusion`，`:596-612`），另有一条负控 —— `profile=none` 的会话必须报 `stepper=0 / advanced=0`，否则「advanced=1」只说明这一格被写死成了 1（`:614-621`）。

**二、跨层只传标志，不传散文。** 「世界重建了没有」跨层只读 `PhysicsRunReport.world_rewound`（`src/core/physics_report.h:150`）；谁把结论接回对 `warnings` 的英文散文匹配，形状守卫就点名**文件:行**（`tests/test_77_physics_invariants.py` 的 `CrossLayerPassesFlagsNotProseTest`，`:390`；含「换一个针也红」的臂 `:416-427`）。散文只负责**报**。

## 修订（2026-10-03）：会话交给导出的是**身份**，不是一个名字

上面「补记（票 09）」写着「导出的就是窗口里跑过的那一份：导出按**会话的** profile / substeps 传参」。那句承诺原来只传一个**名字** —— 名字会重新解析，同名的另一份文件就漂到别处（配方与读数：`.scratch/physics-structure/evidence/profile-identity-hole.md`；窗口用路径给的那一份、导出的 bake 解析到仓库那份，两条路都自称 `profile=stable`，没有一步报错）。今天传的是**身份**：

- 会话记下解析到的那一份的**路径**（来自内置默认时记本次请求的那个拼写）与**该文件字节的 sha256**（`src/session/timeline.h:160-165`、`src/session/timeline.cpp:970-979`；这个来源摘要只有一处实现：`report/manifest.cpp` 的 `profile_source_sha256`）；
- 导出把这两个值交给 `bake`（`src/session/app_session.cpp:1412-1416`），`bake` 逐位校验、不匹配**点名拒绝**、一个字节都不写（`src/bake/bake_operator.cpp:558-581`）；
- 「按名字解析」的两处静默行为同时收掉：名字查不到**点名拒绝**（`src/physics/physics_profile.cpp:466-475`），「用内置」必须是显式拼写 `stable` / `builtin` / `builtin-mmd`（名单一份：`src/physics/physics_profile.cpp:570-573` 与 `src/gui/main.cpp:400-409` 共用），`none` 在只认 Profile 的入口上点名拒绝并指向该入口自己的开关（`src/physics/physics_profile.cpp:456-465`）。

**是否改变产物语义：是**（B 类）—— 只在「窗口用路径给 Profile」「名字打错」「用内置」这几条路上；默认输入下的成功产物逐字节不变（字节墙 `--check` 17 条产物 0 条不同）。判据：`tests/test_65_physics_in_the_window.py` 的导出臂改成「会话解析到的那一份 + 它的来源摘要」，`tests/test_05_profile.py` 的两条回退臂改成「点名拒绝」并加一条内置拼写的正控（理由写在用例里）。

**补记（2026-10-13）**：上面第 1 条那句“`MainWindow` 持有 `AppSession` —— 唯一所有者”已由 ADR-0042 修订——会话的持有者搬到了算子层的一个**宿主**，窗口是一台宿主、也是它的一个视图；本条要解决的事（那个能点得动的东西必须存在）不变。
