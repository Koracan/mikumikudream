# 21a: 抽读出来的判据自身措辞与手抄名单（A/C）

**What to build:** 按 `.scratch/test-cleanup/audit-03-spotcheck.md` §2、§4 的候选改下列模块；§7 抽读后留的不动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc21a`（branch `test-cleanup/21a-spotcheck-a`）
**Files:** `tests/test_06_portable_package.py`、`tests/test_08_manifest.py`、`tests/test_70_atomic_bake_products.py`、`tests/test_85_link_determinism_flag.py`、`tests/test_07_export_abc.py`、`tests/test_09_oracle_vertices.py`、`tests/test_13_oracle_samples.py`、`tests/test_23_vmd_key_order.py`、`tests/test_25_interleaved_tracks.py`。其它文件禁止改。
**Depends on:** 无

- 删判据自身的报告措辞 / git check-ignore 片段 / 散文复述（§2.1-2.4、§4.3）。
- 把"有且仅有 / 有序"改成 `assertIn`：test_07 的 inputs/outputs、test_09 的两个输出文件、test_23 的"恰好十二"。
- test_13 的 `matrix_layout` 改成结构化格或与声明常量比；test_25 的 `棒@10 ...` 改成按 `<name>@<frame>` 解析记号。
- 留 rc / 退出码 / 具名格 / 资产值。

**Acceptance:**
- [x] `mise run build` 后按文件 pattern 跑绿（-j 2；可分两趟）。（跑绿；`test_06` 整模块在本机被跳过，见未决 1）
- [x] 至少两条改写反证（多一件 output / 多一份 sample 仍绿；删掉名字红）。四条改写各做了一组，见反证表。
- [x] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。

## Readings

### 跑法与计数

`mise run build`（rc=0）之后，同一趟 pattern（`test_06*|test_08_manifest*|test_70*|test_85*|test_07*|test_09_oracle*|test_13_oracle*|test_23*|test_25*`、`-j 2`、`--no-build`），exe-sha256 全程 `ca422a89…`：

| 时刻（结果文件 `build/test-results/<时刻>-pattern-j2.txt`） | 树 | cases | pass | fail | skip |
|---|---|---:|---:|---:|---:|
| `20261026T151843Z` | 这 9 份文件的 HEAD 原文（副本还原后跑，改动文件已备份） | 121 | 105 | 0 | 16 |
| `20261026T151710Z` | 改后第 1 趟 | 121 | 105 | 0 | 16 |
| `20261026T152044Z` | 改后第 2 趟 | 121 | 105 | 0 | 16 |
| `20261026T152124Z` | 改后第 3 趟 | 121 | 105 | 0 | 16 |
| `20261026T152211Z` | 改后第 4 趟（提交前最后一趟） | 121 | 105 | 0 | 16 |

- 改前改后计数完全一致：没有哪一条因为被改写而换 verdict，删掉的断言也没有把哪一条用例变空。
- 16 条 skip 全部是 `test_06_portable_package`：缺 `build/portable-build`（`mise run build` 不产它；取回命令 `mise run portable-build`；本机没有 `MMDM_QT_ROOT`，即便跑也仍缺 `mmdm_gui.exe`）。见未决 1。
- 本次改动落地的用例（都 pass）：`test_07_export_abc.ExportAbcFixtureTest.test_abc_and_manifest_are_written`、`test_09_oracle_vertices.ExistingFakeDoubleStillWorksTest.test_default_config_through_the_existing_fake_double`、`test_13_oracle_samples.OracleSampleFilesTest.test_provenance_structure_of_the_four_skeleton_samples` 与 `…test_a_tampered_provenance_sha256_is_caught`、`test_23_vmd_key_order.CollapseReproducesTheTwelveSamplesTest.test_the_sample_list_is_the_one_from_the_ticket`、`test_25_interleaved_tracks.HandmadeInterleavedTest.test_file_level_and_internal_order_round_trip`、`test_70_atomic_bake_products.TheExportsOwnAccountTest.test_a_digest_that_is_not_this_runs_is_red`（与 `TheExportsOwnReportTest` 那条，常量删掉后三处消息只剩同一句事实）、`test_85_link_determinism_flag.EveryLinkEdgeIsDeterministicTest.test_iii_dropping_the_switch_is_red`、`test_08_manifest.RelativePathResolutionTest.test_verify_prefers_the_file_next_to_the_manifest`。

### 反证

只改捕获读数 / 副本，产品源码没动。驱动是这一次的一次性脚本（`build/test-tmp/tc21a-ce/`，不进仓库）。表里"改前"是这一行原来的判据原文，"改后"是改写后的判据。

| 面 | 喂进去的 | 改前 | 改后 |
|---|---|---|---|
| test_07 inputs/outputs | 产品自己写的那份清单（`build/test-tmp/export-abc/drop.manifest.json`，roles = model/motion → mesh_abc/expected_vertices） | green | green |
| | 多记一件 output（`manifest_json`，盘上有那份文件、sha256/bytes 都对） | RED `['mesh_abc', 'expected_vertices', 'manifest_json']` | green |
| | inputs 两条次序对调 | RED `['motion', 'model']` | green |
| | 抽掉 `mesh_abc` 那条 | RED | RED `the manifest does not record the 'mesh_abc' it wrote (the roles it does record: ['expected_vertices'])` |
| test_09 输出目录 | 采集器那一趟的真目录（`build/test-tmp/t09-vertices/existing-double/out`） | green | green |
| | 多一件记账 `status.json` | RED `['oracle.jsonl', 'provenance.json', 'status.json']` | green |
| | 不写 `oracle.jsonl` | RED | RED `the default config has to write 'oracle.jsonl' (it wrote ['provenance.json'])` |
| test_13 matrix_layout | `assets/oracle/single-body-drop/provenance.json` 原文 | green | green |
| | 同一布局换一种说法（`…转置：平移落在第四列`） | RED | green |
| | 改成 `d3dmatrix（原样：D3DMATRIX）` | RED | RED（读侧读成 `d3dmatrix` ⇒ `TRANSLATION_INDEX` 给 (12,13,14)） |
| test_25 键序 | `build/mmdm_io_selftest.exe` 对 `interleaved.vmd` 的真 stdout | green / green | green / green |
| | 分隔符换成逗号 | RED | green |
| | 列表折成两行 | RED | green |
| | 一个键一行 | RED | green |
| | 次序改成 `棒@0 支点@10 棒@10 支点@0` | RED | RED |
| | 少一个键 | RED | RED |

- 删掉的六条是"判据自己那份报告措辞 / 片段"，没法用产品级反证打红（它们拦的不是产品行为），所以上面只对四条改写做反证；六条各自"覆盖没了哪一面、怎么重新立"写在下一节。
- 顺带堵住一处假绿：test_25 的第一版按整段 stdout 扫记号（不分行），上面"次序改了"那一格是绿的——`file:` 那一行的尾巴与 `got :` 那一行的开头在记号流里相邻，拼出了一条两个列表都没有的 run。改成按行分组（只有记号与分隔符的续行并入上一组）之后，同一段文本从 green 转 RED。证据就是上表最后两行。

### 删掉了哪一面覆盖，重新立的条件

1. `test_06` `L90` `assertIn("build", git check-ignore -v 的输出)`：删掉的是"那条 .gitignore 规则写在 `build` 那一段、`-v` 那行里含 build"。产物被忽略仍由 `check-ignore` 的退出码判，没露在 `git status --porcelain` 里由下一句判。重新立的条件：将来需要知道产物落在哪个目录段（例如 dist 挪到仓库外、只剩另一条规则忽略），那时判产物实际路径 + 退出码，不判规则名。
2. `test_08` `assertIn("warnings (0)", summary.stdout)`：删掉的是"人读那一行汇总里有 `warnings (0)`"。同一件事由同模块 `test_summary_json_is_one_document_on_stdout` 的机读格 `summary["warning_count"] == 0` 判。重新立的条件：报告不再有机读的 `warning_count` 那一格。
3. `test_70` `assertTrue(any(DIGEST_NOT_THIS_RUN in line …))` 与常量 `DIGEST_NOT_THIS_RUN`：删掉的是"那条红里必须含这句判词"。"这件事必须红"仍由同一条的 `assertTrue(problems, …)` 判；产品级那一面（出口自报的 sha256 对盘上字节）由 `TheExportsOwnReportTest` 的 `assertEqual` 判。常量随之删掉，三处消息里只剩同一句事实。重新立的条件：产品把这条红改成答案里的 code 格时，判那一格。
4. `test_85` `L286-292`（`missing` 列表 / `len(table) == len(missing)` / 逐 exe `assertIn(entry["exe"], joined)`）：删掉的是"红的理由行数等于链接边数、每行点名一个 exe"。"拔掉开关就红"仍由 `assertTrue(problems, …)` 判；"每条链接边都带开关"由 `test_i` 的 `entry["switch"]` 判。重新立的条件：`problems` 不再逐边给出时。
5. `test_23` `assertEqual(len(SAMPLES), 12)`：清单数（今天那张手抄表的形状）；删掉的是"表长 == 12"。表里每一份的两个文件都在由上一句判，票 08 拒过的三份在表里由下一句判。重新立的条件：样本表变成产品 / 资产自报的读数（census 从诊断变成产品面）。
6. `test_13` `L80-84` 的三种 hint（`does not match` / `has no` / `record incomplete`）：删掉的是"三种篡改各自的红里含哪句判词"。每一种仍判"必须红"。重新立的条件：篡改模式变成产品答案里的 code 格。

### 注释的理由

- `test_25` `key_groups` 上方那一行：分组规则（只有记号与分隔符的续行并入上一组）在代码里看不出意图，而它挡的那个假绿（两个带标签的列表拼出第三条 run，见反证节）不看这句话想不到。其余改动没有新增注释，只有各模块 docstring 加了一行 tombstone（沿用本仓清理票的写法：删了什么 + 重新立的条件）。

### 未决

1. `test_06` 整模块在本机被跳过，所以 `L90` 删掉之后"check-ignore 退出码 + git status"两面仍绿这件事没有实跑读数（只做了 `py_compile` 与被删行不参与其余断言的静态确认）。补齐：在有 Qt 的机器上 `mise run portable-build` 后跑同一 pattern。
2. `test_25` 的解析要求一次报告里的键序落在同一个"组"里。自检若改成每行都带标签（`bone=棒 frame=10`）或整体换成 k=v 拼法，判据会红；那时按 k=v 解析（模块 docstring 已记这一条）。`L172` 的"读→写逐字节相同"留着——它判盘上字节，记号那条判内部模型的报告，两侧不同。
3. `test_13` 的 `matrix_layout` 一格现在借 `tools/mmd_harness/oracle.py` 的 `Oracle.layout` 与 `TRANSLATION_INDEX`（产品外的读侧唯一实现，不是 `src/`）。读侧若改名，这一条会 `ImportError`/`AttributeError` 而不是红。重新立：读侧换成 provenance 里结构化的 indices 格时按那一格判。
4. 本票只跑了 pattern：快档、全量档、自检档都没跑（票只要求 pattern）。`test_85` 是 §10 已列的自检档候选，移档在另一张票。
