# 03: 模型池给每一份模型一个身份

**What to build:** 每一份模型实例拿到一个单调递增、删除不复用的身份；窗口的模型列表、结构视图的模型行与读数都报它（`#3` 这种形式）；"当前模型"这一格长出"没有"这一档，且只有一处说它。

**Blocked by:** 02

**Status:** resolved

- [x] 加入两份模型后，读数里当前模型报出身份与名字；删掉第一份之后，第二份的身份不变
- [x] 结构视图的模型行与窗口的模型列表显示同一个身份，外观一致
- [x] 存盘再开，两份身份与存盘前相同
- [x] 同一个 PMX 实例化两次，两份身份不同
- [x] 身份不复用：删掉一份再加入一份，新的拿到的是更大的号
- [x] 反证：让新加入的那份复用一个被删掉的号，上面最后一条必红

## 判不了什么

0 份时"当前模型缺席"那一格在下一票里判；本票只判"有一份或多份"时身份的形状。

## Comments

### 做了什么

分配器（`src/session/timeline.h` / `timeline_edit.cpp`）：删掉 `next_model_identity()`（"场景里最高的 + 1"，也就是删除之后会重发），换成池自己的一格 `identity_cursor_` 与 `allocate_model_identity()`（`++`，只增不减）。`append_model` 仍是"一份实例进场景的唯一落点"：没有身份的那一份（装载、追加）在这里拿到一个号；带着身份回来的那两份（工程文件、重做）就是它自己那一个，游标跟着长到至少它，于是之后下发的号不会撞上场景里已有的。删除（`remove_the_model`，今天只有"撤销一次追加"会调到它）不回退游标——那个号就这么被用掉了。

撤销记录带号（`src/session/app_session_load.cpp` 的追加路径）：`ModelAppendDelta` 里那份实例以前是"赋值之前"的副本（身份还是 0），重做时就从 `append_model` 再向池要第二个号；它今天只落在同一个数上，是因为旧分配器正好是"最高的 + 1"。现在记录在 append 之后取回场景里刚落地的那一份，号随记录走：追加一次（`#2`）、撤销、重做，读回来还是 `#2`。

`#3` 的拼法只此一处（`src/core/scene.h` 的 `model_identity_text` / `model_label_text`）。读数（`src/session/session_state.h` 与 `session_state.cpp`、`session_state_json.cpp`、`app_session.cpp`）新增 `model_identity` 那一格（`#3` 这种形式，与 `model_name` 并列）；结构视图的模型行（`src/session/row_model.h` / `.cpp`）在行模型里报同一个 `model_identity`，那一行显示的是 `#3` 加名字——与"窗口的模型列表"共用同一个拼法。

当前模型那一格长出"没有"这一档（`CurrentModel`：present + index，时机 `WhenTheCurrentModelIsNamed`）：`AppSession::current_model()` 是唯一说"现在没有当前模型"的地方（没有会话、或者那一份不在场景里，就是 present=false），`model_index` / `model_identity` 两格的在场都由它决定；没有第二个布尔位，0 也不再冒充"没有"（状态行文本里那两格读 `-`）。`AppState` 里 `model_index` 那一格换成 `CurrentModel`，读者一律先判 present（或落到 `.index`，越界仍按既有的具名拒绝）。

### 判据在哪

新模块 `tests/test_273_the_pool_hands_out_identities.py`（7 例，全绿）。无窗口：一条 `open_project` 起的一台宿主（`mmdm.exe --session start`，不链 Qt）上跑 `add_model` / `select_bone` / `state` / `row_model` / `undo` / `redo` / `save_project`；每一臂开始的那份单模型工程由 `timeline_dump --project-save` 现做。期望值来自资产的字节（PMX 头里那一段名字，模块自己解析）与产品自己写下的工程文件，没有一处来自被测实现自报的期望。

1. 第一条 → `TheReadingNamesTheCurrentModelsIdentityTest.test_the_reading_reports_the_identity_and_the_name_of_the_current_model`：工程打开读 `#1` 与资产名字；追加一份读 `#2` 与它的名字（`model_index=1` 同时判）；撤销这一次追加——**产品今天真的执行的那条删除只有"撤销一次追加"**（`remove_the_model` 的唯一调用者，它只能拿掉末尾那一份）——之后留下的那一份还读 `#1`、名字不变；重做回来还是 `#2`（号住在记录里）。字面意义上的"删掉第一份"要 05 的删除算子，本票没有它：判的是"拿走一份之后，留下的身份不动"这个形状。
2. 第二条 → `TheStructureRowAndTheReadingAgreeTest` 两条：对同一份实例，`row_model` 的 `model_identity` 与 `state` 的 `model_identity` 是同一串，模型行显示的是那一串加名字；第二份读另一个号。窗口的模型列表今天不存在（窗口里点名模型的只有结构视图那一行，`src/gui` 里没有任何列出多份模型的控件），所以票面说的两处今天是同一处：结构视图那一侧画的就是行模型那一行的 `name`（`structure_view.cpp` 逐行照抄 `row.name`），拼法只有 `scene.h` 一处，列表来的时候读的是同一处。
3. 第三条 → `TheIdentitySurvivesTheRoundTripTest`：存盘前后两侧读数相同，盘上那两段各自写下的 `identity` 数就是读数里那两个号；把存下的文档再开一次，两个号还是它们。
4. 第四条 → `TheSameAssetTwiceGetsTwoIdentitiesTest`：同一份 PMX 加两次，三份实例读 `#1` / `#2` / `#3`，三份名字一样（身份不是名字，也不是资产路径），盘上三段是三个不同的 `identity` 加同一条 `reference`。
5. 第五条 → `ADeletedNumberIsNotHandedOutAgainTest.test_a_new_model_never_takes_the_number_a_removed_one_had`：追加得 `#2`，撤销（那个号被拿掉），再加一份得 `#3`（更大）；再走一轮更大；存盘之后文件里是 1 与第三个号，被撤掉的号不在场景里也不在文件里任何一处。
6. 第六条 → 同模块 `test_a_reused_number_is_caught`：拿产品自己刚答的那一份读数，把 `model_identity` 改成被撤掉的号，第五条那条判据（`the_pool_gave_a_new_number`）必红。

### 先红后绿

先红：模块先写、产品一个字没改（分支上 `c3f83d55`，只加了那个测试文件），同一条命令：

```
mise run test --no-build --pattern test_273_the_pool_hands_out_identities -j 4
[RESULT] passed 0, failed 7, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=7 passed=0 failed=7 errored=0 skipped=0 unknown=0 => not green
[FAIL] test_273_the_pool_hands_out_identities.ADeletedNumberIsNotHandedOutAgainTest.test_a_new_model_never_takes_the_number_a_removed_one_had: AssertionError: unexpectedly None : the state reading carries no model_identity cell (the appended model): the current model's identity has to be one of the cells the reading reports, in the form #3
[FAIL] test_273_the_pool_hands_out_identities.TheStructureRowAndTheReadingAgreeTest.test_the_model_row_shows_the_number_the_reading_reports: AssertionError: unexpectedly None : the state reading carries no model_identity cell (model 0): the current model's identity has to be one of the cells the reading reports, in the form #3
```

那两行判词后面跟着"当时那一份读数"的全文，这里截掉了；七条红臂的红因是同一句（那一格不在），第五条要的"更大的号"在产品改好之后才有得判。

同一份产品上"重号是可能的"那一条，用产品自己的字节量（build/ 下的一段一次性探针，跑完不留；同一台无窗口宿主上：开工程、加一份、存盘、撤销、再加一份、存盘，取每段写下的 `identity`）：

```
identities after the first add: [1, 2]
identities after undo+add: [1, 2]
```

反证（产品级）：只把分配器改回 03 之前那一个（"场景里最高的 + 1"），别的都不动，同一条命令：

```
mise run test --no-build --pattern test_273_the_pool_hands_out_identities -j 4
[RESULT] passed 5, failed 2, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=7 passed=5 failed=2 errored=0 skipped=0 unknown=0 => not green
[FAIL] test_273_the_pool_hands_out_identities.ADeletedNumberIsNotHandedOutAgainTest.test_a_new_model_never_takes_the_number_a_removed_one_had: AssertionError: '#2' == '#2' : the pool handed out '#2' again: a number a removed model instance had is never handed out a second time
[FAIL] test_273_the_pool_hands_out_identities.ADeletedNumberIsNotHandedOutAgainTest.test_a_reused_number_is_caught: AssertionError: '#2' == '#2' : the pool handed out '#2' again: a number a removed model instance had is never handed out a second time
```

前一至四臂与第二份那一臂仍绿：这一次坏的只有"删除不复用"，判据点名的是它。

还原之后（提交 `9de26532`，`dirty=no`），同一条命令：

```
mise run test --no-build --pattern test_273_the_pool_hands_out_identities -j 4
[RESULT] passed 7, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green
```

既有判据的窄跑（同一个提交，`-j 4`，一次跑完：这一批判"当前模型那一格 / 模型行 / 状态读数"的模块，含窗口那几支）：

```
mise run test --no-build --pattern 'test_123*|test_126*|test_127*|test_190*|test_191*|test_194*|test_202*|test_204*|test_248*|test_253*|test_254*|test_256*|test_258*|test_259*|test_260*|test_261*|test_263*|test_268*|test_273*|test_61*|test_184*|test_213*|test_214*|test_153*|test_133*|test_106*|test_62*' -j 4
#20261028T113633Z-pattern-j4 pattern D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p03@9de26532 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p03\build\mmdm.exe (dirty=no, branch=p03-identity-pool, exe-sha256=a30df4f2aa8f9638cec5f7b2866b56c0325f2fcfafec4648805fbab087818bd7, cpus=14, stale=no)
counts: cases=285 passed=285 failed=0 errored=0 skipped=0 unknown=0 => green
```

同一提交上，判"宿主分布那张表"那一族（本模块在 `tests/window_ledger.py` 里多一条）：

```
mise run test --no-build --pattern 'test_run_all_tiers*|test_run_all_cold_start_budget*|test_run_all_stale_guard*|test_tools_mise_test*|test_readings_report_writers*' -j 4
counts: cases=69 passed=69 failed=0 errored=0 skipped=0 unknown=0 => green
```

整档快档没有跑：那是收尾那一步（调度者做）。

### 判不了什么

- 0 份模型的会话里"当前模型缺席"这一格：本票只把那一档的形状搭出来（`CurrentModel` + `WhenTheCurrentModelIsNamed`），判它的是 04；本模块每一臂都至少留一份模型。
- 字面意义上的"删掉第一份"：今天产品真的执行的删除只有"撤销一次追加"，它只能拿掉末尾那一份；中段删除、重排之后身份不动是 05。
- 分配器只在一份会话的寿命里记得自己发过什么号。工程文件里只有活着的身份、没有游标，所以"存盘再开之后，刚才被撤掉的那个号也不发"今天没有任何一处记得（04/05 若把游标写进工程，第五条要跟着改）。本票判的是同一份会话里删除之后的追加。
- 窗口的模型列表：它今天不存在，所以"两处显示同一个身份、外观一致"今天是"结构视图那一行与读数"，判的是行模型的读数，不是像素。
- 身份进工程文件、缺身份 / 重号在装载期被拒：02 与 `test_268` 的事，本模块只在它成立的前提下读那两格。

### 越界与跨票

- 当前模型那一格换形状的机械一路：`src/session/app_session_edit.cpp` / `app_session_keys.cpp` / `app_session_readings.cpp` / `app_session_load.cpp` / `app_session_rows.cpp` / `session_borrow.cpp`、`src/gui/time_view.cpp` / `the_catch_up_seam.cpp`（`.index` 与 `!present`）。行为一处没变，05 拿到删除与重排时，这几处按 `present` 判的地方就是现成的入口。上传账那一片（`app_session_view.cpp` / `interface_reading_operators.cpp` / `viewport_scene.cpp`）与皮肤计数一个字节没碰；`project_file*`、gizmo、动作写回、身份前缀串同样没碰。
- 测试机器那半边：`tests/window_ledger.py` 的 `WINDOWLESS_HOST_MODULES` 加一条（本模块没有窗口）；`tests/instrument_self_report.py` 与 `tests/test_123_session_state_shape.{cpp,py}` 认了这一档新时机（探针那一份 `SessionStateCells` 也填上了 `current_model` 与 `#4`）；`tests/test_254` 的"模型行叫什么"改成"身份加名字"（03 的契约）。
- 05 不必再决定：号由池发、号随撤销记录走、删除不回退游标；"没有当前模型"只有 `CurrentModel::present` 一处，不许另立布尔；模型行与列表的拼法只有 `scene.h` 一处（`model_identity_text` / `model_label_text`）；读数里 `model_identity` 是 `#3` 文本、`model_index` 仍是一次性的下标（重排不许用它当身份）。删除算子落地时，撤销侧"只认末位"那条假设要换成记录里点名的那一份，身份不用再动。
- 06 不必再决定：同一条 `model_identity` 格与同一个拼法，别为列表另起一套；本票没有新立读数通道。
- ADR（"身份由带版本的那一格承担，下标只是顺序；有会话不等于有模型"）与词汇表那两条不在本票。
