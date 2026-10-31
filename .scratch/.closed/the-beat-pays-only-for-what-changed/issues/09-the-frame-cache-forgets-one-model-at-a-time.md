# 09: 帧缓存一次只忘一份模型

**What to build:** 帧缓存条目仍是一帧一条，但内部逐模型带姿态号与编辑版本；命中逐模型判，编辑模型 m 的第 f 帧只作废 m 的那一份；闭包（08）说这次编辑触到物理时，f 及之后整条条目作废。

**Blocked by:** 08, 03

**Status:** resolved

- [ ] 编辑模型 1 某帧（不触物理）：模型 0 仍命中——逐模型失效格里只有模型 1，命中格里有模型 0。
- [ ] 编辑触到物理：f 及之后整条条目作废，逐模型失效格里两个模型都在。
- [ ] 命中之后的画面与摘要跟重算逐位相同（既有那族口径不变）。
- [ ] 相机、时间轴、场景对象变化仍整条失效（既有判据不改）。
- [ ] 反证：把失效退回"整条清空"（注入），第一条必红。

## 判不了什么

命中之后世界仍要重放（票 06 的决定不动），"世界在别处"这句话必须照旧说出来。条目容量仍不设上限，这一票不碰内存。

## Report

分支 `bp-physics`；开工时按规矩 `git merge main` 一次（fast-forward 到 `67df9432`，带进来的是 05/15/18/20/21
与两份新测试，与这一票要动的文件没有交集）。提交 `feat: ticket 09 -- the frame cache forgets one model at a time`：
实现 + 两条新判据 + 改形的 test_324 + 这条 Report + `docs/adr/0039-*.md` 与索引那一行，一个提交。

### 做了什么（对着票面六条）

一、条目里逐模型那一半仍然是票 03 留下的那个键（模型的号 + 它自己那份编辑数据的版本），这一票让它真的决定命中。
`the_entry_still_answers` 现在问的是"整条还答不答得了这一帧"：整批那一半对得上、世界结果不陈旧、并且这一拍的
每一份模型自己那一半也还是条目里那一个；`the_models_the_entry_lost` 交出这一拍答不出来的那几份模型（整批那半
不是这一拍时每一份都算答不出来）。三个读者（`the_frame_is_cached`、`frame_state`、`digest_frame`）仍要求整条
作答 —— 摘要不能拿半份条目算出来。

二、整批那一半不再是合并的编辑版本那一个数，而是一次对账：条目里记的合并版本 + 逐模型各自多出来的和，等于这一拍的
合并版本。等号成立时这中间没有一次编辑点过整批的名字（相机轨、模型的顺序、一份模型的来去、说不出自己点了什么的
那几种）；不成立时整条条目作废。两个数出自同一个写点（`note_edit_data_may_have_changed`），所以这是一次对账，
不是第二个来源。

三、失效范围：`recompute_the_range` 不再无条件 `cache_.clear()`。碰得到物理（或没有世界可留）时照旧整条清掉；
碰不到时条目留着，逐模型那一半由上面的键自然作废。一次点名里，答得出来的模型各记一次命中、答不出来的各记一次失效
（`count_the_models_the_cache_invalidated` 读同一个 beat key）。条目形状一个字节没动：一帧一条、含全部模型的
结果、里面仍然不放蒙皮，没有按"帧 × 模型"拆。

四、反证是产品级注入 `$MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY=1`（落在 `timeline_frame_cache.cpp`，产品自己打
一行 `[WARN] ... TEST INJECTION ...`）：把"没碰到物理的编辑"退回成"整条条目作废"。

五、`MotionRange::cache_entries_dropped` 现在字面为真：只有真的丢掉条目时才是条目数，逐模型作废那一路读 0
（日志行分两种说法：`invalidated N entries` / `kept N, and model m's half of every one of them is gone`）。

### 这一跑的读数

```
[T357] A: non-host edit -> hits [4, 1], invalidations [0, 3], rewinds=0, touched/untouched=0/1
[T357] B: the run wrote one key through the write-back seam (bone '先端', frame 3, model 1)
[T357] C: host edit -> invalidations [2, 2], hits [3, 3], rewinds=1
[T357] D: injected -> hits [1, 1], invalidations [2, 2] (clean: [4, 1] / [0, 3])
[T357] E: the red names: the injected arm: the model the edit never named lost its answer 2 time(s) in the cache
          (it reads [2, 2], expected 0 in the first cell)
[T357] F: 4 frame(s) and 1 named digest(s) are byte for byte the same in the two arms
[T358] A: on=True off=False hits=3
          digests {'0': '1ee748468c73f8e4...', '3': '3993f66b85200411...'} | without the edit: {'3': '5d5f440453d87b9a...'}
[T358] B: frame 3 reads 3993f66b85200411 with the edit and 5d5f440453d87b9a without it
[T358] C: hits=[2, 2] invalidations=[0, 0] batch hits=2 skins=[0, 0]
[T358] D: the visit after the edit -> cache='miss' evaluations=4 world=3 replayed=0
[T358] E: a doctored reading: frame 3: the content digest with the cache is '0000...' while the same walk
          with the cache off reads '3993f66b85200411...'
```

逐条对着票面：第 1 条是 A（只有被编辑的那一份模型进失效格，没被动过的那一份多答了编辑之后那几次拜访，世界没被碰）；
第 2 条是 C（碰物理时两份模型都在失效格里、两条条目各带走两份、世界重建一次）；第 3 条是 T358 的一与二（开缓存与
关缓存两臂的整帧摘要逐位相同，而这一次编辑真的动了那一帧）；第 4 条是"既有判据不改"（test_103 / test_111 / test_15 /
test_297 / test_34 都在原来的格子上判，见验收读数）；第 5 条是 D、E、F；第 6 条是 T358 的 C（一条被答上的帧对每一份
模型各算一次命中、命中交回来的是骨与形态权重，蒙皮两格是 0）。

### 改过的既有判据

只有 `tests/test_324_the_cache_answers_one_model_at_a_time.py`（票 03 留下的那一条；它自己的正文写着"票 09 落地后
它会红在 1,0 上，那正是它该红的时候"）。

- 原来判什么：编辑的那一趟逐模型失效读 `1,1`（一次编辑把整条条目作废，那一帧的每一份模型都失去答案）、命中读
  `1,1`；并且命中格之和恰好等于整批命中乘模型数（两趟都判这个等号）。
- 改成判什么：编辑的那一趟失效读 `1,0`（写下的那个键点的是模型 0 的名字，只有它那一半作废）、命中读 `1,2`
  （模型 1 在编辑之后回到那一帧那一次仍然作答）；形状那一条改成"命中格之和 >= 整批命中乘模型数"，等号只在没有
  编辑的那一趟上判（那一趟每一次作答都是整条作答）。那一趟红在写键那道门上的判词一字未动。
- 为什么不是弱化：原来能抓的两件事都还在 —— "一条模型一格"与"整批那两格与逐模型那两格不许互相矛盾"（下界那一半
  仍在；整批命中那一路每次都计一份模型一格，所以逐模型的和不可能更小）。等号那一半按定义已经为假（部分作答合法
  之后它不再成立），而新的判法把等号钉在它还成立的那一趟上，并且比原来多钉一件事：没有编辑时每一次作答都是整条
  作答。"那一趟的答案是编辑之后那一份"由既有的 `test_297` 与本票的 `test_358` 判。

`src/session/identity_table.cpp` 里 `frame_cache_entry` 那一行的 `invalidated_by` 改了一句：原来写"编辑数据被
编辑过就整条失效"，现在写整批那一半动的是哪几样、一份模型的编辑只拿走它自己那一半。这是声明文本，形状判据
`test_289` 一个字没动，仍绿（14 行、每行一个读者测试）。

### 先红、注入红、转绿

改前那一枪：把这一票的 8 份 `src/` 文件退到基线（先从副本备份、退完重建），同一批判据照跑。原始红：

```
RED-A test_357 (baseline product: the whole entry goes on every edit)
  [FAIL] test_357...TheEditedModelIsTheOnlyOneForgottenTest.test_only_the_named_model_loses_its_answer:
    the run that edits a bone no rigid body hangs on: the model the edit never named lost its answer 2 time(s) in
    the cache (it reads [2, 2], expected 0 in the first cell): one model's edit must not take another model's half
    of an entry away
  [FAIL] test_357...TheWholeEntryInjectionIsRedTest.test_the_control_arm_is_green: (same two problems, verbatim)
  [FAIL] test_357...TheWholeEntryInjectionIsRedTest.test_the_injection_says_out_loud_that_it_is_one:
    AssertionError: False is not true : the arm that was injected carries no line naming
    MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY as a TEST INJECTION: []
  counts: cases=15 passed=12 failed=3 errored=0 skipped=0 unknown=0 => not green
```

同一次跑里 `test_358` 八条全绿（那一枪时这条模块还是 8 条，之后多了一条改答案里的值那一臂）—— 那一条判的是"缓存只是加速、条目形状与世界的边界"，它在改前与改后都必须绿，
所以它不是我这一票的新行为，是"口径不变"的守卫。

注入那一臂的红（同一枚 exe、同一个工程，只差一个环境变量）：

```
[T357] D: injected -> hits [1, 1], invalidations [2, 2] (clean: [4, 1] / [0, 3])
[T357] E: the red names: the injected arm: the model the edit never named lost its answer 2 time(s) in the cache
          (it reads [2, 2], expected 0 in the first cell): one model's edit must not take another model's half of
          an entry away
[T357] F: 4 frame(s) and 1 named digest(s) are byte for byte the same in the two arms
```

转绿：`counts: cases=16 passed=16 failed=0 errored=0 skipped=0 unknown=0 => green`（`test_357*|test_358*` 那一趟；357 带一条产品级注入的反证、358 带一条改答案里的值的反证，两条都有正控）。

### 验收读数（这一趟真跑的）

- `mise run build` -> `[OK] build/mmdm.exe`（快档用的就是这一枚）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_357*|test_358*'` ->
  `cases=16 passed=16 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 读数面 / 帧缓存 / 世界面的既有消费者：
  `test_324 test_297 test_357 test_358 test_15_timeline test_309 test_310 test_325 test_326 test_287 test_289
  test_305 test_306 test_301 test_272 test_33 test_344 test_345 test_346 test_103 test_111 test_102 test_109
  test_126 test_176 test_121 test_104 test_105 test_172 test_75 test_77 test_177 test_178 test_266 test_62` ->
  `cases=226 passed=226 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 另外两片：`test_239 test_34 test_114 test_119 test_141 test_143` ->
  `cases=112 passed=112 failed=0 errored=0 skipped=0 unknown=0 => green`。
- `mise run lint` -> rc=0（`source_hygiene.py --all` 无一条命中）。

### 判不了什么

- 判不了"条目里那一半真的被留下了复用"：这一票判的是逐模型的判定与读数（哪一份模型还答得出来），没有留下第二份
  字节可对照。世界那一侧的省下由 `world_edits_*` 与 `rewinds` 说，帧缓存这一侧只说答不答得出来。
- 判不了相机轨、时间轴、场景对象那三条路：`timeline_dump` 没有那扇门。它们的整条失效靠整批那一半的对账，这一趟
  只由既有的世界与缓存判据守着（那几个模块都跑了、都绿），没有一条新判据点名它们。
- 判不了墙钟与内存：一条也没有。条目容量仍不设上限，这一票不碰内存。
- 判不了"一个身份真的只有一个推进点"（与 01/03 同一条）：逐模型键与合并版本仍由同一个写点同时挪，这是声明，
  只有读那份实现的人说得清。

### 与票面不符 / 留了什么旧账

- 票面第 2 条写"f 及之后整条条目作废"：实现上碰得到物理时清掉的是全部条目（含 f 之前的），因为世界从起始帧重建、
  条目里没有逐帧的"世界版本"。今天就是这样，这一票没有收窄；要把 f 之前那几条留下需要另一条判据来读它。
- 逐模型失效记在"被点名"那一刻，物理那一路记在"丢条目"那一刻：两处记的时刻不同（一个数的是被重新问到的次数，
  一个数的是被丢掉的条目带走的份数）。读数都说得清各自是什么，但两个数不能相加着读。
- `frame_identity`（样本那一格 `edit_identity`）仍是整批一个串，没有拆：它对读者说的是"这一份会话的编辑数据是
  第几版"，与条目里逐模型的判定不是同一件事。`test_297` 用它判"编辑动了身份"，仍绿。
- 世界在别处时，一次部分失效仍要走重放，重放逐帧重算每一份模型：逐模型的省下只发生在"世界已经站在这一帧"那一路
  （那一路本来就是 08 的 republish 按逐模型那张表重算姿态）。帧缓存不把某一半姿态塞回求值器 —— 条目里的骨是从
  求值器的私有状态导出的（物理写回、追随骨、IK 的中间量都不在条目里），塞回去等于用半份状态冒充整份。

### 写下的注释与理由（每一条都在答"代码看不出来的那一件事"）

- `frame_cache.h` 的 `FrameCacheBeatKey`：合并的编辑版本与逐模型那几个之间的那次对账是这一票唯一的非显然算式；
  不看这一句，读的人只会看到"相减再比相等"，猜不出它在说什么。
- `frame_cache.h` / `frame_cache.cpp` 的 `the_models_the_entry_lost`：为什么整批那半不是这一拍时"每一份都答不出来"
  （问的已经是另一份会话、另一条时间轴或另一个世界的答案了），以及那一格 1 是什么意思。
- `frame_cache.h` 的 `note_the_models_it_answered` / `note_the_models_it_lost`：这两格记的是"被点名的那一次"，
  不是"编辑的那一次"（与丢条目那一路不同）；两个写点在代码里看不出区别。
- `timeline_frame_cache.cpp` 的 `the_frame_cache_forgets_the_whole_entry`：它只是反证缝、正常路径上恒假；没有这句，
  后来的人会把它当成一条真开关。
- `timeline_edit.cpp` 的"碰得到物理就整条丢"：条目与世界的关系（物理世界是全局的、帧的字节是整个世界跑出来的）
  看不出来，只看代码会以为清整条是懒。
- `timeline_edit.cpp` 的"这个数在判定之前读"：`cache_entries_dropped` 现在只有整条丢掉时才是条目数，读的先后决定它读什么。
- `timeline.h` 的两处声明（beat key 与注入缝）：与同文件里既有声明同一形状，一句话说它是什么。

### 风险

- 一份模型的编辑之后，条目里属于它的那一半一直"答不出来"，直到某一帧被重新点名、世界也真的算过它（那一次会把
  条目重做成整批的这一拍）。在这中间，同一帧每被拜访一次就多记一次该模型的失效 —— 这是"问一次记一次"的口径，
  不是漏记也不是重复记，但读的时候要知道它按拜访数长。
- 整批那一半用"合并版本减去逐模型的和"对账，前提是 `model_edit_versions_` 与 `edit_version_` 只由同一个写点
  挪。第三条改这两格的写点（或者让某一处不动逐模型那一格就挪合并那一格）会让对账读成"整批动过"，条目整条作废 ——
  错在保守那一侧，不会让旧答案冒充新答案。


## 主控记的一处偏差（随 09 落地）

票面第 2 条写“触到物理：f 及之后整条条目作废”。落地的实现在碰物理时清的是**全部**条目（包含 f 之前）——
这是改之前就在的行为，这一票没把它收窄。“f 及之后”因此是实现的子集：判据在那一臂上只要求两份模型都在失效格里，它对“清全部”与“清 f 及之后”
两种写法都成立。这一条偏差已写进 ADR 0039 与票面 Report；“只清 f 及之后”列入 22 号收尾票的“剩下没被证明的”。
