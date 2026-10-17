# 08: 删掉那三条入口

**What to build:** 窗口那个程序不再有那三条内部入口与它们那份参数声明 —— 名字只剩**一份**，住在算子那一侧。随之变成死码的参数组一起删。

**次序**：这一票必须排在 04–06（三条算子都落地）与 07（两条最贵模块已经开始换判据）之后，且审计清单已执行完。

**Blocked by:** 03, 04, 05, 06, 02, 07

**从 04 / 06 交接过来的"剩下的那几臂"**（它们已经换了启动器、但**没有**把整行搬走的模块里的残余，04/06 的口径是不在它们的票里顺手吃掉，留给这一票；逐行点名见两张票的收账）：

- `test_89_session_source_group`：三条 dump 入口的**声明面**那 3 行（"三族拼的是同一份声明"那一条）—— 入口一删，这条读数的对象就变成算子侧的参数表，是这一票必须改的。
- `test_62_viewport_timeline_binding`：2 处 `viewport_dump` 臂（只收全量档，要 `--tier full --pattern` 练到）。
- `test_16_selection`：1 处 `viewport_dump` 臂（与手柄那半同文件 ⇒ 与 05 的改动一起收）。
- `test_113_the_viewport_entries_take_the_preview`：名字骗人，它其实全是手柄那一族（2 次 `gizmo_dump` + 1 次点名拒绝 + 4 次 `--help`）⇒ 与 05 一起收。
- `test_88_viewport_entries` 里那 7 条判"**入口那一句拒绝的形状**"的臂（`test_the_text_is_the_entry_shaped_one`、`test_a_value_the_entry_cannot_use_is_refused_in_the_same_shape` 的 5 个子例、`test_a_value_the_entry_can_use_is_not_refused_that_way`）：它们读的是 `[FAIL] entry '<名>' …; nothing was done` 这句话，没有入口的宿主说不出 —— 入口一删，这七条要么改成读算子那句拒绝、要么跟着入口一起退休。**期望值只在这一处改**。
- **一处行为的净变化要一并裁定**：`--viewport-size` 的上界（`kMaxScreenshotSide = 16384`）是截图自己的事实，06 没把它进口（算子里是自己的一条 1000000 整数上限）⇒ 在 16385…1000000 之间"旧入口拒、新算子收"。入口删掉之后这是**产品行为的净变化**：要么算子也收 16384、要么在算子自己的 help 里把"这个界属于截图那件事、这条读数没有它"写成一句可读的话。两条都是可判的，选哪条这一票拍。

**Status:** landed（main `841348ee`，一笔；rebase 到 main 无冲突）。

**技术 lead 的独立复核**：
- **三条入口真没了**：我用 `gui_environment()` 那套环境自己跑了一遍 —— `--help` 清单里三个名字都不在（`timeline_window` / `viewport_render` / `gizmo_window` 都还在），`mmdm_gui --help <三名>` 一律 **rc=2**；同一批名字在 `mmdm` 那一侧 `--help <名>` **rc=0**、照样能点名调用。入口表 15 → **12** 行，`param_groups.h` 里 `play_params` / `output_params` 两份声明**消失**。
- **`--viewport-size` 的裁定我认**：界搬进 `src/session/screenshot_limits.h`（一份 `constexpr`），`gui/screenshot.h` 成薄壳只 include，两个算子读同一个符号 ⇒ 16385..1000000 两族都拒。判据判的是**行为**（16384 收且写出产物、16385 rc=2 且点名那个界、不留产物），不是 help 里那句话。选"算子也收 16384"也对：删入口不该顺手改产品收不收一个尺寸。
- **两处 ADR 措辞**逐字看过：`timeline_dump`（命令行那个程序的内部算子）与 `timeline_probe`（窗口那个程序的一条内部入口）——事实对了，没记历史。
- **账面**：预算与理由 64 → **64** 键，15 行数值变化与它报的逐条一致（合计 476），理由按删完之后的事实重写、类词未动。
- **判据性质变了那 5 条我逐条读过**：`test_88` 三条（入口那句 → 算子那句；5 个子例同改；"两个面读同一份声明"改成算子 `viewport_dump` 对入口 `viewport_render`，反证换成摘一个成员 / 翻一次 state）、`test_89` 两条（新 `TheReadingsDeclareTheSameTiersTest` 仍判**两向**的"整层 / 半份要理由 / 一层不接要理由"，只是改成读算子侧参数表；"两个名字都能用"改判"只剩算子那个名字"）。没有一条被放宽成"能跑就行"。
- **我自己跑的档位**：build 绿、自检档 **386/0 green**；快档那一趟撞到 `test_tools_mise_clean` 3 条 error（`%TEMP%/mmdm-mise-clean` 是进程全局根，与并行那棵树撞了，单独跑该模块 27/27 绿）—— 记进计划的观测段，不是本票改动。集成档（main，含 08）快档 `20261017T101812Z-fast-j8` = **2817/0 green**、182 模块、**476** 次窗口启动。

**我在 feature 结尾那次全量档里抓到了一处本票的漏（已修，`6f25b99f`）**：`tests/test_63_export_baked_vmd.py`（**只收全量档**）的 `cli_materialize_motion` 还在用 `mmdm_gui` 跑 `timeline_dump`（`exe=gui_environment().exe`）—— 入口一删它就是 `[FAIL] mmdm_gui: no entry named 'timeline_dump'`，连带第二条因为上一步没写出那份 motion 而死。归根究底是**我给的验收跨度不够**：本票只窄跑了 test_60/61/62/69/70 五个只收全量档的模块，漏了 test_63。修法：换成 `mmdm.exe` 那条算子（不占窗口冷启），**期望值一个字未动**（那份 motion 的字节仍要与窗口交给运算子的一致）；模块实测冷启 22 → **21**，预算与理由按实测重锚。窄跑 `20261017T114617Z-pattern-j8` = 34/34 绿。

**留给票 09 的**：`WINDOW_HOST_REASONS` 里 `[interface-entry]` 那句类定义仍点名三个已删的入口名（类词瘦身是 09 的）；`gui_entries_support.py` 的 `GROUP_CALL` 仍列 `play_params` / `output_params`（读者词汇表，09 一并看）。

- [ ] 那三条入口与其参数声明从窗口那个程序里删掉；同一件事不再有两份声明、两份解析、两份拒绝文本。
- [ ] 随之死掉的参数组删掉（先确认全仓没有别的读者）。
- [ ] 按入口名驱动的那几条判据改到算子名上；**期望值只在这一处改**，其余一个字不动。
- [ ] 两处把这三条当「入口」写的 ADR 文本跟着改（或补一句修订）。
- [ ] 冷启预算与理由表按实测重锚；两档绿。
