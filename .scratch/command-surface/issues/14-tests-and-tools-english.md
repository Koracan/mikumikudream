# 14: tests 与 tools 里的代码改用英文（注释仍可中文）

**类：** A（判据的行为不变；只改判据自身的文本）
**档位：** 必须做
**来源：** spec 的「语言」与 User Stories 24。

**What to build:** 判据与工具脚本里的**代码文本**改用英文：断言消息、测试方法名、脚本里的诊断行、命令行帮助字符串。注释与文档字符串仍可中文（这是本仓明确的口径）。本票**只改用例名与断言消息**，期望值不在射程内（那是票 20、21、22 的事）——所以它不阻塞在它们后面，也不许顺手改任何期望值。但两边会改同一批测试文件，**合并时排序，别互相踩**：本票先动消息与名字，票 20 到 22 再动被比对的文本。

**Blocked by:** 09, 13（两张都已合入，开工时按现状核一遍）

**Status:** claimed（2026-10-04 派工：分支 `t14-tests-and-tools-english`，工作树 `.dsh/wt/wt-english`）

- [ ] tests/ 与 tools/ 下的断言消息、用例名、诊断行都是英文
- [ ] 注释与文档字符串的语种**不做规定**（本仓口径），因此本票不设「无中日韩字符」的整树判据
- [ ] 快档与全量档全绿，且 0-skip 基线不变；跳过的用例理由照既有契约（缺什么文件、找过哪些候选、怎么取回）
- [ ] 判据的**行为**没变：本票不许顺手改任何期望值（那是别的票的事）；唯一允许的改动是文本与用例名
- [ ] 反证：随便挑一条改过名的用例，把它期望的输出文本改一个字符，必须红

## 边界

**归本票：** tests/ 与 tools/ 下的英文代码文本。

**不碰：** src/ 下的代码（票 13 与 16/17/18 已管）；.scratch 与 docs（层 3/4 不做规定）；任何期望值。


**2026-10-04（技术负责人，第一批验收）：** 票 14 的**第一批**已合入 master（分支 `t14-tests-and-tools-english`，commit `dd51336` / `da00a0b` / `a3f8cc3`，合并 `7fe2708`）。它是**部分交付**，这一点它自己先说了，我核过之后同意：这一轮做的是 **runner 的报告行 + skip 理由帧 + 钉着它们的约 100 条判据**（55 个文件、约 1160 处替换）。

自己重跑过的：
- 钉文本那一族判据（12 个模块：`test_run_all_*` 全部 + `test_02_dsh_root` + `test_80_asset_policy` + 两个 guard）⇒ `Ran 113 tests in 138.297s` / `OK`。
- 合入后的快档 ⇒ `[RESULT] passed 1865, failed 0, errored 0, skipped 0, unknown 0`。
- 报告行确实是英文（小跑一次直接看 `[RESULT]` 行）。

**票面"用例名改英文"这一项实测是空集**：全树 2289 个 `test_*` 定义里**含中日韩字符的 0 个**（本来就是英文 snake_case）。所以反证改在"它真的改过的那条被钉文本"上做 —— 处置正确。

**它顺手修的一个真缺陷（我确认该修）**：`tests/run_all_harness.py:render_registry_value()` 用 `'"%s"' % value` 生成表值，**值里含双引号就会生成一份解析不了的 `run_all.py`** —— 中文时无害，正是本票会踩的坑；改成 `repr()`，只动文本生成、不动判定。

**三处文档漂移由技术负责人改掉**（`50653d3`）：`docs/agents/test-disciplines.md` 两处、`docs/adr/0020` 一处。

**剩下的（第二轮，已发回同一个代理）**：`tools/` 的产出者与诊断（`check_portable.py` / `portable_common.py` / `pack_portable.py` / `python_embed.py` / `verify_qt.py` / `deploy_*.py` / `mmd_harness/**` / `saba_harness/**`）+ `tests/` 里剩下的约 700-900 条**断言消息**。**`assertIn("<中文>", <产品输出>)` 那一类是期望值、不是消息 ⇒ 本票不许翻**（`src/` 正被票 20/21 改成英文，那些期望归它们各自的票）。

**2026-10-04（技术负责人，第三轮验收）：** 第三轮已合入 master（分支 `t14-tests-and-tools-english`，commit `0bfea20` / `b34c3dc` / `a04fa99` / `34c9f43` / `8b7bda0`，合并 `4fa3a8c`）。15 个文件、±244 行。

- item 1（`pack_portable.py` 71 个锚点 + `portable_common.py` 38 个锚点）与 item 2（`mmd_harness/**` + `saba_harness/**`，9 文件 87 个锚点）**做完了**，打包字节类的字段一个字符未动；GUI 标签字面量（`startswith("是")`、`&Yes`、`AVI_SETTINGS_TITLE`、export-steps 比较）按**期望值**留中文。
- **补丁器改成逐锚点**（`.dsh/tmp14/apply2.py`，带自测：3 好 1 坏，好的落盘、坏的被点名）—— 这正是上一轮白丢两个文件的原因，改完 item 1 一次跑成 71/72。
- item 3（叶模块的断言消息）**没开始**，如实登记：剩下的 ~42k 字符。

**我自己复核的两处：**
1. 它改过的那几条消费判据：`tests.test_84_api_json_exit` / `tests.test_84b_packaged_api_doc` ⇒ 全绿。
2. **它的 `--deploy` 交接时是失效的，我修好了**：我在主检出量到部署的那两份（`compare_bone_dumps.py` / `selftest.py`）sha256 是 **master 那一份**，不是它分支那一份 ⇒ 它分支上 `test_26_saba_harness_recipe.test_the_verifier_is_green_on_this_machine` 实测**红**（报「部署与配方不一致」，点名那两个文件与两个哈希）；master 上同一模块是绿的。合入后我在主检出 `python tools/verify_saba_harness.py --deploy` 重新部署 ⇒ `Ran 8 tests` / `OK`。

**由此登记一条共享状态危害（不是本票的缺陷，但下一个人一定会踩）：** `verify_saba_harness.py --deploy` 写的是**主检出的共享目录** `.dsh/vendor/saba-harness`。并行的工作树里**谁最后跑 `--deploy`，谁就把别的树的 recipe-drift 判据打红** —— 而那条判据的报错说「重新部署」，对赢家是对的、对其他树是**误导**（他们会去重部署，然后又把别人打红）。本轮的实测就是它：它部署过、另一个代理（基线是 master 的）又部署回 master 那一份。
处置（本轮已按此做）：**改 `tools/saba_harness/**` 或 `tools/mmd_harness/**` 的分支，只在自己工作树里部署，并在回报里写清 sha256 与时刻；由技术负责人在合入后于主检出统一收口一次。** 若以后并行度更高，就该让判据支持「按配方目录判定」而不是只认那一个共享目录。

**2026-10-04（技术负责人，第四轮验收）：** 第四轮已合入 master（分支 `t14-tests-and-tools-english`，commit `0bfea20`…`b8d7ef1`，合并 `2284ca2`）。15 个文件、±327 行、约 320 条 **msg 位置**的消息；这一轮**没有改产出者**，所以没有消费方要跟。

自己重跑过的：
- 合入后的快档：`[RESULT] passed 1883, failed 0, errored 0, skipped 0, unknown 0`（与合并前一致 —— 消息改动不该动任何计数，这正是它该有的样子）。
- 合入后的全量档：`[RESULT] passed 2307, failed 0, errored 0, skipped 0, unknown 0`。
- **共享目录收口**：它这一轮没改 `tools/*harness/**`，但为了拿到绿边界又从自己工作树部署了共享的 `.dsh/vendor/saba-harness`（它报了时刻 2026-10-05T09:45:15Z 与两个 sha 前缀）。合入后我在主检出 `python tools/verify_saba_harness.py --deploy` 重新收口 ⇒ `test_26_saba_harness_recipe` `Ran 8 tests` / `OK`。

## 它报的一条"发现"被我用测量否掉了（重要）

它报：**票 20 的提交（`9542f1e` / `2a40f6d`）覆盖了第一轮在 `test_77` / `test_74` 里已经翻好的消息**，"那两个文件在我改过的行上又变回中文了"，并推断"别的 T20 碰过的文件可能也还留着第一轮的残留"。

我为此写了一个**逐合并的集合级检查**（对每个合并提交，比较它改动过的每个文件在合并前后**中日韩字面量的集合**，报出"合并后才出现的中日韩字面量" —— 那正是"被覆盖回去"的指纹）：

```
T14r1: 46 changed files, 1 with NEW CJK literals   (tests/test_74_mmd_tools_replay.py +1 —— 它自己加的)
T14r2: 11 changed files, 0
T20  : 49 changed files, 1                     (tests/test_68_export_progress.py +2 —— 它自己的期望值改动)
T21  : 17 changed files, 1                     (src/eval/skeleton_evaluator.cpp +1 —— 它登记的那个数据名)
T22  :  4 changed files, 0
T14r3: 15 changed files, 1                     (tools/portable_common.py +1 —— 它自己这一轮的)
T23  : 11 changed files, 4                     (它新增的用例 + 两个 .gitattributes 里的 # 注释)
```

**它点名的两个文件，单独量：** `tests/test_77_physics_invariants.py` 在 T20 合并前有 **348** 条中日韩字面量、合并后 **347** 条（**新增 0**）；`tests/test_74_mmd_tools_replay.py` 是 **213 → 213**（**新增 0**）。⇒ **T20 一条都没有覆盖回去。**

最可能的解释：**第一轮本来就是逐文件的部分翻**（46 个文件、约 1160 处替换 ⇒ 平均每个文件二十几处，而那两个文件各有几百条消息），所以它这一轮重做的那些行**从来没被翻过** —— 它把"我在第一轮碰过这个文件"记成了"我翻过这些行"。**没有工作丢失**，这一点我用测量钉住了，不靠记忆。

**由此记一条验收纪律（以后每张纯文本分支都要用）：** 纯文本改动**两档看不出来**（改了消息、判据照样绿），所以"两档全绿"不能当它的验收读数。纯文本分支的验收工具是**扫描**：字符数/集合数必须按预期方向动，而且**每次合并之后都要再量一次**（合并可能把别人的文本吃回去）。上面那个逐合并的集合级检查就是干这个的，我已经把脚本口径写在本条里，谁都能重跑。

**它自己的一条诚实说明值得记**：它先试了"改一条 msg"当反证，结果整个模块照样绿 —— 因为 **msg 只在断言失败时才渲染**，改 msg 永远不可能让绿的变红，那是同义反复不是证据。它换了**期望值**一个字符来做反证（`test_ground_truth_location.py:155`），红里带出产出者的整段英文原文，改回即绿。**这一条判断是对的**，而且它把"这条反证证明了什么、没证明什么"分开写了。

**剩下的（已拆成三片并行做）**：约 40k 字符的 msg 位置消息，分布在约 140 个叶模块里；另有**一整块新解锁的活**（票 20 已落地 ⇒ 比对 `mmdm_gui` / 窗口 / 探针输出的那些 `assertIn` 第一个参数现在可以翻了，但每条都要先读懂它在比什么，翻错一次就是全量档红）—— 它建议那一块**不要**排在消息前面，我同意：消息那一片动不了任何东西。
