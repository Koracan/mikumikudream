# 52: 把那 7 个 cam-authored 消费者改读**库内**副本（并顺手把读侧那句会烂的计数改成不会烂的话）

**Status:** in progress（分支 `impl/repoint-cam-consumers`，worktree `.dsh/wt/cam`）

**由来**：票 48 把 `assets/mmd-authored/cam-authored{-2}.vmd` 入库（零改动、`git cat-file blob` 逐项核过），
但**票面边界只允许"新增用例 + 计数钉子"** ⇒ 那 **7 个既有消费者仍在 `gt.require("collect2","cam-authored.vmd")`**：
`test_04c` / `test_17` / `test_23` / `test_24` / `test_32` / `test_34` / `test_36`。
★ **后果** ★：`.dsh/ground/collect2/cam-authored{, -2}.vmd` **现在还不能删**（删了那 7 个模块会以"现场在而文件缺"变红）⇒ 入库的"落地"只完成了一半。

## 要做的

1. ★ **改读库内** ★：那 7 个模块（以及你 grep 出来的任何别的 `collect2/cam-authored` 消费者）从 `gt.require("collect2", ...)` 改成读 `assets/mmd-authored/` 下的**库内**副本；
   * ★ **判据一个字都不许改** ★（sha256 钉、逐段/逐帧断言、反证全部保留）；**不许**放宽成"存在即可"；
   * 若某处原本依赖"真值现场在不在"来决定 skip/红 ⇒ 改成**库内文件在不在**（库内文件必须在 ⇒ 缺了就该红，不是 skip）；
2. ★ **谁删谁不删的证明** ★：改完之后，**模拟** `.dsh/ground/collect2/` 整体不存在（照票 28/48 的"换机器招"：把 `tests/`+`assets/` 拷到仓库外，或临时改名），
   ⇒ 相关模块**必须全绿、`[SKIP-CENSUS]` 0 条**（贴原始输出）★ —— 这就是"可以删了"的判据 ★；
3. **顺手（我裁的）**：`tests/oracle_common.py` 注释里"截至票 28 共 14 份"**已过期**（实际 18 份）。
   ★ tech lead 裁决：**注释可以改，行为一个字节都不许动** ★（票 28 的"读侧不许动"针对的是**规则**，不是注释；票 28 的跟进轮也已经改过这个文件的注释）。
   要求两条：(a) 用**AST 相等**（或等价的独立手段）证明**没有一行行为改动**；(b) ★ **改法要抗烂** ★ —— **不要再写一个会过期的数字**，改成"**实际份数以 `assets/oracle/status.json` 的记账表为准**"这类**指向唯一事实源**的写法。

## 边界

拥有：那 7 个（及 grep 出的其它）消费者模块、`tests/oracle_common.py`（**仅注释**）、票面。
不许碰：`src/**`、`assets/**` 的**字节**（只读）、`docs/adr/**`、`AGENTS.md`、`tests/run_all.py`、`tests/ground_truth.py`、`tests/test_run_all_stale_guard.py`、别人的票面。**不要 merge/push。**

## 回报

分支 + sha + diff + **每个模块 旧路径→新路径** + "`collect2` 整体不存在 ⇒ 全绿 0 skip"的原始输出 + `oracle_common.py` 的 AST 相等证明与新的那句注释 + 有没有改判据（若有，逐条旧→新 + 为什么）+ 窄跑 + 没做到的。
## Comments

### 实现轮（票 52）：改读库内落地 —— 代码 sha `a430c4b`，分支 `impl/repoint-cam-consumers`，worktree `.dsh/wt/cam`

**做了什么**：7 个消费者 + grep 出的第 8 处（`tests/test_ground_truth_location.py` 那条 `gt.require("collect2", ...)` 与它的登记表）改读**库内** `assets/mmd-authored/`；`tests/oracle_common.py` **只动注释 / docstring**；`docs/agents/dsh-layout.md` 里票 48 写的状态点名同步（那两句现在说的是同一件事的反面）。

★ 判据一个字都没改 ★：摘要值 钉（`（摘要值按政策移除）` / `（摘要值按政策移除）`）、逐段/逐帧逐字节断言、反证、与票 32 实测表一致的首差偏移（（比率数字按政策移除））、（比率数字按政策移除） 两个长度 —— 全部原样；**没有**任何一处被放宽成"文件存在即可"。库内文件**缺了是红**（每个模块一个 `mmd_authored()` 定位器：不在就 `AssertionError`，并点名它是哪一份、该在哪），**不是 skip** —— "干净克隆 ⇒ 响亮 skip"那条纪律针对 `.dsh/` 下的第三方采集，库内字节不属于它。

#### 每个模块 旧路径 → 新路径

| 模块 | 旧 | 新 |
|---|---|---|
| `tests/test_04c_camera.py` | `ground_truth_file(*("collect2","cam-authored{, -2}.vmd"))`（= `gt.require`，8 处调用） | `mmd_authored("cam-authored{, -2}.vmd")` ⇒ `assets/mmd-authored/`（**不再 import ground_truth**） |
| `tests/test_24_camera_interp_byte_order.py` | `gt.require(*CAM_AUTHORED{,_2}_REL)`（3 处） | 同上（**不再 import ground_truth**） |
| `tests/test_17_undo.py` | `gt.require(*CAM_REL)` + `except GroundTruthUnavailable: skip` | `mmd_authored(*CAM_REL)`（那条 try/except 整个删掉：没有 skip 这条路） |
| `tests/test_23_vmd_key_order.py` | `gt.require(*CAM_AUTHORED{,_2}_REL)`（4 处） | `mmd_authored(...)`（`那份第三方动作见证` 那条仍走 `gt.require`） |
| `tests/test_32_motion_edit.py` | `gt.require(*CAM_AUTHORED{,_2}_REL)`（2 处） | `mmd_authored(...)`（`那份第三方模型见证` / `那份第三方动作见证` 仍走 `gt.require`） |
| `tests/test_34_session_camera.py` | `ground_truth.require("collect2","cam-authored.vmd")` | `mmd_authored("cam-authored.vmd")`（**不再 import ground_truth**） |
| `tests/test_36_session_honesty.py` | `gt.require(*CAM_REL)` + `except GroundTruthUnavailable: skip` | `mmd_authored(*CAM_REL)` |
| `tests/test_ground_truth_location.py` | `REQUIRED_TRUTH_FILES` 里那两条 + `test_pointing_at_the_real_site_is_green` 拿 `("collect2","cam-authored.vmd")` 当试样 | 删掉那两条（**就地留注释说明不是漏登记**，照票 48 的先例）；试样换成仍在册的 `("_recon","那份第三方模型见证的独立解析结果")` |

`AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")`；路径常量 `CAM_*_REL` 从 `("collect2", ...)` 变成 `("cam-authored*",)`（**判据常量** `CAM_AUTHORED_SHA` / `CAM_AUTHORED_2_SHA` / `CAM_REENCODED_BYTES=379` / `CAM_SOURCE_BYTES=416` / `CAM_FIRST_DIFFERENCE=367` 一个都没改）。

#### ★「能不能删现场那两份」的判据：原始输出 ★

臂 **A（主判据）**：整棵检出拷到**仓库外** `D:\t52-check\sim2`（没有 git；再补上 `.dsh/{ground,tda,lamb}` 与 `build/*.exe`；`.dsh/ground` **在**、里面**只少**那两份 cam-authored）—— 这是票 28/48 那招的等价形态，且避开了"整个现场不在 ⇒ 响亮 skip"那一档。跑相关 10 个模块（`--allow-stale-binary`：本支不碰 `src/**`，用的是主检出的 exe，理由见下）：

```
===== PATTERN test_04c_camera.py =====                 Ran 19 tests ... OK   [SKIP-CENSUS] 跳过 0 条
===== PATTERN test_17_undo.py =====                    Ran 20 tests ... OK   [SKIP-CENSUS] 跳过 0 条
===== PATTERN test_23_vmd_key_order.py =====           Ran 11 tests ... OK   [SKIP-CENSUS] 跳过 0 条
===== PATTERN test_24_camera_interp_byte_order.py ===== Ran 8 tests ... OK    [SKIP-CENSUS] 跳过 0 条
===== PATTERN test_32_motion_edit.py =====             Ran 24 tests ... OK   [SKIP-CENSUS] 跳过 0 条
===== PATTERN test_34_session_camera.py =====          Ran 22 tests ... OK   [SKIP-CENSUS] 跳过 0 条
===== PATTERN test_36_session_honesty.py =====         Ran 8 tests ... OK    [SKIP-CENSUS] 跳过 0 条
===== PATTERN test_48_ingest_witnesses.py =====        Ran 13 tests ... OK   [SKIP-CENSUS] 跳过 0 条
===== PATTERN test_ground_truth_location.py =====      Ran 11 tests ... OK   [SKIP-CENSUS] 跳过 0 条
===== PATTERN test_fixture_channel_discipline.py ===== Ran 16 tests ... OK   [SKIP-CENSUS] 跳过 0 条
```

（每条 `[SKIP-CENSUS]` 的原文都是 `[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）` + `[SKIP-CENSUS]   0 条：本机所有用例都真的跑了`；全份原始输出 `D:\t52-check\logs\armA2prime.log`）

臂 **A′（票面的字面读法：`collect2` 整体不存在）**：同一棵树的 `collect2/` **整个**删掉 ⇒ 7 个消费者（`test_04c`/`test_17`/`test_23`/`test_24`/`test_32`/`test_34`/`test_36`）+ `test_48` **仍然全绿、0 skip**；只有两个模块报红，而**红的全是别人的依赖**：

```
FAIL: test_every_required_truth_file_exists_when_the_site_marker_is_present (test_ground_truth_location.RequiredTruthFilesTest)
  真值现场在（D:\t52-check\sim3\.dsh\ground），但这次要用的文件不在：…\collect2\ikon-nocam\ikon-nocam.vmd、…\collect2\ikoff-nocam\ikoff-nocam.vmd
FAIL: test_ground_checks_are_red_when_the_file_is_missing_and_skip_when_the_site_is_absent (test_fixture_channel_discipline.FixtureChannelDisciplineTest)
FAIL: test_nocam_fixtures_are_byte_identical_to_the_files_the_ground_truth_consumed (test_fixture_channel_discipline.FixtureChannelDisciplineTest)
```

（`grep -o 'collect2\\[a-z-]*\\[a-z-]*\.vmd'` 在这份日志里**只**命中 `collect2\ikoff-nocam\ikoff-nocam.vmd` 与 `collect2\ikon-nocam\ikon-nocam.vmd` —— 那是 `test_fixture_channel_discipline` 仍在读的两份，**不是**本票的对象，它们的登记也不许跟着删。全份：`D:\t52-check\logs\armA3.log`）

臂 **B（换机器招：整体拷到仓库外，连 `.dsh` 都没有）**：`test_04c` （比率数字按政策移除）、`test_24` （比率数字按政策移除）、`test_48` （比率数字按政策移除） 全绿 0 skip；`test_23` （数量按政策移除） skip、`test_32` （数量按政策移除）、`test_ground_truth_location` （数量按政策移除） —— 逐条点名的文件**只有** `（仓库外的第三方见证现场）` 与 `（仓库外的第三方见证现场）`（第三方采集，与本票无关）；**没有任何一条 skip 提到 cam-authored**（五份日志 `grep -c` 都是 0）。全份：`D:\t52-check\logs\armB.log`）

臂 **C（为什么不用 `$MMDM_GROUND_DIR` 当判据）**：把它显式指到"少那两份"的现场 ⇒ 7 个消费者 + `test_48` 也是全绿 0 skip，但另有 **3 条既有用例**报红，红的**不是**产品而是该开关的权威语义（`test_the_canonical_site_wins_over_the_legacy_depth_expression` 要求现场根以 `.dsh/ground` 结尾；`test_a_missing_site_skips_and_prints_every_candidate` 在环境还原后重算候选表、里面多了那条显式覆盖；`test_ground_checks_…_skip_when_the_site_is_absent` 期待 `GroundTruthUnavailable`，而显式覆盖走的是"现场在而文件缺 ⇒ 红"）⇒ 所以主判据用臂 A 的**真现场形态**（`.dsh/ground` 在、文件不在），不用覆盖开关。

#### `tests/oracle_common.py`：AST 相等证明 + 新的那几句

尺子（`D:\t52-check\ast_proof.py`，独立脚本，四把）：

```
[A] 文本 diff 的改动行 17 条；其中既不是注释/空行、也不在 docstring 区间里的 = 0 条
[B] AST（docstring 归一到 '<DOCSTRING>'，不带行号）相等 = True
[B2] docstring 共 旧 22 / 新 22 处；被改的 1 处（check_provenance_schema，行 216 -> 218）
[C] docstring 归一化后的规范化源码（ast.unparse）逐字节相同 = True
[C2] code object 树逐项比（co_code / 名字 / 全部常量 / flags）：相等 = True（31 个 code object）
[D] 反证（return [] -> return [1]）：A 逐行分类报出 = True；B AST 报出 = True；C 字节码报出 = True
[结论] 只有注释 / docstring 变了，行为一个字节没动
```

新的那几句（不再写会过期的数字，指向**唯一事实源** `assets/oracle/status.json`）：

* `tests/oracle_common.py:40-43`（`/1` 那一栏）：`"/1" = 入库至今的历史记账（票 27 之前那 12 份 —— LEGACY_V1_RUNS 里那份含 synthetic/ 的名单 —— 加上票 28 及其后入库的每一份；★ 实际份数以 assets/oracle/status.json 的记账表为准 ★ —— 这里不写具体数字，那种数字每入库一次就过期，而读侧本来就不按份数判）`
* `tests/oracle_common.py:219-224`（`check_provenance_schema` 的 docstring）：`… ★ 实际份数以 assets/oracle/status.json 的记账表为准 —— 这里不写具体数字：那种"截至票 N 共 M 份"的说法每入库一次就过期，而读侧本来就不按份数判 ★ …`

#### 改了判据吗？—— 只有 `test_ground_truth_location.py` 两处**登记 / 试样**（逐条 旧 → 新 + 为什么）

1. `REQUIRED_TRUTH_FILES`：删掉 `("collect2","cam-authored.vmd")` 与 `("collect2","cam-authored-2.vmd")`。**为什么**：它们不再是"本机有现场却少了文件"的入口（消费者改读库内），留着的话清掉现场那两份 ⇒ 这条守卫**红** —— 而它红的理由恰恰是本票要消灭的那件事。票 48 对 `collect.append-translate` / `collect.sdef-skin` 的处置是同一条（就地留注释、注明"不是漏登记"）。
2. `test_pointing_at_the_real_site_is_green`：试样 `gt.require("collect2","cam-authored.vmd")` → `gt.require("_recon","那份第三方模型见证的独立解析结果")`。**为什么**：这一条判的是"指向真现场时 require 给出真实存在的路径"（含嵌套子目录那一路），标本没了就换一份**仍然在册**的；判据本身（`assertTrue(os.path.isfile(...))`）一个字没动。

★ 其余一切判据（sha256 钉、逐段/逐帧、反证、票 32 的实测表、`motion_edit.source_not_reproducible` 的点名与首差偏移）**逐条原样** ★。另有两条 `gt.require("collect2", "cam-authored.vmd")` **故意保留**（`test_the_legacy_expression_alone_misses_a_repo_root_shaped_tree` 在临时目录里造假现场；`test_an_empty_ground_dir_is_red_not_a_silent_skip` 用空目录判红）—— 它们只用这个字符串当**试样名**，不消费那份字节。

#### 窄跑（本树；用主检出的 exe + `--allow-stale-binary`）

* 基线（真现场原样，本树）：上面那 10 个模块 **全绿、每模块 `[SKIP-CENSUS] 跳过 0 条`**（`D:\t52-check\logs\baseline.log`）
* 顺手受影响的守卫：`test_02_dsh_root.py` 22、`test_02_discipline_docs.py` 15、`test_02_fixtures.py` 19、`test_io_docs_pins.py` 6、`test_28_clean_ik_truth_ingest.py` 13、`test_19_vertex_oracle_samples.py` 7、`test_13_oracle_samples.py` 8、`test_14_sdef_real_spherical_deform.py` 3、`test_c3_append_translate.py` 12 —— **全绿、0 skip**（`D:\t52-check\logs\guards.log`）
* **为什么用 `--allow-stale-binary`**：本支**不碰 `src/**`**（改的全是 `tests/**` + 一个 docs），所以本树里没有构建产物；窄跑用**主检出** `build/*.exe` 拷进本树 `build/`（`.gitignore` 的 `/build/` 覆盖它，不进提交），因而显式放行陈旧判定 —— 这不影响本票的结论（被测二进制与 `src` 字节都不是本票的对象）。

#### 没做到的 / 需要裁决

* `assets/mmd-authored/README.md:82-85` 还写着"那 7 个消费者**仍然**通过 `ground_truth.require` 读采集现场那份 … 否则删掉会红" —— 随本票**过期**了，但 `assets/**` 本票**只读**（字节不许碰）⇒ 留给下一次动 assets 的轮次 / 由 tech lead 裁决（新写法：把那段换成"票 52 起消费者读库内"）。
* `docs/build/qt-gui.md:1098`（`RealMmdProductSessionCameraTest` 的输入那一列）与 1682 起的实测记账同样是旧路径 —— 票面"拥有"清单里没有它，本轮**没动**（那些数字是历史实测，只有"输入"那一列需要一次口径同步）。
* `.dsh/ground/collect2/cam-authored{, -2}.vmd` **本轮没有删**（清场是另一票的事；现在删已经安全 —— 见臂 A / A′）。
* 数字口径提醒：票面说"实际 18 份"，本机**实测**（代码自己的 `iter_provenance_files` = `assets/oracle/*/provenance.json`）是 **16** 份、全部 `/1`（`status.json` 记账 7 骨骼级 + 8 顶点级 + `synthetic/`）；`assets/oracle/README.md:137` 那句"18 份"自己括号里的算式也只到 16 —— 这正是把数字整句删掉、指向 `status.json` 的理由；那张 README 在本票边界外，没动。
