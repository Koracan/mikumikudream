# 21: 同帧重跑只属于导出预览

**What to build:** 同帧重跑那条重建理由只在导出预览成立；实时预览走续走与 republish，不重建世界。判据跑在库层器械里，不进窗口。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

- [ ] 新增一支库层器械，照既有"每一拍一行"那一支的形状：以实时预览开会话、走一拍让世界站在游标上、在同一帧上编辑一根宿主骨、报出这一次的世界重建理由与 `rewinds`。
- [ ] 改后：实时同帧编辑的重建理由不再是同帧重跑，`rewinds` 不涨；导出预览的读数与今天逐位相同。
- [ ] 器械只判理由文本与计数，不判时序：不等时钟、不取钟、不把时长交给超时参数。
- [ ] 器械源随测试进仓，并登记到链接确定性那份名单里（照既有的 C++ 器械做法）。
- [ ] 反证：用既有的"降级这条判断"那族注入，第一条必红。

## 判不了什么

器械不等真实窗口的定时器，所以"在窗口里点一下"那条路没有被证明。同帧编辑对世界的字节影响只在这支器械的测点上证明。
(End of file - total 17 lines)

## Report

分支 `bp-front`（开工前 `git merge main` 一次，之后 HEAD=4bc94c96，没有再 merge），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 第 1 条，一支新的库层器械：`tests/test_351_the_same_frame_rerun_belongs_to_export.cpp`（target
   `same_frame_rerun_test`，`src/session/CMakeLists.txt` 里声明，链 `mmdm_session`，不进包）。它照
   `test_176` 的形状，一份进程跑四段 `RERUN` 行：`real-time/no-edit`、`real-time/same-frame-edit`、
   `export/no-edit`、`export/same-frame-edit`。每段：以该预览开会话（`open_and_load`）→ `go_to(20)` →
   `continue_the_world_one_beat()` 让世界站在游标上 →（编辑那两段）在 20 帧上给"第一根载着刚体的骨"写一条
   旋转键（走产品自己的唯一写点 `apply_bone_key_edit`，带 journal）→ `refresh_after_edit(0)` →
   再 `go_to(20)`，报出这一段的重建理由、`rewinds` 增量、`beats`、`world_frame`、`host_bodies`。
   行形是 `tests/instrument_self_report.py` 新认得的一行 `RERUN`（六个格，读者是本票两条判据）。
2. 第 2 条，改后：实时那一段的理由从 `same-frame-rerun` 变成 `none`、`rewinds` 1 -> 0；导出那一段
   `no-snapshot` / 1 一格不动。实现落在 `src/session/timeline_world.cpp`，是一段连续小段：
   - 匿名 namespace 里两个函数：`the_same_frame_rerun_is_the_export_previews(start)`（判断门：导出预览，或
     `$MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1` 时也算）与 `note_the_same_frame_rerun_injection(log)`
     （注入时一次性那一行 `[WARN] ... TEST INJECTION ...`）；
   - `ExportWorldPolicy::rebuild_reason()` 那条 else-if 加一个门（`starts_over()` 那一半）；
   - `TimelineSession::advance_world_policy()` 里一行调用（那一行警告的落点，会话自己的 log）。
   14 号道 08 在这份文件的另一棵工作树里改，这三处收在一处连续小段里，合并时按段取即可。
3. 第 3 条，器械不判时序：没有钟、没有 `sleep`、没有时长型参数；它只判理由文本与两个计数（外加三格"这一
   段真做了它说的事"的事实）。
4. 第 4 条，登记：`tests/test_85_link_determinism_flag.py` 的 `EXTRA_LINKED_EXES` 加一行（点名判据与它读
   什么）；另外把新 exe 加进 `tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS`——与 `same_frame_beat_test.exe`
   同一组八个目录（两个 exe 链同一套库；不加的话那条陈旧判定看不见它）。器械源随测试进仓。
5. 第 5 条，反证：见第三节。**这一条与票面不符，我改了做法**：
   - 票面要"用既有的 `$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT` 那族注入，第 1 条必红"。实测做不到：那族注
     入做的是"把某一条已经成立的重建理由压成不重建"，而改后实时预览那段的重建理由恒为 `none`，压不动
     （注入臂与干净臂逐位相同，判据不会红）；拿它去压导出预览那一段压的是另一条判断（`no-snapshot`），
     与本票这条无关。改前那枚 exe 上，`=same-frame-rerun` 也确实只会让实时那一段变成 `none`（判据反而
     由红转绿），所以它不可能成为这条判据的反证。
   - 于是新增一条产品级注入 `$MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1`：把改动前那条判断原样放回
     来（两条预览都重跑同帧），产品自己在第一次问世界时往会话 log 里打一行
     `[WARN] timeline: $MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1 is injected: ... This is a TEST
     INJECTION (counter-proof of 'the same-frame rerun belongs to the export preview'), not a normal path.`，
     器械把那一行照原样转给 stderr。`tests/test_352_the_same_frame_rerun_everywhere_is_red.py` 判它：干净臂
     在 351 上绿、注入臂必红并点名判什么/期望什么/实际拿到什么、注入只动那一段的 reason 与 rewinds 两格。
6. 读数上没有新增第五个缝：新格挂在库层逐拍器械那一族（本批唯一允许新器械的那一支）。
7. 写下的注释（逐处理由）：`src/session/timeline_world.cpp` 那一句——"同帧重跑只属于导出预览"这条判断的
   边界（为什么是预览的起点策略决定它）从代码里读不出来，门本身只是一个布尔；器械源里三处——行形约定、为
   什么是"第一根载着刚体的骨"、为什么把产品那一行警告转给 stderr（这支器械没有别的自报信道）。
8. 票面之外确实非改不可的四处，都在 tests 那一半（源码卫生与判据纪律要求，不是可选项）：
   - `tests/instrument_self_report.py`：认得 `RERUN` 这一行（新 tag、六个格、`reruns()`）。它是器械自报行
     的唯一读者，新行不加进去就只能自己另写解析（那正是被禁的"另写一份"）。
   - `tests/run_all_graph.py`：见上（陈旧判定）。
   - `tests/switch_reset_support.py`：加一段 `the_reset_from_the_open_arm()`（见二之四）。
   - `tests/test_141_the_sources_say_it.py`：那条历史注记里"三条重建理由各由一条用例按行为判"今天不再成立，
     补一句谁接手（它不是判据，是"现在由谁拦"的活话）。

### 二、改形/删掉的既有判据（原来判什么 / 改成判什么 / 为什么不是弱化）

这一票动了"实时预览在同帧编辑之后重建世界"这件字节事实，四处既有判据点名要跟着改。逐条：

1. `test_111_one_world_machinery_two_policies.TheSameFrameRerunJudgmentTest`
   `test_the_realtime_world_is_reseeded_on_the_frame_it_stands_on`（改名为
   `test_the_realtime_world_keeps_the_state_it_carries_after_the_edit`）：
   - 原来判：`rt.after == here.after`（编辑之后实时那一帧 == 一个以该帧为起点开会话的世界）以及
     `rt.after != ex.after`。第一句正是"实时预览按该帧重新播种"，改后不成立（实测 37bfd29e vs d12c3002）。
   - 改成判：`rt.after != here.after`（不再按该帧重新播种）以及照旧的 `rt.after != ex.after`（也不是导出
     那条从起始帧重放下来的世界）。
   - 为什么不是弱化：等号与不等号判的是同一件事（有没有按该帧重新播种）的两面；"编辑看得见"由同类的
     `test_the_edit_is_visible_on_every_arm` 守着，理由与 rewinds 那一半由 test_351 的读数判。
2. 同一个类的 `test_weakening_this_one_judgment_is_red_and_names_what_it_judged`：**删掉**。原来判
   "`$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT=same-frame-rerun` 把那次重新播种拿掉"（削弱臂与 `here` 不同）。
   改后这条削弱在实时预览上没有东西可拿，削弱臂与不削弱臂的字节逐位相同（实测都是 d12c3002），那条判据答不
   出"产品换一种同样正确的写法它还绿吗"。原来的覆盖换成：读数那一半 = test_351（`none` / 0）+ test_352
   （注入把那次重跑放回来，351 必红）；字节那一半 = 上面那条改形后的臂。重新立的条件：`same-frame-rerun`
   这条理由重新在两条预览之一上由产品自己驱动得到。
3. `test_103_world_start_points.TheEditTest.test_an_edit_does_not_send_the_world_back_to_the_start_frame`：
   与 1 同一个事实（`rt.after == here.after`），同一改法（`assertNotEqual`），理由同上。它没被删：这条臂压的
   是"编辑没有把世界送回起始帧重放"，名字与 111 那条不完全同义（两条今天同形，改前也同形；合并它们不属本票）。
4. `test_115_seed_transient.TheSeedTransientTest`：见证人换人。
   - 原来判：`reset_physics` 落下的那一帧字节 == `the_real_time_world_seeded_at_start_arm()`（一个"以该帧为
     起点开会话"的实时世界）。那一份字节改后变了（208d55 -> 那一份不再是刚播种的世界），于是不再能见证 reset。
   - 改成判：`reset_physics` 落下的那一帧字节 == **另一段历史**里同一个 reset 落下的字节
     （`the_reset_from_the_open_arm()`：会话就开在该帧上、世界带着开场那一份，然后在那一帧上 reset；
     `tests/switch_reset_support.py` 新增这一段）。实测两段历史（从起点帧走过来 / 开在该帧上）的 reset 都落
     在 `11345c9c5e8b8e99`，而世界自己带过来的那一帧是 `23c319eae4d26dfb`（对照臂照旧）。
   - 为什么不是弱化：两段历史的开场差得更远（一段从起点帧重放到该帧、一段就开在该帧上），判的仍是"reset
     落在那一帧上、不是世界带过来的那一帧"这件字节事实。`seeded_at_start` 那一臂保留（
     `test_115_start_frame_hint` 还在用它的两格 CELL），只是不再当这里的见证人。

### 三、反证（原始红，三段）

RED-A（改前的产品、同一支器械、同一条判据）：把判断门临时退回"两条预览都重跑"，重建之后一跑：

    [FAIL] test_351...(TheSameFrameRerunBelongsToTheExportPreviewTest)
    AssertionError: Lists differ: ["real-time/same-frame-edit: the world reb[248 chars]d 0'] != []
    real-time/same-frame-edit: the world rebuild reason is 'same-frame-rerun', and this arm owes 'none'
    (rewinds=1, expected 0): the same-frame rerun is the export preview's judgment
    real-time/same-frame-edit: this read of the frame the world stands on rewound the world 1 time(s), expected 0
    Ran 4 tests ... FAILED (failures=1)

RED-B（产品级注入 `$MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1`，新 exe 上 test_352）：

    [T352] A: [WARN] timeline: $MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1 is injected: the same-frame
            rerun is judged in the real-time preview too, so a read of the frame the world stands on discards and
            reseeds the world there  [.. TEST INJECTION (counter-proof of 'the same-frame rerun belongs to the
            export preview'), not a normal path.]
    [T352] C: injected 'same-frame-rerun' rewinds=1 -> real-time/same-frame-edit: the world rebuild reason is
            'same-frame-rerun', and this arm owes 'none' (rewinds=1, expected 0): the same-frame rerun is the
            export preview's judgment
    [T352] D: 4 arm(s) x 5 cell(s) identical; only real-time/same-frame-edit.reason/rewinds differ

RED-C（改形那四处判据在改后、改形之前的原始红）：

    [FAIL] test_111...TheSameFrameRerunJudgmentTest.test_the_realtime_world_is_reseeded_on_the_frame_it_stands_on
           self.assertEqual(self.rt["after_sha256"], self.here["after_sha256"], ...
           [T111] same-frame-rerun: rt d12c3002ee7b230a | export 21fe17e11d508a53 | real-time seeded at that
           frame 37bfd29e60c0fbf6
    [FAIL] test_103_world_start_points.TheEditTest.test_an_edit_does_not_send_the_world_back_to_the_start_frame
           + 37bfd29e60c0fbf698cfe770ee0a6121bc0bd65c68758a618d1141fe8f65c1c5
    [FAIL] test_115_seed_transient...test_the_reset_lands_on_that_frame_bit_for_bit /
           test_a_reset_that_landed_on_another_frame_turns_that_criterion_red
           [T115] the reset frame's bytes: reset-at-the-cursor 11345c9c5e8b8e99 | a real-time world seeded on
           that frame 208d55561071c36d | the world's own frame 23c319eae4d26dfb

（这三条在同一枚改后 exe 上重跑过：把判断门临时退回改前那一份，111 / 103 / 115 全绿 —— 红确实是这一票造成的，
不是别的道。）

### 四、关键读数（原样行）

同一支器械、同一份样机（`deform-after-physics`，第 20 帧），改前 / 改后逐行：

    改前（今天）:
    INSTRUMENT version=1 lines=4 cells=2
    RERUN name=real-time/no-edit reason=none rewinds=0 beats=1 world_frame=20 host_bodies=0 cells=6
    RERUN name=real-time/same-frame-edit reason=same-frame-rerun rewinds=1 beats=1 world_frame=20 host_bodies=1 cells=6
    RERUN name=export/no-edit reason=none rewinds=0 beats=1 world_frame=20 host_bodies=0 cells=6
    RERUN name=export/same-frame-edit reason=no-snapshot rewinds=1 beats=1 world_frame=20 host_bodies=1 cells=6

    改后（干净）:
    RERUN name=real-time/no-edit reason=none rewinds=0 beats=1 world_frame=20 host_bodies=0 cells=6
    RERUN name=real-time/same-frame-edit reason=none rewinds=0 beats=1 world_frame=20 host_bodies=1 cells=6
    RERUN name=export/no-edit reason=none rewinds=0 beats=1 world_frame=20 host_bodies=0 cells=6
    RERUN name=export/same-frame-edit reason=no-snapshot rewinds=1 beats=1 world_frame=20 host_bodies=1 cells=6

    改后（注入 $MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1）:
    RERUN name=real-time/no-edit reason=none rewinds=0 beats=1 world_frame=20 host_bodies=0 cells=6
    RERUN name=real-time/same-frame-edit reason=same-frame-rerun rewinds=1 beats=1 world_frame=20 host_bodies=1 cells=6
    RERUN name=export/no-edit reason=none rewinds=0 beats=1 world_frame=20 host_bodies=0 cells=6
    RERUN name=export/same-frame-edit reason=no-snapshot rewinds=1 beats=1 world_frame=20 host_bodies=1 cells=6

一条与票面不符的现场（我照实测记录）：票面说"同帧重跑那条理由今天对实时预览与导出预览都成立"。实测这份脚本
上它只在实时预览成立——导出预览那一刻世界被丢掉、从起始帧重来，读的是 `no-snapshot`（不是
`same-frame-rerun`）。改后这条理由在两条预览上都没有被任何判据驱动到（它剩下的唯一入口是
`follow_the_current_model` 里 `range.changed` 那一支：换当前模型且跨度变了；今天没有判据走那条路），
所以 `$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT=same-frame-rerun` 这个取值今天也取不到效果（没删，等那条入口
有判据时再说）。

判据自己的打印（同一枚 exe）：

    [T351] A: real-time same-frame edit 'none' rewinds=0 host_bodies=1 | export 'no-snapshot' rewinds=1
    [T351] B: the rerun put back on the real-time arm -> real-time/same-frame-edit: the world rebuild reason is
             'same-frame-rerun', and this arm owes 'none' (rewinds=1, expected 0): ...
    [T351] C: today's export reading ('no-snapshot', 1) moved -> export/same-frame-edit: the world rebuild reason
             is 'none', and this arm owes 'no-snapshot' (rewinds=0, expected 1): ...
    [T352] B: the control arm holds: the real-time edit keeps the world, the export edit rebuilds it
    [T111] same-frame-rerun: rt d12c3002ee7b230a | export 21fe17e11d508a53 | real-time seeded at that frame 37bfd29e60c0fbf6
    [T115] the reset frame's bytes: reset-at-the-cursor 11345c9c5e8b8e99 | a session opened on that frame, reset
           there 11345c9c5e8b8e99 | the world's own frame 23c319eae4d26dfb

### 五、验收读数（这一趟真跑的，命令与原样的行）

- `mise run build` -> `[OK] ...\build\mmdm.exe`（`exe-sha256=a3d30d772ca41aae8541856834f38a8cddb984a117f0c8a82dde0c2fd281ed24`；
  器械那枚 `same_frame_rerun_test.exe` 的 sha256 是
  `1b606bdde3f211758e9ef33e6ff9d82bfb961bac20b54e5764c548f3e879737a`，下面所有读数都在这一对上）。
- `mise run test --tier fast --no-build -j 3 --pattern 'test_351*|test_352*'`
  -> `counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T123122Z-pattern-j3.txt`）。
- `mise run test --tier fast --no-build -j 3 --pattern '<这一票读数面的既有消费者>'`，pattern 是
  `test_351*|test_352*|test_111*|test_103*|test_115*|test_116*|test_15_*|test_16_*|test_17_*|test_33_*|test_40_*|`
  `test_45*|test_30_*|test_121*|test_119*|test_114*|test_113*|test_112*|test_110*|test_62_*|test_173*|test_177*|`
  `test_178*|test_269*|test_276*|test_322*|test_323*|test_324*|test_325*|test_326*|test_265*|test_266*|test_287*|`
  `test_290*|test_291*|test_292*|test_297*|test_298*|test_303*|test_304*|test_36_*|test_85*|test_141*|test_176*|`
  `test_102*|test_109*|test_126*`
  -> `counts: cases=382 passed=375 failed=0 errored=0 skipped=7 unknown=0 => green`
  （`build/test-results/20261030T122945Z-pattern-j3.txt`；7 个 skip 全是 `test_15_packaged_acceptance_extended`
  那族"便携构建产物不在"，与这一票无关）。整档留在主检出跑。
- `mise run lint` -> 一句也不说（`src/` 与 `fixtures/specs/` 零命中）。

### 六、判不了什么与风险

- 不判字节：同帧编辑对世界与画面的字节影响不在这支器械的测点上（票面自己写的）。窗口那条路上的字节由
  `test_111` 改形后的那一臂判（"实时那一帧不是从该帧起跑的那一份"），它今天仍然是绿的。
- 不判真窗口：器械不等真实窗口的定时器，"在窗口里点一下"那条路没有被这一票证明（由 `test_111` /
  `test_103` 的窗口臂间接守着，它们判的是字节相等/不等，不是定时器）。
- 不判别的帧、别的样机：只跑 `deform-after-physics` 的第 20 帧。别的样机上"这一拍世界到底有没有推进"
  可能不同（`beats` 那一格会当场红），但"别的帧也这样"没有被证明。
- 不判导出预览的同帧重跑：这条理由今天没有判据驱动得到（见四）。因此"它属于导出预览"这句话今天是由
  **代码里的门 + test_351 的导出臂读数（`no-snapshot` 不变）** 守着的，不是由一条真的 `same-frame-rerun`
  读数守着的。
- 注入那一族不是"只改账"：`$MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1` 退的是实时预览那次重跑，所以
  两臂的字节不同（与 `$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT` 同性质）。这一票的判据一格字节也不判，所以
  这不是它的问题；但"注入只该动账"那条纪律在这一族上本来就不成立，记在这里免得被当成疏漏。
- 风险（请合并时看一眼）：实时预览"空工程开会话 + 装模型"这条开场路上，世界少了一次同帧重跑，于是
  "开场之后世界处于哪一份状态"变了（test_115 的见证人因此换掉）。如果有别的门依赖"开场那一次重跑把世界
  抹平"，那是这一票的射程之外，今天没有判据盯着它。
- test_103 与 test_111 改后各有一条同形的臂（改前也是同形），我没有合并它们（不属本票）；要合并的话一句话
  的事，但要另立一张票说清留哪一条。


## 主控改的票面两处（随 21 落地）

1. **现场**：原票面说那条理由“今天对实时预览与导出预览都成立”。实测只对实时预览成立：导出预览在那一刻读的是
   `no-snapshot`（世界丢掉、从起始帧重来）。所以这一票收的是“实时预览那一臂”，导出那一臂的读数一格不动（判据里写明）。
2. **反证**：原票面要求用既有的 `$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT` 那族。实测做不到——那族是“把已成立的重建理由压成不重建”，
   而改后实时那段恒为 `none`，压不动；在改前那枚产品上它只会让判据由红转绿。改成新增产品级注入
   `$MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE=1`（把改动前的判断放回来，产品自打 `[WARN] ... TEST INJECTION ...`），
   判据要求注入臂必红且只动那一段的两格。
