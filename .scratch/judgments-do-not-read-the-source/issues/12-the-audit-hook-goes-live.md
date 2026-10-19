D:\Koracan\source\cpp\mikumikudream\.scratch\judgments-do-not-read-the-source\issues\12-the-audit-hook-goes-live.md
1	# 12: 契约：审计钩子上线
2	
3	**What to build:** 测试机器入口装一条审计钩子：任何判据打开并读取 `src/` 下的文件即红，三档一起生效，窄跑同样受约束。不设登记表、不设豁免。射程写进文档：它挡手滑、不挡恶意（子进程读源码看不见），绕过入口单跑模块不在射程内。它自己的判据走既有的假仓库族。
4	
5	**Blocked by:** 04, 06, 07, 08, 09, 10, 11
6	
7	**Status:** ready-for-agent
8	
9	- [ ] 一个故意读 `src/` 的用例 → 整跑红并点名是哪个模块读了哪个文件
10	- [ ] 反证：把读源码的那一行去掉 → 同一套假仓库转绿
11	- [ ] 三档都受约束；`--pattern` 窄跑同样受约束
12	- [ ] 钩子不误伤：读 `tests/`、`tools/`、`i18n`、vendor、产物目录与临时目录的用例照常绿
13	- [ ] 文档写明射程与两处已知缺口（子进程、绕过入口的单跑）
14	- [ ] 上线后整跑绿：没有任何一条判据还在读 `src/`
(End of file - total 14 lines)


## Comments

接手时的现状（01–11 已合入 main）：判据侧的迁移已完成，测试机器入口还没有审计钩子。开工前先重测一次「现在还有谁读 src/」——这份名单在迁移过程中变过好几次，别用旧读数：把 `PYTHONPATH` 指向一个只记录 `open`/`os.open` 事件的 `sitecustomize.py`（本次普查用的原型在 `.dsh/tmp/audit/`），跑一遍快档与自检档，按调用方模块汇总。迁移末期已知的残余读者集中在两份 `test_141` 模块与 `test_124` 的 `parse_rows` / `test_89` 的 `inline_entry_params` 这几个跨模块 helper 上，它们自己的用例已经不读 src/，但被别人的用例调用。
