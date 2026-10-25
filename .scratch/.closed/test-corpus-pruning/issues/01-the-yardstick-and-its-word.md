# 01: 标尺：误咬的证据与词的归属

**What to build:** 这次删除靠两问裁决——主口径是**误咬**（一次合法的改动会不会让它红），副口径是**盲区**（有没有一种坏法只有它会红，仅在两条判据仲裁谁活时用）。把这件事变成可引用的东西：几个真实的误咬案例、准则里的一节、词汇表里的一个词，以及"编号不复用"那一条。

**Blocked by:** None (can start immediately).

**Status:** done

- [x] 3~5 个真实误咬案例记在票面：改动是什么、哪条判据红了、最后改的是判据还是产品；每个都指得出 git 提交或已结的票
- [x] 测试准则的 §8 扩成"什么该删"：三删两留、两问的次序、"同一件坏事只留一条"、准入那条（一条新判据要答得出它拦住的是哪一件真实会出错的事）；不新增任何机器判据
- [x] 词汇表（验证那一份）加**误咬**：一条判据因为产品换了一种同样正确的写法而红。不复述**源码锚点**已有的定义，两个词互相引用
- [x] 编码一条：模块编号的空位不复用、不重排
- [x] 两处散文改动不碰任何测试文件，快档的用例数因此逐字不变

## Comments

落账：分支 `pr/prune-01` 提交 `126d8553`，已合入 main（合并提交 `abb746c2`）。快档 3244 例 / 221 模块，与删前逐字相同。

实现：两个散文文件（`docs/agents/test-disciplines.md` 的 §8 与 §7.1 末段、`docs/glossary/verification.md` 的**误咬**）加这一页的 Comments。没有动 `tests/`、`src/`、`tools/`、`mise.toml` 与 `mise-tasks/`；机器判据一条没加。§8 末尾原来粘着一段讲源码审计射程的话（§7.1 的东西），改写 §8 时把它移回 §7.1，内容一字未动。

四个误咬案例，取证只用 git 提交与已结的票：

**1. 帮助页上那句旧语法**（票 12 `19217764` → 判据 `30e9d913`）

- 改动：票 12 的实施者把窗口探针的 `--op` 动词方言整条删掉，入口只剩 `--script`；帮助页于是不再印 `export-baked-vmd:<path>` 这句语法。
- 红的：`tests/test_63_export_baked_vmd.py` 的 `ContractTest.test_the_new_op_is_named_in_the_entries_own_help_and_the_user_list_does_not`（`30e9d913^` 那份 blob 第 630 行，判的是帮助页里有没有那句话；今天改名为第 635 行的 `test_the_entry_documents_exactly_the_parameters_it_declares_and_the_removed_name_is_not_a_listed_entry`）。`30e9d913` 的提交信息：`test_63 still asked window_probe help to document the verb grammar the dialect took with it`。
- 最后改的是判据（`30e9d913`）：判词改成"入口帮助报的参数集合 == 它声明的参数集合"（两向），产品一行没动。

**2. 拒绝不许看着像绿**（票 13 `79061220` → 判据 `179f0cdf`、`922dfac1`）

- 改动：票 13 的实施者把窗口探针并进 python 入口，入口报出脚本得出了什么：拒绝成为答案里的一条事实，由脚本自己决定怎么收尾。
- 红的：`tests/test_70_atomic_bake_products.py` 的 `ProductLandsAtomicallyTest.test_a_failing_operator_that_names_nothing_is_a_named_defect`（`179f0cdf^` 第 765 行，今天第 774 行）与 `tests/test_63_export_baked_vmd.py` 的 `FailurePathsTest.test_without_a_session_is_refused_by_name`（`922dfac1^` 第 403 行，今天第 408 行）同族八条。它们判"一次拒绝要让这一跑不以绿收场"，而合并后的入口让整跑以绿收场。
- 最后改的是判据：脚本给探针时不接住拒绝、跑完按"有没有拒绝"收尾（`179f0cdf` 的 helper 与 `922dfac1` 的八条臂），产品一行没动。

**3. 一条读数该落几行账**（票 05 `ce537a66` → 判据 `7524fd76`、`c9c7014d`）

- 改动：票 05 的实施者给 `pixel_of` 一族读数具名并声明 `a_reading=true`：读数只交值，不落账。
- 红的：`tests/test_66_viewport_navigation.py` 的 `OneCameraTest.test_the_assembly_camera_and_the_picking_camera_are_one_and_the_same`（`7524fd76^` 第 497 行）：它经 `ProbeCase.assert_view_navigation_invariant` 那条"每个动词恰好一行账"（同 blob 第 257 行）逐条判，而 `pixel_of` 现在是读数，实测 `account_delta=0 record_delta=0`。
- 最后改的是判据：期望值改读产品自己的声明（`--api-json` 的 `a_reading`，`7524fd76`）；test_62 里手抄的 `READING_VERBS` 名单与 test_126 里那张手抄的"每条该几行"表（`c9c7014d`）一起删掉——同一件坏事的另外两处，不另立案例。

**4. 那条读数换了启动器**（票 08 `841348ee`）

- 改动：票 08 的实施者把 `timeline_dump` / `viewport_dump` / `gizmo_dump` 三条内部读数从窗口程序搬到命令行程序的算子面：名字、参数、字节都不变，只是不再起窗口。
- 红的：`tests/test_70_atomic_bake_products.py` 的 `TwoProcessesOneRelativeTargetTest.setUpClass`（`841348ee^` 第 896 行，今天第 802 行）与 `tests/test_69_strings_point_at_real_things.py` 的 `timeline_run`（第 128 行）拿 `mmdm_gui` 的入口名起读数；入口一删，`test_15` 的七条命令行纪律臂、`test_59` / `test_60` / `test_61` / `test_64` / `test_69` / `test_70` 各一处读数与 `test_14` 的一条 `--help` 渲染同时红。
- 最后改的是判据：同一口径换启动器（`run_gui` → 命令行那个程序），期望值一个字节没动。

对照：不是每条红都是误咬。票 11 的两处红是产品真的坏了（内置脚本跑完没把外层会话 access 还回去、控制台那段代码没跑在外层 access 上），最后改的是产品；症状与修法在 `22697f86` 与 `.scratch/interface-layer-operators/issues/11-migrate-the-menu-and-packaging-call-sites.md` 的 Comments。

验收原始输出：

```
$ git -C D:\Koracan\source\cpp\mikumikudream\.dsh\wt\prune-01 diff --name-only
.scratch/test-corpus-pruning/issues/01-the-yardstick-and-its-word.md
docs/agents/test-disciplines.md
docs/glossary/verification.md
```

```
$ mise exec -- python tests/run_all.py --tier fast --list 2>&1 | tail -1
[INFO] 29 more modules belong to the self-test tier (not collected this time): test_140_the_criteria_take_no_time, test_157_the_pre_commit_hook_judges_the_comments, test_158_the_source_read_audit, test_159_the_source_tree_is_formatted, test_179_the_one_beat_occupancy_bench_item, test_71_environment_boundary, test_readings_report, test_readings_report_writers, test_run_all_bench_machine_face, test_run_all_blocks, test_run_all_cold_start_budget, test_run_all_foreign_binary, test_run_all_lock, test_run_all_not_judged, test_run_all_parallel, test_run_all_perf, test_run_all_prestage, test_run_all_result_file, test_run_all_result_file_header, test_run_all_skip_path, test_run_all_stale_guard, test_run_all_stall, test_run_all_subtree, test_run_all_tiers, test_scratch_files_have_one_root, test_sha256_guard_runs_in_self_test, test_tools_mise_build, test_tools_mise_clean, test_tools_mise_test; run them with: mise run test --tier self-test
```

这一跑里要的那一句在同一份输出的第 3245 行，逐字是 `[INFO] 3244 cases (tier=fast; 221 modules)`；`--list` 先印它，后面还跟着全量档与自检档两条 `not collected` 摘要，所以上面那条命令的 `tail -1` 取到的是最后一条摘要。用例数 3244 / 模块 221 与验收要求逐字相符，两处散文改动没有动任何测试文件。
