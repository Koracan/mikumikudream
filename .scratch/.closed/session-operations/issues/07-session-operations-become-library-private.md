# 07: 会话操作成为库内私有

**What to build:** 会话操作（改编辑数据 / 选择 / 游标 / 撤销栈 / 预览 / 工程的那些）在会话库之外不可见：窗口、端口、脚本都够不到它们，只有算子实现与库自己够得到。这是把「窗口只许经算子」从纪律变成编译期事实的那一步。

**Blocked by:** 06

**Status:** done

- [x] 会话库之外的任何翻译单元都调不到会话操作（见证：故意加一处调用，构建必须红）
- [x] 外部仍够得到且**只剩**这些：构造、只读快照与读数、借条、问人、记账、视图状态、手势解释器（以及只读地拿到活时间轴与手柄对象）
- [x] 反证：把某条读面方法也藏起来，构建必须红 —— 证明「还剩什么」这份名单是准的，不是随手写的

## Comments

### 一、做了什么（第 1 条勾）

1. `src/session/app_session.h`：声明表里 `kind=Action` 的那**十八行**从公共面上搬到 `private:` 那一段
   （行序就是表里的行序），并在那一段的第一句写清切割线与**唯一一条边**：`friend struct SessionLibraryDoor;` ——
   这个类里唯一一处 `friend`。搬走的是：new_project / open_model / open_motion / open_project / save_project /
   export_baked_vmd / dump_bones / set_frame / select_bone / pick / select_model / edit_pose / keypose / undo / redo /
   set_preview / reset_physics / toggle_physics。留在公共面上的（同一份头里逐段写着它归哪一类）：构造、读数、借条、
   问人、记账九条、视图状态六条、手势解释器（`mouse_op`），以及只读地拿到活时间轴与手柄（`timeline_session()` /
   `gizmo()`）。
2. `src/session/session_action_door_internal.h`（新，内部头）：`SessionLibraryDoor` 把那十八个名字**原样**转一次手
   （自己不做判定、不碰一格数据、不记一行账）。它带 `#if !defined(MMDM_SESSION_LIBRARY) #error ...`，与那四份内部头同一
   形状，于是 tests/test_144 那条 glob 自动把它算进"每一个内部头都是一扇门"。
3. `src/session/session_rows.cpp`：十八个调用点改走那扇门（`SessionLibraryDoor::set_frame(session, frame)`），
   别的字节不动。它本来就是"声明表那一行的实现"，改完之后它也是**全仓唯一**一个调会话操作的地方。

**为什么门只有一处**：C++ 的 friend 只认类型，于是"只有声明表那一行的实现能调它们"这句话必然落成"只有一个类型是朋友"；
那个类型的**定义**住内部头（库外 include 编不过，诊断点名会话库与 include 这个动作），所以"谁能开这扇门"由那一条编译
命令行说，不由注释说。要再多一个够得到它们的地方，就得在 app_session.h 里再写一行 `friend` —— 那是审计时一眼看得见
的一行，而不是藏在某个 .cpp 里的一句私情。（没有选 `#if defined(MMDM_SESSION_LIBRARY)` 包住类体那一条路：那会让同
一个类在库里与库外有**两份定义**，成员一旦长出一格数据就是两份布局 —— 一处事实一处来源在这里就是类只有一份定义。）

### 二、会话库之外还剩什么（第 2 条勾，逐类点名）

| 类 | 名字（判据那张表把每一类各点一次，编得过就是读数） |
| --- | --- |
| 构造 | 构造函数本身、`set_profile`、`set_viewport_size`、`the_host_starts_the_session_in`、`use_the_host`、`open_request`（spec D：它归构造，不做算子） |
| 只读快照与读数 | `state` / `state_text` / `physics` / `selected_pose` / `view_camera` / `evidence` / `appearance` / `has_session` / `views` / `preview_cell` / `profile_choice` / `export_in_progress` / `session_account` / `front_end_record` / `last_write_back` / `carried_evidence` / `project_path` / `last_error` |
| 借条 | `borrow_interaction_context` |
| 问人 | `ask_the_user_for_a_path` |
| 记账（票 06 的九条） | `note_refusal` / `note_console` / `note_viewport_ledger` / `note_viewport_assembly` / `note_bone_pixel` / `note_help_usage` / `note_help_about` / `note_quit` / `note_playback` |
| 视图状态（票 06 的六条） | `orbit_view` / `pan_view` / `zoom_view` / `align_view` / `navigate_view` / `toggle_view` |
| 手势解释器 | `mouse_op`（切割线唯一的具名例外，spec A） |
| 活对象（只读地拿到） | `timeline_session()` / `gizmo()` |

**这份名单为什么正好是这些**（不是"我数了数剩下的"）：它就是删除法的那一份 —— 公共面上原来有五族东西，
(a) 声明表那十八行 → 会话操作，搬走；(b) 宿主面（构造 / 读数 / 借条 / 问人 / 记账 / 视图状态 / 手势 / 活对象）→ 留下。
没有任何一条落在两类之外：`refresh_after_edit` / `resident_world_beat` / `resident_loop_wanted` /
`carry_session_log` / `request_export_cancel` / `dialogs` 这些也在 (b) 里（它们是执行侧收尾、常驻那一拍、
结论带出来的那几笔、取消旗标与注入队列），只是不在票面点名的那八类里，所以没有进那张见证表 —— 见证表只判**每一类各点
一次**这件事，它不是"公共面全集"的判据（全集那一半由集合判据判：那十八行一个都不剩）。

### 三、判据

**新增 `tests/test_148_the_session_actions_are_the_library_private.py`**（快档 rest 组，12 条用例，一个块，实测 19.1 s）。
两个来源，各一份读法：**集合**读 `app_session.h` 的类体（访问说明符按花括号深度算，嵌套结构自己的 public/private 不算，
注释先剥掉），名字面读**声明表**（`test_124` 的 `parse_rows`，不另抄名单）；**够不够得到**问**编译器**（那份见证用会话库
自己那一条编译命令编，只去掉 `MMDM_SESSION_LIBRARY` —— t144 的 `LibraryCompile` / `compiler_environment` 是唯一实现，
vcvars 整个模块只跑一次）。

* 集合：那十八个名字**一个都不在公共面上**（红时点名那个方法），而且**都还在私有那一侧**（"不在公共面"不许靠把方法删掉
  成立）；正控是票面那八类每一条都还在公共面上（公共面读成空 / 名单读成空都是红）。
* 见证（负）：`tests/witness_outside_calls_a_session_action.cpp`（库外那句 `session_.set_frame(3);`）必须编不过，且诊断里
  **有那个方法名**与 `private`（只要求"编不过"不够：一个笔误也编不过）。
* 见证（正）：判据当场生成一份"库外够得到的每一类各点一次"的翻译单元（45 行 / 8 类），必须编得过。
* 射程写在模块头：它判**会话库之外**（src/session 以外 + 这两份见证），不判"界面层有没有私有能力"（票 09 / test_146），
  不判 include 根是否收窄（spec Out of Scope 6），也不判那十八行还在不在声明表里（test_124 / test_145）。

**改的两条**：`tests/test_146_the_window_paths_are_whitelisted.py` 少了第五类"反证开关"那一格（界面层直调会话保存）——
它的读数从 **31 处 / 5 类**变成 **30 处 / 4 类**（手势 2、构造 6、宿主面 12、记账 10）；`tests/test_130_quit_with_save_prompt.py`
删掉 `$MMDM_QUIT_SAVE_ENTRANCE=operator` 那一条反证（它要的那句直调现在写不出来），窗口冷启 9 → 8
（`tests/window_ledger.py` 的预算与理由同步）。**这不是顺手改**：不删这两处，构建就红（见第四节反证一）。

### 四、反证读数（每条都真跑一遍）

**反证一（真树注入）**：往 `src/gui/shell.cpp` 尾部加一句 `session_.set_frame(3);` ⇒ 构建红：

```
FAILED: [code=2] src/gui/CMakeFiles/mmdm_gui.dir/shell.cpp.obj
D:\Koracan\...\src\\gui\\shell.cpp(1503): error C2248: "mmdm::gui::AppSession::set_frame": 无法访问 private 成员(在"mmdm::gui::AppSession"类中声明)
```

（注入前 `shell.cpp` 是 1500 行 / sha256 前缀 7c3c2e98a05b3532，注入后 1504 行；从 HEAD 还原，sha256 前缀与行数逐字回到原样。）

**反证二（真树注入）**：把 `AppSession::state()` 那一行声明挪到私有那一边 ⇒ 构建红：

```
FAILED: [code=2] src/session/CMakeFiles/mmdm_session.dir/session_state_json.cpp.obj
D:\Koracan\...\src\\session\\session_state_json.cpp(14): error C2248: "mmdm::gui::AppSession::state": 无法访问 private 成员(在"mmdm::gui::AppSession"类中声明)
FAILED: [code=2] src/session/CMakeFiles/mmdm_session.dir/session_borrow.cpp.obj
D:\Koracan\...\src\\session\\session_borrow.cpp(45): error C2248: "mmdm::gui::AppSession::state": 无法访问 private 成员(在"mmdm::gui::AppSession"类中声明)
```

（还原后 `app_session.h` 的 sha256 前缀 5fac677c9d6fd996 与注入前逐字相同。顺带读到一件事：`state()` 在**库内**也有读
者（那份状态文档的序列化与借条），所以这一臂的第一次红先落在库里 —— 界面层那一片在 ninja 停下来之前还没轮到。）

**影子头两臂（判据自己每跑都跑，不靠人记）**：

* `set_frame` 在影子头里挪回公共那一边 ⇒ 同一个见证**编得过**，`access_problems()` 红并点名
  `set_frame compiles in a translation unit outside the session library`；对照臂（真头、同一条命令）仍然编不过。
* `state()` 在影子头里藏到私有那一边 ⇒ 那份"每一类各点一次"的见证**编不过**，且诊断里同时有 `state` 与 `private`；
  对照臂（真头）仍然编得过。

**纯函数那几臂（同一个判定函数喂坏输入必须红）**：`set_frame` 回到公共面 ⇒ `face_problems` 红并点名
`set_frame is on AppSession's public face (line N ...)`；`state` 藏起来 ⇒ `allowed_face_problems` 红并点名
`state is not on AppSession's public face any more`；空的 family / 空的公共面 / 空的私有面 / 一段没有 class AppSession
的正文 ⇒ 四条各自红；一段 C2065 诊断（编不过但一个字都没说"私有"）⇒ 红；一份"编得过"的读数 ⇒ 红。

### 五、顺手清掉的一处死数据

`AppOutcome` 的 `pick_attempted` / `pick_px` / `pick_py` 三格删掉了（票 04 留下的）。先全仓 grep 过：
只有 `app_session_edit.cpp` 的 `pick` 里那六处写，**零个读者**（探针那几行 `[PICK]` 自己打印的是 `GizmoOpResult` 那几格）。
删了三格声明 + 六处写，行为一个字节不动（全量快档全绿）。

### 六、验收计数

* `CMAKE_BUILD_PARALLEL_LEVEL=12 mise run build`：绿（两个 exe + 四个 C++ 器械）。
* `mise run test --no-build -j 12`（整个快档）：**cases=2950 passed=2950 failed=0 errored=0 skipped=0 unknown=0 => green**（技术负责人在这一棵树上自己跑的那一趟，`build/test-tmp/t07-verify.log`；原来的 agent 在收到这一格之前就断了，这一行由技术负责人补上并提交）。
* 新判据 `test_148` 单跑：**cases=12 passed=12**（19.1 s；打印 `[T148] the public face: 62 name(s); the private side: 49
  name(s); the session actions read out of the declaration table: 18` 与 `[T148] the allowed face that compiles from
  outside: construction (5), readings (18), borrow (1), ask (1), bookkeeping (9), view-state (7), gesture (2), live objects (2)`）。
* `test_146` + `test_148`：25 passed。`test_124 / 126 / 130 / 144（内部头）/ 145 / 147` 六块窄跑：104 passed。

### 七、要复核的判断

1. **切口的边界取"声明表里 kind=Action 的每一行"**，所以 `save_project` / `export_baked_vmd` / `dump_bones` 这三条
   **写文件**的动作也算会话操作、被搬走了。理由是票面那份定义（"编辑数据、选择、游标、撤销栈、预览、工程"）与"不手抄
   第二份名单"同时成立只有这一种切法：声明表是唯一写着"哪些是 Action"的地方。代价是 `session_executor.cpp` 的退出流程
   失去了 `$MMDM_QUIT_SAVE_ENTRANCE=operator` 那条反证（test_130 那一臂删了，冷启 9 → 8），它的作用由编译期那张见证接替。
   若复核认为"写文件的也算"，那要选的是另一条线（例如"只有 kind=Action 且 `creates_the_session == false`"），它会放过其中几条。
2. **门是一个被 friend 的 `struct SessionLibraryDoor`**（18 条一行一条的转发），不是"每个动作一个 public 包装"。
   代价：库里多一份机械转发（75 行），加一条会话操作要动三处（表里一行 / 私有面一行 / 门里一条）—— 少一处都编不过。
   另一条被否决的路是 `#if defined(MMDM_SESSION_LIBRARY)` 包住类体（零改动，但要两份类定义，见第一节末）。
3. **`state()` 在库内也有读者**（状态文档的序列化、借条）。所以"读面"不是"只有外面在用的东西"，本票没有因此把它搬到
   门后 —— 门只给会话操作用。
4. **`test_146` 的第五类整个消失了**（"反证开关"）。这一类的消失不是收口没做完，而是那一句直调**写不出来**了；
   同一个坏形现在由 `test_148` 的两臂见证（影子头把声明挪回公共面 ⇒ 编得过 ⇒ 红）来判，而不是靠一次运行时注入。

### 八、不在这一票里的（照 spec 的 Out of Scope，各记一行）

* 手势那条路与"视口/时间轴面板直连活时间轴 / 手柄对象"仍旧直连（那是实时预览的骨架，spec Out of Scope 1、2）；
* 前端记录搬家、入口参数组与声明表的名字重叠、`pixel_of` 挪游标那个缺陷、公共头视图（include 根收窄）、
  "编辑后收尾"两个施行者 —— 都没有动；
* `mmdm.api` 的号没动（涨号归票 11）。本票的产品可见字节不变：那十八个算子面一个字都没变，改的只是"谁够得到"。
