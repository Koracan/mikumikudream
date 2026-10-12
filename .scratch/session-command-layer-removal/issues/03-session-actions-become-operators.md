# 03: 会话上的动作成为算子

**What to build:** 会话上的动作都成为算子（开关工程与资产、擦帧、选骨与选模型、改姿态、打键、撤销/重做、导出、预览开关、重置物理、抓窗口与截图…）。脚本或一封控制端口请求调它们之后，**直接拿回**会话状态那一份数据；缺会话、缺窗口都是具名拒绝，且什么都没做。

**Blocked by:** 01, 02.

**Status:** landed（落地：main `6e712e5`；本票一笔。tech lead 复核：自跑一遍快档 2420/0；`--api-json` 的 `session` 块与 main **逐字节相同**（7014 字符）、`control_port` 块结构相同、算子 22 → 39 且多出来的正是那 17 条动作、声明带数据的**恰好**是那 17 条；自己另驱动了一遍新面（`select_bone` 拿回可下标的数据、离屏 `screenshot` 具名拒绝 rc=2、`mmdm.exe` 里 `invoke_operator` 具名拒绝 rc=2、CLI 那条 `set_frame` rc=3「这个前端没有这条入口」）。`mise run bench` 由 tech lead 补跑。两个开口已收进票 06 / 票 10，见 Comments 末段）

- [x] 脚本用算子入口调一条会话动作，拿得到会话状态那份数据（可直接下标）。
- [x] 一封控制端口请求调同一条动作，答案里同时有文本结论与那份数据。
- [x] 点名要窗口的那几条在没有窗口的前端上具名拒绝，且什么都没做（会话状态与计数都不变）。
- [x] "需要什么上下文"这件事只写在算子的声明里一处，四周不再有第二份同名清单。


## Comments

票 03（分支 `sclr/impl`）—— 会话上的**动作**成为算子：一份实现、两个面各说自己的名字。

### 落地形状

* **声明表搬下算子层**（`src/operators/session_family.{h,cpp}`）：23 行（动作 / 四条点名读数 / 那一格计数
  都在表里，因为票 04 要从**同一张表**长出它那四条读数算子，不许再有第二份声明），每行九格：旧面名字 /
  稳定名 / 参数（名字 + 一句说明 + 闭集取值）/ 一句人话 / **哪一类** / **要什么上下文**（None / Session /
  Window）/ **造不造会话** / **算子面**（空 = 这一行还没有算子面）/ 那一格说明（为什么没有，撞名也写在这）。
  旧面那一族命名空间与 `--api-json` 的 session 块仍然是**渲染自同一张表**（`api_json.cpp` 与
  `embedded_python.cpp` 各改成一个 include + 换个取值）。
* **一行一条算子**：有算子面的行各注册一条（17 条，名字就是稳定名、summary 就是那一句人话、参数表照抄
  那一行），`answer_carries_data = true`，**没有** `execute`（invoke-only）。注册照表循环做，`add_operator()`
  返回假就地打一行 `[FAIL]` 点名那一行（撞名会静默丢掉一行，那是本仓最不能接受的失败模式）。
* **一份实现**：`WindowSessionActions`（`src/gui/session_executor.cpp`）实现算子层那个借用接口
  （`operators/session_actions.h`：`run` / `refusal` / `state_json` / `has_window`）。旧面那条绑定
  （`WindowSessionBinding`）**持有**它，两条面走的是同一个 `run_the_action()`：
  旧面说自己是 `session.<命令>`、数据里那一格是 `session`，算子面说自己是算子名、数据那一格是
  这个前端的 surface。**标签由一个参数带进去**（`SessionCaller{label, surface}`），实现里一个字节都不
  自己拼 —— 旧面因此逐字节不变，新面一个 `session.` 前缀都不引入。
* **`refusal()` 就是那一段前置判定**（`session_action_refusal()`，与实现里跑起来头一件事问的是同一份）：
  算子的 poll 问它 ⇒ 拒绝在算子面上也是 `rc=2` 且**真的什么都没做**，而不是跑完才发现判定否。参数形状、
  缺会话、缺真窗口、`screenshot` 的空路径都在这一段里。
* **数据那一半**：宿主现读的那份会话状态（票 02 唯一那个序列化点）。声明了带数据的算子**答否的那一次
  也交**（它说的是"这个会话现在长这样"）—— 否则端口那条"声明带数据却交不出"会把它报成"拼坏的文本"。
* **`makes_the_session()` 消失**：那是按命令名比出来的第二份清单，现在读表里那一列
  （`creates_the_session`，它读的只有这一处）。
* **三个前端接上同一个借条**（`src/gui/session_borrow.cpp`）：`SessionBorrow` 摆这次调用带哪几格
  （场景 / 图 / 选择 / 事务 / 摘要宿主视图 / **会话动作那个宿主**）。窗口控制台与脚本入口那条
  Python 出口经 `SessionBinding::borrow_interaction_context()` 借；控制端口的 `run_operator` 借的
  是**同一个** `WindowSessionBinding` 里的同一张借条（原先它自己摆一份，那一份删了）。
  `mmdm.exe` 那一侧没有绑定 ⇒ 传空指针 ⇒ 算子自己的 poll 具名拒绝（`rc=2`）。
* **`window` / `screenshot` 那两行要的上下文与别行不同**：它们答的是**眼前那个窗口**，不要会话
  ⇒ 表里那一列是 `Window`，报出来的那几位只有 `window`（没有 `session`）。"这个窗口是不是**真**窗口"
  是 poll 当场问宿主的那一次动态判定（离屏那个空壳不算），它用的仍是 `missing_context_reason()`
  那一处唯一的句子。
* **两个预览名字搬下算子层**（`operators/session_state.h`，`gui/preview_modes.h` 只 `using` 过来）：
  否则算子层的表要 include `gui/`，而"下面的层不依赖上面的层"是构建图说了算的 ——
  `tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS` 当场把这条抓红了（`motion_edit_invoke_identity_test.exe`
  的图里多出 `gui`）。搬完那一格只剩 `mmdm_gui.exe`（命令行那个程序的图里**一格 gui 都没有**）。
* **`OperatorParam` 多了闭集那一列**（`values`，逗号分隔），`--api-json` 渲染它（`split_csv`），取值
  仍来自各自唯一那一份符号（`pose_component_names_text` / 两个预览名字 / `digest_scope_names_text`）。

### 判据

新增器械 `tests/test_124_session_actions_are_operators.py`（14 条，起**两**个窗口进程，已登记进
`tests/run_all_collect.py` 的 `WINDOW_COLD_START_BUDGETS`）：
从源码读那张表（自己写的小解析器：九格按顺序读，少一格就报错；与机读出口两向对账 ⇒ "解析器跳行"会红），
逐行判**算子面真的在注册表里**（名字 / 一句人话 / 参数表 / 上下文那几位）、空着算子面的行声明了为什么、
撞名那一行不许在注册表里冒充成"这一行的算子"；一条脚本经算子入口拿到的数据可直接下标（`data['frame']`）、
旧面读到同一帧、离屏前端里 `window` / `screenshot` 具名拒绝（rc=2）且计数与帧号一个都不动（同一个前端里
`set_frame` 跑得过 = 控制组）、一封控制端口请求同时拿到文本结论与数据、`execute` 那条路是 rc=3、
17 条动作在命令行上**逐条**都是 rc=3、旧那份第二名单的名字与"造会话的两个名字写在同一行"都不再出现。
三条反证常驻：改掉一行的算子面 / 翻掉一行的上下文那一列 / 把旧名单写回一份源码副本 ⇒ 必须红并点名。

既有判据**改了七处**（都是"跟着形状走"，没有一处是放宽）：

1. `tests/test_91_console_and_executor.py`：`DECLARATION` 那条读源码的路径与切分标记改成新的家与
   `session_rows()`（表搬下去了）。**判的东西没变**（声明 == 模块里真的有）。
2. `tests/test_84_api_json_exit.py`：同上（它 import 的是 test_91 那份读法）；另外两处
   `TheSkillPointerCounterProofTest` 的反证原来拿"最后一节"当"一条指针"的落点，而
   `dump_bones` / `window` 这两个名字现在文档里**两节都用**（会话那一节 + 算子那一节）⇒ 注入会一次删两行。
   改成先挑一个**名字唯一**的节并自证它只有一条指针 —— 判的还是"少一条名字 / 改一句摘要必须红并点名"。
3. `tests/test_122_operator_answer_carries_data.py`：三条"今天产品里没有声明者"的判据换成
   "声明者**就是**会话上那一族动作"（算子面从表里读）。原来那三条现在是错的（不再有那样的产品形状），
   新写法仍然两向、仍然点名，并且多了"声明表里真的有算子面"这一半。
4. `tests/test_83_operator_declarations.py` 的器械 `tests/test_32_invoke_identity.cpp`：
   "声明了 poll 的恰好是这几个"那份名单现在从**算子层那张表**算出来（有算子面的行），不是再抄一份名单。
5. `tests/test_27_invalid_params_exit_code.py`：`OPERATOR_NAMES` 那份"名字是承诺"的清单 22 → 39（新增
   17 条会话动作），判词里的 21 也跟着改成从清单长度取。
6. `tests/run_all_collect.py`：新增模块的窗口冷启预算 2 条（一次脚本入口、一台离屏控制端口）。
7. `tests/run_all_graph.py`：`gui` 那一格的拥有者只剩 `mmdm_gui.exe`（见上面预览名字那一段）。

**没改**的：四类前端的结论文本一个字节没动 —— `--api-json` 的 `session` 块与 `control_port` 块与
main 上那一份**逐字节相同**（只多出 17 个 operator 对象），既有判据（test_92 的信封字段表 / test_105 /
test_106 / test_112 / test_113 / test_121 那一族）全绿。

### `dump_bones` 撞名：查到的事实 + 建议（**决议留给 tech lead**）

* **同名，两个产品**。注册表里那条 `dump_bones`（`src/eval/dump_bones_operator.cpp`）：无头、参数走
  `--model`（必填）/ `--motion`（选填）/ `--start` / `--end` / `--output`（必填）/ `--format`（json|csv）/
  `--profile` / `--substeps` / `--vertices`，产出 = **把一个模型过一遍动作、逐帧写出每根骨的世界矩阵**
  （JSONL 或 CSV）。会话命令那条 `dump_bones(path)`：一个参数，写**这个会话此刻那一帧**的每骨世界矩阵，
  字段与数值格式与上面那条 `--format json` 相同（`app_session.cpp` 那一段的注释就写着"两条独立出口可以
  逐位对账"）。
* **形状不同、参数表不能共用**：一条要 model+motion+output+一串物理开关，另一条只要一个 path（模型与
  动作来自会话）。`Registry::add` 撞名保留先注册者 ⇒ 照表一行一条注册会把会话那条**静默丢掉**。
* **本票的处理**：那一行的算子面在表里**留空并声明**（`kAlreadyTakenFaceNote` 把撞名写清），旧面照旧工作。
  我没有改它的名字、没有削弱它的声明、没有把 `--model` 改成选填、也没有给一条算子塞两份参数表 ——
  今天一张声明表一个参数表，表达不了"一个名字两条路、两条路参数表不同"。
* **建议**（二选一，都不在本票边界里）：要么等参数表能分路（typed-operator-params 那件事）时让已有那条
  算子长出一条交互入口（会话的那条路 = 只写当前帧、模型与动作来自会话），要么它本来就是"一条动作串几步"
  ⇒ 落成一条**内置脚本**（把会话物化 → 调算子 → 清理），而内置脚本那个扩展口是票 06 的事。

### 边界与两处如实记下的地方

* **实现自己给出的那些拒绝在算子面上是 `rc=1`（跑了但判定否），不是 2**：能**碰会话之前**判完的都进了
  前置判定（poll 问它 ⇒ rc=2、什么都没做），而需要读会话才知道做不做得了的那些（例如 `set_frame` 越界，
  `set_preview` 名字不在那两个里，导出预览下 `reset_physics`）由实现交回来 —— `OperatorResult` 没有"这是
  拒绝"这一格，而加一格是本票没有的新形状（既有 invoke 算子如 `motion_set_key` 也是这个形状）。旧面那
  条路仍然报 2（它把实现的 refused 折进自己的退出码）。**要不要把它们也变成 2，请 tech lead 定。**
* **那句"要一个窗口"的拒绝里带着 `(ctx == nullptr)`**：离屏窗口（有交互上下文、只是不是真窗口）走的是
  同一句（`missing_context_reason(kNeedsWindow, …)`），于是那句话的后半截对不上眼前的情形。这是**既有**
  的句子（旧面 `mmdm.session.screenshot()` 在离屏下说的就是这一句），本票只把标签换成了算子名 —— 改那句话
  就是改那唯一一处实现、并把旧面钉住的字节一起动，不在本票边界里。
* **还有一份按名字比出来的短名单**：`names_the_appearance()`（哪几条动作要的是"窗口里画的那一份"）仍在
  `session_executor.cpp`。它不是"要什么上下文"那一列（那一列只有一处），但确实是另一种"按名字列一行"；
  本票没把它搬进表（那要动行形状，而票 04/05 的读数与记账不靠它）。如实报上。

### 没做 / 驱动不了的

* 四条点名读数与那一格计数**没有**注册算子（那是票 04 的注册面）：表里那五行照样在、`kind` 那一列说清了
  它们是哪一类、算子面留空并声明了为什么。它们的行里已经带着票 04 需要的东西（类别 + 那三族读数的参数）。
* `dump_bones` 那一行没有算子面（见上）。
* `mise run bench` **没跑**：它守护的是"同一次跑内的两臂之差"（段比 / 量级一致 / 斜率），而这一票在会话
  动作那条路上只多了一次前置判定（亚微秒），不改那些差值的口径；记账那一相的重锚是票 05 的事。
  全量档也没跑（本票验收不要求）。

### 验收

```
mise run build            -> [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\sclr\build\mmdm.exe
mise run test --tier fast
[RESULT] passed 2420, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 397 cases (run them with: mise run test --tier full); self-test tier 260 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
```

（快档收集集 2406 → 2420，多出来的 14 条正是新模块那 14 条。）
另外两条（因为动了测试机器那两张表）：`mise run test --tier self-test --no-build` ⇒
`[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0`；`mise run portable-build` ⇒
`[OK]`（新单位在便携构建里也编得过）。

### tech lead 复核对账（独立于上面的自测）

* `mise run test --tier fast`（我自跑）：`passed 2420, failed 0, errored 0, skipped 0, unknown 0`。
* `--api-json` 与 main 逐字比：`session` 块 7014 字符**逐字节相同**、`control_port` 块解析后相同、
  `operators` 22 → 39（新增的正是 `edit_pose / export_baked_vmd / keypose / new_project / open_model /
  open_motion / open_project / redo / reset_physics / save_project / screenshot / select_bone /
  select_model / set_frame / set_preview / undo / window`），声明 `answer_carries_data` 的**恰好**这 17 条。
* 另用一段自己的脚本驱动新面：脚本入口里 `mmdm.invoke_operator('select_bone', index='1')` 拿回可下标的 `data`
  （`selected_bone=1`、骨名读出）；离屏下 `screenshot` 具名拒绝 `ContextRefusedError` / rc=2；`mmdm.exe -b` 里
  同一句具名拒绝 rc=2；`mmdm set_frame --frame 3` 是 rc=3「这个前端没有这条入口」。
* **bench 由我补跑**（这笔改在受那条契约守护的路上：`session_executor.cpp` 被重写）：`MMDM_TEST_LOAD='quiet: ...'`
  下 `mise run bench --no-build` ⇒ `[OK] bench`，8 items / 8 measured / 0 void / 0 invalid，99.1 s；读数在
  `build/bench-results/20261012T180345Z-bench.txt`（`premises = complete`，两枚 exe 的 sha256 印在 header 里）。
  两条契约读数是平的：`read_only_command_slope` 的斜率 1x→2x `-0.066 µs/key`、2x→4x `+0.033 µs/key`
  （`ceiling_us_per_key = 0.5`）；`edit_excess_over_digest_growth` 的超出量落在允许带内（`allowed 46.586 ms`）。

### 两个开口的决议（tech lead）

1. **内容级拒绝在算子面上报 rc=1 而不是 2**（你如实报上来的那条）：**收**，但不是本票的事 ⇒ 落成**票 10**
   （`10-the-answer-can-say-it-refused.md`，`Blocked by: 04, 05`、`Blocks: 08`）。它必须在旧面删掉之前落地，
   否则「拒绝必须能被判成什么都没做」这条不变量会随旧面一起消失；我实测到的两条读数写在那张票里。
2. **`dump_bones` 撞名**：本票这样留（注册面留空 + 表里声明）是对的，**不收**在本票；收口写在**票 06** 的
   Comments 里（旧面删掉之前必须有人收，两条候选路都写在那一份里）。我另核过：这一行**没有**被静默丢掉——
   `register_the_session_faces()` 注册不上会往 stderr 打 `[FAIL]`，而表里那一行的 `face_note` 把撞名**声明**
   出来了（不是运行时才发现）。
