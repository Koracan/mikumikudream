# 13: 上传账常驻一格"这一拍蒙了几次"

**What to build:** 账上"这一拍蒙了几次"是常驻的一格，取自装配那一侧的计数；上传记录里不再另存同一个数，"没有上传"不再是这一格缺席的理由。

**Blocked by:** 无

**Status:** resolved

- [x] 一拍里没有任何上传记录时，账里仍报出"蒙了几次"（今天这一步直接早退，必红）
- [x] 有上传记录时，账里只有一个数，不再两处
- [x] 装配每拍清零、每蒙一份加一的语义不变
- [x] 那条"一拍不重蒙"的判据搬到窗口侧（判据本身不改）
- [x] 反证：注入"这一拍不清零"，读数必红

## 判不了什么

不判渲染后端之间谁多蒙了一次。

## Comments

### 做了什么

这一格的家是装配自己那一份输出：`ViewportScene::skin_count`（`src/session/viewport_scene.cpp` 里每拍清零、每蒙一份加一，那三行一个字没改）。上传账读的是**窗口手上那一批**（`Viewport::scene()`，也就是装配交下来的那一份场景）里的它 —— 不是从上传记录里抄来的第二个数。

拆掉的拷贝：`UploadFacts::skin_count`、`RenderCoreFrame::skin_count`，以及把它搬过去的两行（渲染核心 `tally.facts.skin_count = frame.skin_count`、视口控件 `frame.skin_count = scene_.skin_count`）。今天 `grep -rn skin_count src/` 只剩四处说法：装配的数（`viewport_scene.h` 的两格、清零、加一、场景 JSON）、窗口那一批的读者（上传账算子）、`appearance` 那条读数（它读自己刚做的那一次装配）、会话那一份账（`note_viewport_ledger`，读 `resident_assembly_`）。

"没有上传"不再是这一格缺席的理由：`uploads == 0` 那道提前返回在两处都换成了"照答这一格、把空账点名"。答案里 `uploads=0` 仍是真读数（一次也没传），`skipped` 那一格换成那句话（not one upload record ... not one upload cell of this answer is a reading ...），那句人读的话降成 `[WARN]`。离屏那一条具名拒绝一个字节没改：那道缝本身不存在时仍然拒答。

会话那一份账（`src/session/app_session_view.cpp` 的 `note_viewport_ledger`）同样处理：读装配自己数的那一格（`resident_assembly_.skin_count`），空账点名而不拒答。

### 判据在哪

新模块 `tests/test_272_the_ledger_keeps_the_skin_count.py`（4 例，一跑起 2 个真窗口进程），只读产品自报的读数：上传账那条算子自己的答案（JSON 那几格 + 它印的那句话）、同一跑里 `state` 的实例数、以及窗口自己有没有真的上传过。

1. 第一格 → `test_a_beat_with_no_upload_record_still_reports_the_skin_count`。现场是一个真窗口（platform=windows）而一块也没上传过：`QT_WIDGETS_RHI_BACKEND=opengl`（产品自己的那个旋钮）把组合后端点成视口没有声明的那一个，视口按自己的规矩拒绝在另一个后端上装作成功，于是 `uploads=0`。操作串是 open_model / open_motion / set_frame 5，然后读一次账。判：这是一份读数、`uploads` 是 0、`skin_count` 有值，并且等于同一拍在**真上传过的**窗口上读到的那个数（两边都是 1）—— 蒙皮次数不因为 GPU 收没收到而变。
2. 第二格 → `test_the_answer_carries_one_skin_number_and_not_two`：答案的 JSON 里名字带 skin 的格恰好是 `['skin_count']` 一个，那句人读的话里 `skin_count=` 恰好出现一次。同一模块内的反证：把一格 `skins` 塞进同一份答案，判词必须红并点名那两个名字。
3. 第三格 → `test_the_assembly_zeroes_the_count_each_beat_and_adds_one_per_skinned_model`：一份模型的一拍读 1、两份模型（同一份资产放两份的工程，由产品自己的 `timeline_dump --project-save` 写出再复制一段）的一拍读 2，且 `state.instances` 那一份说这一跑真有 2 条实例 —— "每蒙一份加一"不是空判；每一拍都从零开始，不是 1、2、3 或 2、4、6。
4. 第四格 → `test_a_beat_whose_pose_did_not_move_does_not_re_skin`（那条"一拍不重蒙"的窗口侧形态，判据本身不改）：同一帧再来一拍，上传记录不增长（没交新的一批），账上那一格也不增长（1→1、2→2；重蒙一次就翻倍）。

那条"一拍不重蒙"的判据今天住在窗口侧三条判据里（test_178 的第一条、test_192 的第五条、test_197 的第一条都读账上这一格），理由都是窗口那一拍。本票让它留在那里，判词与期望值一个字没改，也没有把它改从别的数重新推出来：这一格读的仍是装配自己数的那一个数，只是它跟着窗口手上那一批走。新模块第四条把同一条判据在窗口侧再写一遍，作为这一票自己的现场。器械侧那两条（test_265 第三条、test_266 第一条读的是没有窗口的那一跑）判的是同一件事的会话一半，没删也没改 —— 删掉就少一条射程。

### 先红后绿

先红（基线产品，只带新模块与两张表的新行；`git stash push -- src/` 之后重编，exe-sha256=fca7e889…）：

```
mise run test --no-build --pattern test_272_the_ledger_keeps_the_skin_count -j 4
[RESULT] passed 3, failed 1, errored 0, skipped 0, unknown 0
#20261028T110950Z-pattern-j4 ... counts: cases=4 passed=3 failed=1 errored=0 skipped=0 unknown=0 => not green
[FAIL] test_272...TheLedgerKeepsTheSkinCountTest.test_a_beat_with_no_upload_record_still_reports_the_skin_count: viewport_ledger: refusing: a real window (platform=windows) came up, but the viewport uploaded NOT ONCE - initialize() did not succeed, or no scene ever reached render(). That is not an empty ledger, it is the picture never moving at all, so it is refused instead of reported as 'nothing pending'; nothing was read
  File "tests/test_272_the_ledger_keeps_the_skin_count.py", line 363, in test_a_beat_with_no_upload_record_still_reports_the_skin_count
    self.assertEqual(problems, [], ...
AssertionError: Lists differ: ["the window that uploaded not once: the u[345 chars]ead"] != []
First extra element 0:
"the window that uploaded not once: the upload ledger answered no reading: viewport_ledger: refusing: a real window (platform=windows) came up, but the viewport uploaded NOT ONCE ... nothing was read"
```

另三格这一跑是绿的（3 passed）：它们判的是记录还在时也成立的事（一个格名、一拍 1/2、同帧不重蒙）—— 这一票必红的那一格是第一条。

反证注入「这一拍不清零」（`src/session/viewport_scene.cpp` 把 `assembly->skin_count = 0;` 拿掉，重编，exe-sha256=2b17b87a…）：

```
mise run test --no-build --pattern test_272_the_ledger_keeps_the_skin_count -j 4
[RESULT] passed 1, failed 3, errored 0, skipped 0, unknown 0
#20261028T111223Z-pattern-j4 ... counts: cases=4 passed=1 failed=3 errored=0 skipped=0 unknown=0 => not green
[FAIL] ...test_a_beat_whose_pose_did_not_move_does_not_re_skin: one model: the beat on the same frame: the ledger says the assembly skinned 5 time(s), expected 1: a beat that re-skins a pose that did not move would push that number up (the batch the window holds was skinned once, and this beat skinned nothing more)
[FAIL] ...test_a_beat_with_no_upload_record_still_reports_the_skin_count: [WARN] viewport_ledger: a real window (platform=windows) came up, but the viewport uploaded NOT ONCE ... skin_count=2 (how many times the assembly skinned the batch the window holds ...)
[FAIL] ...test_the_assembly_zeroes_the_count_each_beat_and_adds_one_per_skinned_model: two models at 'two-models-beat-3': the ledger says the assembly skinned 6 time(s), expected 2: every beat starts the count from zero and adds one per skinned model (an accumulation would read 4, 6, ...)
```

还原那一句，重编（exe 逐字节回到 7208cbdf…），同一条命令：

```
mise run test --no-build --pattern test_272_the_ledger_keeps_the_skin_count -j 4
[RESULT] passed 4, failed 0, errored 0, skipped 0, unknown 0
#20261028T111949Z-pattern-j4 ... counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green
[T272] A: no upload record at all -> uploads=0 skin_count=1 (the same beat, really uploaded: skin_count=1)
[T272] B: the answer names the count once (['skin_count']) and a second name is red: a doctored answer: the answer names the skin count ['skin_count', 'skins'] (expected exactly one cell named 'skin_count'
[T272] C: one model -> [1, 1], two models -> [2, 2, 2] (a beat that skins twice would read 2 and 4)
[T272] D: a beat on the same frame leaves uploads at 7 / 7 and the count at 1 / 1
```

既有判据的窄跑（`tests/` 里判上传账、`skin_count`、或这两张表的模块全在名单里；`-j 4`，一次跑）：

```
mise run test --no-build --pattern 'test_62_viewport_timeline_binding|test_126_the_account_and_the_front_end_record|test_148_the_session_actions_are_the_library_private|test_174_the_beat_hands_over_and_draws_in_two_cells|test_175_the_batch_shares_the_asset_geometry|test_177_the_viewport_rebuilds_only_what_changed|test_178_the_camera_move_does_not_skin|test_179_the_one_beat_occupancy_bench_item|test_185_the_window_readings_and_the_catch_up_seam|test_192_a_drag_is_a_beat_per_displayed_frame|test_197_the_properties_follow_the_number|test_261_the_assembly_keeps_one_geometry_slot_per_model|test_265_the_beat_stops_rebuilding_what_it_could_keep|test_266_the_counts_take_over_from_the_stopwatch|test_272_the_ledger_keeps_the_skin_count|test_run_all_cold_start_budget' -j 4
[RESULT] passed 102, failed 0, errored 0, skipped 0, unknown 0
#20261028T111926Z-pattern-j4 ... counts: cases=102 passed=102 failed=0 errored=0 skipped=0 unknown=0 => green
```

两句源码卫生（格式与注释 / 字面量）也是窄跑判的，提交之后（`dirty=no`，`@3f498885`）：

```
mise run test --no-build --pattern 'test_159_the_source_tree_is_formatted|test_157_the_pre_commit_hook_judges_the_comments|test_run_all_blocks' -j 4
[RESULT] passed 34, failed 0, errored 0, skipped 0, unknown 0
#20261028T112259Z-pattern-j4 pattern ...@3f498885 ... (dirty=no, branch=p13-ledger-skin-count, ...) counts: cases=34 passed=34 failed=0 errored=0 skipped=0 unknown=0 => green
```

`mise run build` → OK（`[OK] ...build/mmdm.exe`）。整档快档没有跑：那是收尾那一步（调度者做）。

### 判不了什么

- 不判渲染后端之间谁多蒙了一次（票面就写着）。
- 这一格里没有"这是哪一拍"的编号：它是**窗口手上那一批**的装配计数。一拍没交新的一批（同一帧再来一下、只读一次账）时，它读的仍是那一批的数 —— 第四格判的正是"没重蒙"，不是"归零"。要做到"每一拍一个自己的零"就得给拍编号，那是新缝，这一票不新造。
- 没有会话的窗口（刚起来、什么都没装）答 `skin_count=0`：那是装配计数自己的零，不是"这一拍一次也没蒙"的读数；本模块不判那一种现场。
- 零上传那一格判不了"这台机器为什么没上传"：`has_a_real_window()` 只问平台名，本模块用产品自己的旋钮造出现场并把 `uploads=0` 读出来；任何判"画面跟手"的判据都得先读 `uploads>0`（既有那几条都这么读）。
- 会话那一份账（`note_viewport_ledger`，`src/session/app_session_view.cpp`）今天没有调用者，它的新语义没有一跑能读到；本模块只判窗口算子那一条路。

### 越界与跨票

- `src/gpu_render/render_core.h` / `render_core.cpp` 与 `src/gui/viewport.cpp`：拆掉记录里那份拷贝的必经之路（`RenderCoreFrame::skin_count` 与两行抄写），不在票面点名的文件里，但没有第二处能删掉那个字段。只删不增，行为不变。
- `tests/window_ledger.py`：`WINDOW_COLD_START_BUDGETS` 加一笔（2 个窗口）与 `WINDOW_HOST_REASONS` 一条理由；`test_179` 与 `test_run_all_cold_start_budget` 判这两张表，窄跑绿。
- `tests/test_178_the_camera_move_does_not_skin.py`：`skin_count_of` 那句 docstring 按这一格的新含义重写（它现在读的是窗口手上那一批的数）；判词与期望值没动，这一跑仍绿。
- `src/session/viewport_scene.cpp` 只在反证注入时动过一次（`assembly->skin_count = 0;` 注释掉再原样改回），`git diff` 里这个文件没有变化；另一个 agent 在改名的那几个身份字符串一个字节没碰。
- `UploadFacts` 少了 `skin_count` 一格：以后谁要给上传账加"这一拍蒙了几次"，读窗口手上那一批（`Viewport::scene().skin_count`），不要再立一格。
