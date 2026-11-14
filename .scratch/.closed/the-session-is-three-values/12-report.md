# 12 报告：影子树跑一次

分支 `stageii/12-the-shadow-tree-runs`，基线 `36d14122`；合进 main 之后另开 `stageii/12b-the-instrument-follows-the-view`（基线 `574547c6`）修合并断掉的那一处：main 上手势已经并进 `View`，器械原来手数形参的造视图写法编不过，现在改走视图自己的写门 `session::write_the_cursor`。一支 exe，链 `mmdm_host_next`／`mmdm_operators_next`／`mmdm_session_next`，把新层今天有的那部分真跑一遍。工具票，不是判据：它不进任何档，没有一条 Python 读它的行。

## 一、器械跑了什么

源码 `tests/the_shadow_tree_runs.cpp`（不是 `test_NNN_*`：那个前缀在本仓意味着判据，这是一支工具器械），目标 `shadow_tree_runs` 写在 `src/host_next/CMakeLists.txt`。为什么不在 `src/operators_next/CMakeLists.txt`：顶层最后才 `add_subdirectory(src/host_next)`，写在下面那两层时 `mmdm_host_next` 还不是一个 target，`target_link_libraries` 会把它当成盘上一个库文件名。它是一支 exe，不是一条层边——没有任何层链它。

它按顺序做六件事：

1. 把 `operators::the_state()` 的存盘点写成 32 个 0x12、工程路径写成 `instrument/project.mmdm`，然后 `register_the_state_family()`。今天没有任何产品入口装这四条读数，器械自己装。
2. 造一份会话：`session::Session(EditData(), View(), EditStack())`（空工程）；`host::SessionHost` 按值持有它。
3. 在一条脚本作用域（`OperatorDoor::Scope`）里按名字调四条读数：`state`、`phases`、`appearance`、`evidence`。每条一行：名字、形状、口怎么判的、拒绝理由、答案自己的文本；这一条的几个关键格（`state` 的 `save_point`／`project_path`／`dirty`，`appearance` 的 `view_key`／`frame`）各占一行 `state-cells`／`appearance-cells`。
4. 注册一条临时的写视图算子 `instrument_move_the_cursor`（返回 `AnswerTheView`，把游标加一交给视图自己的写门 `session::write_the_cursor`），打印注册表从它的返回类型算出来的写面，然后走一次落地：落地前后各一行视图／编辑数据／撤销史的身份。落地之后再读一次 `appearance`。
5. 把派生存储的两条已知量（`held_bytes`、`budget_bytes`、笔记本条数）在作用域收尾前后各打印一次。预算设成"塞笔记本之前那个空存储的字节数"，再往笔记本塞两条，于是收尾那一次 `settle()` 有东西可丢。
6. 退码：13 步全绿 0；任何一步自报失败 2，失败那一步的读数已经在它前面的行里。

## 二、看到什么

命令与读数：

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；器械 `build/shadow_tree_runs.exe`。另：`cmake --build build --target shadow_tree_runs` 只重编这一支、exit 0（`Building CXX object … the_shadow_tree_runs.cpp.obj` + `Linking CXX executable shadow_tree_runs.exe`）。裸 shell 里直接跑那条会挂在 `LNK1181: 无法打开输入文件 kernel32.lib`——链接器要 `LIB`，那一格由 `mise run build` 的环境给（照 `tools/cmake_driver.py` 的 `lib_dirs()` 导出即可） |
| 2 | `build/shadow_tree_runs.exe` | exit 0，13 步、0 失败；完整输出见下 |
| 3 | `git diff --stat` | 相对 main 的那一笔：器械源码与这份报告两处，产品一行没动。整票相对基线 `36d14122`：`src/host_next/CMakeLists.txt` +10 行、`tests/the_shadow_tree_runs.cpp` 新增（`git diff` 不看新文件）。旧树那几片全空：`git diff --stat -- src/session src/gui src/cli src/operators src/core src/control tests` 零行；档位登记表（`tests/run_all_collect.py`、`tests/window_ledger.py`、`tests/run_all*.py`）一个字节没动 |
| 4 | `mise run lint` | exit 0 |
| 5 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`stale=no`，结果文件 `build/test-results/20261112T151654Z-fast-j4.txt`（HEAD `574547c6`，`build/mmdm.exe` sha256 `bea4586b…6859`；main 走过之后产品的字节不再是旧基线那一条，这一笔没有碰任何产品文件） |
| 6 | 反证（退码 2） | 把源码复制到 `build/test-tmp/`，只把判据这一侧的那一句期望改成 `"forged-elsewhere"`，用同一套编译与链接命令编出第二支 exe 跑：`[FAIL] the state answer carries the project path this run wrote`、`instrument done steps=13 failures=1`、exit 2（这一条在并进 main 之后重跑过，结论一样）。树里没有留开关，跑完把现场删掉 |

完整机读输出（这是原件；`phases` 那一行的 `ms` 是墙钟，换一次跑会变，别的那几格不变）：

```
instrument: one session, one host, four readings, one landing and one settle, on the new layers
registry names=appearance,evidence,phases,state
[ ok ] the registry holds 'state'
session view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0
[ ok ] the session this run made holds no model
[ ok ] the registry took the temporary view-writing operator
[ ok ] the temporary operator is in the registry by name
face name=instrument_move_the_cursor document=no view=yes history=no
[ ok ] the face was read off the answer's own type: it writes the view and nothing else
step=1 reading name=state shape=State door=ok ok=yes refused=no refusal="-" text={"surface":"","has_model":false,"has_motion":false,"frame":-1,"cursor":-1,"start_frame":0,"end_frame":0,"load_end":0,"undo_depth":0,"undo_cursor":0,"edit_identity":"dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511","history_cell_identity":"dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511","selected_bone":-1,"selected_bone_name":"","instances":0,"model_order":[],"selected_bones":[],"selected_morphs":[],"selected_morph":"","selected_camera":false,"view_attached":false,"bones":0,"from_project":false,"project_path":"instrument/project.mmdm","profile":"stable","profile_origin":"exe-relative-profiles","substeps":2,"step_seconds":0.0166666667,"gravity":[0,-98,0],"physics":true,"preview":"export","dirty":true,"render_device":"","gesture_bones":[],"candidate_poses":0,"gesture_morphs":[],"candidate_morphs":0,"save_point":"1212121212121212121212121212121212121212121212121212121212121212"}
[ ok ] the door ran 'state'
step=2 state-cells save_point=1212121212121212121212121212121212121212121212121212121212121212 project_path=instrument/project.mmdm dirty=yes
[ ok ] the state answer carries the save point this run wrote
[ ok ] the state answer carries the project path this run wrote
[ ok ] the state answer says the value moved since that save point
step=3 reading name=phases shape=Text door=ok ok=yes refused=no refusal="-" text={"edit_digest":{"calls":0,"ms":0},"motion_encode":{"calls":0,"ms":0},"viewport_assembly":{"calls":0,"ms":0},"evaluation_replay":{"calls":0,"ms":0},"state":{"calls":1,"ms":0.3069},"row_model":{"calls":0,"ms":0},"outline_and_live_range":{"calls":0,"ms":0},"real_time_world_advance":{"calls":0,"ms":0},"viewport_beat_skipped":{"calls":0,"ms":0},"viewport_beat_hand_over":{"calls":0,"ms":0},"viewport_beat_upload_and_draw":{"calls":0,"ms":0}}
[ ok ] the door ran 'phases'
step=4 reading name=appearance shape=Appearance door=ok ok=yes refused=no refusal="-" text={"frame":0,"edit_identity":"dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511","view_key":"75371804b6576b5e4b66d9ab612e3b6b6d76d8999e7e6989b6a984dd6285de08","pose_sha256":"","physics_advanced":false}
[ ok ] the door ran 'appearance'
step=5 appearance-cells when=before view_key=75371804b6576b5e4b66d9ab612e3b6b6d76d8999e7e6989b6a984dd6285de08 frame=0
step=6 reading name=evidence shape=Evidence door=operator-failed ok=no refused=yes refusal="evidence: refusing: nobody named a model and this scene has no current model (it holds 0 model instance(s): (none)); nothing was read" text={"model":0,"model_identity":"","bones":0,"product_ok":false,"product_bytes":0,"product_sha256":"","bone_keys":0,"morph_keys":0,"camera_keys":0,"problem":""}
[ ok ] the door ran 'evidence'
step=7 landing when=before view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511
step=8 reading name=instrument_move_the_cursor shape=None door=ok ok=yes refused=no refusal="-" text=
[ ok ] the door ran 'instrument_move_the_cursor'
step=9 landing when=after view_identity=b40ed4154a09133bb8b070bb7dabc45c4dd0c81cfcb82fd3c5efb37b7beb87d8 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511
[ ok ] the door erased the written face after the landing
[ ok ] the landing replaced the view cell it wrote
[ ok ] the landing moved the edit data over unwritten
[ ok ] the landing moved the history over unwritten
step=10 reading name=appearance shape=Appearance door=ok ok=yes refused=no refusal="-" text={"frame":0,"edit_identity":"dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511","view_key":"c91b802429caad29ccd900436f5e7f7a1d8f3ea00a01610d168c0b7c8b71b207","pose_sha256":"","physics_advanced":false}
[ ok ] the door ran 'appearance'
step=11 appearance-cells when=after view_key=c91b802429caad29ccd900436f5e7f7a1d8f3ea00a01610d168c0b7c8b71b207 frame=0
[ ok ] the second appearance reading answers the view the landing wrote
[ ok ] the second appearance reading is not the first one
step=12 store when=before held_bytes=1686 budget_bytes=1334 frames=2
[ ok ] the store holds more than its budget before the scope closes
[ ok ] the store's notebook holds the two entries this run noted
step=13 store when=after held_bytes=1334 budget_bytes=1334 frames=0
[ ok ] the outermost close dropped the notebook entries
[ ok ] the outermost close settled the store to its budget
instrument done steps=13 failures=0
```

值得点名的几格：

- 器械造视图不列格子：`write_the_cursor(view, view.cursor() + 1)` 拿旧视图、写游标那一格。手势并进 `View` 那一票让 `View` 的构造多了一格，器械因此一个字都不用改；下一票再给 `View` 加一格，它也一样跟着走。手数形参个数的那种写法在合并时断过一次，这里不留第二次机会。
- 落地那一对行：视图身份 `16b22956…` → `b40ed415…`，编辑数据与撤销史的身份一个字节没动。答案类型说写视图，写的就只是视图，其余两格按值移过去。写面 `document=no view=yes history=no` 是从 `AnswerTheView` 算出来的，注册处没有一处手写它。
- 落地之后再读 `appearance`：`view_key` 从 `75371804…` 变成 `c91b8024…`，而 `frame` 两格都是 0。游标从 −1 走到 0，`the_display_frame` 把它夹到起始帧 0，所以"帧"那一格看不出这一次落地；看得见的是画面键。
- 并进 main 之后读数只动了一处：画面键的两个值都换了（`96e57b03…`／`7f4198ad…` → `75371804…`／`c91b8024…`），而视图身份 `16b22956…` 与编辑数据、撤销史那两串一个字节没动。手势那一格进了画面键、不进身份，与那条裁决一致。
- `state` 的三格真的被读到：存盘点与工程路径都是器械写进去的已知值，`dirty=yes` 由"编辑数据身份 ≠ 存盘点身份"算出。这是第五个形参（不纯签名）今天唯一被真跑的一次。
- 存储：作用域里连调五条之后 `held_bytes=1686 > budget_bytes=1334`、笔记本 2 条；最外层收尾之后 `held_bytes=1334`、笔记本 0 条。收尾就是 `shut_the_scope` 里那一次 `settle()`——作用域里面那几条调用没有结算，只有最外层收尾那一次结算。
- `evidence` 在空工程上拒绝（`door=operator-failed`、`refused=yes`），理由在 `refusal` 那一格：没有当前模型，场景 0 份实例。
- 反证那一支从 `build/test-tmp/` 里跑起来时，`profile_origin` 从 `exe-relative-profiles` 变成 `builtin-default`：`the_resolved_profile` 认的是 exe 旁边的 `profiles/`，换了 exe 坐的位置，同一份空会话答出另一个 origin。这是影子树今天的一处射程，记在下面。

## 三、影子树今天哪里还答不了

1. 造不出一份非空会话。没有装载器，器械只能手写 `Session(EditData(), View(), EditStack())`，于是四条读数答的都是空场景：`instances=0`、`bones=0`、`pose_sha256` 空、`evidence` 拒绝，`phases` 里只有 `state` 那一格非零。
2. `State` 没有写者。四条读数里 `state` 只读它，`save_project` 那一族（05b）还没落地，器械是把存盘点与工程路径直接写进 `the_state()` 才看见它们进答案的；`TheExportTable` 还是空占位，没有一处读者。
3. 没有注册点。`register_the_state_family()` 今天只有器械自己调，产品侧一个入口都不装这四条读数。
4. `evidence` 的答案文本说不出为什么。拒绝理由只活在 `refusal` 与日志里，`problem` 那一格是空的——读它的人拿到一行全空的证据。
5. 派生存储没有写者。帧记事本与产物证据都靠机器填，而两台机器都还没搬；器械为了让 `settle()` 有东西可丢，用存储自己的写门塞了两条笔记本条目。收尾那次结算于是只丢得掉笔记本那一格。
6. `AppState::render_device` 与 `surface` 是没人填的格（`state` 填空串）。它们不是缺陷，是两张票之间还没接上的边。
7. `the_resolved_profile` 的答案依赖 exe 坐的位置（见上），新层还没有一处说"profiles 在哪"。

## 四、票 10 之前该再补哪几段

1. 装载那一段：一条把工程与模型读进 `EditData` 的路（新层的第一个写算子）。在那之前 `evidence`、`phases`、`appearance` 的多数格子验不到。
2. 装表那一段：谁在进程启动时装 `register_the_state_family()`（以及后面每一族），一处唯一的注册点。今天它只在器械里。
3. `State` 的写者那一段：05b 的 `save_project` 与导出那一族，否则那三格永远由外面直接写。
4. 派生存储的写者那一段：帧记事本与产物证据各自的第一条实现。在那之前 `settle()` 的读数只能由器械造出来。
5. `evidence` 的拒绝那一段：把理由也写进 `problem` 那一格（或者让答案文本与 `refusal` 只有一处来源）。今天它有两条说法，其中一条是空的。
6. `profiles/` 的位置那一段：由一处说清（exe 旁边还是仓库根），否则同一份会话换一个 exe 位置就换一个 `profile_origin`。
7. 票 11 收尾时，这支器械要么删掉，要么改造成新层的第一个真判据；它现在没有一条 Python 读它的行，也不该有。
