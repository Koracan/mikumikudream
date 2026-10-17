# the-readings-leave-the-window：落地顺序与现场

base 提交：`dd14caa1`（main，工作树干净）。**前置已满足**：`.scratch/cli-session-host/` 的 09 / 14 / 15 都已 landed（那一批 01–15 全部 landed），本 feature 开工。

## 顺序（票面为准，`.scratch/the-readings-leave-the-window/issues/`）

01 → 02 → 03 → 04 → 05 → 06 → 07 → 08 → 09 → 10

- **01 与 02 没有前置、互不碰文件**（一条在窗口侧模块内部拆类，一条在两条入口面模块里换判据）⇒ 先吃掉两笔最大收益。
- **03（审计）前移**：它产出「逐模块处置表」，04–06 照它执行自己那一族；它授权的小出口（节拍日程那一条）也落在它自己身上。
- **04–06 一族一票**，按「算子先落地、同票把那一族借了界面层车的判据换启动器」切。
- **07 是 02 的第二笔**。
- **08（删入口）排在最后**：它要求 04–06 与 07 都过手、且审计清单已执行完。
- **09 / 10 是收尾**：判据机器跟着事实瘦身、一次性验收账。

## 每票的验收口径

- **一票一 commit，前缀 `reading:`**；**一票一工作树**：`git worktree add -b read/NN ../mmdm-wt-read-NN <当前 main>`，主树归 tech lead（集成档在主树跑）。
- 实现者报自己那趟 `mise run build` + `mise run test`（快档）的读数与结果文件路径；**动到测试机器或构建入口时追加 `--tier self-test`**。**全量档整跑只在 feature 结尾由 lead 跑一次**（用户裁定：别为每票付一趟 13 分钟）；改动若碰到只收在全量档的模块（`FULL_TIER_ONLY` 那 17 条），用 `--tier full --pattern "<那几个模块>"` 窄跑练到，不许用 `test_*.py` 顺手确认。
- **搬判据的票：期望值一个字节不动**（换的是启动器）。期望值变了就是搬错了。
- **换判据的票：票面写清「换了哪条判据、现在靠什么证明那几条性质」**，并带会红的反证（含构造非零现场）。
- 冷启预算与理由表按**实测**改，不手抄常量；越界仍然空判。
- **验收是一次性账**，不往仓库里添永久判据。
- lead 独立复核后收账（标 landed、记 lead 那趟读数与前提）。

## 进度

- **01 landed**（main `bd73f266`）：46 类 / 172 例搬进 7 份无窗口模块（`test_141_*`），窗口启动数一条没变（1478 → 1478），预算数字未动。
- **02 landed**（main `93433d9e`）：`test_87` 532→108、`test_90` 197→39，快档窗口启动 **1478 → 896**（−582），用例 2805 → 2808（+3 是它新增的三条反证 / 全局 flag 用例）。
- **03 landed**（main `ac19e504`）：73 行逐模块处置表（搬 8 / 留 65 / 缺哪一格 0）+ 内部算子 `beat_schedule`（收益实测 = **0** 次窗口启动，诚实记账）；**世界推进不是免费搬**（判据要「关于」框那句结论文本）—— 票 04 的票面已按此改正。
- **07 landed**（main `f8e9e9c6`）：两条最贵模块并成一条（48 条用例），预算/理由 73 → 72 键，`test_87` 108 → 131（两条合计 147 → 131）。
- **01b landed**（main `ec8df17e`）：stub 端口那棵树改成每模块自己的根（两处跨模块 scratch 依赖）；清空 `build/test-tmp` 后整份快档零 scratch 红。
- **04 landed**（main `416becdd`）：`timeline_dump` 成为内部算子，13 个模块换启动器（4 个整条搬走后**行删掉**），预算/理由 73 → **69** 键；参数名与入口那份 **17 对 17、差集为空**，产物逐字节相同（抹掉实测耗时两行后三份 sha256 一致）。命令行解析新增"开关型参数不吞下一个 token"（问声明那一格，不加自己的 return）。
- **集成档（01+02+03+04+07+01b）**：快档 `20261017T072735Z-fast-j8` = 2809/0 green、182 模块、**712** 次窗口启动（基线 1478 ⇒ **−766**）。
- **06 landed**（main `5b8f4ec3`）：`viewport_dump` 成为内部算子；`test_14` 32→14、`test_88` 28→26、`test_34` 5→3（合计 −22），表仍 68 键。`--backend` 的接受集合**一份**搬进会话库（Qt TU 只留名字→Api 映射），`mmdm.exe` 图里仍无 `src/gui`。
- **集成档（01+02+03+04+06+07+01b）**：快档 `20261017T081040Z-fast-j8` = 2809/0 green、182 模块、**690** 次窗口启动（基线 1478 ⇒ **−788**）。
- **05 landed**（main `f7d62971`）：`gizmo_dump` 成为内部算子；`--op` 可重复按我拍的口径落地（`OperatorParam` 第七格带缺省、`parse_params` 问声明、多值换行累积、api-json 未动）；11 个模块换启动器、4 行删掉（17/19/38/40），表 68 → **64** 键。我给 `test_34` 重锚到 **1**（06 搬视口半 + 05 搬手柄半，合并后实测）。
- **docs 清理合入**（`72c75854`，用户在 `mmdm-wt-docs` 里做的，18 笔、只碰 `docs/`，ff 合入；ADR 0009/0012 里那两句"那两个入口"措辞仍在，归 08 改）。
- **集成档（01+02+03+04+05+06+07+01b+docs）**：快档 `20261017T085513Z-fast-j8` = 2809/0 green、182 模块、**550** 次窗口启动（基线 1478 ⇒ **−928**，剩 37%）；自检档 386/0 green。
- **08 landed**（main `841348ee`）：三条入口离开窗口那个程序（入口表 15 → 12，`play_params`/`output_params` 跟着死），判入口形状的判据改判算子那句拒绝（5 条性质变了、其余只换启动器）；`--viewport-size` 的 16384 界搬进 `session/screenshot_limits.h` 一份、两族同判。表 64 → 64 键、15 行重锚。
- **集成档（01–08 + 01b + docs）**：快档 `20261017T101812Z-fast-j8` = **2817/0 green**、182 模块、**476** 次窗口启动（基线 1478 ⇒ **−1002**，剩 32%）。
- **指针清理 landed**（main `df493052` + ADR 修订 `acc8955b`）：用户要求的“任何地方都不指向 .scratch”落地（ 50 文件 / 91 处 → 只剩两份豁免）；`test_71` 新增一类扫全仓被跟踪文本（含 docs/ 与产品字符串）+ 四条反证；一处产品拒绝句去掉路径、两条期望值跟着改（性质未变）；ADR-0018 决定 5 的边界点清。集成档快档 `20261017T110153Z-fast-j8` = 2822/0、**476** 次、自检档绿。
- **08 待派（已过期）**：删三条入口 + 把"判入口形状"的判据改到算子面（`test_88` 那 7 条、`test_16` 复参臂、`test_89` 声明面、`test_62`/`test_18` 残余臂）+ `--viewport-size` 上界裁定 + 两处 ADR 措辞。

- **09 landed**（main `a92573b7`）：类词 41/19/3/1 → **window-run 63 + packaged-artifact 1**（`interface-entry` 整类删掉、`judged-shape` 并入 window-run），理由逐条重写、预算只重锚 `test_106` 2→1、stall 锚换成“最重的块 119.6 s（`test_02_vendor_verify`）= 360 的 3.0 倍”并把“同一个块另一趟 77.3 s”写进同句当 ADR-0043 的现场；窗口那一侧的账搬进 `tests/window_ledger.py`（`run_all_collect.py` 1576 → **1013** 行）+ 44 处陈旧路径注释跟着改。
- **全量档整趟（feature 结尾那一次）**：`20261017T120002Z-full-j8` = **3237/0 green**、199 模块、**634** 次窗口启动（基线 3220 例 / 1648 次 / 193 模块 ⇒ 窗口启动 **−1014**，剩 38%；例数 +17 是新判据）。**第一次那趟有 2 红**：`test_63_export_baked_vmd`（只收全量档）的 materialise 还在用 `mmdm_gui timeline_dump` ⇒ 08 的窄跑跨度不够漏了它，已换算子（`6f25b99f`）并把它的预算按实测 22→21 重锚；`test_60` 那句陈旧“21”改成实测的 20。
- **10 landed**（分支 `read/10`，base `ec2f9c12`）：一次性验收账。两棵树用**同一份**临时补丁（在 worker 那条缝上给 `mmdm.exe` 加一个同形的兄弟计数器，跑完 `git checkout --`，两棵树 `git status` 干净、进提交的只有票面与这几行）量出逐模块四列：窗口启动 **1478 → 476**（−1002）、命令行启动 **1912 → 2321**（+409），两个程序合计 **3390 → 2797**（净 **−593**，每省一次窗口只花 0.41 次命令行）；读数 `20261017T122000Z-fast-j8`（base，2805 例 / 176 模块）与 `20261017T122915Z-fast-j8`（本树，2822 例 / 182 模块，绿）。
- **10 的结论二**：留下的 64 条理由 = `window-run` **63** + `packaged-artifact` **1**（`tests/window_ledger.py`），逐类抽样点名落在票 10 里；窗口侧归零的那 9 行正好是预算表里消失的 9 个键。
- **10 的墙钟与最重块**（测量，不设上界）：快档 310.5 → 304.0 s（退掉补丁那趟 318.8 s），全量档 813.7 → 639.1 s；快档最重块 `test_02_vendor_verify` **105.2 s**（多趟 60–105 s），全量档最重块 `test_86_deterministic_relink` 416.7 → **266.6 s** —— 后者是 360 s 那道 stall 界的 **1.35 倍**，09 那句"3.0 倍"的锚只看快档，改动不改它。
- **10 的留白**：`test_69_strings_point_at_real_things` 的命令行启动数没量（要便携包）；base 那棵树撞到 `test_26_saba_harness_recipe`（部署的 `saba_dump.cpp` 与配方逐字节不同，与本批无关、未修）。

## 观测到、不归本批（记一笔，别在本批里"顺手修"）

- **`test_run_all_subtree.ABlockThatEndsTest.test_with_the_hold_removed_the_tree_is_collected_by_identity`** 在负载下会红（"nothing collected the window this block left behind"）；两趟独立整跑各撞到一次，单跑 5/5 绿。子进程收尾与进程表可见性之间的竞态 ⇒ 测试系统的缺陷，不是本批的产品判决。
- **短读数被判成红 / 判成未判定**：`--help <oper>` 偶发回来 **0 字符 + rc=0**（我 12 次连跑复现不出来；三处独立撞到）：
  - 票 07 那趟：`--help select_model` ⇒ 成形检查记了 **fail**（+2 unknown）；
  - 我在 `rm -rf build/test-tmp` 之后那一趟快档（`20261017T065908Z-fast-j8`）：`test_84_api_json_exit.TheDeclaredSetsAreTwoWayTest.test_every_operator_documents_exactly_the_parameters_it_declares`（operator=`ik_takeover_probe`）⇒ `NotJudged`，整趟 **no-verdict**（`rc=7`）。
  ADR-0043 的口径是"短读数落 NotJudged"⇒ 第二处的行为对、第一处（记 fail）**不对**；两处都说明"读回来的字节会短"这件事在负载下有真实的成因，重取虽消失但**不许当 flaky**。
- **并行两棵树撞在同一个临时根上**：`tests/test_tools_mise_clean.py:39` 的 `TMP = %TEMP%/mmdm-mise-clean` 是**进程全局**的，不随树走 ⇒ 两条树同时跑同一档位时，`CleanOrphanWindowSweepTest` 3 条 error（`FileNotFoundError` 在另一个进程刚删掉的 staged 副本上）。我在 08 的树里撞到、单独跑该模块 27/27 绿。**不归本批修**（与 01b 修的跨模块 scratch 依赖是同一族病，只是这次跨的是树）。
- **跨模块 scratch 依赖**：`test_141_a_run_keeps_no_window` 借了 test_99 的 `setUpModule` 建的目录与 staged 包 ⇒ 全新树 6 条 error（已在 01b 修）。
- **本 feature 的真基线**（main `a6d6b2bc`）：快档 **2805 例 / 1478 次窗口启动**（176 模块）、全量档 **3220 例 / 1648 次**（193 模块）、自检档 386 例。旧 commit message 里的 "2800" 是更早那一跑的数字。

## 开工前核过的现场事实（与旧交接不同之处以这里为准）

- 判据机器的理由类今天是**四类**（`judged-shape` / `window-run` / `interface-entry` / `packaged-artifact`）：`script-blocked` 已随 clihost 14 整类删掉 ⇒ 票 09 的「五类收成两类」按**四类收成两类**执行。
- 预算表 73 行（与理由表逐键对上）；`test_87_gui_entries` = 532、`test_90_help_matches_the_binary` = 197。
- **逐模块窗口启动数的实测已经有**：全量档 `build/test-results/20261016T195447Z-full-j8.jsonl`（193 模块 / 3210 例 / 1648 次窗口启动）、快档 `20261017T012230Z-fast-j8.jsonl`（176 模块 / 2800 例 / 1478 次，`verdict=green`）。交接里「全量档那 9 个窗口模块没实测」这条**已闭合**，别再花一趟全量档去补。
- 读一份已有读数用 `mise run readings -- verdict|failures|compare <读数>`（读数机器已 landed）；`MMDM_TEST_LOAD` 已从测试侧退场、同机并行几棵树的 test 结论互不影响（ADR-0043）⇒ 并行工作树不需要整跑令牌。

## 现场纪律

- 平台 Windows；写文件偶发 `ReplaceFileW EIO (Win32 1175)` ⇒ 重试即过，重试前先读一遍确认哪一处真的落了。
- 行尾：`docs/` 与仓根 md 今天全 CRLF（未被规则钉住，是 `core.autocrlf` 的结果），`.scratch/`、`tests/`、`src/` 是 LF。
- 判据纪律：一处事实一处来源、不判措辞（措辞只用来报）、反证要有牙、预算与迁移清单**两向**对账、只改测试时期望值不许动。
- 一次性脚本与读数放 `.dsh/`。
