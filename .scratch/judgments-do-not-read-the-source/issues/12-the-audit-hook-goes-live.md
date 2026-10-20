D:\Koracan\source\cpp\mikumikudream\.scratch\judgments-do-not-read-the-source\issues\12-the-audit-hook-goes-live.md
1	D:\Koracan\source\cpp\mikumikudream\.scratch\judgments-do-not-read-the-source\issues\12-the-audit-hook-goes-live.md
2	1	# 12: 契约：审计钩子上线
3	2	
4	3	**What to build:** 测试机器入口装一条审计钩子：任何判据打开并读取 `src/` 下的文件即红，三档一起生效，窄跑同样受约束。不设登记表、不设豁免。射程写进文档：它挡手滑、不挡恶意（子进程读源码看不见），绕过入口单跑模块不在射程内。它自己的判据走既有的假仓库族。
5	4	
6	5	**Blocked by:** 04, 06, 07, 08, 09, 10, 11
7	6	
8	7	**Status:** ready-for-agent
9	8	
10	9	- [ ] 一个故意读 `src/` 的用例 → 整跑红并点名是哪个模块读了哪个文件
11	10	- [ ] 反证：把读源码的那一行去掉 → 同一套假仓库转绿
12	11	- [ ] 三档都受约束；`--pattern` 窄跑同样受约束
13	12	- [ ] 钩子不误伤：读 `tests/`、`tools/`、`i18n`、vendor、产物目录与临时目录的用例照常绿
14	13	- [ ] 文档写明射程与两处已知缺口（子进程、绕过入口的单跑）
15	14	- [ ] 上线后整跑绿：没有任何一条判据还在读 `src/`
16	(End of file - total 14 lines)
17	
18	
19	## Comments
20	
21	接手时的现状（01–11 已合入 main）：判据侧的迁移已完成，测试机器入口还没有审计钩子。开工前先重测一次「现在还有谁读 src/」——这份名单在迁移过程中变过好几次，别用旧读数：把 `PYTHONPATH` 指向一个只记录 `open`/`os.open` 事件的 `sitecustomize.py`（本次普查用的原型在 `.dsh/tmp/audit/`），跑一遍快档与自检档，按调用方模块汇总。迁移末期已知的残余读者集中在两份 `test_141` 模块与 `test_124` 的 `parse_rows` / `test_89` 的 `inline_entry_params` 这几个跨模块 helper 上，它们自己的用例已经不读 src/，但被别人的用例调用。
(End of file - total 21 lines)


## Comments

落地记录（main `58a7285e`）。钩子在 `tests/src_read_audit.py`，由 `tests/run_all_worker.worker_main` 在每个工作进程里自己装上：三档与 `--pattern` 窄跑都经过它；它判的是「真的打开了吗」（builtins.open / io.open / os.open 被调用且路径落在 `<repo>/src` 下），不是文本里有没有 `src` 字样；被吞掉的红会被补记成当时那条用例的失败。没有登记表、没有豁免。

普查（装钩子前，sitecustomize 原型同时记两档）：读 `src/` 的只有 13 个点、9 份模块，全在快档；自检档一次都没有。收敛后这 13 处全部搬形或删除并留话：`test_141_the_sources_say_it` 的 8 个类、`test_141_the_executor_and_the_stepper_are_named_once`（整份删除）、`test_124` 的 `TABLE`/`parse_rows` 一族、`test_89` 的 `inline_entry_params`、`gui_entries_support` 的组声明读者、`physics_invariants_support` 的四个死 helper；声明表读数改由 `test_123_session_state_shape.read_declaration_rows` 从器械的 `SESSIONDECL` 行取。

读数：快档 `cases=2975 passed=2975 => green`（收敛删掉 44 条判据）；自检档 `cases=433 passed=433 => green`。钩子自己的判据 `tests/test_158_the_source_read_audit.py` 六条假仓库用例全绿：三个档位与窄跑各一条红、去掉那一行后同一棵假仓库转绿、读 `tests/ tools/ i18n/ vendor/ build/ ` 与临时目录不误伤。

两处已知缺口，写在 `docs/agents/test-disciplines.md` §7.1：子进程读源码看不见；绕过入口单跑模块不在射程内。

留下的债（都不影响钩子生效）：`test_111` / `test_116` / `test_117` / `test_130` 里那四族已无人调用的源码锚点 helper 仍在文件里（运行期不再触发），删它们是一次机械清理。
