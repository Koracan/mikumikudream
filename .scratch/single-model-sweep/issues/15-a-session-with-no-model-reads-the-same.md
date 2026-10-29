
# 15: 0 份模型的会话说的是同一句话

**What to build:** 窗口那几块面板与同一族的几条读数，在"这个场景里一份模型都没有"时说的是这件事本身，而不是一个空名字、也不是"还没到"。格子（面板上的行、读数的格名）与带模型时同一套，只有值不同。

**Blocked by:** 14

**Status:** resolved

- [x] `properties_state` 不再印空名字：模型那一格的值说"没有"，骨数那一格同理（0 是"有一份模型，它一根骨都没有"）
- [x] `properties_pose` 那族 "no model yet …" 改成事实口气；同一族（状态行、探针读数、时间视图、结构视图、i18n 目录）一起看过一遍
- [x] 0 份模型时那几块面板与带模型时同一套格子：属性面板的四行、时间视图的帧与范围、结构视图的工程根与镜头那一行都在
- [x] 判据：同一扇窗口里同一条命令在 0 份与 1 份模型下各跑一遍，比那几块面板的格子集合
- [x] 反证两趟：把"空名字"改回去、把一格删掉，判据都必红（做完还原）

## 为什么

用户下的裁决：0 份模型的会话必须被当作一个真正的会话——带模型的会话有的一切它都有，只有语义上真要求一份模型的那几样例外。
票 14 把"与模型无关的读数"收成了同形状，这一票收它的另一半：**话**。读数已经同形，窗口面板与几条读数还把 0 份模型写成一个空名字或"还没有"的口气。

## 清查（改动前，原文读数）

一扇 offscreen 窗口，`--script` 三个调用（`set_frame` / `add_model` / `set_frame`），语言 zh：

    [PANEL] 0 份：text=model '' / 第 0 帧 / 末帧 0（装载记录 0） / 撤销 0/0；未选中骨 / 0 根骨
            properties_pose=no model yet: this scene holds 0 model instance(s) - import a PMX or open a project that carries one
    1 份：  properties_state="model '単関節振り子'|第 0 帧 / 末帧 0（装载记录 0）|撤销 1/1；未选中骨|4 根骨"

同族的另外几句（源码里，0 份模型时的那条拒绝）：

- `read_pose` / `pose_if_computed`：`no model yet: this scene holds 0 model instance(s) - import a PMX …`（面板那一格印的就是它）
- `morph_weight`：`no model yet: this scene holds 0 model instance(s), so there is no morph weight to read`
- `dump_bones`：`the bone exit: this session has no model instance yet - …`
- `set_ik_graph_text`：`the session has no model instance yet: …`
- `export_baked_vmd`：`this scene holds 0 model instance(s) - there is no motion yet and no model either (an empty project) …`

判成"措辞、属于这一票"的：**空名字**（一个叫 `''` 的模型）与 **yet 那口气**（"还没到"）。判成"不是这一票"的：
`session_decls` / `capability_table` 里那几条（那是发布出去的算子面，归票 10/12）；`prop.no_session`（≠"没有模型"，
那是一个还没开口的窗口）；`delete_model` 与 `set_ik_graph_text` 里报"这个场景有几份"的那几句（它们说的就是份数）；
时间视图的 `rows=0`（0 份模型时"选中的那几行"是空的，这是语义，不是遗迹）；`structure_kind` 在两边不同（0 份模型的根
是工程那一行，带模型的根是模型那一行，这是行模型自己的形状）。

## Comments

落地：分支 `sms-17-no-model-says-so`。

### 改了什么

- `i18n/catalog.tsv`：`prop.state.model` 从 `model '%1'` 改成 `model: %1` / `模型：%1`（zh 那一列原来照抄英文，一起改了）；
  `prop.state.bones` 从 `%1 bones` 改成 `bones: %1` / `骨：%1`；新增 `prop.none`（`none` / `没有`）。
- `src/gui/properties_panel.cpp`：那两格的值在"场景里没有模型"时取 `prop.none`，格子本身与带模型时同一套。
  反证缝 `$MMDM_PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME=1` 把空名字塞回去（注入时自己报一行 `[WARN]`）。
- 那几句 "no model yet" 改成事实口气 `this scene holds no model - …`：`read_pose` / `pose_if_computed` / `morph_weight` /
  `dump_bones` / `set_ik_graph_text` / `export_baked_vmd`。这一族的形状沿用票 14 收出来的那一句：这个场景里没有模型 ——
  缺的是哪一样（要哪一样才做得到）。

### 改后的原文读数

    zh 0 份：[PANEL] text=模型：没有 / 第 0 帧 / 末帧 0（装载记录 0） / 撤销 0/0；未选中骨 / 骨：没有
            properties_pose=this scene holds no model - a pose is one model's bone at this frame, so there is no bone
                            to read here (import a PMX, or open a project that carries one)
    zh 1 份：properties_state="模型：単関節振り子|第 0 帧 / 末帧 0（装载记录 0）|撤销 1/1；未选中骨|骨：4"
    en 0 份：[PANEL] text=model: none / frame 0 / last frame 0 (load record 0) / undo 0/0; No bone selected / bones: none
    en 1 份：properties_state="model: 単関節振り子|frame 0 / last frame 0 (load record 0)|undo 1/1; No bone selected|bones: 4"

探针那几行（同一条命令在两边：值不同，格子相同）：

    op 0（0 份）[PROPS]     pose_line=this scene holds no model - a pose is one model's bone at this frame, …
                [STRUCTURE] rows=2  row_model_rows=2  identities_match=1
                [TIME-VIEW] has_session=1 rows=0 error=-
                [TIME-VIEW-LIVE] no_session=0 range_label=帧 0 / [0..0] time_label=t = 0.0 s（30 fps）
                                 data_label=帧 0：cache=hit frame:0/start:0/preview:start-frame/open:1/edit:1/bones:0/vertices:0
                                 cursor=0 range=0..0
    op 2（1 份）[PROPS]     pose_line=no bone selected (click a bone in the viewport, …)
                [STRUCTURE] rows=15 row_model_rows=15 identities_match=1
                [TIME-VIEW] has_session=1 rows=1 error=-
                [TIME-VIEW-LIVE] no_session=0 range_label=帧 0 / [0..0] … cursor=0 range=0..0

### 判据

`tests/test_286_a_session_with_no_model_reads_the_same.py`（6 臂）：一扇 offscreen 窗口跑 `set_frame` / `add_model` / `set_frame`，
第 0 次与第 2 次是**同一条命令**在 0 份与 1 份模型下的两遍读数。

1. 两边的场景是它自称的那个（`has_model` / `instances` 与同一个帧）；
2. 属性面板：两边状态格的行数相同、每一行都是本语言目录里 `prop.state.*` 的某一行填上取值、没有一行把取值留空；
3. 时间视图：两边都挂着会话（`has_session=1` / `no_session=0`），范围 / 时刻 / 数据三格都有字，且 `start <= end`；
4. 结构视图：两边树里的行数都等于行模型的行数、身份逐行对上，且不是空表；
5. 姿势那一格：0 份模型与"有模型但没有选中骨"说的不是同一句（缺的东西不同，答案就不能相同）；
6. 反证：`$MMDM_PROPERTIES_STATE_ZERO_MODEL_IS_AN_EMPTY_NAME=1` 把空名字塞回去，第 2 条必红并点名那一格。

整条快档：`counts: cases=2162 passed=2162 failed=0 errored=0 skipped=0 unknown=0 => green`（票 14 之后是 2156，本票新增 6 条）。

### 反证那一趟（两趟都是"改产品 → 重建 → 跑 → 还原"）

一、空名字：0 份模型时 `model_cell` 取空串——

    [RESULT] passed 5, failed 1, errored 0, skipped 0, unknown 0
    FAIL test_2_the_properties_panel_has_the_same_cells_in_both_worlds:
      the 0-model properties cell #0 reads '模型：', which is the row 'prop.state.model' with its value left empty:
      that cell says nothing about the thing it names …

二、少一格（0 份模型时删掉骨数那一行）——

    [RESULT] passed 5, failed 1, errored 0, skipped 0, unknown 0
    FAIL test_2_the_properties_panel_has_the_same_cells_in_both_worlds:
      the 0-model panel holds 3 cell(s) ['模型：没有', '第 0 帧 / 末帧 0（装载记录 0）', '撤销 0/0；未选中骨'] and the
      panel with a model holds 4 [… , '骨：4']: the cells say something about this session, so neither may have a
      cell the other lacks

两趟都还原，重建之后同一条判据回到 `cases=6 passed=6 => green`。

### 判不了什么

话怎么说不是产品面，判据不读它，所以"yet 那口气"这一半没有任何一格看着它：判据能拦的是"留空的取值"与"少了一格"，
拦不住"把没有模型说成还没到"。骨数那一格同理（说"没有"还是说 0，两种写法的取值都不是空的）。要把这一半也钉住，
得先有产品自己的那一格（例如 pose 行的一格 code），那时这一条判据能改形过去。

