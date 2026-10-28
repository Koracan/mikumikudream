# 15: 导入 PMX 是往池里加一份，不是换一份

**What to build:** 窗口 File 菜单那一行"导入 PMX 模型"在场景已经有一份模型时**再加一份**（池的追加），而不是把现有场景换掉。没有会话时它照旧建立会话并得到一份；空工程时它得到一份。

**Blocked by:** 03（身份与追加那条路）, 04（空工程那一档）

**Status:** resolved

- [x] 场景已有一份模型时导入第二份：模型数从 1 变 2，第一份的身份、名字、动作与它在池里的位置一个字节不变
- [x] 导入之后当前模型是刚加的那一份（读数点名它的身份与名字），而不是原来的那一份
- [x] 0 份模型的空工程里导入：得到 1 份，会话仍是原来那一份（不是新会话），读数 has_session=1 / instances=1
- [ ] 没有会话时导入：建立会话并得到 1 份（与今天逐格相同）—— 那一条分支在代码里（`do_import_model` 的第一行），
      这一格**没判**：本版到不了一个"没有会话"的 `AppSession`（窗口与无窗口宿主起来就各持有一份 0 份模型的空工程），
      没有一条按了会红的路去按它。详见 Comments 的"判不了什么"。
- [x] 一次导入一个事务：撤销一次把刚加的那一份拿掉，场景回到导入之前（模型数、身份、动作、当前模型一起回来）
- [x] 同一份 PMX 导入两次是两份实例、两个不同的身份（池发号，不按路径去重）
- [x] 读数与答案说清楚这一下是"加了一份"：点名新身份、导入后的模型数与当前模型
- [x] 反证：把菜单那一行改回 `open_model`，第一条必红

## 今天的样子

窗口那个动作在 `src/session/app_session.cpp:293` 声明成 `mmdm_action_import_pmx` → 算子 `open_model`（`src/gui/capability_table.cpp:23` 的 `file.import_pmx` 行也指向它）。`open_model` 的语义是**把会话整个换掉**（`src/session/app_session_load.cpp:301` 的 `do_open_model` → `load(resolved, …)`；声明里那句原文是 "open a PMX as the session model, replacing the one it holds"）。池的追加早有另一条路：`add_model` / `do_add_model`（`src/session/app_session_load.cpp:341-397`），它一次一个事务、带撤销记录、发新身份、把当前模型站到新加的那一份上——但窗口上没有任何一行通向它。

于是：池在窗口上只有"换一份"，"再加一份"只有脚本与命令行拿得到。

## 判不了什么

- 拖拽导入、多选导入、以及"导入时先问一句"不在本票。
- 菜单里"导入 VMD 动作"那一行不动：动作是会话的一份，不是池里的一份。
- `open_model` 算子本身保留"换一份"的语义（命令行与脚本靠它开一份新的），本票只改窗口那一行的落点。

## Comments

### 做了什么

窗口那一行改落点：`mmdm_action_import_pmx` 现在落在一个新算子 `import_model` 上（`app_actions()` 那一格、
能力表的 `file.import_pmx` 那一格、声明表里的 `import_model` 一行、`session_rows` 里的那一半，以及
`SessionLibraryDoor` 的一个转发）。`add_model` 与 `open_model` 两条路一个字节没动：`import_model` 只决定走哪一条。

- 没有会话对象时它调 `do_open_model`（照旧开一份新的会话，与今天逐格相同）。
- 会话已经有一份（哪怕是一份 0 份模型的空工程）时它调 `do_add_model`（池的追加：一次事务、一条撤销记录、
  新身份、当前模型站到新加的那一份上）。
- 0 份模型的空工程那一档要多一步：那份空工程在 `open_an_empty_project` 里把拾取会话整个松开了（0 份模型没有
  可点的东西），而追加之后这一份要能被画、被点。所以这一档先把拾取会话按进来的那一份接上
  （`gizmo_request_for` + `validate_request`：视口像素或模型路径不成立时按名拒绝，一个字节都不动），再走追加；
  追加被拒（读不进来）时把拾取会话原样还回去，读数与按下之前一样。加进去之后它把这一份记成这份会话的
  `model_path_`：File 菜单下一行（导入 VMD）与导出那一行都挂在那一格上（test_59 那串"每个菜单项点一次"
  就会当场红：`new_project` → `import_pmx` → `import_vmd`）。

"这一下是加了一份还是开了一份"由产品自己的格说：`[STEP]` 的 command 格与答案的 landed 格报的是窗口那一行
落到的入口（`import_model`），同一行的 state 那几格说加进去的是第几份、一共几份、撤销栈长了几格，答案那一句
点名它落到的身份（`model N`）、导入后的模型数与"当前模型是刚加的那一份"。换一份那条路报的是 `open_model`，
模型数与撤销栈都从头来（新会话从 0 开始）——两条分支的读数因此分得开。

### 判据在哪

| 票面那一格 | 读数 / 缝 |
| --- | --- |
| 模型数 1 → 2、当前模型是新加的那一份 | `test_281` 的 `[STEP]` 那一行（instances / model_index / model_identity）与 `state` 的 JSON 那几格（model_name / model_reference / model_identity / instances） |
| 第一份的身份、名字、动作、位置一个字节不变 | 盘上的工程文件：`model_segments()` 切出两段，第一段与导入前那份文档的第一段逐字节相同（身份、reference、动作、transform 都在这一段里），第二段的 reference 解析到新资产，两段身份不同 |
| 空工程里得到 1 份、仍是原来那一份会话 | `has_session` 仍为真、instances 0 → 1、**撤销栈 0 → 1**（新开的会话从 0 开始）、存盘里只有一段；外加下一行（导入 VMD）仍然绿（它挂在会话的模型那一格上） |
| 一次导入一个事务 | 撤销一次之后 instances / model_index / model_identity / model_name / undo_cursor 都回到导入前，存盘字节与导入前那份逐字节相同 |
| 同一份 PMX 两次两个身份 | 两次按那一行之后的 model_identity 不同；存盘两段的 identity 不同、两段 reference 都解析到同一份资产 |
| 反证 | 把 `app_actions()` 里那一格改回 `open_model`（别的都不动），重编，`test_281` 七条全红（见下） |

判据不读 src/ 的文本：那一行是经 `trigger_action` 按的（用户按的就是它），导入的文件走窗口自己的对话框队列
（`MMDM_FILE_DIALOG_ANSWERS`），两个模型名来自 `gizmo_dump`（命令行那个程序对资产本身的自报）。

### 先红后绿

先红（把 `src/` 全部 stash 回基线的产品上跑这一份判据）：

```
mise run test --no-build --pattern 'test_281_the_import_appends_a_model' -j 4
[RUN] tier=pattern jobs=1 elapsed=4.2s cases=7 pass=0 fail=7 error=0 skip=0 unknown=0
[CASE] ...TheImportRowAppendsTest.test_importing_into_a_scene_that_holds_one_adds_the_second status=fail reason=the answer does not name the model count after the import ('2 model instance'): [STEP] window op 4 trigger_action action=mmdm_action_import_pmx ok=1 status=ok action=mmdm_action_import_pmx command=open_model ... model='衝突対B' model_index=0 model_identity=#1 instances=1 ... message=opening model '...\collision-pair.b.pmx': model name '衝突対B', 3 bones; there is no motion yet
[CASE] ...test_the_file_row_lands_on_the_entry_that_appends status=fail reason=+ import_model
[CASE] ...test_the_model_that_was_there_keeps_its_bytes_and_the_added_one_is_the_second status=fail reason=+ [] : after the import the document holds 1 model object(s), and the scene holds 2
[CASE] ...test_one_undo_takes_the_added_model_back_out status=fail reason=+ ('1', 'ok') : [STEP] window op 7 undo ok=0 status=refused action=undo ... message=undo did not happen:undo stack: there is nothing to undo (depth=0, cursor=0)...
[CASE] ...test_importing_into_an_empty_project_gives_one_model_in_the_same_session status=fail reason=the answer does not name the model count after the import ...
[CASE] ...test_the_same_pmx_twice_is_two_instances_with_two_identities status=fail reason=AssertionError: 1 != 2 : the second press gave 1 model instance(s)...
[CASE] ...test_a_doctored_reading_is_caught status=fail reason=Diff is 8549 characters long...
```

反证（只把 `app_actions()` 里 `mmdm_action_import_pmx` 的目标改回 `open_model`，重编；新算子仍在，别的都没动）：

```
mise run test --no-build --pattern 'test_281_the_import_appends_a_model' -j 4
[RUN] tier=pattern jobs=1 elapsed=9.3s cases=7 pass=0 fail=7 error=0 skip=0 unknown=0
[MODULE] module=test_281_the_import_appends_a_model cases=7 blocks=1 window_cold_starts=3 window_cold_start_budget=3
[CASE] ...test_importing_into_a_scene_that_holds_one_adds_the_second status=fail reason=the answer does not name the model count after the import ('2 model instance'): [STEP] window op 4 ... command=open_model ... model='衝突対B' model_index=0 model_identity=#1 instances=1 undo_depth=0 ... message=opening model '...\collision-pair.b.pmx': model name '衝突対B', 3 bones; the motion that is already open '...\collision-pair.vmd' is kept as it was
[CASE] ...test_the_model_that_was_there_keeps_its_bytes_and_the_added_one_is_the_second status=fail reason=+ [] : after the import the document holds 1 model object(s), and the scene holds 2
```

还原之后（这一跑的工作树里就是这次改动）：

```
mise run test --no-build --pattern 'test_281_the_import_appends_a_model' -j 4
[RUN] tier=pattern jobs=1 elapsed=4.3s cases=7 pass=7 fail=0 error=0 skip=0 unknown=0 => green
[MODULE] module=test_281_the_import_appends_a_model cases=7 blocks=1 window_cold_starts=3 window_cold_start_budget=3
```

提交之后（干净的工作树、`dirty=no`、`stale=no`）同一条命令再跑一次：

```
#20261028T143114Z-pattern-j4 pattern ... (dirty=no, branch=p15-import-appends, stale=no)
counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green
```

File 菜单那几行 / 导入与打开那两条路 / 模型数与当前模型 / 能力表那几族（一次窄跑，`-j 4`）：

```
mise run test --no-build --pattern 'test_59_window_wiring|test_60_file_actions|test_63_export_baked_vmd|test_199_the_capability_table_lands|test_248_a_multi_model_project_survives_the_round_trip|test_253_the_current_model_is_a_cell_that_already_exists|test_254_the_row_identity_knows_its_model|test_258_one_more_model_can_be_added|test_259_the_timeline_derived_quantities_follow_the_current_model|test_260_the_constraint_graph_follows_the_current_model|test_268_the_project_carries_model_identity|test_273_the_pool_hands_out_identities|test_277_an_empty_scene_is_a_project|test_281_the_import_appends_a_model' -j 4
[RUN] tier=pattern jobs=4 elapsed=65.9s cases=127 pass=124 fail=3 error=0 skip=0 unknown=0
[MODULE] module=test_199_the_capability_table_lands cases=4 blocks=1 window_cold_starts=2 window_cold_start_budget=2
[MODULE] module=test_248_a_multi_model_project_survives_the_round_trip cases=10 blocks=1 window_cold_starts=0 ...
[MODULE] module=test_254_the_row_identity_knows_its_model cases=14 blocks=1 window_cold_starts=1 window_cold_start_budget=1
[MODULE] module=test_258_one_more_model_can_be_added cases=7 blocks=1 window_cold_starts=0 ...
[MODULE] module=test_277_an_empty_scene_is_a_project cases=8 blocks=1 window_cold_starts=2 window_cold_start_budget=2
[MODULE] module=test_281_the_import_appends_a_model cases=7 blocks=1 window_cold_starts=3 window_cold_start_budget=3
[MODULE] module=test_59_window_wiring cases=15 blocks=1 window_cold_starts=20 window_cold_start_budget=26
[MODULE] module=test_60_file_actions cases=14 blocks=1 window_cold_starts=13 window_cold_start_budget=20
[MODULE] module=test_63_export_baked_vmd cases=9 blocks=1 window_cold_starts=4 window_cold_start_budget=21
```

那三条红都在 `test_59`，而且**在基线的产品上同样红**（把 `src/` stash 回基线、重编、只跑 test_59）：

```
mise run test --no-build --pattern 'test_59_window_wiring' -j 4
[RUN] tier=pattern jobs=1 elapsed=16.7s cases=15 pass=11 fail=4 error=0 skip=0 unknown=0
[CASE] ...FailurePathsTest.test_a_request_that_cannot_run_is_refused_by_name_and_moves_nothing status=fail reason=[FAIL] gui window probe: one of the ones named above did not hold (rc=2)
[CASE] ...FileDialogInjectionTest.test_the_dialog_only_ever_runs_off_an_injected_answer status=fail reason=[FAIL] gui window probe: one of the ones named above did not hold (rc=2)
[CASE] ...TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest.test_the_verdict_is_the_operators_own_refusal status=fail reason=+ ('0', 'refused') : with no session this row has to end as a NAMED refusal ...
```

（基线上多出来的第四条 `ActionListContractTest` 是"判据已经改成 import_model、产品还在基线"的时差，还原即绿。）

算子面那一族（新增了一条可见的会话算子，所以把按算子表逐条对账的几份也跑了一遍）：

```
mise run test --no-build --pattern 'test_122_operator_answer_carries_data|test_124_session_actions_are_operators|test_125_the_readings_are_their_own_operators|test_246_the_menu_row_builds_controllers|test_84_api_json_documents|test_182_the_internal_operator_list_ships' -j 4
[RUN] tier=pattern jobs=4 elapsed=12.2s cases=49 pass=49 fail=0 error=0 skip=0 unknown=0 => green
```

`test_61_the_structure_view_and_properties`（只在全量档）在这台机器上是红的：三条窗口/探针臂
（`[FAIL] gui window probe: one of the ones named above did not hold (rc=2)`、`test_the_real_character_addresses_every_bone`、
`test_the_visible_pose_at_frame_zero` 的 KeyError）加三条 ERROR。它判结构视图与属性面板，本票一个字节没碰那条缝，
所以按判不了处理、没有再去基线复现。

### 判不了什么

- **"没有会话时导入会开一份新的会话"这一格没判。** 本版没有一个"还没有会话"的 `AppSession`：窗口与无窗口宿主
  一起来就各持有一份 0 份模型的空工程（`AppSession` 的构造函数），往后的每一次装载都只在旧会话还活着时换掉它，
  指针不会变成空的。`do_import_model` 第一行那条分支因此在本版驱动不出来；不是"没写"，是"没有一条按了会红的路"。
- 拖拽导入、多选导入、"导入时先问一句"不在本票。
- 菜单里"导入 VMD 动作"那一行不动（动作是会话的一份，不是池里的一份）；本模块只用到它来证明空工程那一档
  之后会话认得了自己那一份模型。
- 第二份模型的像素 / 上传 / 物理：归装配与物理那一族；本模块只判会话自报的格与盘上的字节。
  （顺带记一笔：`[STEP]` 的 upload_error 那一格在主跑里有一句
  `[FAIL] viewport: the evaluated result does not line up with the scene instance (1 vs 2)`——那是视口在
  "当前模型换了之后重画"这一拍上的既有读数，本票不改装配；它不影响本票判的那几格，也没有被本票弄红或弄绿。）
- 打包那一趟（`tools/check_portable.py` 的窗口路径）没有跑：它要点一次"导入 PMX"再点"导入 VMD"，
  与 test_59 的那一串同形，按本机打包条件跑不了。

### 越界与跨票

- `src/session/session_decls.cpp`、`src/session/session_rows.h`、`src/session/session_rows.cpp`、
  `src/session/session_action_door_internal.h`、`src/session/app_session.h` 各多一处：一个新算子要走同一处登记
  （声明表 + 那一半 + 门）。`import_model` 是 Visible 的（命令行与脚本也能按名调它），所以 `test_32` 的
  上下文规则表不必动（它按声明表现算）。
- `tests/test_59`、`tests/test_60`、`tests/test_63` 的动作账里那一格从 `open_model` 改成 `import_model`；
  `test_60` 的那一条（原来叫"开一份新会话"）改名并改判"进的是原来那一份工程"（instances / undo_depth 两格）。
- `tests/window_ledger.py`：`WINDOW_COLD_START_BUDGETS`（3）与 `WINDOW_HOST_REASONS` 各加一条本模块的行 —— 本模块
  起窗口（`WINDOW-MODULE:`），这两张表是登记处，不动就跑不起来。
- 05/06 那条路（删一份 / 重排）一个字节没碰；身份发号器、空工程规则、`project_file.cpp`、动作写入也都没碰。
  空工程那一档多出来的两处（接上拾取会话、把 `model_path_` 记成这一份）只落在 `do_import_model` 那个分派里：
  空工程这一份会话的"0 份模型"规则仍由 `open_an_empty_project` 说，本票没有改它。

