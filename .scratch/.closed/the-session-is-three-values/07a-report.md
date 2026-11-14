# 07a 报告：装载器（new_project / open_session / open_project）

分支 `stageii/07a-the-loaders`，基线 `2c91183e`。一个提交：装载器这一族、器械的工程往返（含二次往返与 pin 的往返）、存盘那一侧的同一件事、进度表与这份报告。最终 sha 见回报。

## 一、三条的签名与答案

新文件 `src/operators_next/loaders_family.cpp` 与 `loaders_family.h`。三条都是五形参那种（末尾 `State &`）：

```cpp
AnswerWith<EditData> the_new_project(const Params &, const EditData &edit, const session::View &,
                                     const session::EditStack &, State &state);
AnswerWith<EditData> the_session_this_call_names(const Params &params, const EditData &edit, const session::View &,
                                                 const session::EditStack &, State &state);
AnswerWith<EditData> the_project_this_call_names(const Params &params, const EditData &edit, const session::View &,
                                                 const session::EditStack &, State &state);
```

答案的形状一样：`reading.shape = Text`、一句英文散文、`log` 一行；载荷只有一格 `edit()`，视图与编辑史原样移过去。三个名字注册成 `new_project`（Visible）、`open_session`（Internal）、`open_project`（Visible），参数表：`new_project` 无参数，`open_session` 五个，`open_project` 一个必填 `path`。

每一份值是什么：

- `new_project`：一份空文档（0 份模型、0 个镜头键、时间轴在 0、重力是默认那一格、两格结尾记录都是 0），只带走**这一跑自己的物理形状**（`session` 三格：档位名、子步数、步进开关）。其余每一格都是新文档自己的（对象表、四个不认识段、宽高比都取空文档的缺省）。
- `open_session`：空文档 + `TimelineValue(start, kTimelineFPS, 命名了 end, end)` + 这一跑的物理形状与宽高比，外加两格结尾记录：站着的末尾（命名了 `end` 就是它，否则是起点）与键够到的末尾（空会话就是起点）。调用没点名的格子取空文档的缺省（`profile` 是文档自己的 `stable`、`substeps` 是文档自己的 2、`camera_aspect` 是视图口缺省的 1.6）。`profile=none` 落成"步进器关 + 档位名还是默认那个"（沿用旧树那条拼法），其余档位名先过 `resolve_physics_profile`：解析不了、或 `substeps` 不在该档允许的集合里，就拒绝。
- `open_project`：`project_read` 之后把文件读成一份值：文件自己的起始帧与 fps 先进时间轴，重力/对象表/视口/会话三格/四个不认识段/format 照抄，文件带镜头键时写一条 `CameraTrackValue`（来源 `project(<路径>)`，与旧树同一句），每一份模型走 `add_a_model`（带着文件里那个号；记录里的 `source_path` 是引用解析之后的绝对路径；动作走 `the_value_of_a_loaded_motion`；图带着文件里的字节与来源）。**文件点名的每一个模型引用都要读通**（经算子层的资产缓存解析）；有一条读不通就整份拒绝，不拿"能读的那几份"降级场景。末尾与 pin 见第四节。

## 二、写面与纯度

```cpp
static_assert(writes_of_the_implementation<decltype(&the_new_project)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_session_this_call_names)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_project_this_call_names)> == Writes{true, false, false});

static_assert(touches_the_state_of_the_implementation<decltype(&the_new_project)>);
static_assert(touches_the_state_of_the_implementation<decltype(&the_session_this_call_names)>);
static_assert(touches_the_state_of_the_implementation<decltype(&the_project_this_call_names)>);
```

判据（用户裁决 + 这一票的补充）：`State &` 标记的是"这笔调用写本层的状态（存盘点、工程路径、导出表）"。读盘本身不必因此变不纯——答案只由参数与三份值决定，存储里的缓存只改代价、不改字节。所以 `open_motion`/`open_camera` 那种只读文件、只写编辑数据的是纯的；这三条要写 `State` 的格子，所以收 `State &`。`open_project` 读文件、并把点名的 `.pmx` 解析进资产缓存，这两件事都不改答案里的一个字节：把派生存储删掉，同一份文件读出来的身份逐字相同。

## 三、路径与存盘点谁写

新树里写这两格的只有四处（`git grep --untracked -n 'state.project_path\|save_point.identity =' -- src/operators_next`）：`save_project` 两格、本族的 `new_project`（清路径 + 存盘点 = 新值）、`open_session`（同前）、`open_project`（路径 = 这个文件 + 存盘点 = 读出来的值）。`state` 那条读数只读它们，`dirty` 仍是"编辑数据身份 ≠ 存盘点身份"。

拒绝时这三条**一格都不写**：任何一处提前返回之前都没有碰 `State`。拒绝是那一步答案自己的（`ok=false`、`refused=true`、`refusal` 一句，"上一次被拒"没有第二个家）。

## 四、pin 与两格结尾记录

文件里跟时间轴末尾有关的只有两格：`timeline.end` 与 `timeline.end_live`。这一票给它们定下的意思是：

- `end`：**这份文档站着的末尾**（pin 住的时候就是钉在的那一帧）；
- `end_live`：**它的键够到的末尾**（镜头轨与每份动作最后一个键的最大值，且不早于起点）。

于是两格相等 **当且仅当**末尾是跟着键算出来的；不相等 **当且仅当**这份文档把末尾钉住了，钉在 `end`。读回来：`end_pinned = (end != end_live)`、`pinned_end = end`（没钉住时 `pinned_end` 取键够到的那个末尾）。两格都用到，没有丢一格，也没有往文件里加第三格。

存盘那一侧（`save_project`，同一件事的另一半）改成写这两格的**真值**而不是抄回读到的旧值：

```cpp
doc.end_record = the_timeline_end(edit);     // 站着的末尾：钉住就是钉住的那一帧
doc.end_live = the_live_end_of(edit);        // 键够到的末尾
```

`the_live_end_of` 是这一票在 `values.h/.cpp` 里新加的那半个算术（`the_timeline_end` 现在由它和 pin 一格拼出来，写法只有一处）。

读的时候两格还会被**归一**成"一次存盘会写的那两个数"：站着的末尾 `pinned ? end : live`、键够到的末尾 `live`。这样"打开 → 存盘 → 再打开"落在同一份值上：第二次存出来的字节与第一次逐字相同（第六节第 5 行），第二次打开的身份与第一次相同（第 6 行）。

为什么不是"读进来一律置真、钉在 `end_record`"（这是审阅时先提出、随后被这一票的证据推翻的一条）：旧树里 `request.end_pinned = true` 只出现在 **open_session 的请求构造**里（`src/operators/session_open_operator.cpp:39-41`，在 `if (param_named(params, "end"))` 里面），而 `open_project` 走的是 `AppSession::open_project` → `load_project`（`src/session/app_session_load.cpp:92-105`），那里的 `TimelineRequest` 是 `end_frame = -1`、`end_pinned` 保持缺省的 false。旧树装载一份工程**不钉**；产品里看到的末尾是 `live.timeline_end()`（`src/session/readings.cpp:111`），也就是跟着键算出来的那个。而 `end_record` 在旧树里是一个只进不出的见证（存盘抄回读到的值），从空会话出生的工程它一直是 0：一律置真会把这种工程的末尾钉在 0，一份 200 帧的动作打开就只剩一帧。所以 pin 与否由那两格的关系回答，不由"是不是从文件来的"回答。

仍然认下的一条已知限制，如实记（并写进了规格的一节）：

- 钉在**恰好等于键够到的末尾**上时，两格相等，读回来是"没钉住"：末尾一样（同一帧），只有 `end_pinned` 那一格从真变成假，身份因此不同。两个数说不出"钉住的正是键的末尾"。这是格式的表达力限制，不是缺陷：文件只有这两格，加第三格就改了字节，而那一格在真实资产里从不带来不同的末尾。规格里那一节叫「文件里那两格说不出的事」。

## 五、因为你而死的那个格子：`state` 的 `load_end`

两格一改定义，`state` 读数里的 `load_end` 就与 `end_frame` 永远是同一个数（前者读 `project().end_record()`，而它现在就是"站着的末尾"）。同一张票删掉，不记成下一张的账：

- `state_family.cpp`：不再写 `state.load_end_frame`（旧树 `AppState` 的那个字段由旧产品自己的读数填，新层不碰它）；
- `reading_text.cpp`：不再把那一格填进 `SessionStateCells`，并在序列化之后把它从文本里剪掉——**旧树那张格子表还写着它**（`session_state.cpp:258`，旧产品的 `state` 仍打这一格），而旧树一行不许动。这一处 `without_the_load_end_cell` 是那条边界上的删除，不是兼容口。
- 算子数不变（仍 73），只是那一格没了。

### 剪的这一刀不许悄悄失效

第一次写的剪法假设了三件事：`load_end` 前面一定有个逗号、后面一定有 `,` 或 `}`、旧序列化器的键序不变。任何一条变了，它就静默 no-op，`state` 又开始打一个死格，而没有东西会红。现在这一刀**要么切干净、要么把原文原样交回去**，交付物因此固定：

- 入口：不是以 `{` 开头、以 `}` 结尾的一个对象，就原样返回；
- 找不到 `"load_end":` 就原样返回（那是它已经没了，正常）；
- 找得到、但找不到结束符，或切完还含 `load_end`，也原样返回——**不返回切了一半的东西**；
- `the_state_text` 里那个 `pop_back()` 同理：不是 `}` 就不 pop，也不追加 `save_point`，把那个文本原样交出去。

显式失败选的是"原样返回 + 器械那条断言红"，不是 `assert`。理由有两条，都是这台机器上的读数：这一跑的构建是 Release，`-DNDEBUG` 在编译行上（`build/CMakeCache.txt:49`），`assert` 会展开成空——那正好是这次要消灭的那种沉默；而且 `src/` 里 `assert(` 一处都没有（`git grep` 零匹配）。器械跑的是产品一样的 Release 二进制，它那三条断言在任何构建里都还在。

器械加了 `check_the_state_cells`（两处 `state` 读数之后各调一次）：答案是一个对象（首 `{` 尾 `}`）、不含 `"load_end"`、含有这一层追加的 `"save_point"`。红绿各一次：

```
# 帮手短路成 return text; 的那一跑
state-cells-shape one_object=yes no_load_end=no save_point=yes
[FAIL] the state answer names no load_end cell
instrument done steps=56 failures=2   (exit 2)

# 恢复之后的那一跑
state-cells-shape one_object=yes no_load_end=yes save_point=yes
instrument done steps=56 failures=0   (exit 0)
```

票面的账记在 `.scratch/the-session-is-three-values/issues/10-the-front-ends-move-to-the-new-layers.md` 的清单里：把 `state` 的格子表搬进新层时，`load_end`（旧表那一行、`SessionStateCells::load_end`、`AppState::load_end_frame`）与 `without_the_load_end_cell` 一起删。

## 六、往返怎么证

器械 `tests/the_shadow_tree_runs.cpp` 加了一段工程往返（只增不删）：`new_project` → `save_project` 写 `build/tmp/07a/round-trip.mmdm` → `open_project` 读回来 → 再存一次（字节对照）→ 再读一次（身份对照）→ `state` → `evidence` → 一份钉住的会话同样走一趟 → 从盘上伪造一份不是工程的文件（反证）→ 删掉临时文件。器械也把 `save_project` 那一族与装载器那一族注册上（此前只注册 state / rows / rig 三族）。

`./build/shadow_tree_runs.exe`，`steps=56 failures=0`：

```
step=32 opened-session-cells start=10 end_pinned=yes pinned_end=20 physics=no substeps=2 aspect=1.5 project_path=(cleared)
step=34 project-round-trip when=new identity=0272465493950cd3a12dc782d83a92a8d2b1af8fb389edced2a8c99321e39aa3 models=0 camera_keys=0
step=36 project-round-trip when=saved path=build/tmp/07a/round-trip.mmdm bytes=413 sha256=e86e667a4e995814b86c14aabc19e2724f8be9021b35e642e2b56b01fb33fc7c
step=38 project-round-trip when=opened identity=0272465493950cd3a12dc782d83a92a8d2b1af8fb389edced2a8c99321e39aa3 same=yes
step=41 project-round-trip when=saved-again path=build/tmp/07a/round-trip.mmdm bytes=413 sha256=e86e667a4e995814b86c14aabc19e2724f8be9021b35e642e2b56b01fb33fc7c same-bytes=yes
step=43 project-round-trip when=opened-again identity=0272465493950cd3a12dc782d83a92a8d2b1af8fb389edced2a8c99321e39aa3 same=yes
step=45 state-cells when=after-load save_point=0272465493950cd3a12dc782d83a92a8d2b1af8fb389edced2a8c99321e39aa3 project_path=build/tmp/07a/round-trip.mmdm dirty=no
step=47 evidence-cells when=after-load refused=yes says-no-current-model=yes
step=51 pinned-round-trip start=10 end_pinned=yes pinned_end=20 same=yes
step=53 project-round-trip when=refused refused=yes same=yes
step=54 project-round-trip when=cleaned path=build/tmp/07a/round-trip.mmdm gone=yes
```

读这几行：

- 第 3 行是"身份逐字相同"：第 1 步造出来的空工程与同一份字节读回来的值，两个 64 位十六进制逐字相同（`same=yes`）。第 2 行的 413 字节与 sha256 来自答案自己的 `outputs`，不是器械另算的。
- 第 5、6 行是"打开再存不改变语义"：把读回来的值再存一次，写出的字节与第一次**逐字相同**（`same-bytes=yes`，sha256 同一串）；再读一次，身份与第一次打开**逐字相同**（`same=yes`）。
- 第 7、8 行是 `state` 与 `evidence`：路径就是刚写的那个文件、`dirty=no`；`evidence` 仍拒绝，理由是"nobody named a model and this scene has no current model"——空工程没有模型，不是没有装载器。
- 第 9 行是 pin：`open_session(start=10, end=20)` 那份值存盘再读回来，起点 10、`end_pinned=yes`、`pinned_end=20`，身份与存盘前逐字相同。这一行就是第四节那套两格写法的验收。
- 第 10 行是反证：往盘上写一份不是工程的文件，`open_project` 拒绝，且**编辑数据逐格没动**——拒绝不可能把已经打开的文档换成空的一份。
- 第 1 行是 `open_session` 点名的格子逐个念出来；`project_path=(cleared)` 是"打开一份会话把工程路径清掉"那条。

为什么身份会相等（这一票唯一值得写下来的推理）：`EditData` 的身份由四样算（模型表、顺序、镜头轨、`project`），`ProjectValue` 的身份由时间轴四格、号池游标、重力、对象表、`viewport.unknown`、会话三格与它的不认识段、四个不认识段、两格结尾记录算（`format`、`camera_aspect`、`viewport.frame` 不进身份）。文件把这些格子都写下来、又都读回来；号池游标不在文件里，但两条路推出来的数目一样（空文档是 0；有模型时两路都是"最大号"，`add_a_model` 会把游标抬到号上）。pin 那一格靠第四节的两格关系推回来，读的时候两格归一成"一次存盘会写的那两个数"，于是存盘是它自己的不动点。

格子表（器械第 1 步那一行，`state` 的答案现在就是这些格，算子数仍 73）：

```
surface has_model has_motion frame cursor start_frame end_frame undo_depth undo_cursor edit_identity
history_cell_identity selected_bone selected_bone_name instances model_order selected_bones
selected_morphs selected_morph selected_camera view_attached bones from_project project_path profile
profile_origin substeps step_seconds gravity physics preview dirty render_device gesture_bones
candidate_poses gesture_morphs candidate_morphs save_point
```

（旧产品的 `state` 里还有一格 `load_end`；那是旧树那张表的事，这一票不动旧树。）

## 七、与票面的四处不同（每处都有据）

1. `open_session` 只收五个参数（`profile`、`start`、`end`、`substeps`、`camera_aspect`），不是旧树那九个。`preview` 是视图的格子，`frame_cache` 与 `time_base` 是这一跑自己的格子，`ik_graph` 是"装模型时按骨名对账"那一格的输入——四个在**空工程这份值里没有家**。把没有家的参数收进来，就是收一个落不下去的声明；这一票的写面是 `AnswerWith<EditData>`（票面那张表），视图与跑的方式都不在写面上。它们的去处写在第十一节。
2. `new_project` 带走这一跑的物理形状（三格），不是纯粹的缺省。旧树的新建工程用"这一跑已经站着的那一份"（在跑里新建的工程保留档位、子步、步进开关），这三格在值里恰好有家，所以照旧。
3. 拒绝时答案的格子里装的是**进来时那一份值**。`AnswerWith<EditData>` 的实现只有一种返回类型，而落地不会跳过答案写过的格子；于是"拒绝且什么都不改"的唯一写法是把原来那份值原样交回去（同一份持久结构，落地之后再取出，身份不变，一次撤销步都不会多）。
4. 三个调用都不碰视图与编辑史。旧树的装载会重建视图（游标、选择）并把撤销史从头开始；这一票的写面只有编辑数据，所以视图与史原样移过去（第 4 行就是这条的读数：`view_identity` 与 `history_cell` 与装载前逐字相同）。谁来重置史是 08 的事（作用域收尾推一次检查点），谁来重置视图是 06 的事。

## 八、动了哪几个文件

- `src/operators_next/loaders_family.cpp`（新）、`loaders_family.h`（新）。
- `tests/the_shadow_tree_runs.cpp`：只增不删。
- `src/operators_next/writing_family.cpp`：`save_project` 写两格结尾记录的那两行 + 同一句报数的措辞（第四节的"同一件事的另一半"，审阅时点名允许）。
- **热点文件 `values.h`**：第 18-21 行，新增 `the_live_end_of` 的声明与三行注释（键够到的末尾；它和 pin 一格拼出时间轴的末尾）。
- **热点文件 `values.cpp`**：`the_live_end_of` 的函数体（4 行，从原来的 `the_timeline_end` 里原样搬出来），`the_timeline_end` 改成一行 `end_pinned ? pinned_end : the_live_end_of(edit)`——两处算术只剩一处。
- `src/operators_next/state_family.cpp`：删掉写 `state.load_end_frame` 的那一行（第五节）。
- `src/operators_next/reading_text.cpp`：不再把那一格填进 `SessionStateCells`，并加了 `without_the_load_end_cell` 把旧序列化器打出的那一格从文本里剪掉（第五节，含为什么只能这样做）。
- `.scratch/the-session-is-three-values/spec.md`：新增一节「文件里那两格说不出的事」。
- `.scratch/the-session-is-three-values/issues/10-the-front-ends-move-to-the-new-layers.md`：清单里加了一条——`state` 的格子表搬进新层时，`load_end` 与 `without_the_load_end_cell` 一起删。
- `.scratch/the-session-is-three-values/progress.md`（23→26、50→47）与本报告。

`reading_text.h`、`derived_store.h` 一行都没动。旧树一行未动。新层里没有 `WritingContext`/`ReadingContext`/`LandTheEdit`/`__TO_REMOVE`/`SessionLender`，没有 `next` 后缀的类型或函数名，没有 TODO 与欠账注释；字符串字面量全英文。

## 九、注释（逐条理由）

`loaders_family.cpp` 十一处（含函数体里那两处）、`values.h` 一处、`writing_family.cpp` 一处、器械四处。每一处都是"从这一行看不出为什么必须这样"：

1. 文件头两个常量上：`"none"` 与 `"project"` 这两句拼法的家在旧会话头里，那里同时声明着新层要换掉的那个会话类；写在这里是这一票唯一的重复事实，理由必须留在原地。
2. `the_empty_project_of_this_run`：说清"只有物理形状跟着这一跑走，其余是新文档自己的"。
3. `the_shape_this_call_names`：说清"没点名的格子取空文档的缺省"，以及为什么在这里读档位。
4. `the_project_with_its_ends`：说清这两格是"存盘写、读盘读回来"的那一对，所以三条调用都要写它们。
5. `the_document_a_project_file_holds` 的入口：说清"每一条引用都要读通，读不通就整份拒绝"以及为什么。
6. 同函数里 `pinned` 上面那三行：说清两格各自是什么意思、以及"相等 ⟺ 跟着键走、不相等 ⟺ 钉住并在第一格里"——第四节的整套推理，代码本身只有一行比较。
7. 同函数里起始帧那两行：说清"起始帧先落进时间轴，末尾等所有键到齐再定"（否则 `the_live_end_of` 会拿缺省的起点 0 去比）。
8. 同函数末尾：说清"末尾等键到齐才定；文件钉住时用文件那个，否则用键够到的"。
9. `the_load_refused`：说清"落地跳不过答案写过的格子"，所以拒绝要把原值交回去——下一次改动最容易改坏的一处。
10. `static_assert` 那两行上：与其余六族同一句话、同一条理由（写面与纯度是从实现的签名读出来的）。
11. `writing_family.cpp` 存盘那三行：说清两格各自是什么意思、以及"钉住的末尾就是靠这一点穿过文件的"——改掉"抄回旧值"之后必须留下的那句。
12. `values.h` 那一行声明上的三行：说清"键够到的末尾"与"时间轴立着的末尾"是两件事。
13. `reading_text.cpp` 的 `without_the_load_end_cell` 七行：说清这一格为什么在这里剪掉（旧序列化器还写着它、旧树不许动），以及**这一刀为什么只允许"切干净或原样交回"、为什么不用 `assert`**（Release 的 `-DNDEBUG` 会把它变成空，正是要消灭的沉默）——三行代码里没有一处看得出这两条。
14. 器械四处：往返那一段为什么这么判（含二次往返）；`open_session` 那一段判的是"点名的格子落在文档自己的格子里"；pin 那一段为什么必须走一趟文件；反证那一段为什么必须从盘上伪造。

## 十、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；新层四个目标（`session_next`/`operators_next`/`host_next`/器械）重编后 `warning` 行 0 条。全档里仅有的两条 warning 是旧树 `core/persistent_key_map.h:91`，基线提交上就在，这个文件未改 |
| 1 | `mise run lint` | exit 0 |
| 2 | 注册行与自证 | 见第一节与第二节 |
| 3 | `./build/shadow_tree_runs.exe` | exit 0，`steps=56 failures=0`，读数见第六节；`state` 的格子表与那三条形状断言（`one_object=yes no_load_end=yes save_point=yes`，两处各一次）见第五节，红绿各一次也在那里 |
| 4 | `git diff --stat 2c91183e -- src/session src/gui src/cli src/operators src/core src/control` | 空（零行） |
| 5 | `./build/mmdm.exe --api-json` / `sha256sum build/mmdm.exe build/mmdm_gui.exe` | 73 条；`bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`，与 15 报告记下的基线两条逐字相同；两个 exe 这一票没有被重链 |
| 6 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`dirty=no`，exe 的 sha256 与第 5 条同一条 |
| 7 | 本文件 | — |

## 十一、下一票接点

- **07（add_model）先接这一条**：装载器里"读一份工程里的模型"那一段（绑定引用的 `.pmx`、动作、图、号）**还没有被器械走到**——新层今天没有任何一条调用能把一份模型放进值里，所以带模型的工程文件只可能来自这棵树之外。`add_model` 落地时用同一段路（`asset_key_of` + 资产缓存 + `add_a_model` + `ModelRecord`），并把它作为第一次真正跑那种工程；那一票应当顺手在器械里补一份**带模型**的往返，那也顺便验证第四节那两格在有键的文档上的不动点。
- **06（视图写）**：工程文件里的 `viewport.frame` 是游标该站的那一帧，`preview` 是视图那一格。这三条装载器都不写视图，所以"打开之后站在哪"由视图那一票（或前端）说。`open_session` 少掉的 `preview` 也在这里接。
- **08（史）**：旧的装载把撤销史从头开始；这一层这条写在作用域收尾那一次检查点里，接口是 `OperatorDoor` 的监听者。三条装载器都不写史。
- **10（前端搬家与接口表）**：`open_session` 的参数表从九格变成五格；`frame_cache` 与 `time_base` 是跑的方式，它们没有进三份值，也不再进 `State`——前端搬家时要么成为前端自己的格子，要么成为一条读数，不能回到 `State` 里。另外，`state` 那张格子表搬进新层时，`load_end` 与 `without_the_load_end_cell` 一起删（已记进那张票的清单）。

## 提交

一个提交：装载器这一族、器械的工程往返（含二次往返、pin 的往返与反证）、存盘那一侧写两格结尾记录、进度表与这份报告。最终 sha 见回报。
