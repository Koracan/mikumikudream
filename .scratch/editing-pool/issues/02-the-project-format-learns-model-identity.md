# 02: 工程格式升到第 3 版：模型身份与逐模型约束图

**What to build:** 工程文件里每一份模型实例带一个身份；约束图从"工程顶层一格"变成每份模型各带一份；工程证据里那个单数的资产投影删掉；装载期对旧版本的拒绝改成一句实话。

**Blocked by:** 无

**Status:** resolved

- [x] 存一份两模型工程：每段模型都带身份，两份身份互不相同，且与它们在数组里的位置无关
- [x] 两份模型各装一份不同的约束图，存回再开：两份各回自己那一份，不按骨名加骨数撞号
- [x] 工程文件里不再出现那个单数的资产投影键；读数里也不再报那一格
- [x] 装载第 2 版文件被拒，拒绝文本只说"这个构建写第 3 版、没有升级路径"，不再讲上一版约束图的来历
- [x] 一份三模型工程打开再存回，逐字节相同
- [x] 反证：把某一份模型的身份改成与另一份相同，装载按名拒绝——两份不许共享一个身份

## 判不了什么

不判界面怎么显示身份，也不判旧工程能不能开（旧工程按"不存在"处理）。

## Comments

### 做了什么

格式（`src/session/project_file.h` / `project_file.cpp`）：`mmdm.project/3`。模型对象第一个成员是 `"identity": <正整数>`；约束图从工程顶层那一格挪进每份模型对象，键名 `ik_graph`，形状与旧顶层那一格逐格相同（`present` / `format` / `source` / `text` 或 `text_hex` / `bytes` / `sha256` / 未知成员原样带回）。C++ 侧 `ProjectDocument::graph` 删掉，改成 `ProjectModel::identity` 与 `ProjectModel::graph`。

图 blob 的格式串 `kProjectIkGraphFormat` **不升版**，仍是 `mmdm.project.ikgraph/2`：这次变的是它在文档里的位置，它装的那份图字节、读它的唯一解析器（`ik_constraint_graph_to_text/from_text`）与"这张图对哪份模型"的对账（骨名 + 骨数）一个字节没变。升版会声称 blob 自己的形状变了，而它没变，还会让所有既有图无理由换标。

装载（`src/session/timeline.cpp`）：身份从文件读（`instance.identity = record.identity`），不从位置重新编号；缺这一格时按名拒绝（`required field 'project.scene.models[i].identity' is missing`），`identity <= 0`、超出 2^31-1 也按名拒绝；两份模型共享一个身份时按名拒绝，点名两个位置与那个号。每一份模型的图装进它自己那一格（`set_ik_graph_text(model, ...)`），不再"按骨名加骨数找一份对得上的"——两份同名同骨数的模型那样会撞到同一格上；`--ik-graph <文件>` 那一路仍按名字加骨数装（文件没点名模型，那是既有语义）。

存盘（`src/session/timeline_edit.cpp`）：`fill_project_document` 逐份写身份、它自己的 transform、整份 motion 与它自己的图（`has_ik_graph(i)` / `ik_graph_source(i)` / `ik_graph_text(i)`）；`ProjectEvidence` 里那几格（`graph_bytes` / `graph_sha256` / `graph_carrier` / `graph_source`）仍是"当前模型那一份"的读数，没有变成逐模型的一串。

读数（`src/session/timeline_run.cpp`）：`project.model_reference`（单数，= 列表第一项）删掉；`project.model_references`（复数）保留。`grep -rn model_reference tests/ tools/` 里除了会话状态的同名格（`state.model_reference`，另一件事）没有读者读那一格。

旧版本拒绝（`project_file.cpp`）：`version < 3` 只回一句"这个构建写第 3 版、没有升级路径"；上一版约束图那段（version 1 graph / per frame takeover account / re-derive 的指引）整段删掉。更新的版本那一支一个字没动。

内存（`src/core/scene.h`）：`ModelInstance::identity`（0 = 这一份还没有身份）。`append_model` 是模型进场景的唯一落点，没有身份的那一份在那里拿 `next_model_identity()` = 场景里最高的 + 1（0 份时 1）；装载先按文件把身份设好再进场景，所以"存盘写的就是它手上那一份"。

### 判据在哪

新模块 `tests/test_268_the_project_carries_model_identity.py`（9 例，六格一票面一格）。期望值全部来自盘上的字节、产品自己写下的那一段或产品自己的读数；两模型/三模型工程由产品自己的单模型存盘 + 复制 `scene.models` 那一段造出来（`model_segments` + 新帮手 `with_another_identity`，test_248 里），没有第二套"把模型塞进场景"的机制。

1. `TheIdentityOfAModelTest`：两臂。(a) 两模型工程的身份写成 7 与 9，打开再存回仍然写 7 与 9（不是 0/1，不是按位置重编）；(b) 产品自己分配：无窗口宿主上 `open_project` → `add_model` → `save_project`，第一份是 1、第二份比它大。
2. `TheGraphsComeBackToTheirOwnModelTest`：同一份资产（single-leg-ik.pmx）放两次，图 B 是图 A 把 `constraint.0.iterations` 改一 —— 两张图按骨名 + 骨数对两份模型都成立，只有"按哪一份模型"能分开它们。打开再存回：两段逐字节相同，每段里的图文本仍是自己那一份（读的是盘上的字节，不是读数）。
3. `TheSingularProjectionTest`：读数里没有 `project.model_reference`，`project.model_references` 逐个点名两份 reference；工程文件里也没有那个键。
4. `AnOlderFormatIsRefusedInOneLineTest`：把文件自己写下的版本号改成 2 → 拒绝里点名 `mmdm.project/3` 与 `no upgrade path`，且不再出现 `takeover account` / `version 1 graph`；改成 4 → 拒绝保持原形（点名 4 与 3、`NEWER than what this program knows`）。
5. `TheThreeModelProjectIsAFixedPointTest`：三模型工程（身份 1/2/3，各带同一份图）打开再存回，整份文件逐字节相同。
6. `TwoModelsMayNotShareAnIdentityTest`：反证两臂 —— 重号按名拒绝并点名 `scene.models[0]` / `scene.models[1]` 与 `identity=<号>`；缺身份按名拒绝并点名 `scene.models[1]`。

### 先红后绿

红（提交 `b781aeb9` 的代码 + 新模块；run `20261028T102649Z-pattern-j4`，head=b781aeb9）：

```
mise run test --no-build --pattern test_268_the_project_carries_model_identity -j 4
[RESULT] passed 0, failed 9, errored 0, skipped 0, unknown 0
counts: cases=9 passed=0 failed=9 errored=0 skipped=0 unknown=0 => not green
[FAIL] ...TheIdentityOfAModelTest.test_every_model_carries_an_identity_that_is_not_its_position: AssertionError: the model segment carries no "identity": '{\n        "reference": "../../../assets/fixtures/single-leg-ik.pmx",\n        "motion_source": ...
[FAIL] ...TheIdentityOfAModelTest.test_the_product_assigns_an_identity_to_the_model_it_appends: AssertionError: the model segment carries no "identity": ...
[FAIL] ...TheGraphsComeBackToTheirOwnModelTest.test_each_model_comes_back_with_its_own_graph: AssertionError: the setup project: scene.models[0] carries no constraint graph
[FAIL] ...TheSingularProjectionTest.test_the_file_and_the_reading_carry_only_the_list_of_references: AssertionError: 'model_reference' unexpectedly found in {'loaded': True, ... 'model_reference': '../../../assets/fixtures/single-leg-ik.pmx', ...}
[FAIL] ...AnOlderFormatIsRefusedInOneLineTest.test_a_version_two_file_is_refused_and_the_refusal_says_why_in_one_line: [OK] timeline dump: wrote '...v2.json' (7417 bytes, ...)   ← 第 2 版文件被这一版读了
[FAIL] ...AnOlderFormatIsRefusedInOneLineTest.test_a_newer_version_is_refused_in_the_shape_it_always_had: [FAIL] the project file '...v4.project.json' cannot be used: ... NEWER than what this program knows ('mmdm.project/2' - version 4 > 2)
[FAIL] ...TheThreeModelProjectIsAFixedPointTest.test_opening_and_saving_a_three_model_project_writes_the_same_bytes: AssertionError: the model segment carries no "identity": ...
[FAIL] ...TwoModelsMayNotShareAnIdentityTest.test_two_models_that_share_an_identity_are_refused_by_name: AssertionError: the model segment carries no "identity": ...
[FAIL] ...TwoModelsMayNotShareAnIdentityTest.test_a_model_without_an_identity_is_refused_by_name: AssertionError: the setup could not take the identity out of the second model
```

反证（三次产品级改动，每次只坏一处，跑同一条命令；head 都是 b781aeb9）：

(a) 装载把每张图按骨名加骨数装到对得上的那一份（`install_the_ik_graph_where_it_matches`）—— run `20261028T104003Z-pattern-j4`：

```
[RESULT] passed 7, failed 2, errored 0, skipped 0, unknown 0
counts: cases=9 passed=7 failed=2 errored=0 skipped=0 unknown=0 => not green
[FAIL] ...TheGraphsComeBackToTheirOwnModelTest.test_each_model_comes_back_with_its_own_graph: AssertionError: the project that was saved: scene.models[1] carries no constraint graph
[FAIL] ...TheThreeModelProjectIsAFixedPointTest.test_opening_and_saving_a_three_model_project_writes_the_same_bytes: AssertionError: Diff is 11147 characters long. Set self.maxDiff to None to see it. : the three model segments are not the ones that were read
```

(b) 去掉重号检查 —— run `20261028T104052Z-pattern-j4`：

```
[RESULT] passed 8, failed 1, errored 0, skipped 0, unknown 0
counts: cases=9 passed=8 failed=1 errored=0 skipped=0 unknown=0 => not green
[FAIL] ...TwoModelsMayNotShareAnIdentityTest.test_two_models_that_share_an_identity_are_refused_by_name: [OK] timeline dump: wrote '...shared-id.json' (7366 bytes, sha256 f7fe254d...)   ← 两份共享一个身份的文件被读了
```

(c) 存盘把位置当身份（`written.identity = index + 1`）—— run `20261028T104150Z-pattern-j4`：

```
[RESULT] passed 8, failed 1, errored 0, skipped 0, unknown 0
counts: cases=9 passed=8 failed=1 errored=0 skipped=0 unknown=0 => not green
[FAIL] ...TheIdentityOfAModelTest.test_every_model_carries_an_identity_that_is_not_its_position: AssertionError: + [7, 9] : opening and saving a project renumbered the models' identities: [7, 9] -> [1, 2] (an identity is stored with the project, not derived from the position in scene.models)
```

绿（提交 `e0e19f74`，dirty=no，一次跑完所有被改到或主语变了的模块；run `20261028T104814Z-pattern-j4`）：

```
mise run test --no-build --pattern 'test_268_the_project_carries_model_identity|test_248_a_multi_model_project_survives_the_round_trip|test_253_the_current_model_is_a_cell_that_already_exists|test_254_the_row_identity_knows_its_model|test_256_the_candidate_knows_which_model_it_belongs_to|test_258_one_more_model_can_be_added|test_259_the_timeline_derived_quantities_follow_the_current_model|test_260_the_constraint_graph_follows_the_current_model|test_261_the_assembly_keeps_one_geometry_slot_per_model|test_264_the_morph_rows_can_be_selected_and_their_keys_deleted|test_20_project_file|test_60_file_actions|test_193_the_ik_graph_comes_from_the_model|test_237_constraint_shape|test_242_generate_controllers_from_names_and_hierarchy|test_245_the_fold_writes_the_models_own_ik_switch|test_40_ik_graph_from_model|test_40_ik_derive_fold|test_40_ik_takeover_invoke|test_241_controller_value_lives_in_one_place|test_244_collapse_turns_controllers_into_fk' -j 4
[RESULT] passed 228, failed 0, errored 0, skipped 0, unknown 0
counts: cases=228 passed=228 failed=0 errored=0 skipped=0 unknown=0 => green
```

新模块自己那一次绿（同一份代码，run `20261028T103243Z-pattern-j4`）：`counts: cases=9 passed=9 failed=0 errored=0 skipped=0 unknown=0 => green`。整档快档没有跑（那是调度者的事）。

### 判不了什么

- 身份在界面上怎么显示（`#3` 那种形式）、窗口的模型列表、"当前模型没有"那一档：03。本票只判身份存在、存得下、往返得回来、不许重号。
- 分配器"单调、删除不复用"：03。这里的 `next_model_identity()` 只是"场景里最高的 + 1"，撤销一次追加之后再追加会拿回同一个号。
- 0 份模型的工程（空场景装载/存盘）：04。本模块每一份样机至少一份模型。
- `identity <= 0` 与超出 2^31-1 那两句拒绝没有判据钉住：没有产品路径能造出那种文件（样机只能由产品存盘 + 测试改字造出来，而测试改字改的是"改成多少"，不是"改成非法"）。

### 越界与跨票

- 改了这些既有判据模块（格式换了，它们钉的就是那个格式或读的就是那一格）：`tests/test_20_project_file.py`（版本串 /2→/3、图那一格改读 `scene.models[0].ik_graph`）、`tests/test_60_file_actions.py`（版本串）、`tests/test_193_the_ik_graph_comes_from_the_model.py`（工程里那格图，含它内嵌脚本里的 `document['ik_graph']`）、`tests/test_237_constraint_shape.py`（手写图那一支）、`tests/test_242_generate_controllers_from_names_and_hierarchy.py`（3 处 + 一个 `the_graph_blob` 帮手）、`tests/test_245_the_fold_writes_the_models_own_ik_switch.py`（4 处 + 同一个帮手）。
- 造第二份模型的 8 个模块里，复制出来的那一段现在要另一个身份：`tests/test_248_a_multi_model_project_survives_the_round_trip.py` 新增 `with_another_identity`，test_248 自己与 `test_253` / `test_254` / `test_256` / `test_260` / `test_261` / `test_264` 用它（后 6 个 import 它）；`test_259` 只 import test_248 的 `with_second_model`，一个字节没改。`tests/test_260` 的 docstring 里"工程文件里仍是一格图"那句跟着改了（它现在是错的）。
- `tests/window_ledger.py` 的 `WINDOWLESS_HOST_MODULES` 加了一条（新模块只有一台不链 Qt 的宿主，其余是 `timeline_dump` 的跑）；`WINDOW_COLD_START_BUDGETS` 与 `WINDOW_HOST_REASONS` 一个字节没动。
- 边界内新增：`ModelInstance::identity`（`src/core/scene.h` —— ModelInstance 就在那里）、`ProjectModel::identity/graph`、私有的 `TimelineSession::next_model_identity()`；`src/session/session_state*`、GUI、gizmo、vmd_file、motion_edit 一个字节没动（会话状态的 `model_reference` 格是另一件事，仍读 `TimelineSession::model_reference`）。
- 03 要接的：`next_model_identity()` 换成永不回收的分配器；追加的撤销/重做现在也走 `append_model`，而 `ModelAppendDelta` 里存下的那一份没有身份，重做会重新分配一次 —— 03 要么把分配到的号存进 delta，要么把分配挪到"第一次追加"那一处。读数与窗口报 `#3` 时读 `Scene::models[i].identity`（不是下标），工程里那一格的键名是 `identity`。
- 04 要接的：`fill_project_document` 的空场景 pad（`doc->models.resize(scene_.models.empty() ? 1 : ...)`）现在会写出一份 `identity: 0` 的模型；那一支今天走不到（会话至少一份模型），04 删 pad 时把这句一起删。`project_read` 里 `scene.models is empty` 那句拒绝仍在（04 的地盘，本票没动）。
- 05/06 要接的：身份与下标现在是两件事，`remove_the_model` 仍只认末位；删掉中间一份之后"身份不变、下标变"，逐模型图的键是身份 —— 图跟着模型那一段走，删掉一份时那一段跟着它走（本票保证的是"每段模型带一份图"，不是"删一份时那一格怎么搬"）。
- 07 要接的：曲线的读写落在 `scene.models[i].motion` 的那一格，与身份无关；但"改过的键清掉原块"那条判据要的逐字节往返，前提就是本票的三模型 fixed point。以后把格式升到第 4 版时，`AnOlderFormatIsRefusedInOneLineTest` 会跟着改版本号，"更新的那一版拒绝保持原形"那一条臂是那一次的守门。
