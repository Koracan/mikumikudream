# 11: 判据合成一条

**What to build:** 只留一条判据：同一个键给出相同的字节，删掉派生存储之后再问也一样；跨调用、跨脚本、跨工程实例都算。

**Blocked by:** 10

**Status:** resolved

- [x] 只保留一条判据，它从算子调用口进，比对答案里的值与逐字节结果
- [x] 删掉原来看世界站在哪一帧、每版本一张快照、一次调用一张的那三条
- [x] 不新增测试专用入口，不为判据在产品里开口子
- [x] "不写输入的调用写不了输入"这条不写判据，它由类型保证

## Comments

落地：`tests/test_426_one_key_gives_the_same_bytes.py` 新增（376 行，7 例），298 / 332 / 385 三个模块（237 + 234 + 227 + 236 行，15 例）连同它们的器械一起删。产品侧一个字节没动。

### 一、那三条：现状、读者、删掉之后谁失去看守

四条都是从代码与 tests/ 里认出来的，名字与行数是删之前的树上的：

| 文件 | 它判什么 | 读者 | 删掉之后 |
| --- | --- | --- | --- |
| `tests/test_298_the_world_stands_elsewhere.py`（237 行，3 例，绿） | 游标移到一帧之后世界真的跑了（`world_diagnostics` 的 `substeps>0`、`hit=false`，相位表 `evaluation_replay` 的调用数在那一趟涨了）；退回算过的帧是命中（`substeps=0`、`hit=true`，装配交出的 `upload_frame` / `upload_batch_sha256` 与第一次那一份相同）；谁也没算过的下一帧世界又跑 | 只有它自己那 3 例；没有人 import 它，docs/ 与 ADR 里一处也没有 | 那两个相位/诊断括号在这一个模块里的看守没了。同一性质仍有读者：`test_417` 的 hit/miss 两臂（命中一步不走、没算过的帧一定走）、`test_419`（重建次数）；"同一帧两次读交出同一批字节"那半由本票这一条接住（五次问的 `viewport_batch` 摘要逐字节比） |
| `tests/test_332_one_snapshot_per_version.py`（234 行，3 例，绿） | `state` 相位在一次读上长 0、在七种写点（帧/选中骨/形态行/撤销/`edit_pose`/存盘/预览档）各恰好长 1，而且每条命令的答案里那一格是新值 | 只有它自己那 3 例 | 七种写点各推进一次版本这份普查没了；同一条计数仍由 `test_330` 判（一条 doing 命令恰好 1、一次读 0，它的十几个括号正好包含这七种写点），"答案里是新值"也由 `test_330` 按格判。删掉的是一份会各自漂移的副本，不产生盲区 |
| `tests/test_385_one_picture_per_call.py`（227 行）+ `tests/test_385_one_picture_per_call.cpp`（236 行）+ `one_picture_per_call_test` 目标（9 例，绿） | 一次调用里 `viewport_assembly` 相位长了几次（要恰好 1）；这次调用带进来那对像素与交出去/写盘那张图是不是同一对；同一调用里两个读者拿到的是不是同一张 | 只有它自己那 9 例，加上 `tests/instrument_self_report.py` 里 PICTURE / READERS 两种行形（producer 只有这一个器械） | "一次调用装一次"与"图属于这次调用带进来那对像素"没了看守；装配计数还有 `test_174`/`185`/`192`/`197` 按名读，"可复现的那一张图"由 `test_422` 判，落盘字节由本票这一条按 key 比（`render_frame` 的 sha 在七份读数里） |

跟着一起删的铁锈（行形是那一份读者的契约，producer 没了就只剩死格）：`tests/test_385_one_picture_per_call.cpp` 整份、`src/registration/CMakeLists.txt` 里 `one_picture_per_call_test` 那一段、`tests/test_85_link_determinism_flag.py` 的 `EXTRA_LINKED_EXES` 那一行（不删，链接边那条判据会红）、`tests/instrument_self_report.py` 的 `TAG_PICTURE`/`TAG_READERS`/`pictures()`/`readers()`/`ROW_CELLS` 两行/两个行形的说明，以及只被这两行用过的 `step`/`assemblies`/`site_width`/`site_height`/`width`/`height`/`same` 七个词。

### 二、留下的那一条

- 入口只有一处：算子调用口。无窗口宿主（`mmdm.exe --session start` 的端口）上一段脚本按名字调 `mmdm.invoke_operator`，没有测试专用入口，产品里没有为它开任何格或旋钮。
- 一把键是这次调用面对的那两格：答案里的 `edit_identity`、`frame`、`start_frame`、`preview`。
- 答案里的值 = `digest` 的 `edit_data` 与 `viewport_batch` 两个 64 位摘要 + `row_model` 整份行表；盘上的字节 = `dump_bones` 那份姿态与 `render_frame` 那张图的 sha256。
- 五路、七份读数：①同一个脚本里问两次（中间写一根骨造出另一把键并问一次、再撤销回来，编辑数据的身份回到原来那一份）；②同一个宿主的第二个脚本；③把 `derived_store_budget` 压到 1 字节之后（否则这条臂名不副实：它自报四类可重算的格归零、`held_bytes` 只剩世界与快照那一格，判据核这一句）；④另一个进程从头建同一把键（它的派生存储生来是空的 —— 这就是"删掉派生存储之后再问"，删除发生在产品外：换一个进程）；⑤另起两个进程，各自打开第一趟存下那份工程文件、把游标放到同一帧（同一份工程的两个实例，各自的派生存储都是新的）。
- 读数（sha 是那一份 values 的 sha256 前 16 位，七份全等就是同一把键给出同一份字节）：

```
[T426] one call, twice    frame=12 start=0 preview='export' edit=82c66e87cbb6 sha=7f50cdd1c28dd535
[T426] one call, twice    frame=12 start=0 preview='export' edit=82c66e87cbb6 sha=7f50cdd1c28dd535
[T426] a second script    frame=12 start=0 preview='export' edit=82c66e87cbb6 sha=7f50cdd1c28dd535
[T426] the store dropped  frame=12 start=0 preview='export' edit=82c66e87cbb6 sha=7f50cdd1c28dd535
[T426] another process    frame=12 start=0 preview='export' edit=82c66e87cbb6 sha=7f50cdd1c28dd535
[T426] another instance   frame=12 start=0 preview='export' edit=18cc7dd566f1 sha=81c3b09fdc82740b
[T426] another instance   frame=12 start=0 preview='export' edit=18cc7dd566f1 sha=81c3b09fdc82740b
[T426] the key written in between: sha=da4140ba5085ce17
```

- 压到 1 字节之后存储自报的那一格：`{"budget_bytes":1,"held_bytes":747,"held":{"picture_and_assembly":0,"row_model_and_digests":0,"frames_and_records":0,"parsed_graphs":0,"world_and_snapshot":747},...}`。
- 中间那把键必须真的挪动一项派生量（今天挪的是 `rows` 与 `bones`）：它自己的摘要换了是重言式，所以那一条只认派生量，判据核这一句 —— 否则"交出旧值"在这条判据上根本看不见。

### 三、两次红（各改一处、重编、跑本模块，跑完从副本还原）

红一，让存储在命中那一路给某一格多一个字节（`AppSession::the_row_model_slot` 的命中分支往第一行的名字尾部补一个空格），同一把键的第二问就与第一问差一个字节：

```
[FAIL] test_426_one_key_gives_the_same_bytes.OneKeyGivesTheSameBytesTest.test_one_key_gives_the_same_bytes: 'the key one host built': a second script answered rows=85d66cc6b74e7cfe where the same key answered 079028b61bc86716: one key gave two different values (a digest of what each names: 85d66cc6b74e7cfe vs 079028b61bc86716)
```

红二，让帧缓存记住它上一把键（`remember_the_frame_in_the_cache` 把新条目的 `state.identity` 与 `model_keys` 换回这一帧上那条旧条目的），于是"删掉之后重新算"的那一路把另一把键的字节交给了这一把键：

```
[FAIL] test_426_one_key_gives_the_same_bytes.OneKeyGivesTheSameBytesTest.test_one_key_gives_the_same_bytes: 'the key one host built': one call, twice answered bones='49533a5f509a097e3cf4441665b41cf32067c89bf1c4c193e99faa1b68496950' where the same key answered '6f43615716bde974eef4330e94661d56d297130a6612f54378cc86f471aae211': one key gave two different values (a digest of what each names: eb505f72ae3ac434 vs 26463779e792a9f8)
```

红里点名的是判什么（同一把键给出两个 values）、期望什么（第一份）、拿到什么（第二份），并且按格点名（`rows` / `bones`）。两处都从副本还原，还原后同一棵树复跑 7/7 绿。

判据一侧的反证常驻在模块里（每趟都跑，各一条）：某一格多一个字节、键的四格改一格、整份读数拿掉一路、存储自报没丢干净、中间那把键说成与它相同 —— 五条都红并点名。

### 四、绿

- `mise run build` 绿（`build/mmdm.exe`，exe-sha256 `494c0eec…`）。
- 快档：`counts: cases=1466 passed=1466 failed=0 errored=0 skipped=0 unknown=0 => green`（`build/test-results/20261109T193647Z-fast-j8.txt`，收尾那次 rebase 之后跑的）。1466 = 1474 − 15（删掉的三条）+ 7（本票这一条）。
- 自检档：`counts: cases=402 passed=402 failed=0 errored=0 skipped=0 unknown=0 => green`（`build/test-results/20261109T193900Z-self-test-j8.txt`，同一棵树）。第一遍自检档红过一条：`test_sha256_guard_runs_in_self_test` 抓到本模块自己那一处裸的 `hashlib.sha256(` —— 进程内那一处改走 `tools/hashing.py`，脚本里那一处按 `test_416`/`test_417` 的先例登记进 `tools/check_sha256_implementations.py` 的豁免表（count=1，理由：那段脚本在嵌入解释器里跑，`tools/hashing.py` 不在它的路上，它算的是产品刚写下的那两个文件）。
- `mise run lint` rc=0。

### 五、判不了什么、最可能被推翻的一个决定

- 不判"算了没算"：相位表、命中率、重建次数一格都不读 —— 同一把键算两次与算零次在这一条上一样绿。这一条正是那三条副本要说的同一件事，现在只剩一处。
- 不判两把不同的键之间该有什么关系。今天打开一份工程文件之后，编辑数据的身份（`18cc7dd5…`）与用命令建出来那一份（`82c66e87…`）并不相等，所以"工程的另一个实例"自成一组建在它自己那把键上。这一条只是"同一份工程的两个实例给出同一份字节"，不是"打开工程回到存档那一刻的身份"。
- 不判会话自己那几格历时读数（`changes`、`dirty`、`undo_depth`、`project_path`）：它们不是这把键的函数。
- 不判控件手里那张图：这里的图是 `render_frame` 落盘的那一份，窗口的装配与像素在窗口那一侧（`test_422` 那一族）。
- 最可能被推翻的一个决定：把"工程的另一个实例"自成一组建在它自己那把键上，而不是要求它与命令建出来的那一份逐字节相同。另一种读法是"存盘再打开必须回到同一个身份"，那是产品侧的另一件事（存盘/读盘的规范化），这一票没有做，也没有判；如果它该在这一票里，这一条的组会从两组变成一组，读数会立刻红在 `edit_data` 那一格上。
