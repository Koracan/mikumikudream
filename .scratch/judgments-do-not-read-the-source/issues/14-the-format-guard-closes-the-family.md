D:\Koracan\source\cpp\mikumikudream\.scratch\judgments-do-not-read-the-source\issues\14-the-format-guard-closes-the-family.md
1	# 14: 守卫收尾：格式化探测器转绿
2	
3	**What to build:** 自检档一条判据，用仓库里那份 `.clang-format`、钉住的同一个版本对 `src/` 全树跑 `--dry-run --Werror`，要求无输出；版本不符也红。它等于把「一次格式化摊出两百多条红」那件事机器化，从此这一族不许长回来。
4	
5	**Blocked by:** 13
6	
7	**Status:** ready-for-agent
8	
9	- [ ] 全树干净时绿；把一个文件改回未格式化状态 → 红并点名那个文件
10	- [ ] `clang-format` 版本不是钉住的那一个 → 红并报出实际版本
11	- [ ] 判据只在自检档，不进快档与全量档；快档时间没有因此变长
12	- [ ] 报告里写清它拦的是哪件真会出错的事（重构与格式化被冻结这件事本身）
(End of file - total 12 lines)


## Comments

接手时的现状：这条守卫要钉的 `.clang-format` 已经比测量那 220 条红时多了一条 `BreakStringLiterals: false`，所以「同一份配置」指的是今天这份；版本仍钉 23.1.3（`mise.toml` 的 `[tools]` 与钩子取的是同一条约束）。守卫落在自检档，用外部工具进程那条缝跑 `--dry-run --Werror`，版本不符也红。
