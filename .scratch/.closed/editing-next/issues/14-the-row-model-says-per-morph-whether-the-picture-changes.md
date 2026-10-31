# 14: 行模型逐形态说清"拖了会不会变"

**What to build:** 把那笔"本层没有形态求值支持"的过期断言换成一格逐形态的读数：这一种形态被权重驱动之后会不会改变画面。三种沉默收敛成同一种具名回答——翻转与脉冲（读入时就自报不求值）、材质、UV1-4。权重仍然可以被编辑、仍然透传进导出，行模型只说它不改变画面。

**Blocked by:** 06

**Status:** resolved

- [x] 顶点型、骨骼型、组型三种形态的读数说"会改变画面"
- [x] 材质、UV1-4、翻转、脉冲四种的读数说"不改变画面"，并与"自报不求值"的那两种说法一致（不是两份措辞）
- [x] 读数不再出现"整层不支持"这种话：同一份模型上顶点型与材质型各有各的答案
- [x] 反证：把一格读数改回全局 false，上面第一条必须红
- [x] 这一格不影响编辑：不改变画面的形态仍然点得中、拖得动、存得进、导出得走

## 今天的样子

`model.morph_evaluation_supported = false` 是写死的（`src/session/row_model.cpp:230`、读出于 `:509-511`），行模型算子也跟着说"本层没有形态求值支持"（`src/session/row_model_operator.cpp:23-27`）。实际上权重每帧都在采样，顶点形变真的在动。

## 判不了什么

- 本票不实现材质、UV、翻转、脉冲的求值：那四类被求值不在这一批（spec 点名了）。
- "不改变画面"只在当前这一版为真；说话的方式要能随着将来支持而改口，不是一条永久结论。

## Comments

### 做了什么

- 一处判定：`morph_type_changes_the_picture(MorphType)`（`src/core/scene.h` / `scene_types.cpp`，就在 `morph_type_name` 旁边）。顶点、骨骼、组说会（三者都进求值）；贴图、UV1-4、材质、翻转、脉冲说不会。求值能力长出哪一类，就改这一张表——一处事实一处来源。
- 行模型那一格换了：`Row::empty_reason`（唯一的生产者是那句"本层没有形态求值支持"）换成 `Row::picture`（`MorphPicture::Changes / DoesNotChange / NotAMorph`），读数里是 `changes_the_picture: true | false | null`。`RowModel::morph_evaluation_supported` 与 `morph_note` 两格随之退场，schema 升 `mmdm_gui.row_model/3`（一格进、三格出，形状变了就带版本）。
- 算子的日志与摘要不再说"本层没有形态求值支持"，改成"每一个形态行为它自己那一种形态说权重会不会改变画面"；`select_row` 点形态行的那句拒绝也不再拿"本层没有求值支持"当理由，它现在说的就是它真正的原因：这份会话的选中格装的是骨或模型，形态不是这两者。
- 反证缝：`$MMDM_ROW_MODEL_MORPH_PICTURE_ALL_FALSE=1` 把这一格钉回全局 false（这一批之前那句断言），注入时自己报一行 `[WARN]`。
- `tests/test_190` 里读 `morph_evaluation_supported` 的那条用例随这一格一起削掉（模块 docstring 记了"原来判什么、为什么删、什么条件下该重新立"）。

### 判据在哪

`tests/test_255_the_row_model_says_whether_a_morph_changes_the_picture.py`（6 条，一次无窗口会话，`run_operator`，不起窗口）。

样机由本模块自己写一份带 11 种形态的 PMX：形态规格语言（`fixtures/specs`）刻意没有"材质"这个词（写侧不为它出力），所以带材质的那一份只能由字节写出来。写的对不对不由它自己说——同一个模块用 `tests/fixture_bytes.py` 读回来逐条对账（形态数 11、每个名字的类型就是写下去的那一个字节、读到文件尾），对不上当场报错；动作由 `tests/test_08b` 的 `write_vmd` 写，每个形态有两帧键。

- 一、逐形态：每一行的 `changes_the_picture` 等于"盘上那份 PMX 字节里的类型"查表的结果（那张表来自本批规范：顶点 / 骨骼 / 组会改变画面，其余不会）；把说"会"的那几行点名出来，正好是顶点、组、骨骼三个。
- 二、四种不改变画面的形态（贴图、UV1-4、材质、翻转、脉冲）在同一格上回答同一个值——一格布尔，不是每种一份措辞；产品读入时自报不求值的两条（`pmx21.flip_morph` / `pmx21.impulse_morph`，从 `inspect` 的 warnings 读）正是这一格说"不改变"的其中两个。
- 三、同一份模型上顶点型说 true、材质型说 false：两句话同时成立，所以"整层不支持"那一笔断言不可能还立着。
- 四、这一格不影响编辑：11 个形态行都带着盘上动作里属于它的键帧；`save_project` 再 `open_project`，读回来逐形态一致；`export_baked_vmd` 的产物用 `fixture_bytes` 解析，11 个形态的名字、帧与权重一个不少。
- 五、反证：`$MMDM_ROW_MODEL_MORPH_PICTURE_ALL_FALSE=1` 之下整份读数全是 false，第一条判据点名顶点、骨骼、组三行；另有把单行翻过来、整份改成 false、丢掉一行形态行三种坏读数喂给同一批判据函数，各自必须红。

### 先红后绿（三份原始输出）

一、红（票 06 合入之后的 `build/mmdm.exe`，`mise run test --no-build --pattern 'test_255_*' -j 3`）：

```
[RUN] tier=pattern jobs=1 elapsed=6.2s cases=6 pass=1 fail=5 error=0 skip=0 unknown=0
[FAIL] ...test_every_morph_row_says_whether_a_weight_changes_the_picture: the control reading: the morph 'morph.flip' is type 9 and the row says changes_the_picture=None where the expectation is False
[FAIL] ...test_one_model_answers_differently_for_a_vertex_and_a_material_morph: AssertionError: None is not True : the vertex morph reads None while a weight on it really deforms the vertices
[FAIL] ...test_the_four_kinds_that_do_not_change_the_picture_answer_the_same_way: the kinds that do not change the picture: the morph 'morph.flip' (type 9) says changes_the_picture=None where every kind in this group answers False
[FAIL] ...test_the_product_pinned_to_the_global_answer_turns_the_first_judgement_red: False : the injected reading is not the global false: {'morph.impulse': None, 'morph.vertex': None, ...}
[FAIL] ...test_the_judgements_turn_red_on_bad_readings: the control reading is judged red
```

判的是"这一种形态被权重驱动之后会不会改变画面"；期望的是顶点 / 骨骼 / 组 true、其余 false（类型来自字节）；基线拿到的是 `None`——那一格根本不存在，能读到的只有一句整层的"本层没有形态求值支持"。唯一绿的那条是"这一格不影响编辑"（键、工程、导出那三件在基线上本来就成立，它是这一条的正控）。

二、绿（改完、`mise run build` 之后同一条命令）：

```
[RUN] tier=pattern jobs=1 elapsed=6.4s cases=6 pass=6 fail=0 error=0 skip=0 unknown=0
```

三、产品级反证（`$MMDM_ROW_MODEL_MORPH_PICTURE_ALL_FALSE=1`，同一个无窗口宿主的读数与判据函数）：

```
open_model True
open_motion True
schema = mmdm_gui.row_model/3
morph rows = [('morph.impulse', False), ('morph.bone', False), ('morph.vertex', False), ('morph.group', False), ('morph.uv', False), ('morph.uv2', False), ('morph.uv3', False), ('morph.uv4', False), ('morph.texture', False), ('morph.material', False), ('morph.flip', False)]
the judgement:
  RED: the injected reading: the morph 'morph.bone' is type 2 and the row says changes_the_picture=False where the expectation is True
  RED: the injected reading: the morph 'morph.vertex' is type 1 and the row says changes_the_picture=False where the expectation is True
  RED: the injected reading: the morph 'morph.group' is type 0 and the row says changes_the_picture=False where the expectation is True
```

同一份注入也由模块里 `test_the_product_pinned_to_the_global_answer_turns_the_first_judgement_red` 每次都跑一遍（正控绿、注入红、红里点名顶点那一个）。

### 相邻面

`test_190`(8：削掉一条)、`test_191`(7)、`test_194`(29)、`test_243`(17)、`test_249`(9)、`test_253`(9)、`test_254`(14)、`test_122`(9) 全绿。

### 判不了什么

- 材质、UV、翻转、脉冲这四类的求值不在这一批（spec 点名了）：本模块判的是"读数怎么答"，不是"画面真的没动"。像素那一半要等那四类求值有了才有得判。
- 形态的拖拽与落笔（候选权重、形态键写入、一次手势一个事务）是形态那一批的票：本模块只判这一格不挡路——行在、键在、工程与导出都在；今天没有任何产品路径读这一格来决定做不做一件事（`select_row` 点形态行的拒绝理由与求值能力无关，是"选中格装的是骨或模型"）。
- "不改变画面"只在当前这一版为真：将来那四类求值进场，这一格要改口，本模块的期望表跟着规范改。

### 越界与跨票

- `src/core/scene.h` / `scene_types.cpp`：那张表住在类型名字表旁边（形态类型是 core 的事实），不在行模型里。别处要问"这一种形态会不会改变画面"应当读它，不要各写一份 switch。
- `tests/test_190_the_row_model_reads_the_disk.py`：削掉读 `morph_evaluation_supported` 的那条用例（那一格在这一票里退场）。这是判据跟着产品改口，不是产品跟着判据留旧账。
- `tests/test_243_controllers_are_grabbable.py` 里那份**手工拼的**坏读数还带着 `empty_reason` 这个键：它是一份喂给自己判据函数的字典，不读产品读数，所以没改——留着它不构成第二处来源。
