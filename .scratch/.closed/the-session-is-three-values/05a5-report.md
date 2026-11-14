# 05a5 报告：行模型在新树上重写

分支 `stageii/05a5-the-row-model`，基线 `94e4c7d8`。这一票只有一条读数：`row_model`。旧树一行未动（下面第 4 条，含一处票面自相矛盾的说明）。

## 一、签名与答案

纯的那一副，四个形参：

    AnswerNothing the_rows_this_value_shows(const Params &, const EditData &edit, const session::View &,
                                            const session::EditStack &);

- 它不读视图，也不读编辑史：所以后两个形参无名。它读的是编辑数据、存储里的 `assets` 格与它自己那一格 `row_model`。
- 纯度与写面都是编译期从签名算出来的（`src/operators_next/the_rows.cpp:361-364`）：

      static_assert(writes_of_the_implementation<decltype(&the_rows_this_value_shows)>.empty());
      static_assert(!touches_the_state_of_the_implementation<decltype(&the_rows_this_value_shows)>);

- 答案形状沿用旧声明：`session::RowModel`（`src/session/row_model.h:61`），一个形状、一份拼法，没有在新树里抄第二份同名的 `Row`。票面说答案型 `AppRowModel` 在 `src/session/app_session.h`，实测那里没有这个类型——旧声明只有 `session::RowModel`；那份头没有被 include，新树一处也没引用它。载荷类型（`RowKind`/`RowIdentity`/`Row`/`MorphPicture`/`RowModel`、它们的 `text()` 拼法与 `row_kind_name`、`kRowModelSchema`）与别的读数借 `AppState`/`ParsedAssetCache`/`EditProductEvidence` 是同一件事：它们的家今天是旧会话库，搬它们的那一票是票 11。
- 答案的文本是 `the_rows_text`（`the_reading_text.cpp`），与旧 `row_model_json` 同一个 schema（`mmdm_gui.row_model/5`）与同一批格子：`schema`、`has_model`、`roots`、`rows[]`（identity/kind/name/kind_text/level/parent/special/changes_the_picture/key_frames）、`rows_total`、七格计数。新树里没有"`OperatorAnswer` 带类型载荷"那一半，答案是 shape `RowModel` 加这段文本。

## 二、键：哪几格，为什么少一格就答错

`src/operators_next/derived_store.h` 的新格：

    struct RowModelSlot {
        Identity edit_version;      //  这份值的身份
        std::string assets;         //  这些行是从哪几份解析资产拼出来的
        session::RowModel rows;
        bool holds = false;
        long long builds = 0;       //  真拼了几次（命中不动它）
    };

键就是这两格，比较只有一处（`derived_store.cpp` 的 `the_rows_still_answer`）：

    return row_model.holds && row_model.edit_version == edit_version && row_model.assets == assets;

- `edit_version` = `edit.identity()`。行模型从值里读的每一格都在它里面：模型有哪几份与它们的次序（`order_`）、每份模型的号、每份动作（骨/形态/ik/控制器四条轨与它们每一条键）、模型记录里的文件路径、镜头的键（`EditData::compute` 把 `model_slots_`/`order_`/`camera_track_`/`project_` 折成这一枚身份）。少了它，写一条键之后行上的帧号还是旧的、加一份模型之后行数还是旧的。
- `assets` = 按模型次序拼起来的、每份解析资产的 `AssetKey::text()`（路径、字节数、写入时刻），认不出文件的那一份拼 `-`。行上的骨名、展示帧、形态与类别、ik 开关全来自解析结果，而解析结果的键是盘上那个文件，不是值。少了它，同一个路径上的文件被换掉（值不变）之后，行模型会照旧答旧骨架的名字与旧的展示帧。
- 为什么 `assets` 要在读键**之前**绑：`bind_the_assets(edit)` 先跑，再读这一格。文件在同一个路径上出现/被换掉不是值的改动，只有这一步看得见（`the_rows.cpp:309-315`）。
- 为什么键里没有视图那一格：这个答案一个视图格都不读。票面写的"视图（折叠、选择、显示筛选）"在今天的代码里不在 `View` 上——折叠是控件的 `isExpanded`（`src/gui/structure_view.cpp:158-160`），可见行与选中行是时间视图自己算的（`src/gui/time_view.cpp:762` 的 `row_indices_with_ancestors`、`choose_visible_rows`），旧形状里也没有"可视/选中"两格。把 `view.identity()` 放进键只会让每一次移游标整份重拼，而那一格不改变答案。要让"可视/选中"进答案，形状得先长格，那时视图身份才该进键（见第五节）。
- 失效条件两条，各有代价：值变了（写键、加删模型、换动作、改镜头键）、或者某一份资产的键变了（换文件）。两条都成立时不答，整份重拼一次；`builds` 只在真拼时加一。

## 三、搬了哪几段

搬（`src/session/row_model.cpp` → `src/operators_next/the_rows.cpp`）：

1. 行树拼装：`the_camera_row`、`a_model_tree`（展示帧组与组里那几条骨、未分组的骨、形态四个类别与它们的行、控制器那一组、ik 行、模型行本身）、`append_group`/`union_frames`/`key_frames_of`/`frames_named`、`morph_group_tag`/`a_standard_category`。三份形状一样的轨名←帧号映射合成了一处 `track_frames`（差别只是"这一条轨按哪一格起名"）；计数的九格、`level`、`parent`、`special`、`picture` 的算法一字未改。
2. 序列化：`row_json`/`frames_json`/`strings_json`/`picture_json` 搬进 `the_reading_text.cpp`，与别的答案文本同一处。
3. 编排按新会话重写：旧树那份缓存是 `edit_version + the_value_sequence()`（会话代号，这一轮已删）；新树先 `bind_the_assets`、再读两格键、再拼，拼的那一段跟着 `Phase::RowModel` 的计时器（`phases` 读数里的 `row_model` 那一格仍是它的账）。
4. 排版上的两处收紧：模型认不出文件时不再解引用空资产（旧 `a_model_tree` 直接 `asset->skeleton`）：它留着模型行、没有孩子；`the_rows_of` 里的 `tree.front()` 加了空判（旧 `build_row_model` 在空树上取 front 是未定义行为）。

没搬（都在旧树上，随票 11 走）：

- `a_key_write_moves_the_rows`：旧树那条"一次键的写只挪几行"的增量路。它是绕过键的第二条写路（`DerivedStore::RowModelSlot::the_value_moved_to` 直接把 `edit_version` 改成新的），搬它会让"这一份行模型是哪一份值的答案"多一个来源。代价记在这里：一次键的写现在整份重拼一次行模型。
- `row_indices_with_ancestors`、`selection_rows_of`：新树今天零读者（读它们的是 `time_view`/`structure_view`）。它们读的是选择而不是值，等视图写那一票或界面层搬家时再定家。
- `find_row`、`row_holds_a_key`、`parse_row_identity`、`row_identity_syntax_text`：同理零读者；`row_identity_text`/`row_kind_name` 仍从旧声明借（形状自己的拼法）。

## 四、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；`build/mmdm.exe`、`build/mmdm_gui.exe`、`build/shadow_tree_runs.exe` 都链出来了；`mmdm_operators_next` 零警告 |
| 2 | `mise run lint` | exit 0（`source_hygiene.py --all` 无输出） |
| 3 | 注册与纯度 | 注册在 `the_rows.cpp:368-381`（`register_the_rows_family()`：`row_model`、`OperatorVisibility::Visible`、`add_operator`）；自证两条见第一节 |
| 4 | 键 | 见第二节（`derived_store.h` 的 `RowModelSlot`、`derived_store.cpp` 的 `the_rows_still_answer`、`the_rows.cpp:309-338`） |
| 5 | 旧树零改动 | `git diff --stat 94e4c7d8 -- src/session src/gui src/cli src/operators src/core src/control tests` 只有一行：`tests/the_shadow_tree_runs.cpp \| 40 ++++++++++++++++++++++++++++++++++++++++`。产品那六个目录为空。这一行是票面第 7 条（加分项）要的器械，见第六节的说明 |
| 6 | 产品侧不变 | `./build/mmdm.exe --api-json` 仍是 73 条 |
| 7 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`stale=no`，`dirty=no`，`branch=stageii/05a5-the-row-model`，exe-sha256 `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859`（结果文件在 `build/test-results/`，一次一趟）；红模块名：无 |
| 8 | 旧树全树 | `git diff --stat 94e4c7d8 -- src ':!src/session_next' ':!src/operators_next' ':!src/host_next'` 为空；`mise run build` 出来的 `build/mmdm.exe` 的 sha256 与基线同一条（`bea4586b…6859`），因为新层一个字节都不进产品 |

器械那一趟（票面第 7 条的加分项），`build/shadow_tree_runs.exe` exit 0、`steps=19 failures=0`，与行模型有关的那几行：

    registry names=appearance,evidence,phases,row_model,set_render_device,state
    step=3 reading name=row_model shape=RowModel door=ok ok=yes refused=no refusal="-" text={"schema":"mmdm_gui.row_model/5","has_model":false,"roots":["camera:0"],"rows":[{"identity":"camera:0","kind":"camera","name":"camera","kind_text":"camera","level":0,"parent":"","special":false,"changes_the_picture":null,"key_frames":[]}],"rows_total":1,"groups":0,"bone_rows":0,"morph_rows":0,"camera_rows":1,"ik_rows":0,"controller_rows":0,"ungrouped_bones":0,"duplicate_bone_items":0,"morph_items_under_display_frames":0}
    step=4 row-model-cells has_model=no rows_total=1 camera_rows=1 roots=["camera:0"]
    step=5 reading name=row_model shape=RowModel door=ok ok=yes refused=no refusal="-" text={…同行 3…}
    step=6 row-model-builds builds=1 rows=1
    [ ok ] two row model readings spelled the rows once: the store answered the second
    step=7 reading name=row_model shape=RowModel door=ok ok=yes refused=no refusal="-" text={…同行 3…}
    step=8 row-model-builds after-forge=2
    [ ok ] a forged key cell made the store spell the rows again
    step=9 reading name=phases shape=Text … "row_model":{"calls":2,"ms":0.0124} …
    step=18 store when=before held_bytes=2102 budget_bytes=1750 frames=2
    step=19 store when=after held_bytes=1750 budget_bytes=1750 frames=0
    instrument done steps=19 failures=0

三件事被真跑了一遍：空工程答的是"镜头那一行、0 份模型"（`has_model=no`、`rows_total=1`、`roots=["camera:0"]`）；同一份值读三次只拼了一次（`builds=1`，`phases` 里 `row_model.calls` 也是 1）；把键里 `assets` 那一格从外面改坏之后同一个问题重拼了（`builds=2`、`phases` 里 `calls=2`）——反证落在键这一侧，产品里没有留任何开关。

## 五、下一票从这里接

1. 05a6（账）：`derived_store`/`derived_store_budget` 要报这一格。已经就位的有 `RowModelSlot::builds`（真拼几次）与 `the_bytes_of_the_rows`（那把尺子把它算进 `held_bytes`），以及 `settle()` 里的丢弃次序：档位 → 行模型 → 帧记事本 → 产物证据（行模型比一次求值便宜，所以排在一次求值之前）。这一改动让器械原来那条"收尾丢掉笔记本"的自测换了现场：它在量预算之前把行模型那一格也清空（`tests/the_shadow_tree_runs.cpp` 里那两行），否则结算先拿行模型付账、笔记本就留下来了。
2. 票 09a/06：`selection_rows_of` 与 `row_indices_with_ancestors` 还没有新家。它们读选择的四档、换成行身份，是"选择 → 行"的一条映射，与值无关；视图写那一票（或界面层搬家那一票）该给它安排一处。
3. 票 10：`structure_view`/`time_view` 今天自己算可见行与选中行（`isExpanded`、`choose_visible_rows`）。如果"每行的可视与选中"要成为答案的格，形状在那时长大，键加视图身份那一半——现在是故意不加的。
4. 票 11：`session/row_model.h` 里的载荷与拼法搬进本层（届时 `the_rows.h` 直接把 `Row`/`RowModel`/`RowIdentity`/`row_kind_name`/`kRowModelSchema` 收到自己名下）；旧树的 `build_row_model`、`row_model_json`、`selection_rows_of`、`a_key_write_moves_the_rows`、`readings.cpp` 的 `the_row_model` 与旧 `DerivedStore::RowModelSlot` 一起删。

## 六、两处与票面字面的出入（先来找我）

1. 票面说答案型 `AppRowModel` 在 `src/session/app_session.h`。实测那个头里没有这个类型：旧声明是 `session::RowModel`（`src/session/row_model.h:61`），`app_session.h` 里与行模型有关的只有一行 friend（`:564`）。我按票面那句"以旧声明为准"取了 `session::RowModel`，没有 include `app_session.h`（新树三个层里搜不到这个名字）。
2. 票面说行模型由"编辑数据 + 视图（折叠、选择、显示筛选）"算出、键由"这几格"组成。实测这三样都不在 `View` 上（折叠在控件、可见/选中行在时间视图），旧形状也没有那两格；所以这一票的行模型一个视图格都不读，键只有"值 + 资产"两格（理由见第二节）。这不是省事：把不读的格放进键，等于给缓存加一个会空转的判据。
3. 票面第 4 条要求 `git diff --stat … tests` 为空、并点名 `tests/the_shadow_tree_runs.cpp` 不许改；第 7 条又邀请把 `row_model` 接进这支器械。我按第 7 条做了（它是一支工具，不是判据，没有任何 Python 读它的行），于是 `tests/` 下唯一的改动就是它：+40 行、零删除。要按第 4 条的字面收，一条命令即可退回：`git checkout 94e4c7d8 -- tests/the_shadow_tree_runs.cpp`（那样第 7 条那几行读数就没了，产品侧一个字都不受影响）。
