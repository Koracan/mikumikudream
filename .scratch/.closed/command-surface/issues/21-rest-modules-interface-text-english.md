# 21: 其余十个模块的接口文本改英文

**类：** A（产物字节不变；被钉着的文本变）
**档位：** 必须做（一条能一次做完的小票）
**来源：** spec 的「语言」；三分法与实测数字见 spec 的 Further Notes。

**What to build:** src/gui 与 src/fixtures 之外那十个模块里属于接口文本的中文字面量改成英文：约六十条，集中在 flag 越界的拒绝文本、Python 运行时选择与数据目录的报出、读侧与报告侧的点名信息。其中最贵的是 flag 越界那一族——它被「同一个非法组合在所有入口给出同一个结论」这条判据逐字钉着，而且是 Python 拒绝类型的文本来源。

**Blocked by:** None (can start immediately；票 03 已合入)

**Status:** accepted（2026-10-04 合入 master）

- [ ] 十个模块里含中日韩字符的字面量逐条分成接口文本与数据两类；数据类进票 23 的 allowlist 并逐条写理由
- [ ] flag 越界的拒绝文本：命令行、Python 拒绝类型、交互入口三处逐字相同的英文（必须是同一次改动，不许只翻一处）
- [ ] 数据目录与 Python 运行时那两条报出改英文，且判据同步（它们本身是「数据真的落在那儿」的判据出口，行为不许变）
- [ ] 快档与全量档全绿；产物字节与退出码一律不变
- [ ] 反证：只翻三处中的一处，那条「逐字相同」的判据必须红

## 边界

**归本票：** src/cli、src/core、src/eval、src/export、src/io、src/operators、src/physics、src/report、src/runtime 下的接口文本字面量，以及比对它们的判据文本。

**不碰：** src/gui（票 20）；src/fixtures（票 22）；界面文本（票 13）；整树判据（票 23）；任何量、退出码、产物字节。

**2026-10-04（技术负责人，验收 + 数据登记代录）：** 票 21 已合入 master（分支 `t21-rest-modules-interface-text-english`，commit `974d4a8`，合并 `20fe74f`）。

自己重跑过的：
- 它改过的那三条判据 + flag 越界那族：`python -m unittest tests.test_11_cli_closure tests.test_03_h2_window tests.test_05_portable_data tests.test_09_oracle` ⇒ `Ran 46 tests in 35.732s` / `OK`。
- 它自己的 diff（对它的基线 `96a8766`）：13 个 `src/` 文件 + `scripts/h2_compare.py` + 3 条判据 —— 与它回报的清单一致。
- 合入后的快档 / 全量档：见下面那条验收读数。

**实测数字按它自己的量改判**：我派工时给的 116（io 17 / report 12 / physics 5）是**我扫的**；它用两套独立扫描量出 **112**（io 16 / report 10 / physics 4），三分法是 界面文本 0 / **接口文本 89** / **数据 23**。以它的数为准（两套扫描互相印证）。

**它的一条头等发现**：票面里「flag 越界的拒绝文本三处逐字相同、必须同一次改动」那一族 —— **本来就是英文，而且全仓只有一处来源**（`src/core/flag_scope.cpp:86` 的 `scope_refusal()`；那文件 0 条中日韩字面量，中文全在注释里）。三个前端是**同一行 `result.log`** 的逐字打印（CLI `src/cli/main.cpp:133`、Python `src/cli/embedded_python.cpp:196`、交互 `InvokeStatus::FlagScopeRefused`），所以「三处一致」是**结构保证**的。它把票面那条反证改成更强的一条：**打断三个打印点里的一个**（给 Python 那条加前缀）⇒ `test_11_cli_closure` 两条红并点名；复原 ⇒ 17 绿。

**它顺手被全量档抓到的一处真缺陷**：`tests/test_70_atomic_bake_products.py:45` 的 `SYSTEM_CODE` 正则原本键在中文「错误码」措辞上，而那条判据是 `FULL_TIER_ONLY` ⇒ **只有全量档看得见**。已改成键英文契约（system error code / Win32 error / errno）。

## 数据登记（23 条，给票 23 的 allowlist）

**A. 落进产物字节的（16 条，改任何一条都会让字节墙立刻红）** —— `src/io/selftest/pmx_selftest.cpp`：
`:80` `self-check model`（PMX model_name 字段）· `:82` `PMX write-side selftest: purpose written in the comment`（model_comment 字段）· `:88` `material 0` / `:94` `material 1`（材质名）· `:102` `all-parent` / `:111` `upper body` / `:123` `head` / `:135` `left leg` / `:143` `left knee` / `:151` `left-leg IK`（骨名）· `:172` `smile` / `:180` `flip`（形态名）· `:194` `ground` / `:209` `sphere` / `:224` `capsule`（刚体名）· `:243` `6DOF spring`（关节名）。

**B. 不在产物字节里、但翻了就等于换掉它所指的那个名字（7 条）**：
- `src/report/h1.cpp:740` 与 `:758` —— 旗舰模型的骨/刚体对（`lower body <-> L_belt_0_1`），分别出现在 `penetration_not_persistent` 的 detail 与 `excluded_reason` 里，**会被序列化进 H1 报告产物**，改措辞就是改产物字节。
- `src/eval/collapse_operator.cpp:952` —— 随包 fixture 自己的骨名（`left leg D / left knee D / left ankle D`），被一条 WARN 点名。
- `src/eval/ik_takeover.cpp:54` —— fixture 的 IK 骨名（`left-leg IK`），`--chain` 要的就是它；句子其余部分本来就是英文。
- `src/eval/camera_dump_operator.cpp:224` —— MMD 自己的 VMD 保存对话框菜单标签（`Camera / Lighting / Self-shadow save`）。
- `src/eval/motion_edit.cpp:183` —— MMD 给 IK on/off 轨道用的那个名字；句子其余部分是英文。
- `src/eval/skeleton_evaluator.cpp:168` —— PMX 2.0 外部父级字段名。**这一条它只改了周围的英文散文，那几个字符逐位保留。**

## 它登记、我确认保留的（不在本票射程）

1. **数据目录 / Python 运行时那一段散文没有判据**：`dirs.reason` / `notice` / `error`、`usable_home().why`、`fallback_note` 在 `test_05_portable_data.py` / `test_01_python_home.py` 里**一条都没被钉**，翻错也没人抓（它是手工核的）。它没有顺手加「判措辞」的判据（那违反本仓「不判措辞」的纪律）—— 处置正确，登记。
2. **内置物理 profile 的 notes 进了产物字节却没有判据**：`physics_probe --output` 会写 `profile.notes`（`physics_probe_operator.cpp:1373`），2289 条里没有一条读它。
3. **一处真实的不一致（我登记为新账）**：`src/physics/physics_profile.cpp` 的内置 notes 现在是英文，而 `profiles/stable.json` 的 notes 还是中文 —— 那个 JSON 是 **sha256 记账的数据文件**（摘要进 manifest 的 `physics.profile_sha256`），翻它就是改产物字节 ⇒ 现在两条代码路径用两种语言说同一件事。要么票 23 显式豁免它并写理由，要么单独开票连同那份记录的摘要一起动。
4. **`scripts/h2_compare.py:728` 的 `--window` argparse 帮助里还有一句中文** —— `scripts/` 不在票 14（tests/tools）也不在本票射程内，登记给票 23 的整树扫。
5. **本树没有行尾规则**：`core.autocrlf=true`（checkout CRLF / blob LF），而这些 `src/`、`tests/`、`scripts/` 路径在 `git check-attr text eol` 下是 `unspecified`，也不在 `tools/check_recorded_bytes_eol.py` 的清单里。它做批量替换时差点把两个文件的行尾翻掉（发现并回滚了）。**票 23 要加整树判据之前，这些路径得先有行尾规则**，否则那条判据本身就依赖平台。
6. **文档漂移（只登记不改）**：`docs/adr/0014-portable-data-lives-next-to-the-exe.md:44` 转述了它改掉的 `dirs.notice`（不是逐字引用，但读者会当成产品原话）。

**合入后的整档读数（技术负责人，`a85c309`）：** 快档 `[RESULT] passed 1865, failed 0, errored 0, skipped 0, unknown 0`；全量档 `[RESULT] passed 2289, failed 0, errored 0, skipped 0, unknown 0`。
