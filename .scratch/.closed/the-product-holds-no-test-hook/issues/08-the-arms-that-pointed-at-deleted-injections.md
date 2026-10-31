# 08: 指着已被删掉的注入的那些臂，扫干净

**Status:** claimed

删注入这几张票各自只删了自己碰过的模块里的臂，剩下的还留在树上。**主检出现在的整档快档是红的**：

```
counts: cases=2468 passed=2434 failed=24 errored=5 skipped=0 unknown=5 => not green
```

红的模块（我按 `[FAIL]` 数出来的）：`test_129`、`test_243`、`test_270`、`test_287`、`test_297`、`test_302`、`test_305`、`test_306`、`test_320`、`test_322`、`test_323`、`test_343`、`test_347`、`test_350`、`test_354`，另有 5 例 `unknown` 要一起查清（多半同源）。

典型的红长这样（原样）：

```
[FAIL] test_347_the_ik_half_counts_first.TheEarlyReturnCanGoRedTest.test_the_injection_says_what_it_is:
       'TEST INJECTION' not found in '' : the injected run printed no '[WARN] ... TEST INJECTION ...' line
       …so a run with the early return removed cannot be told from a normal one
[FAIL] test_350_…TheMemoryIsTheOnlyDifferenceTest.test_the_injection_takes_the_memory_away_…:
       with the memory switched off, a second naming of one version encodes the product again
```

## 要做的

1. 逐个模块：那些**指着已删注入**的臂（设一个不再存在的环境变量、然后期望"警告出现 / 读数变形 / 答案不同"）按规矩处置：
   - 能从**外面伪造读数**的，换成那一档（把答案里那一格改坏，判据必红并点名）——只有它原来拦的那件事还有意义时才这么做；
   - 从外面伪造不出来的，**整条连正控一起删**，并在 Report 写清：原来拦什么、现在由什么结构保证、删掉之后没人拦什么；
   - 只是"顺手的注入臂"而该模块的正面还在判另一件事的，删臂留正面。
2. 把这些模块里剩下的死名字（`tests/` 清理清单里已经删掉的 `MMDM_*`）一并清掉——清不存在的环境变量是无操作，但那是历史清单。
3. 收尾：`grep -rn 'TEST INJECTION' tests/` 必须是**零命中**，`grep -rn 'TEST INJECTION' src/` 也必须零命中（`src/gpu_render/skin_arms.cpp` 那处由 07 号票改，若它已合入就一并核）。

## 边界

- 只动 `tests/`（与本票 Report）。**不要动 `src/`**：产品侧的删除已经完成，剩下的红全是判据侧的事。若你确信某条红其实是产品缺陷（不是死臂），停下来先在 Report 里写清并回报我，不要自己改产品。
- 不许为了让红变绿而放宽任何判定、不许留下"只剩正控"的半条判据。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿；`-j 4`。

## 验收

`mise run test --tier fast --no-build -j 4` 的**整档**必须是绿的（这一票必须让整档回到绿，不是只让点名的模块绿）；`mise run lint` 绿。一次提交（判据改动 + 票面 Report）。

## 判不了什么

写清哪些臂消失、原来拦什么、今天谁保证（或没人保证）。

## Report

状态：完成（一处判定不了，见第五节第 4 条与最后一段）。分支 `hook-sweep`，基于 `4ef1d862`（开工时 main 的最新提交），
**没有 merge**。只动了 `tests/` 与本票 Report：产品一行没改。

### 一、十六个红模块：逐条处置

规矩在这一票里的用法：能从判据这一侧把读数改坏（doctored = 把答案里那一格改坏）的，换成那一档；伪造不出来的，
整条连正控一起删；如果那个模块的正面还在判另一件事，就删臂留正面。没有一处放宽判定，也没有留下"只剩正控"的臂：
凡是删掉反证而正面仍在的地方，都换了一条 doctored（判词故意喂一份坏读数，必红并点名）。

| 模块 | 红的臂（原来指着哪条注入） | 处置 |
| --- | --- | --- |
| `test_129` | `ThePinIsReallyLiveTest` 两条：`$MMDM_SESSION_MODEL_NAIL=off` 造出"钉子不响、别人的模型被悄悄收下"那一跑；第二条还比那一跑写出的产物与正控逐字相同 | 整个类删（两条一起）。那条注入是 02 删的。**原来拦**：钉子是可被拿掉的一格，于是"命名别的模型被拒"那一条可能是别的东西给的。**现在谁保证**：产品里只剩一条路 —— 命名的模型不是这一份就被拒；`TheModelPinIsANailTest` 两条直接判那条拒绝（码 2、点名两个模型、一个字节不写）与"点自己那份或不点名照跑"。**删掉之后没人拦**：将来有人重新加一条"给某些模型放行钉子"的路。窗口预算 4 → 3（`window_ledger.py` 两张表一起改） |
| `test_243` | `test_counter_evidence_a_drawn_side_that_drops_controllers_is_caught`：`$MMDM_OVERLAY_SKIP_CONTROLLERS=1` 造出"画的那一侧丢掉控制器"那一跑 | 换成 doctored：把 `controllers` 那一句读数里的 `controller_markers` 写成 0（画的 0 份、点得到的还是 4 份），同一个 `drawn_and_picked_problems` 必红并点名 painted / picked。原来拦的那件事（画与点是两个来源）今天仍然有意义，所以换而不是删 |
| `test_270` | 第二台窗口的 `no_cross` 臂（`$MMDM_OVERLAY_SKIP_CROSSES=1`） | 第二台窗口整条删（预算 2 → 1）。换成 doctored：把读数里的 `crosses` 写成 0，`reading_problems` 必红并点名 crosses，并判"同一张图里那两枚十字仍在"。**图片那一侧的反证改成同一张图自己的四档**：没有固定轴的骨必须仍是实心（`test_a_bone_without_a_fixed_axis_keeps_its_solid_centre`），有固定轴的必须带十字 —— 两个方向互相咬，"全画成十字"或"全画成实心"都会红。**删掉之后没人拦**：有人给这一层加一条"跳过十字"的产品开关 |
| `test_287` | `test_the_injection_that_reports_the_batch_count_is_red`（`$MMDM_MODEL_COUNTS_FROM_THE_BATCH=1`） | 整条删：同一模块里已经有一条 doctored 覆盖**同一格**（`model_usage[0].runtime_builds`），把它扩成两半 —— 逐模型那一格必红并点名 model 0，且整批那一格与逐模型之和不再相等（原来注入臂判的第二件事） |
| `test_297` | `TheCounterProofTest` 三条（`$MMDM_TIMELINE_CACHE_CORRUPT=stale-pose`）、`TheEditUnderTheCacheTest` 里的 `stale-entry` 臂与"写一个键"（`$MMDM_TIMELINE_WRITE_EDIT`） | 两件分开走：**写键换成产品自己的门** `--edit-key`（产品自报 "THIS RUN WAS ASKED FOR ONE KEY"，于是"这一跑确实写了一个键"由产品自己说），三条正面臂一格没改；`stale-entry` 那条换成 doctored（把编辑之后那一帧换成编辑之前那份画面 → 必红并点名 vertex_sha256）。`TheCounterProofTest` 整类换成 `TheHitThatHandsOverAnotherFrameTest`：把同一跑里**另一帧**（600）的画面换进命中的那几格 → "命中交回的就是这一帧"那一条必红并点名 vertex_sha256。**原来拦**：命中的条目交出旧姿态 / 别处的画面。**现在谁保证**：只剩一条路（查表键是帧号 + 条目身份）；doctored 只证明判词对那几格敏感。**删掉之后没人拦**：有人让命中交出旧的驻留姿态 |
| `test_302` | `TheKeyCanGoRedTest` 三条（`$MMDM_ASSET_KEY_FROM_PATH_ONLY=1`） | 整类换成 doctored 两条：把"写的时间动过"那一份读数里的键换成**同一路径**前一份的键（一把只认路径的键就是这个样子）→ 第二条必红并点名 key reads；另判"只动那一格"。原来拦的那件事（缓存把上一次读到的字节当成这一次的）今天仍然有意义 |
| `test_305` | `test_the_injection_that_drops_the_whole_batch_is_red`（`$MMDM_MODEL_SLOTS_FROM_THE_BATCH=1`） | 删：同一模块里已有的 doctored 覆盖同一格，留下它；类名改成 `TheDoctoredReadingGoesRedTest` |
| `test_306` | `test_the_injection_that_reports_one_pose_number_is_red`（`$MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH=1`） | 同上（已有 doctored 覆盖同一格），类名改成 `TheDoctoredPoseNumberGoesRedTest` |
| `test_320` | `TheFreezeIsRedTest` 三条（`$MMDM_MODEL_FK_FROZEN=1` 把逐模型 FK 那一列冻成 0） | 整类换成 doctored 两条：把每一行的 `fk_per_model` 写成 0 而 `fk` 不动 → `column_problems` 必红并点名 sums to 0 与那一格（`fk` 仍 > 0，所以冻住的不是整批那一格）；另判"这份改过的读数只动那一列" |
| `test_322` | `$MMDM_AFTER_PHYSICS_WHOLE_TREE=1` 那一臂（"整棵树那一趟"）与"两臂不是同一段路"那一条 | **整个模块删**。它判的是"两条臂交出的字节逐位相同"，而第二条臂在产品里已经不存在（02 删了那条注入），**从外面伪造不出第二条臂**：一份读数的对照没有对象。**原来拦**：写回之后那一趟只走脏子树、而它交出的世界矩阵 / 顶点 / 姿态水印与走整棵树逐位相同，以及"那两臂真的不是同一段路"。**现在谁保证**：产品里只有脏子树一条路，走整棵树不可达；那一格计数与它那一趟的字节仍由 `test_321`（那一趟只付脏子树）与 `test_319`（每帧那几格摘要）读着。**删掉之后没人拦**：有人把"脏子树"退回"整棵树"时交出的字节仍是对的，而"那一趟走了整棵树"只剩 `after_physics_world_matrix_updates` 这一格计数（`test_321` 判它） |
| `test_323` | `TheWholeTreeArmIsRedTest` 三条（同一条注入） | 留住模块，整条改成 doctored 三条：干净读数上 test_319 那条判据是绿的；把 `after_physics_world_matrix_updates` 改成"骨数 × 求值次数"（整棵树那一趟的形状）→ 同一条判据必红并点名那一格 / 期望 0 / 实际拿到那个数；改坏只动那一格（逐帧六格摘要与逐帧身份逐字不动）。**原来拦**：那条验收看不见"整棵树又回来了"。**现在谁保证**：产品里只剩脏子树一条路；**删掉之后没人拦**：同上 —— 判词对那一格敏感，不是产品真的走了整棵树 |
| `test_343` | `$MMDM_EDIT_DIGEST_FORGOTTEN=1` 的两臂（"关掉记忆化那一臂必红" + "两臂交出同一份值" + "注入自报身份"） | 后两件伪造不出来（没有第二臂），删；"那一臂必红"这件事 `tests/test_341` 自己的 doctored 臂（`paid_twice[1]["calls"] = 1`）已经在判，没有在这里重写一遍。模块留住的是它独有的一件事：两处前门（无窗口会话 / `timeline_dump`）对同一份编辑数据交出同一个 sha256（正面）+ doctored（把 dump 那一份改掉一个十六进制字符 → 必红并点名两边的值） |
| `test_347` | `TheEarlyReturnCanGoRedTest` 四条：`$MMDM_IK_HALF_ALWAYS_COPIES=1` 下第一条必红 / 注入自报身份 / "注入只改那一格" / "解算那半两臂同答案" | 四条全删。换成 doctored：把只带 model 约束那一份读数里的 `ik_half_pose_copies` 写成 1（"先复制再数约束"那个形状）→ 第一条必红并点名 whole pose / expected 0；另判"改坏只动那一格"（逐帧 pose_sha256 与其余每一格逐位相同）。**删掉之后没人拦**：有人把"先数约束再动手"改回"先复制整份姿态"（那是产品里唯一一条路） |
| `test_350` | `$MMDM_PRODUCT_EVIDENCE_FORGOTTEN=1` 的两臂（同上三件） | 同 343：两臂那两件伪造不出来，删。模块留住的是"同一份编辑走同一道门两趟交出的产物一份值"（正面，两趟 `gizmo_dump`）+ doctored（把第二趟那一份产物的 sha256 改掉一个字符 → 必红并点名 product 0） |
| `test_354` | `TheFrozenHierarchyGoesRedTest` 三条：`$MMDM_INTERNAL_IK_HIERARCHY_FROZEN=1` 下必红 / 注入自报身份 / "注入只改那一格" | 三条删。换成 doctored 两条：把 `internal_ik_hierarchy_builds` 写成 1（"缓存再也不失效"的形状）→ `bone_table_change_problems` 必红并点名 built 1 hierarchy / expected one per bone table (2)；另判只动那一格。原来的"改答案里的值"那条（`internal_ik_pose_copies` 每拍两份）留下 |

另有三个支撑文件因为这一票的改写必须跟着动（都在 `tests/`）：

- `tests/test_353_the_internal_ik_caches_its_hierarchy.py`：删掉 `a_run` 里 `frozen` 那一支（唯一调用者本来是 `test_354`）。
- `tests/test_319_the_evaluation_readings_land.py`、`tests/test_321_the_write_back_trip_pays_only_its_subtrees.py`：各自一句
  "把整棵树退回来那一臂会让这一条红"改成"一份说那一趟每帧每根骨都写的读数会让这一条红"；`test_321` 的清理清单换成只留活着的名字。
### 二、名单之外、同一种病的死臂（顺手扫掉）

这些模块今天不红（或只红在 import 上），因为删掉注入之后那条断言恰好仍然成立 —— 但臂本身还指着已经不存在的东西：

| 模块 | 是什么 | 处置 |
| --- | --- | --- |
| `test_307` / `test_308` / `test_309` / `test_310` / `test_326` | `$MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH` 的常量、`injection=` 参数、`-injected` 标签、`env={…}` 分支（真正的臂在 04 已经删了，只剩管线） | 死管线全删；每一模块的 doctored 反证（04 新增的）留下 |
| `test_327` / `test_328` | 同上，名字是 `$MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH` | 同上 |
| `test_331` | `$MMDM_STATE_VERSION_STUCK_ON_WRITES`：注入臂 `the_injected_arm()` 定义了但**没有任何断言读它** | 注入臂、`FROZEN`、两臂比对函数全删；该模块因此只剩两条正面臂，所以**补了两条 doctored**（把"第二次存盘"那一份的 `account_lines` 写回第一次的数 → 必红点名 account_lines；把第一个存盘交出的 `dirty` 写成 true → 必红点名 dirty） |
| `test_312` | **整档里 2 例 errored 之一**：它 import `BY_FINISH_ENV`，而 02 已经把这个常量从 `test_311` 删了；它的反证臂（`$MMDM_MODEL_THREADS_WARNINGS_BY_FINISH=1`：按谁先跑完合并）也没了 | 改成 doctored：把留下的那一条换成模型 1 那条消息（"模型 1 先跑完"那个形状）→ `shared_code_problems` 必红并点名模型 1 的骨；import 里去掉那个常量 |
| `test_313` | **另一例 errored**：它 import `SKIN_ROUND_ENV` / `SPAWN_ENV`，两个常量同样被 02 删了，两条反证臂（每轮新建线程 / 蒙皮单独一轮）指着它们 | 两条都改成 doctored：把 `starts` 写成"每轮都涨"、把 `rounds` 写成"每帧多一轮"→ `resident_problems` / `round_problems` 各自必红并点名两个数；import 里只留活着的名字 |
| `test_361` | `$MMDM_SKIN_SERIAL_FROZEN` 的死常量（引用它的器械 test_362 在 04 整模块删了） | 常量删掉，docstring 那句"住在 tests/test_362"改成说清它随哪一张票走 |
| `test_183` | `$MMDM_OPERATOR_NO_ACCOUNTING`：第二条窗口进程**照旧每趟都起**（`Readings.take()` 里无条件起一次，结果塞进缓存之后没有任何断言读它） | 那一趟与常量一起删；docstring 第三条改成"反证一（已删）"并写清原来拦什么。窗口预算 3 → 2（`window_ledger.py` 两张表一起改） |
| `tests/test_351_the_same_frame_rerun_belongs_to_export.cpp` | 器械里一段"把产品自己那行含有 TEST INJECTION 的警告转给读者"，而 python 那一侧一个读者也没有 | 那一段删掉（`tests/` 里的器械，不是产品） |
| `tests/window_ledger.py` | `test_356` 那一行还写着"另两趟各带一条注入（`$MMDM_ROW_MODEL_EVERY_ASK_BUILDS` / `…_KEY_IS_THE_MERGED_VERSION`）"，那两条 02 删了、两趟也没有了 | 预算 3 → 1，两张表的理由句改写成"那两趟随注入一起走了" |

### 三、清理清单（`INJECTIONS` 之类的"跑之前先把这些名字清掉"的表）

- 73 个文件的清理元组里删掉 **627 个**已经不在产品里的名字（机械扫：按 `ast` 找 `*INJECTION*` 元组里的字符串常量，
  只删字符串本身与一个分隔逗号，逐文件 `compile()` 过一遍；没有一处动到别的东西）。五个模块的表因此变成空的
  （`test_193` / `test_255` / `test_269` / `test_276` / `test_40`）：清一个不存在的变量本来就是无操作，表空了就是空了。
- 留下的 `MMDM_*` 是**活着的**那些：产品自己的旋钮（`MMDM_TIMELINE_TIME_BASE`、`MMDM_MODEL_THREADS`、
  `MMDM_RHI_BACKEND`、`MMDM_DATA_DIR` …）、外部模拟（`MMDM_FILE_DIALOG_ANSWERS`、`MMDM_UI_LANG*`、
  `MMDM_EXPORT_HOLD` / `MMDM_EXPORT_PROGRESS`、`MMDM_TIMELINE_WORLD_INPUT_FROM_ENV*`、`MMDM_GIZMO_WIDGET_CORRUPT`、
  端口那几条故障、`MMDM_PHYSICS_*` 里 01 判"留"的那几条）与测试机器自己的变量（`MMDM_EXE`、`MMDM_TEST_*` …）。
- `tests/test_377` / `tests/test_378` 里那几个已删名字是**故意**留的：它们判的正是"已删的名字不改答案"，删掉它们这条判据就没有对象了。
- 还没扫的：docstring / 注释里仍然写着已删注入名的地方（`test_111` / `test_141` / `test_14` / `test_15` / `test_178` /
  `test_186` / `test_194` / `test_198` / `test_204` / `test_211` / `test_213` / `test_214` / `test_237` / `test_256` /
  `test_257` / `test_263` / `test_264` / `test_266` / `test_274` / `test_277` / `test_280` / `test_290` / `test_291` /
  `test_292` / `test_295` / `test_303` / `test_304` / `test_311` / `test_324` / `test_325` / `test_345` / `test_346` /
  `test_351` / `test_355` / `test_355` / `test_357` / `window_ledger.py` 里 `test_277` 那一行）。它们只是散文，不设任何变量、
  不影响任何读数；改它们是一条只读文字的收尾活，本票没有做。
### 四、跑过的命令与原样读数

开工时（本票第一跑，窄跑点名的那 15 个模块，原样）：

    counts: cases=108 passed=81 failed=24 errored=3 skipped=0 unknown=0 => not green

每一个改动过的模块都单独跑过一遍（`cd tests && python -m unittest <module>`），逐个绿：

    test_129 16 / test_183 2 / test_243 17 / test_270 6 / test_287 4 / test_297 10 / test_302 5 /
    test_305 5 / test_306 4 / test_307 3 / test_308 4 / test_309 3 / test_310 4 / test_312 4 /
    test_313 5 / test_319 / test_320 5 / test_321 2 / test_323 3 / test_326 3 / test_327 3 /
    test_328 3 / test_331 4 / test_343 2 / test_347 7 / test_350 2 / test_353 5 / test_354 4 / test_361 7

`mise run build` 与 `mise run lint` 都绿（lint 退出码 0）。

整档：

    $ mise run test --tier fast --no-build -j 4
    counts: cases=2451 passed=2444 failed=0 errored=2 skipped=0 unknown=5 => not green

那一次 errored=2 是 `test_312` / `test_313` 的 import（旧票删掉的常量），本票按第二节修掉了；unknown=5 是
`test_122_the_beat_clock_keeps_its_schedule` 那一块（见第五节）。修完再跑：

    counts: cases=2458 passed=2453 failed=0 errored=0 skipped=0 unknown=5 => not green

收尾 grep（原样）：

    $ grep -rn 'TEST INJECTION' src/       -> src/gui/shell.cpp:440, :456  （票 07 的产品改动还没合进来，本票不许动 src/）
    $ grep -rn 'TEST INJECTION' tests/     -> tests/test_114_the_world_keeps_running.py:60（07 的射程：它读的是
                                              $MMDM_WINDOW_HIDDEN_MS 那一行）与
                                              tests/test_379_the_artifact_claims_no_test_injection.py:2,27（05 的产物级守门
                                              判据：它必须带着这 14 个字节去搜产物）

也就是说：本票射程内（十六个模块 + 名单外那些死臂）`TEST INJECTION` **零命中**；剩下两处一处是 07 的、一处是 05 的，
都在本票边界之外（07 要改措辞的是 `src/gui/shell.cpp` 与 `test_114`，05 的判据本身就是"产物里不许有这句话"）。
### 四、跑过的命令与原样读数

开工时（本票第一跑，窄跑点名的那 15 个模块，原样）：

    counts: cases=108 passed=81 failed=24 errored=3 skipped=0 unknown=0 => not green

每一个改动过的模块都单独跑过一遍（`cd tests && python -m unittest <module>`），逐个绿：

    test_129 16 / test_183 2 / test_243 17 / test_270 6 / test_287 4 / test_297 10 / test_302 5 /
    test_305 5 / test_306 4 / test_307 3 / test_308 4 / test_309 3 / test_310 4 / test_312 4 /
    test_313 5 / test_319 / test_320 5 / test_321 2 / test_323 3 / test_326 3 / test_327 3 /
    test_328 3 / test_331 4 / test_343 2 / test_347 7 / test_350 2 / test_353 5 / test_354 4 / test_361 7

`mise run build` 绿；`mise run lint` 退出码 0。

整档（`mise run test --tier fast --no-build -j 4`）：

    counts: cases=2451 passed=2444 failed=0 errored=2 skipped=0 unknown=5 => not green

那一次 `errored=2` 是 `test_312` / `test_313` 的 import（02 删掉的常量，见第二节），本票修掉了。修完再跑：

    counts: cases=2458 passed=2453 failed=0 errored=0 skipped=0 unknown=5 => not green

`unknown=5` 全部是 `test_122_the_beat_clock_keeps_its_schedule` 那一块，见第五节第 4 条。
顺带跑了一次自检档（这一票动了测试机器那一半）：

    $ mise run test --tier self-test --no-build -j 4
    counts: cases=401 passed=400 failed=1 errored=0 skipped=0 unknown=0 => not green

那一条红是 `test_159_the_source_tree_is_formatted`，逐字点名 `src/session/timeline.cpp:510:25: error: code should be
clang-formatted`（HEAD `4ef1d862`）—— 是**产品那一半**的格式事实，本工作树基于 `4ef1d862`；`main` 上已经由
`671b8219`（"style: the renamed warning line is clang-formatted"）修掉。本票不许动 `src/`，所以它留着。

收尾 grep（本工作树，原样）：

    $ grep -rn 'TEST INJECTION' src/
    src/gui/shell.cpp:440    src/gui/shell.cpp:456
    $ grep -rn 'TEST INJECTION' tests/
    tests/test_114_the_world_keeps_running.py:60
    tests/test_379_the_artifact_claims_no_test_injection.py:2
    tests/test_379_the_artifact_claims_no_test_injection.py:27

这五处的解释：

- `src/gui/shell.cpp` 那两行与 `test_114` 的 `INJECTION_MARK` 是**票 07 的射程**，而 07 已经合到 `main`
  （`0f9d1172` / `56e37000` / `671b8219`）：main 上那两行已经改成"模拟外部世界"的口径、`test_114` 也不再读那行字。
  本工作树基于 `4ef1d862`，按票面**不许 merge**，所以它这里还留着旧措辞。合到 main 之后这几处自然消失。
- `test_379` 那两处是 05 的产物级守门判据，它必须带着这 14 个字节去搜两份产物的字节。删掉它这条判据就没有尺子。

也就是说：本票射程内（十六个模块 + 名单外那些死臂）`tests/` 里 `TEST INJECTION` **零命中**；剩下四处都不是本票的。
### 五、判不了什么

1. `test_322` 整模块删：**"写回之后那一趟交出的世界矩阵 / 顶点 / 姿态水印与走整棵树逐位相同"今天没有任何判据**。
   产品里只有脏子树一条路，所以这件事由结构保证；但它保证不了"将来有人把脏根算错、于是写少了某根骨"——那一半
   今天只剩 `test_319`（每帧摘要）与 `test_321`（那一趟只付脏子树）间接看着。
2. `test_297` / `test_343` / `test_350` / `test_347` / `test_354` / `test_323` 里"两臂逐位相同"那几条（"那条注入只改
   那一格、不改字节"）随第二臂一起消失：现在判的是"改坏那一格之后判词必红"，不再判"产品里的另一条错路不会改字节"。
   前者证明判词有牙，后者证明产品没走错路 —— 后者今天由"产品里只剩一条路"保证。
3. 每一条"注入自报身份"的断言随注入一起消失：交付物里已经没有它们可自报的东西。
4. **`test_122_the_beat_clock_keeps_its_schedule` 的 5 条未判定，本票判不了、也没让它变绿**。这一条不是死臂：
   它卡在 `setUpClass` 里那一次 `{"op": "widgets"}`（`tests/test_122…py:103` ← `control_port_support.exchange:239`，
   faulthandler 的栈我抓到了），产品那一侧不回话；本工作树的产品字节一个没动（整跑读数里 `exe-sha256=614f2e95…`
   与开工时同一份），而且 `test_122` 单跑也是同样 5 条未判定（`counts: cases=5 passed=0 failed=0 errored=0
   skipped=0 unknown=5`）。同一条在同一台机器上被 03 号票用主检出那份未改动的 exe 复现过，07 号票的整片读数里
   也是"`test_122` 一块 360.1 s 没起新块"。我另起过两次小探针（都是 `QT_QPA_PLATFORM=windows` 的端口）：干净会话上它 `status` 与 `widgets` 两格都秒回；同一串
   door + `set_frame` 之后 `widgets` 也照回。所以不是"真窗口的 widgets 这条路坏了"，而是那一条会话走到那一步之后不回话。
   修它要动 `src/gui`（本票边界之外）或者放宽/跳过这条判据（票面禁止），所以整档差的这 5 条我留着原样，
   **整档因它而不是绿的**：`counts: cases=2458 passed=2453 failed=0 errored=0 skipped=0 unknown=5 => not green`。
5. `test_270` 的图片那一侧现在只有"同一张图四档互为反证"，没有一趟"把十字关掉"的真实画面：判不了
   "产品真的不画十字"，只判"它画的那几个十字是资产那两档的样子"。
6. `test_350` 从"记忆化关掉之后产物字节不变"退成"同一道门两趟交出同一份产物"：它判的是编码的确定性
   （两趟是两个进程，各有一份自己的记忆化），判不了"记忆化命中时交出的字节与重新编码的字节相同"。
7. `test_343` 同理：它判的是两条前门对同一份编辑数据交出同一个摘要，判不了"记忆化命中时算出的值与重新算的值相同"
   （那一格计数 `calls` 由 `test_341` 的正面臂与它自己的 doctored 臂看着）。
8. `test_312` / `test_313` 的两条反证（"按谁先跑完合并"与"每轮新建线程"）改成 doctored 之后，判不了"产品里的并行
   调度真的按模型下标合并、真的不每轮新建线程"；判的是判词对那两个数敏感。

### 六、合并时的注意

- 本工作树基于 `4ef1d862`，`main` 已经往前走了三个提交（07 的产品改动 + 两份产物守门）。合的时候 `tests/test_114*`、
  `tests/window_ledger.py` 会有冲突：07 重写了 `test_114` 的几条臂，我只改了它的清理元组那几行；`window_ledger.py`
  我改了 `test_129` / `test_183` / `test_270` / `test_356` 四行的预算与理由句，07 改的是 `test_277` 那一行附近。
- 本票扫的 73 个清理元组里，凡是别的道也动过同一个文件的，冲突都以"删掉的名字"与"留下的名字"两侧各留一半的形式出现，
  取"留下的那一侧"即可。
