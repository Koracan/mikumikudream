# 56b: ★ 清掉"只剩值"的行 + 把"长十六进制摘要"变成第二条判据 + 处置 4 个幸存者 ★

**Status:** implemented（判据 = `tools/check_purged_summaries.py` 的四条路；它现在**进了闸门**：
`tests/test_56b_purged_summaries_guard.py` 真的跑它并断言 rc=0）
**分支:** `impl/56b-purge-the-values`
**来由（tech lead 的值级复核）：** 56 那一轮报 `docs/build/qt-gui.md` **11 → 0**（名字），
但**按值**扫还留着**只剩值**的行：它们不含名字、也不含"第三方/见证"字样，所以 A（名字表）
与 B（语境面）都看不见。★ 这条盲区是 56 自己写下的；56b 把它变成一条**会失败的判据**（D）。★

## §0 做了什么（四条裁决，逐条）

| # | 裁决 | 结果 |
|---|---|---|
| (a) | 清掉 `docs/build/qt-gui.md` 里"只剩值"的行 | ✅ 点名 6 处清干净；**另抓到你没列出的 2 处**（同一条资源的字节数/摘要前缀，见 §1） |
| (b) | 新增判据：文档面里"像摘要的长十六进制串"必须有**类别**登记 | ✅ D1 + D2，带**两条**会失败的路，已接进测试闸门 |
| (c) | 4 个幸存者逐条处置 | ✅ 3 个换成库内样机（`.bat` / `selftest.py` / `fidelity.py`），1 个（采集脚本）按裁决保持不动 + 登记例外 |
| 纪律 | 不许把见证测量值写进脚本/登记表/票面 | ✅ 顺手清掉**脚本里**的两处（判据自己的 docstring 里带着示例值）；`.scratch` 的历史票面**没动**，逐条上报（§5） |

## §1 (a) 清掉的位置（**位置 + 类别**，不复述数值）

资源类别：**那份第三方动作见证**（仓库外、已按政策移除）的**体量**与**它自己的摘要值**；

| 位置（清前） | 类别 | 处理 |
|---|---|---|
| `docs/build/qt-gui.md:1268` | 「产物 <字节数> 字节 sha256=<摘要>」——**产物字节 == 源**，所以这个字节数就是它的 | 值 → `（数字按政策移除）` |
| `docs/build/qt-gui.md:1280` | GUI 印的 product_sha256 + 字节数 | 同上 |
| `docs/build/qt-gui.md:1281` | CLI 产物文件 sha256（与 GUI 同一个值） —— ★ **你清单外的第 1 处** ★ | 同上 |
| `docs/build/qt-gui.md:1282` | 「源文件 sha256」= 它的 sha256 前缀 | 同上 |
| `docs/build/qt-gui.md:1691` | `re_encoded=<N> bytes source=<N> bytes identical=true` 的回显串 | 值 → `N`（并写明**两个 N 相等**才是结论） |
| `docs/build/qt-gui.md:1992` | §22.2 判据 1：撤销后"产品 == 源"后引的**源摘要** | 删值，留"**摘要相同**" |
| `docs/build/qt-gui.md:2014` | §22.3 反证 B2：`'' != '<源摘要>'` | 删值，留"字节那一半不是空的" |
| `docs/build/qt-gui.md:2295` | §24.7「源字节逐位回来」行的**字节数 + 源摘要** —— ★ **你清单外的第 2 处** ★ | 删值，留"摘要与源文件**相同**" |

★ 保留的是**结论**（产品字节 == 源文件、撤销后产品 == 源、re_encoded == source、carrier.matches_source）
—— 每一处都补了标准标注「（历史触发点；见证已按政策移除，数字不可再生、不再作为判据）」。★

**另清（脚本里的同类值，同一条纪律）**：`tools/check_purged_summaries.py` 的 docstring 里，
那条"反证示例"原来**带着见证自己的摘要前缀与样本数**（它自己的登记表声称"不带任何见证的测量值"，
而它其实带着）。已换成类别占位符（`<64 位十六进制串>` / `<样本数>`）。

## §2 (b) 新判据：文档面里的"像摘要的长十六进制串"必须有**类别**登记

实现（`tools/check_purged_summaries.py`，第四条路 **D**）：

* **D1**：文档面（受版本控制的 `docs/**` 与仓库根的 `*.md`）里任何**像摘要**的串
  —— `>=16 位十六进制` 且 **a-f 与数字都出现过**（纯数字的小数/大整数因此排掉）
  —— 必须在 `DECLARED_DOC_CATEGORIES` 里有一条**类别**登记；没登记 ⇒ 红，**点名 `文件:行`**。
* **D2**：同一面上，`数字 + 字节/bytes` 的行若与「源文件/源字节/源里/源动作/原始文件/外来的/外部/
  上游/第三方/见证/那份/该份」**同处一行**（★ 判"它在讲谁"，不判数字本身 ★）⇒ 也要类别登记。
* **登记表只放类别与主题词**（glob + line 正则 + category + reason）；`verify_registry()` 会红掉：
  缺 category、kind 不认识、**登记里带了长十六进制串**（不许把值塞回判据里）。
* 当前登记面：`D 文档面长十六进制 49 处（未登记 0）/ D 外部来源字节数 8 处（未登记 0）`，
  分五类：① 允许依赖的 vendor pin（ADR-0005 正面清单：nanoem/bullet/alembic/imath/saba/Qt）；
  ② 我们自己产品/会话/姿态/截图/图的摘要（我们的测量）；③ VMD **格式事实**（骨骼名 15 字节、
  插值块 64 字节）；④ 我们自己**入库**资产的体量（`assets/mmd-authored/cam-authored.vmd` —— 可当场复核）；
  ⑤ ADR-0006 里对**外部 .pmm 样本**的体量记账（设计取舍的证据）。
* ★ 边界（写在脚本 docstring 里，别当盲区）★ 文档面**不含** `.scratch/**`（那是轮次记录，它自己就是
  证据表）；也**不含**生成物 `assets/fixtures/{README.md,manifest.json}`。
* ★ 已知盲区 ★ 登记是**按类别 + 主题词**的、不是按值（按值就等于把测量写进判据）⇒ "把一条已登记行上的
  值换掉"抓不到；那一层由 B（见证语境）与 C（指纹清单）兜，剩下的由人工**值级**复核兜。

### §2.1 反证（★ 原始输出 ★）

（下面贴的是**实现当时**的原始输出：那时本票面与 §2.2 的测试文件还没进 git，所以 `[SUMMARY]` 报
`扫描 480`；它们进 git 之后同一条命令报 `482`。每条都跑了两遍——注入 ⇒ 红、删掉 ⇒ 绿。）

**反证 1：往一份没有登记过的文档里塞一条假的长十六进制摘要 ⇒ 红；删掉 ⇒ 绿**
（假值是当场编的 `a1b2c3d4` × 8 —— 不带任何见证的真实测量）：

```text
### 2) 往 docs/agents/test-disciplines.md 塞一条假的长十六进制摘要
rc=1
[RED] D 未登记的长十六进制摘要 docs/agents/test-disciplines.md:205: （反证用）某份外来资源的摘要 = a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4
[SUMMARY] 扫描 480 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 43 处 / D 文档面长十六进制 50 处（未登记 1）/ D 外部来源字节数 8 处（未登记 0）
[RED] 判据不成立：1 处（见上）

### 3) 删掉那一行 ⇒ 转绿
rc=0
[SUMMARY] 扫描 480 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 43 处 / D 文档面长十六进制 49 处（未登记 0）/ D 外部来源字节数 8 处（未登记 0）
```

**反证 2：往一份**已登记过**的文档里塞同样的假摘要（主题词对不上）⇒ 照样红——
登记不是整文件的通行证；★ 这一行**连"见证"字样都不带**，所以 A/B/C 都不响，**只有 D 响** ★**
（这正是 56 写下的盲区）：

```text
### 4) 往**已登记**的 docs/adr/0002-absorb-saba-source.md 塞同样的假摘要（主题词对不上）
rc=1
[RED] D 未登记的长十六进制摘要 docs/adr/0002-absorb-saba-source.md:53: （反证用）某份外来资源的摘要 = a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4a1b2c3d4
[SUMMARY] 扫描 480 个受版本控制的文本文件 / 名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 43 处 / D 文档面长十六进制 50 处（未登记 1）/ D 外部来源字节数 8 处（未登记 0）
[RED] 判据不成立：1 处（见上）

### 5) 恢复后 rc=0
```

**反证 3：往同一份文档里塞一行「源文件 123456 字节」（D2：判"它在讲谁"）⇒ 红；删掉 ⇒ 绿**
（★ 这一行同样**不带"见证"字样**：它讲的是"源文件" —— 正是那条漏网行的形状 ★）：

```text
### D2 反证：往 docs/agents/test-disciplines.md 塞一行「源文件 123456 字节」
rc=1
[RED] D 未登记的外部来源的字节数 docs/agents/test-disciplines.md:205: （反证用）源文件 123456 字节
[SUMMARY] 扫描 480 个受版本控制的文本文件 / … / D 文档面长十六进制 49 处（未登记 0）/ D 外部来源字节数 9 处（未登记 1）
[RED] 判据不成立：1 处（见上）
### 恢复后 rc=0
[SUMMARY] 扫描 480 个受版本控制的文本文件 / … / D 外部来源字节数 8 处（未登记 0）
```

**反证 4：登记表自检** —— 把 D 登记表里任何一条的 `category` 抽掉 ⇒ 立刻红（在 `build/tmp/` 的
探针副本上跑，不动真树）：

```text
rc=1
[RED] 登记表自检：D 登记缺 category（这张表只许放类别与主题词）：{'kind': 'digest', 'glob': 'docs/adr/000[125]-[^/]*[.]md', 'line': 'sha256|commit|nanoem|bullet|tarball', 'reason': '…'}
[SUMMARY] 扫描 480 个受版本控制的文本文件 / … / D 文档面长十六进制 49 处（未登记 0）/ D 外部来源字节数 8 处（未登记 0）
[RED] 判据不成立：1 处（见上）
```

### §2.2 ★ 判据进闸门（tech lead 追加 2）★

`tests/test_56b_purged_summaries_guard.py`（**7 条，skip 0**）真的去跑 `tools/check_purged_summaries.py`：

1. 本树上 rc=0，且必须打印 `[SUMMARY] 扫描 <N> 个受版本控制的文本文件`（N > 100 —— "扫了 0 个文件"
   装不成绿）；脚本不在 / 解释器跑不动 / git 不可用 ⇒ **红**，**没有 skip 这条路**；
2. 临时 git 仓库（拷 4 个受版本控制的文件 + `git add`）里塞假的长十六进制摘要 ⇒ 判据必须红、
   **必须点名 `文件:行`**；删掉那一行 ⇒ 转绿；
3. 同一招用在**已登记**的文件上（主题词对不上）⇒ 照样红；
4. 塞一条**假的见证测量**（`第三方动作实测 <样本数> 样本`）⇒ B 的样本数模式红；
5. 塞一行 `源文件 <N> 字节`（D2）⇒ D2 红（判"它在讲谁"）。

★ 注入用的值是当场编的（`a1b2c3d4` × 8 与一个编出来的样本数），不带任何见证的真实测量。★

## §3 (c) 4 个幸存者的处置（逐条对上 tech lead 的裁决）

| 文件 | 裁决 | 结果 |
|---|---|---|
| `tools/blender_abc_check.bat`（16 处） | 重指向库内资产；做不到就删 + 登记"这条人工交叉验证没有了" | ✅ **重指向**：CASE 3 = `assets/fixtures/content-rich.pmx` 静置单采样（资产法线绕向判据 **24/24 = 1.0**，阈值 0.95）；CASE 4/5 = `assets/fixtures/chain-hang.pmx` + `chain-hang.vmd`（0..9、`--profile stable --substeps 2`、fps 取自 manifest）与 24fps 负控。两条 out-of-tree SKIP 路**删掉**了（库内资产缺 = **红**，不是 skip）。**性质保留**：仍是人工 A/B（Blender 不进 `tools/test.bat`），且本机真跑过 `cases` ⇒ `[OK] ticket 07 acceptance: all cases passed` |
| `tools/saba_harness/selftest.py`（14 处） | 同上：换成库内样机 | ✅ **重指向**：`content-rich.pmx` + `content-rich.vmd` + `shrinkable-tail.vmd`（同一模型两份动作，0..620）。三条判据一个字没改；本机实跑 `[OK] selftest: 3/3 checks behaved as required`（自比 0/9936、错位 5393/9920、换动作 9936/9936 —— **我们自己样机上的实测**，写成了 `OUR_BASELINES`） |
| `tools/saba_harness/fidelity.py`（4 处） | ★ 基线常量 = 摘要 ⇒ 在我们自己的资产上重测，或删掉并登记 | ✅ 删掉**那一条第三方基线**（连带它引用的两个模块级常量：那一段其实早就 `AttributeError` 了）⇒ 剩下基线的输入**全是库内样机**；本机重跑逐个核对，发现并改掉一条**过期**的负控基线（`ik_fk_raw` 旧记录与现状不符，按实测改；逐条见 `README.md` §7 的表）。**这类"外来资产上的保真度基线"没有了**，理由是那条基线已按政策移除 |
| `scripts/mmd_oracle_collect.py`（1 处） | ★ 保持不动、登记为例外 | ✅ **一个字没动**。理由写进 `DECLARED_SURVIVORS` + `DECLARED_MEASUREMENTS` 两条 registration：它的字节被**入库 provenance** 的 `collector_sha256` 钉死（`tests/test_58_real_mmd_attribution.py` 直接钉）⇒ 改一字就断"真值 ↔ 它当时的采集器"这条链；留下的是**运行期体积警告**（诊断行为），不是文档里对见证的转抄 |

**顺带（不改判据的连带更新）**：`tools/saba_harness/README.md` §7/§8 原来描述的是旧输入（且表里
留着旧输入上的数）—— 换输入之后那份文档就**在说谎**，所以同步更新成库内样机的实测（名字/数值口径：
见证已按政策移除，数字不可再生）；改完 `tools/verify_saba_harness.py --deploy` 重新部署。

### §3.1 ★ test_26 红了 → 修好（tech lead 追加 1）★

现象（`10c83f3` 上就有）：`test_26_saba_harness_recipe.SabaDeployedHarnessTest.test_the_verifier_is_green_on_this_machine`
报「部署的 harness 与仓库配方不一致」（`saba_dump.cpp` / `saba_physics_stub.cpp` / `README.md` / `selftest.py`），
修法就是**重新部署**（同一条原则：字节被"某处配方/记账"钉住 ⇒ 改一边必须跟上另一边）。

```text
$ <python> tools/verify_saba_harness.py --deploy
[INFO] 配方已部署：…\tools\saba_harness -> …\.dsh\vendor\saba-harness（8 个文件）
[OK] saba harness 就位：exe=…\.dsh\vendor\saba-harness\saba_dump.exe（saba 29b8efa8b31c；部署==配方）

$ <python> tests/run_all.py --pattern "test_26_saba_harness_recipe.py"
Ran 8 tests in 9.258s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 8 个用例全部通过
```

## §4 窄跑（全带 `[SKIP-CENSUS]`，**0 条**）+ 前置说明

本树真构建的 exe（`build/mmdm.exe`，02:42 构建）；**没有** `--allow-stale-binary`、**没有**刷任何 mtime；
没有碰 `src/**`（所以没有重新构建）；没有动共享 `.dsh/ground/`（只**读**它）；没有 merge / push。

| 模块 | 结果 |
|---|---|
| `test_02_discipline_docs` | 14 绿 / skip 0 |
| `test_io_docs_pins` | 6 绿 / skip 0 |
| `test_02_fixtures` | 19 绿 / skip 0 |
| `test_ground_truth_location` | 16 绿 / skip 0 |
| `test_03_motion` | 12 绿 / skip 0 |
| `test_58_real_mmd_attribution` | 7 绿 / skip 0 |
| `test_26_saba_harness_recipe`（追加 1） | 8 绿 / skip 0 |
| `test_56b_purged_summaries_guard`（新，追加 2） | 7 绿 / skip 0 |

判据本体（工作树，含本票面与本轮的测试文件）：`[SUMMARY] 扫描 482 个受版本控制的文本文件 /
名字命中 12 处 / 允许幸存 12 处 / 测量 0 处 / 结论标注 47 处 / D 文档面长十六进制 49 处（未登记 0）/
D 外部来源字节数 8 处（未登记 0）` ⇒ `[OK] 判据成立：无未登记的名字、无测量、文档面没有未登记的
摘要 / 外部来源字节数`。

名字命中的**前/后**（`--table --baseline master`）：

| | 命中处数 | 文件数 | 是哪些文件 |
|---|---|---|---|
| 前（`master`） | 52 | 6 | `.bat` 16 / `selftest.py` 14 / 判据本体 12 / 票 56 面 5 / `fidelity.py` 4 / 采集脚本 1 |
| 后（本支） | 12 | **3** | 判据本体 6（它必须点名要挡什么）/ 票 56 面 5（证据表）/ 采集脚本 1（字节被钉死，裁决保留） |

**人工工具实跑**（都是"人工 A/B"，不进 CI）：`cmd /c tools\blender_abc_check.bat cases` ⇒
`[OK] ticket 07 acceptance: all cases passed`（CASE 3 绕向 24/24；CASE 5 24fps 负控如期红）；
`.dsh/vendor/saba-harness/selftest.py` ⇒ `[OK] selftest: 3/3 checks behaved as required`；
`.dsh/vendor/saba-harness/fidelity.py` ⇒ 对照表逐行在本机重测（值见 `README.md` §7）。

## §5 没做到的 / 上报裁决（★ 逐条，位置 + 类别，不复述值 ★）

1. ★ **`.scratch/**` 的历史票面里还有同一类值（22 行 / 8 个文件）** ★：`11-cli-and-operator-closure`(2)、
   `18-keyframing-fk-editing-loop`(1)、`25-interleaved-tracks`(2)、`32-invoke-half…`(4)、
   `33-finish-t16-write-back`(7)、`35-inserted-curve…`(2)、`55b-repoint…`(2)、`56-purge-the-summaries`(2)。
   类别：① 那份见证的**体量**；② 它自己的**摘要值**（其中 `56` 面 §3 的"反证原始输出"里那条是
   **可拼回来的长前缀**）；③ 由它派生的**产物的摘要值**；④ 它的**结构统计**（记录条数等）。
   **本轮没动它们**：那是**别人那一轮的记录**（仓规：只动自己那一段），而且 `56` 面 §3 是那一条
   反证的**证据**。⇒ **请你裁**：(i) 一并按同一口径换成类别占位符（反证另跑一遍贴类别版原始输出）；
   (ii) 或维持"票面即记录"的现状并把这条口径写进纪律。**我没有把任何值写进本票面/脚本/登记表。**
2. **`docs/build/qt-gui.md` 里还有"见证的**结构统计**"**（不在你点名的"字节数 + sha 前缀"那一类里，
   但性质相同）：§24.7 表内两处以「源 N 条 → 编辑后 M 条」「插值块 a/N、名字段 b/N」形式存在的记录数/
   块数，以及 §22.2 判据 1 行内的「源里扁平 / 帧邻居槽位」计数。**没动**：它们嵌在判据表的结论里，
   改写要连结论一起重写 ⇒ 上报裁决（要改我给逐条 old→new）。
3. **`assets/fixtures/{README.md,manifest.json}` 是生成物**，仍不参与行级扫描（理由与 56 一样：
   生成器把一份样机的 notes 拼成一行，行级判据在那里只会制造假红）。
4. **`saba_dump.exe` 没有重建**（配方只动了 `.py`/`.md`，`saba_dump.cpp` 与 `saba_physics_stub.cpp`
   本轮没动；`verify_saba_harness.py` 只核"部署 == 配方"与产物在不在）。要连源码字节一起核，
   仍需一份上游 clone（`--fetch`）。
5. **Blender 侧只跑了`cases`三件**：真窗口的 GUI 验收（票 13–20 的手工那部分）本轮没碰。
6. **`fidelity.py` 里那条被删的基线**：那一段代码其实已经 `AttributeError`（它引用的两个模块级常量
   早被清掉了）—— 说明这条人工路在 56 之后**已经不通**；本轮删掉它之后剩下的每一行都能跑通。
7. 本支**没有** merge / push；全量由 tech lead 跑。
