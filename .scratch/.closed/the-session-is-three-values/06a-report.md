# 06a 报告：值级视图写在新树上

分支 `stageii/06a-the-view-writes`，基线 `254eb95b`（`merge stageii/07b1`）。四个提交：

- `1884f6cc` 族：`src/operators_next/view_writes.h`（12 行）与 `view_writes.cpp`（874 行）。
- `74f6435e` 器械：`tests/the_shadow_tree_runs.cpp` +167 / -1，`probe_the_view_writes` 进门。
- `6797fee1` 读数：`progress.md` 32 → 42、41 → 31，06a 那一行删掉。
- `f3bb0a3e` 顺手修掉的一处基线缺陷：`probe_the_scene` 的两份模型换成被仓库追踪的 `assets/fixtures/*.pmx`（第六节）。
- 本文件。

## 一、十条的形状

十条全是 `AnswerWith<session::View>`，十条全是纯四形参（`const Params &`、`const EditData &`、`const session::View &`、`const session::EditStack &`）。没有一条收 `State &`。

| 算子 | 新树写的格（门） | 照旧树的拒绝（句子逐字搬，句子里的名字按新树的说法） |
| --- | --- | --- |
| `attach_view` | `write_the_view_attachment`；关掉时再叠一道 `write_the_framing_handed_back`（取景交回编辑器相机、候选丢掉） | `--attached` 不是开关 |
| `discard_candidate_pose` | `write_the_candidate`（空候选）+ `write_the_gesture`（放下的那条手势：拖拽那几格清掉、其他格留着） | 无（"没有候选"是一句 ok 的话） |
| `move_view` | 自由：`write_the_editor_camera`；附着：`write_the_candidate`（场景相机的候选取景） | gesture 闭集、dx/dy 只属于 orbit 与 pan、steps 只属于 zoom、缺 dx/dy、缺 steps、steps 0、pan 缺 height |
| `play_pause` | `write_the_playback` | 手势还握着（拖拽没放 / 候选没落键）时开播 |
| `select_bone` | `write_the_selection`（`the_selection_on_the_model` + `the_selection_after_a_bone_click`） | index 为负、场景 0 份模型、model 点名（`the_model_a_call_names`）、index 越界 |
| `select_key` | `write_the_selection`（`Selection::key`）+ `write_the_cursor` | row 不是身份、row 不在行模型里、模型行与组行是聚合行、这一帧没有键 |
| `select_model` | `write_the_selection`（`the_selection_cleared`） | 场景 0 份模型；选择不站在任何模型上 |
| `select_row` | `write_the_selection`（`the_selection_on_the_model` / `after_a_bone_click` / `after_a_morph_click` / `after_a_controller_click` / `after_a_camera_click` / `the_selection_cleared`） | row 不是身份、mode 不在闭集、没有这一行、跨模型的 add/remove、group 行 |
| `set_preview` | `write_the_preview` | name 不是 export / real-time |
| `switch_panel` | `write_the_panels` | panel 不在闭集、on 不是开关、这一格没有面板（照旧树那句"defect, not a typo"） |

写面十条、纯度十条，都在 `view_writes.cpp` 里由实现自己的签名算出来：

```cpp
static_assert(writes_of_the_implementation<AttachViewWrite> == Writes{false, true, false});
...（十条）
static_assert(!touches_the_state_of_the_implementation<AttachViewWrite>);
...（十条）
```

一条拒绝也要交一份视图：落地的几格来自答案自己，答案不交视图就没有东西能在"拒绝不改它"的前提下落地。这一族因此多了一个三行的 `keep_the_view`（`view() = view; refuse(why); text = refusal;`），它是 `answer.h` 里 `keep_the_document` 的视图版。它留在这个文件里而不是搬进 `answer.h`：热点文件这一票一行都不动（见第二节末），而这三行只服务这一族。

## 二、写门怎么用

新视图一次都不自己拼：十条里每一处"新视图"都是 `session::view_write.h` 的一道门交回来的值。相接的四处要看清楚：

- `attach_view` 关掉时写的是两件事，先是附着那一格，再是"取景交回编辑器相机"那一格：`write_the_framing_handed_back` 顺手丢掉场景相机的候选，这与旧树 `hand_the_view_back_to_the_editor_camera` 是同一件事（旧树那两处分别是 `set_the_view_attachment` 与 `take_the_view(write_the_framing_handed_back(...))`）。
- `select_key` 写两格：选择那一格（`Selection::key` 是"这一个键"的家）与游标那一格。两格一次落地，于是"选中的键与游标站的那一帧"不会分家。
- `select_row` 一族点的是选择那一格，但"选择是某一模型的"这件事要先落：跨模型的一次 replace 先把选择落到那一行所属的模型上，再按行种类点下去；`the_selection_on_the_model` / `the_selection_after_*_click` 这六道门正好是这套动作的全部，一行新算术都没有。
- `move_view` 的两支各写一格：自由写编辑器相机，附着写场景相机的候选。场景相机的取景只有一处答案（镜头轨之上盖着候选），这一族用的是一个本地小函数 `the_scene_camera_here`，与 `rig_family.cpp` 的同形函数一致（那一处是读数的相机，这一处是移动的起点）。

热点文件这一票一行没动：`values.h`、`reading_text.h`、`derived_store.h`、`answer.h` 的 diff 都是 0 行（`git diff --stat 254eb95b -- src/operators_next/values.h src/operators_next/reading_text.h src/operators_next/derived_store.h src/operators_next/answer.h` 输出为空）。

## 三、`switch_panel` 修掉的是哪处谎

旧树里这条算子**声明写面为空、却就地改视图**：

- 声明在 `src/operators/session_decls.cpp:803-822`，`/*writes=*/` 那一格写的是 `kWritesNothing`（今天 `build/mmdm.exe --api-json` 里这条读出来是 `"writes":[]`；同一张表里另外九条都是 `["view"]`）；
- 实现在 `src/session/app_session_view.cpp:409-431`，它拿 `AppViewFlags`、改那一格，然后 `timeline_session().take_the_view(write_the_panels(...))`。

所以旧树里"这一调用写了什么"有两个互相矛盾的答案：注册表说它不写会话，实现每写一次都改视图那一格。后果不是美观问题：按写面做记账的那几处（作用域收尾要不要推检查点、前端按写面翻的账、`--api-json` 这张对外的表）读到的都是空集。

新树里写面等于返回类型，这条的返回类型就是 `AnswerWith<session::View>`，于是写面由类型算出来、与实现不可能不一致。器械这一行是修好之后的读数：

```
face name=switch_panel document=no view=yes history=no
```

前端切到新树那一天，产品那张表里这一条会从 `[]` 变成 `["view"]`——这就是这处谎被修掉时外面唯一看得见的那一格。今天产品还是旧树，73 条与两枚 exe 的 sha256 一个字节没动（第八节）。

## 四、与票面与旧树的四处不同，每处都有据

1. `move_view` 多一个 `--height` 参数（整数、可选）。旧树里平移的刻度是 `2*tan(fov/2)*|distance|/height`，那个 height 随借条（`ViewportSite`）进来；新签名里没有借条，而一条调用需要的一个数，它的家就是参数表——`handles` 的 `--width`/`--height` 早就是这个写法。orbit 与 zoom 的算术里一个像素都没有，所以旧树那三条"没有像素就拒绝"在这里只剩 pan 这一条："`--gesture pan needs --height`"。参数表的其余部分与十条的每一句拒绝文案照旧树。
2. `select_key` 不再有"游标移不过去"那一条拒绝。旧树是先 `go_to` 走一步求值（那是时间线机器），再写选择。新树里游标是视图的一格，写它就是写它；显示帧由读数 `the_display_frame` 夹进时间线的范围。帧的求值不属于这一票。
3. `set_preview` 不再自己搬世界：世界起点是那一格的派生（`the_world_start_of(view.preview())`），而走路的那一层今天在新树里还不存在。答案里把这件事写明（"'export' replays from the start frame, 'real-time' carries on from where it stands"），并说清"world 是 walking layer 的，不是这一层的"。
4. `select_row` 跨模型那一支与 `select_model` 的家：旧树里"当前模型"住在 `GizmoSession::model_index()`，选择只是它旁边的一份；新树里"选择站在哪个模型上"就是选择那一格（`Selection::model_identity`）。于是跨模型 replace 先把选择落到那一行所属的模型上（旧树 `stand_on_the_model` 的同一件事），而 `select_model` 读的是"选择站着的那个模型"，没有第二格可以读。

## 五、器械：`probe_the_view_writes`

器械此前是九个探针（state、rows、rig、digest、ledger、history、loaders、writes、scene），writing 那一族没有自己的探针，所以这一票加进来是**第十个**；票面写"第十一个"，我按器械的实数记。

这一台自己造宿主：文档是空的，视图**一开始就附着**（这样唯一那次 `attach_view` 走的是"关掉"那一支，顺带把编辑器相机坐上取景），值里带一条第 5 帧的镜头键（这样 `select_key` 有一个真键可选）。模型由 `add_model` 加进来（`assets/fixtures/arms-without-ik.pmx`，工作树里也有），于是"一个存在的骨"与"一个不存在的骨"都能给出来。十条各调一次；另外 `switch_panel` 调三次（关、开、一个不在闭集里的名字），`select_bone` 调两次（存在、不存在）——票面点名要这两对。

机读行（`build/shadow_tree_runs.exe`，从主检出根跑，见第八节的 cwd 说明）：

```
probe=view-writes host=new view_identity=1f6cb96cfca59376... edit_identity=3cda91f68506207b... history_cell=dd3072a728a3c819... models=0 depth=0 cursor=0
face name=attach_view document=no view=yes history=no
face name=discard_candidate_pose document=no view=yes history=no
face name=move_view document=no view=yes history=no
face name=play_pause document=no view=yes history=no
face name=select_bone document=no view=yes history=no
face name=select_key document=no view=yes history=no
face name=select_model document=no view=yes history=no
face name=select_row document=no view=yes history=no
face name=set_preview document=no view=yes history=no
face name=switch_panel document=no view=yes history=no
step=2 view-writes when=model ok=yes models=1 identity=#1
step=4 view-write name=set_preview ok=yes view_moved=yes edit_same=yes history_same=yes
step=6 view-write name=move_view ok=yes view_moved=yes edit_same=yes history_same=yes
step=8 view-write name=discard_candidate_pose ok=yes view_moved=yes edit_same=yes history_same=yes
step=10 view-write name=attach_view ok=yes view_moved=yes edit_same=yes history_same=yes
step=12 view-write name=play_pause ok=yes view_moved=yes edit_same=yes history_same=yes
step=14 view-write name=select_bone ok=yes view_moved=yes edit_same=yes history_same=yes
step=16 view-write name=select_bone ok=no refused=yes view_same=yes
step=18 view-write name=select_row ok=yes view_moved=yes edit_same=yes history_same=yes
step=20 view-write name=select_model ok=yes view_moved=yes edit_same=yes history_same=yes
step=22 view-write name=select_key ok=yes view_moved=yes edit_same=yes history_same=yes
step=23 view-writes when=key cursor=5 selected_key=camera:0/5
step=25 view-write name=switch_panel ok=yes view_moved=yes edit_same=yes history_same=yes
step=26 view-writes when=panel-closed before=viewport=on timeline=on panels=on console=off after=viewport=off timeline=on panels=on console=off
step=28 view-write name=switch_panel ok=yes view_moved=yes edit_same=yes history_same=yes
step=29 view-writes when=panel-opened before=viewport=off timeline=on panels=on console=off after=viewport=on timeline=on panels=on console=off
step=31 view-write name=switch_panel ok=no refused=yes view_same=yes
probe=view-writes done steps=31 failures=0
instrument done steps=139 failures=0
```

读法：十二条 `view-write` 行里十条是"视图身份动了、编辑数据与史一格没动"，两条（`select_bone #9999`、`switch_panel no-such-panel`）是"按名拒绝、视图身份没动"——拒绝不落地。三条 `view-writes when=…` 行是格子自己的读数（模型身份、选中的键、面板四格的前后）。

红证：把 `discard_candidate_pose` 的 `write_the_candidate(view, GestureOverride{})` 换成 `view`（交回原值），器械 exit 2：

```
[FAIL] 'discard_candidate_pose' wrote the view: its identity moved
[FAIL] the candidate the attach and the orbit held is gone
[FAIL] the door ran 'play_pause' and it answered yes
[FAIL] 'play_pause' wrote the view: its identity moved
[FAIL] the playback cell the call wrote is the one this run reads
instrument done steps=139 failures=5
```

（后面三条是连带的：候选没丢掉，`play_pause` 依规矩拒绝开播。恢复后回到 `failures=0`。）

**这一票没读到的两支**，写在这里免得被当成已验过：

- `move_view` 的自由那一支（写编辑器相机那一格）。要读它，同一台宿主的第二次 `move_view` 得在"已关掉附着"之后跑；而 `discard_candidate_pose` 要一个手上的候选，那个候选只能由"附着时的 `move_view`"产生——两条路都要 `move_view` 的第一次调用，票面写"各调一次"，于是选了产生候选那一支。
- `attach_view` 的"附着"方向（只写附着那一格）。关掉那一次已经走过 `write_the_framing_handed_back`（更重的那一半）。

## 六、顺手修掉的一处基线缺陷：器械只读仓库里被追踪的文件

这是这一票在跑器械时发现、并在 `f3bb0a3e` 里单独修掉的一条：`probe_the_scene` 的第一份模型是 `.dsh/tda/miku.pmx`——一个不属于仓库的文件（`.dsh` 在 `.gitignore` 里）。后果不是"某个人的机器上跑不了"，而是**凡是不带这个文件的检出都红**：工作树里红 13 条、CI 里红 13 条、别人的检出里红 13 条。一支只在作者那台机器上绿的器械，等于没有。

改法两条：

1. 两份模型都换成 `git ls-files` 答得出来的：第一份 `assets/fixtures/chain-hang.pmx`（7 骨、6 刚体、5 关节——于是"存成工程再打开"这一趟也把一个非空的物理段带过了文件），第二份还是 `assets/fixtures/arms-without-ik.pmx`（22 骨、2 形态）。变量名从"角色 / 样本"改成"第一份 / 第二份"，注释里那句"the character the ticket names"随之删掉——它已经不成立。
2. 读数里没有一个数字是被资产钉住的：`rows_total`、`bone_rows`、`rows_total_with_both` 都是**与加模型之前那一次的差**（`rows_total_before=1 → 18 → 52`、`bone_rows=7`），收尾那一问也还是"回到空场景自己的行数"。换一份 fixture 只改印出来的格子，一条断言都不动。这条本来就成立，这次确认并写在这里：谁要再换 fixture，不必去改一个 206。

读数（同一个 cwd = 本工作树根，修前 / 修后）：

```
修前：instrument done steps=108 failures=13     （13 条全在 probe=scene，缺 .dsh/tda/miku.pmx）
修后：instrument done steps=139 failures=0
```

修后的 `probe=scene` 那一行（第 9 步）：

```
step=9 scene when=added ok=yes models=2 identity_before=dd3072a728a3c819... identity_after=8542a8a919b6911a... rows_total_before=1 rows_total_after=18 bone_rows=7 rows_total_with_both=52 order=#1,#2
```

## 七、注释

新族 874 行里 35 处注释，全部是"这一段是什么、为什么必须这样"的函数头，没有一处逐行解释代码。逐条理由：

- `view_writes.h` 一处：这十条为什么都声明同一个写面（视图写没有 delta）。
- `keep_the_view`：为什么拒绝也要交一份视图（落地的几格只认答案自己）。
- `the_frame_this_session_stands_on`、`the_scene_camera_here`、`a_named_switch`、`the_identity_at`：各一句说明它读的是哪一格（`the_scene_camera_here` 那句说清"候选盖在轨上，所以这里与装配、拾取是同一个答案"）。
- `the_gesture_let_go`：手势里哪几格是"拖拽"，为什么其余的格要留着。
- `the_gesture_in_the_way`：为什么这一问读视图而不读计数器（手势就住在视图里）。
- `the_selection_on_the_row_model`：为什么点别的模型的一行要先落模型。
- 十条各一个函数头：一句话说这一条做什么、写哪一格、拒绝在哪一句里。
- 那一排 `static_assert`：写面与纯度是读出来的、不是写出来的，这几行就是证据。

答案文本（英文散文）没有注释：句子本身就是产品文本。

## 八、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0，`[OK] build/mmdm.exe`；全档那一趟（基线）的日志里 20 条 `warning:`，全是基线本来就有的：`third_party/nanoem` 的 `strncpy` 弃用 9 条、`src/core/persistent_key_map.h:91` 10 条（只在 gui/cli 那几个 TU 里报）、`src/gui/structure_view.cpp:73` 的 `-Wswitch` 1 条；这一票的两个新 TU 与器械编进去那几次构建，日志里没有任何 warning 行 |
| 1 | `mise run lint` | exit 0 |
| 1 | `mise exec -- clang-format --dry-run --Werror` 三个文件 | exit 0（钩子也会格式化并重排，提交时已过） |
| 2 | 十条注册 | 见第五节十行 `face`；`progress.md`：32 → **42**，还剩 41 → **31** |
| 2 | 写面十条 + 纯度十条 | `view_writes.cpp` 里十行 `writes_of_the_implementation<...> == Writes{false, true, false}`、十行 `!touches_the_state_of_the_implementation<...>` |
| 3 | `build/shadow_tree_runs.exe`（cwd = 主检出根） | exit 0，`instrument done steps=139 failures=0`，其中 `probe=view-writes done steps=31 failures=0` |
| 3 | 同上（cwd = 本工作树根） | exit 0，`instrument done steps=139 failures=0`——十个探针各自 `failures=0`，包括 `probe=scene done steps=28 failures=0` |
| 4 | `git diff --stat 254eb95b -- src/session src/gui src/cli src/operators src/core src/control src/mmd src/eval src/io src/report` | 空（旧树零改动） |
| 4 | `./build/mmdm.exe --api-json` | 73 条（未变） |
| 4 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`，与基线逐字相同 |
| 5 | `mise run test --tier fast --no-build -j 4` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，exit 0 |
| 6 | 本文件 | — |

基线那一行（同一台器械、同一个 cwd = 本工作树根，这一票之前）：`instrument done steps=108 failures=13`，13 条全在 `probe=scene`，因为 `.dsh/tda/miku.pmx` 不在工作树里；同一个 exe 从主检出根跑是 `steps=108 failures=0`。那 13 条是 07b1 那台探针的路径选择（第六节），这一票把它修掉了：现在两种 cwd 都是 `steps=139 failures=0`。

## 九、旧树那一段还在

`06` 那张票的清单里有"旧树上写视图那一段已删（贴文件与行数）"，但规格写的是"每个概念一张票……旧层里那一段由最后一张纯删除的票统一拿走；在那之前一张票都不删旧树里的东西"，而这一票的硬约束是"旧树一行都不许动"。按后者做，那一条留给最后那张删除票。它要拿走的行（`git grep -c`，按文件数这十一个名字出现的行）：

```
src/operators/session_rows.cpp:73     十条的前置拒绝与 runner
src/operators/session_actions.cpp:19  select_index / select_row
src/operators/session_decls.cpp:17    十条的声明行
src/session/app_session_keys.cpp:13   select_key
src/session/app_session.h:12          十条的声明
src/session/app_session.cpp:7         the_preview_is_now
src/session/app_session_readings.cpp:6  set_preview
src/session/app_session_view.cpp:5    move_view / attach_view / switch_panel
src/session/app_session_edit.cpp:4    select_model / discard_candidate_pose
```

另有两处各一行，只是把名字写在日志或散文里（`src/operators/gizmo_actions.cpp`、`src/operators/content_digest_operator.cpp`），删那一段时一并看。

## 十、下一票接点

- **06b（要机器）**：`pick`、`render_display`、`set_frame`、`step_frame` 要时间线机器。这一族里两处今天立在值上、将来该搬去机器那一层：`the_frame_this_session_stands_on`（哪一帧）与 `the_scene_camera_here`（候选盖在轨上的取景，`rig_family.cpp` 里有一份同形的）。机器立起来时它们搬走，这一族只剩调用。
- **07b2（值级编辑）**：`select_key` 写下的 `Selection::key` 就是那几个写键算子的锚（`delete_key` 读它）；`select_bone`/`select_row` 写下的骨集合是 `keypose`/`edit_pose` 的主语。
- **09a1（世界）**：`set_preview` 的起步点，以及"切预览要不要丢世界"那一问——这一票只写了格子。
- **最后那张删除票**：第九节那九处。
- 器械：`probe_the_view_writes` 的两支没读到的分支（第五节末），06b 的器械接上来之后顺手补上最省：那台宿主已经会走到"已关掉附着"的状态。
