# 11: 装配按模型各留一份几何

**What to build:** 资产几何缓存按模型各留一份，切换与共存时不再每次都换身份；骨骼叠加层跟着当前模型，不再写死第一个。姿态复用的判据因此不再永假。

**Blocked by:** 05

**Status:** resolved

- [x] 一份两模型工程：两个模型都画得出来，第一个的几何在第二个装配时没有被丢掉（复用的读数命中）
- [x] 叠加层画的是当前模型的骨：切到第二个模型，叠加层报出的骨数换成它自己的
- [x] 两个模型交替成为当前模型若干轮：几何创建的计数不随轮数增长（读数可判）
- [x] 单个模型时与今天逐格相同
- [x] 一份模型也没有时装配不崩、叠加层报 0（这条只判得到边界的两侧，见 Comments）

## 今天的样子

`AssetGeometryCache` 只有一份几何槽（`src/session/viewport_scene.cpp:358-372`），两个不同 PMX 交替装配会每次换身份，导致姿态复用判据永假、每拍重蒙（`:806-809`）；数据路径的叠加层写死 `world.models[0]`（`:594`），会话路径按恒 0 的 `selected_model`（`:847-850`），`ViewportScene` 只有一个 `bone_overlay`（`src/session/viewport_scene.h:156`）。

## 判不了什么

- 增量上传不在这一批；本票只判"几何被复用"，不判顶点流少传了多少。
## Comments

### 做了什么

- `AssetGeometryCache` 从"一份槽"变成"按资产身份各一份"：`geometry_for(model, &reused)` 在 `geometry_slots_` 里按
  `AssetIdentity`（路径、字节数、顶点、索引、材质段数）找那一份，找不到才建。同一份资产重新读进来仍是同一份；
  另一份资产不会把上一份挤掉，切换当前模型因此不再是"换身份"。
- 每一批的每一条实例自己带 `asset_geometry_reused`（这一拍命中了没有），`ViewportScene` 那一格全局的
  `asset_geometry_id / asset_geometry_reused / asset` 删掉：一处事实一处来源，批次里有几条实例就有几份读数。
- `appearance` 读数每条实例一句 `instance <i> asset_geometry_id=<n> asset_geometry_reused=<yes|no>`，
  并多一格 `skin_count=<n>`（这一拍蒙了几次 —— 装配自己数的那个数），装配那条上传读数（`upload_ledger`）读同一处。
- 骨骼叠加层自报它画的是哪一份模型：读数行末尾多一格 `overlay model <i>`；数据路径不再写死 `world.models[0]`，
  改成读 `ViewportSceneRequest::bones_model`（`viewport_dump` 的两个新开关 `--bones` 与 `--bones-model`，都进 `--help`），
  越界按名拒绝。会话路径本来就按选择那一格（`SessionSceneRequest::selected_model`，05 接线时落下的），本票只补判据。
- `viewport_dump` 的 JSON 每条实例多带 `asset_geometry_id / asset_geometry_reused / skin_count`。

### 判据在哪

`tests/test_261_the_assembly_keeps_one_geometry_slot_per_model.py`（7 例，无窗口宿主 + CLI 取期望值）：

- 一 `test_both_models_are_drawn_and_the_first_geometry_survives_the_second`：两模型工程（`arms-without-ik.pmx` 与
  `single-leg-ik.pmx`）第一拍两条实例各建自己那份、编号不同、都不算命中；第二拍两条都命中且编号不变
  （第一个的几何没有在第二个装配时被丢掉）。
- 二 `test_the_overlay_draws_the_current_models_bones`：选择落在 0 时叠加层报 22 根骨、`overlay model 0`；
  落在 1 时报 6 根骨、`overlay model 1`；再切回来又是 22。两个骨数来自 `dump_bones` 在同一份 PMX 上独立跑一遍的行数。
- 二（另一条）`test_the_data_path_says_which_instance_it_draws`：`viewport_dump --bones on --bones-model 1` 说它画的是
  `overlay model 1`；`--bones-model 2` 按名拒绝并点名那个号。
- 三 `test_alternating_the_current_model_creates_no_geometry_again`：交替 6 轮，第一份实例的几何编号只有一个值，
  每轮两条实例都报命中；最后两轮 `skin_count=0`（姿态没变就不该再蒙一次，"姿态复用永假"到此为止）。
- 四 `test_a_single_model_session_keeps_one_geometry_and_hits_it`：单模型时一条实例、第一拍建、第二拍命中、编号不变、
  第二拍不重蒙（这一条在基线上几何那几格就是绿的：它是回归哨兵）。
- 五 `test_a_session_without_a_model_refuses_instead_of_crashing`：没有会话时装配按名拒绝（点名缺什么），
  `render_frame` 同样拒绝，之后 `state` 还答得出来（宿主没崩、`has_session=false`）。
- 反证 `test_a_doctored_reading_is_caught`：两条实例报同一个几何编号、第二拍报没命中、轮数里编号变了 —— 三条判词都当场红。

### 先红后绿（三份原始输出）

一、改之前（把 `src/` 退到票 10 那一版再构建，同一个模块）：

```
$ mise run build            # src/ 退到 daaae315（票 10 那一条）之后构建
[INFO] compiler cache: 61 requests: 59 hit / 2 miss (96.7%)
[OK] .../build/mmdm.exe
$ python tests/test_261_the_assembly_keeps_one_geometry_slot_per_model.py
FAIL: test_a_single_model_session_keeps_one_geometry_and_hits_it  AssertionError: the appearance reading does not say how many instances it skinned, so 'the pose was reused' cannot be asked of it at all
FAIL: test_alternating_the_current_model_creates_no_geometry_again  AssertionError: 6 != 1 : over 6 rounds of switching the current model the first instance's asset geometry was created 6 time(s) ([4, 6, 8, 10, 12, 14]): the count grows with the number of switches
FAIL: test_both_models_are_drawn_and_the_first_geometry_survives_the_second  AssertionError: Lists differ: [0] != [0, 1] : this project holds two models and the batch assembled [0] instance(s): '[OK] appearance: ... asset_geometry_id=2 asset_geometry_reused=no ...'
FAIL: test_the_data_path_says_which_instance_it_draws  AssertionError: 2 != 0 : the data path refuses a legal --bones-model: [FAIL] operator 'viewport_dump' has no parameter --bones
FAIL: test_the_overlay_draws_the_current_models_bones  AssertionError: the render reported no bone overlay reading line: '[INFO] viewport: bone overlay: bones 22, drawn 22, ... selected controller none'
ERROR: test_a_doctored_reading_is_caught
Ran 7 tests in 17.962s
FAILED (failures=5, errors=1)
```

二、改好、构建：

```
$ mise run build            # 改好之后
[INFO] compiler cache: 69 requests: 58 hit / 11 miss (84.1%)
[OK] .../build/mmdm.exe
$ python tests/test_261_the_assembly_keeps_one_geometry_slot_per_model.py
Ran 7 tests in 18.722s
OK
```

三、改之后同一个模块就是上面那次 `OK`（7/7）。

回归（都在最后这台构建上重跑过）：`test_1[7-9]*.py` 222/222、`test_2[23]*.py` 99/99、`test_24*.py` 168/168、`test_25*.py` 34/34、`test_40_*.py` 17/17，全绿（外观读数、叠加层读数与叠加层像素那几族都读同一处文本）。

### 判不了什么

- 增量上传：本模块只判"几何被复用"，不判顶点流少传了多少（那是另一笔账）。
- 叠加层画出来的像素不是本模块的事（那一族另有判据，读同一行读数）；本模块判它自报的骨数与它出自哪一份模型。
- **一份"有会话、场景里却一个模型也没有"的会话造不出来**：装载按名拒绝空的 `scene.models`。所以第五条判的是这条边界的两侧：
  没有会话时装配与 `render_frame` 都按名拒绝、宿主还能答下一条命令；数据路径上没有那一份实例时按名拒绝。"叠加层报 0"
  在那种情况下不是报 0，而是根本没有这一批可画 —— 这一格没有产品面能造出来，缺的覆盖是事实。

### 越界与跨票

- `viewport_dump` 多了两个开关（`--bones`、`--bones-model`）与 JSON 的三格：数据路径的叠加层要"不再写死第一个"就得有人点名
  是哪一份实例，而这条路径没有选择那一格。
- `app_session.h` 的 `asset_geometry_id()` / `asset_geometry_reused()` 两个存取器删掉，换成批次自己那几格
  （`AppAppearance::geometries` 与 `asset_geometry_slots()`）：一个事实一处来源。
- 票 10 的"切模型时派生那一份模型的图"会让切换那一拍涨一次编辑版本，于是切换后的第一拍必然重蒙一次；
  第三条判据因此只在两份模型都拿到自己那一格之后的轮次上判 `skin_count=0`。
