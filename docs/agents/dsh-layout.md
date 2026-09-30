# `.dsh/` 的三种东西，以及"库能依赖谁"

> 由来：tech lead 问「`.dsh/` 下的文件应分清是一次性、第三方资源、还是入库前的缓冲；库只能依赖第三方那类」。
> 审计（`git grep -oh '\.dsh/[a-zA-Z0-9_.-]*' -- tests scripts src tools`）显示**库实际依赖了四类**，所以当初补了 **(d)**。
> ★ **2026-09-29 修订（tech lead 裁决）：(d) 撤销、并回 (b)** ★ —— `.dsh/qt/**` 与 `.dsh/vendor/**` 本来就是
> **第三方、不能入库** ⇒ 与 `.dsh/tda/miku.pmx` **同类，许可也一样**（库**可以**依赖 (b)）。多造一个类不算大错，
> 错的是把它的「缺失时」写成**"一律红"** —— 真正要分清的不是"第几类"，而是**"这份东西是干什么用的"**：
> 缺失行为按用途分两条（§0.1）。换机器模拟的审计（A/B 两臂）与原始输出见 §4。

## 0. 一张表（三类）

| 类 | 名字 | 例行 | **库可否依赖** | **缺失时** |
|---|---|---|---|---|
| **(a)** | **一次性**（用后即焚） | `.dsh/wt/**`（worktree）、`.dsh/spike/**`、`.dsh/*.log`（含集成日志）、主树 `build/**` | ★ **不可以** ★ | 无所谓（可再生成 / 已用完） |
| **(b)** | **第三方、不能入库** | `.dsh/embed/python-3.XX.Y-embed-amd64.zip`（便携打包要的官方 embeddable CPython 归档：两三行就让`tools/python_embed.py` 知道东西在哪，缺了是**响亮 skip** + 取回命令）；`.dsh/tda/miku.pmx`（判产品所需：完整人物模型）；`.dsh/lamb/lamb-long.vmd`（判产品所需：标准动作）；`.dsh/qt/**`（Qt 工具链）；`.dsh/vendor/**`（nanoem / bullet / alembic / imath / saba 参照源） | **可以**（唯一允许的"外部"依赖） | ★ **按用途分两条（§0.1）**：判产品所需 ⇒ **红 + 取回途径**；工具链 / 交叉验证参照源 ⇒ **响亮 skip**（原因 + **全部**候选 + 取回命令，进 `[SKIP-CENSUS]`）★ |
| **(c)** | **入库前的缓冲** | `.dsh/ground/**`（`collect*/`、`oracle/`、第三方真值）、将来的新采集 | ★ **不可以** —— 缓冲只能**被消费**（入库或摘要化）★ | 无所谓（库不该需要它）—— ★ 例外：`tests/test_03_*.py` 现在**真的依赖它**（缺 ⇒ 红），另案，见 §4 ★ |

**一句话**：**库只能依赖 (b)**；(a) 永远不许依赖；**(c) 必须被消费掉**（入库 ⇒ 变成库内资产；或"摘要化"⇒ 数字/sha256/命令写进 ADR 或票面，然后删）。

### 0.1 (b) 的两半：**"缺失时怎么办"的判据是"这份东西是干什么用的"**

* ★ **判产品所需 / 协议要求**（`AGENTS.md` 与用户明令）⇒ **红 + 给出取回途径，不许 skip** ★。
  **目前有两份，同一条规矩**：
  * `.dsh/tda/miku.pmx` —— **完整人物模型**的标准用例（用户原话「我们禁止 skip 需要她的测试」）。
    样板 = `tests/ground_truth.py:346-347`：红的话里带下载入口 <https://bowlroll.net/file/4576>、**找过的全部候选**、
    以及"为什么它不 skip"；实现是 `require_miku()` / `RequiredAssetMissing`（**AssertionError** 子类 ⇒ 一条**失败**，
    不会被 `[SKIP-CENSUS]` 当成"少跑了一条"）。
  * `.dsh/lamb/lamb-long.vmd` —— **标准动作**的样板（票 50，用户 2026-09-29 的决定）。同一个形状：红的话里
    **同时**带下载入口 <https://bowlroll.net/file/30717> 与**密码所在的视频** <https://www.nicovideo.jp/watch/sm22498017>、
    **找过的全部候选**（覆盖 → 主检出 → anchor → 祖先链）、以及"为什么它不 skip"；实现是
    `require_lamb()`（与 `require_miku()` **同一个模块、同一个 `RequiredAssetMissing`**）。
    显式覆盖：`$MMDM_LAMB_FILE`（文件）/ `$MMDM_LAMB_DIR`（目录）。
* ★ **派生纪律（票 50，量测出来的）** ★：从 lamb（以及任何「再配布不可」的 (b) 资产）**派生**的动作/切片
  **同样不可入库** —— 依据是该包随附的 `Read me` 声明**再配布不可**（「改変自由」**不等于**「可配布」）。
  派生物只能留在 `.dsh/` 下，或按 §1「摘要化后删」处置。★ 这条最容易踩的送法是「把 lamb 的某一段切片
  做成 fixture 入库」★ —— 改変允许的是**你手上的用法**，不是**把它再发一遍**。
* ★ **lamb 的定位（票 50 实测）** ★：lamb 是「**动作文件级**的标准件」（读 / 曲线 / 折叠 / 写回的
  文件级与键级事实），★ **不是**「能驱动 miku 的动作」★。实测：`lamb-long.vmd` 的 **219** 条骨轨里只有
  **83** 条能在 `.dsh/tda/miku.pmx`（`Tda式ミク・アペンド`，**206** 骨）上命中（= 全身标准人形那一段：
  `センター/グルーブ/上半身/上半身2/首/頭/肩P・肩・肩C/腕捩/ひじ/手捩/手首/親指・人指・中指・薬指・小指/腰/
  足・ひざ・足首・つま先・足ＩＫ・つま先ＩＫ/両目・右目・左目`）；其余 **136** 条落在**真田幸村**专有的骨上
  （`腰布_*_*`、`揺れ*`、`槍/袴/六文銭/前草摺/鉢巻/後ろ髪/目・頬・唇・歯・舌・あご先` 那一批），
  morph 也只有 **22/98** 命中。该文件自己的 `target_model_name` 写着 `真田幸村没第二ver.1.` ——
  **另一个骨架的动作**；读侧会如实报 `vmd.bone_tracks_not_in_model`（在 miku 身上实测 **136/219**）与
  `vmd.target_model_name_mismatch`，**不会静默**。所以「lamb + miku 就能端到端跑」是**错的读法**：
  要端到端驱动 lamb，得有一个骨名与 真田幸村 那套骨架对得上的模型（命中的数据与逐条名单见票面 Comments）。
* ★ **工具链 / 交叉验证参照源**（`.dsh/qt/**`、`.dsh/vendor/**`）⇒ **响亮 skip** ★：reason 里必须有
  **缺的是哪一份（具体到文件 / 目录）+ 找过的全部候选路径（按查找顺序，标存在 / 不存在）+ 取回命令**，
  并由 `tests/run_all.py` 的 `[SKIP-CENSUS]` **逐条**打印（`AGENTS.md` 硬规矩②）。
  ★ **明文的性质：干净克隆 / 没装 Qt 的机器"算绿"** ★ —— 能判的都判了，剩下的是**响亮**的"这次没判"，不是失败。
  为什么不用红：让它们变红只会训练人**忽略红**，而"不许藏住回归"这个目的已经由**响声**达成。
  定位与"跳过 vs 红"的分界**只有一份实现**（`tools/vendor_refs.py`）：这一份参照源不在盘上、又没人显式指定
  ⇒ `VendorRefUnavailable`（SkipTest）；**显式指定**（`$MMDM_VENDOR_DIR`）却不在、或类型不对 ⇒ `VendorRefBroken`（红）。
* ★ **衍生规矩（"响亮 skip"能成立的前提）** ★：**任何"判我们产品对不对"的结论，不许只靠这些参照源** ——
  参照源不在时，**产品自身的判据必须仍然真跑**（入库的资产 / 库内合成输入 / 与规范对账，而不是与某个 oracle 对账）。
  反面样板就是票 44 那条：依赖 (b)+(c) 的**跟踪**用例只能 skip ⇒ P2/C1/C2 写进票面当验收证据，**不**写成跟踪用例。

### 0.2 寻址顺序：**一处实现** `tools/dsh_root.py`（覆盖 > 主检出 > anchor > 祖先链）

五类第三方资源（`.dsh/{tda,vendor,qt,ground,lamb}/**`）**只有一个**寻址实现：`tools/dsh_root.py` 的
`candidates(sub)` / `dsh_root(sub)`。所有消费者**全部**改用它 —— `tests/ground_truth.py`（真值现场 + miku + lamb）、
`tools/vendor_refs.py`（参考源）、`tools/verify_qt.py`（Qt 的候选表）、两个 GUI 用例（`test_13` / `test_28` 的 Qt 候选）：
**规矩只此一处**，谁都不许再自己拼一遍祖先链（"同一件事有八份实现"那个坑，见 `tests/ground_truth.py` 开头第 2 条）。

| # | 候选 | 形态 | 说明 |
|---|---|---|---|
| ① | **显式覆盖**（最高，且**权威**） | `$MMDM_TDA_MIKU`（文件）/ `$MMDM_TDA_DIR`（目录）/ `$MMDM_VENDOR_DIR` / `$MMDM_QT_ROOT` / `$MMDM_GROUND_DIR` / `$MMDM_LAMB_FILE`（文件）/ `$MMDM_LAMB_DIR`（目录） | 指定了就**只看它**（顺序不变）：不在 = 环境坏了 ⇒ miku 与 lamb **红**、其他**响亮 skip**；**不**回落到任何自动候选 |
| ② | ★ **`<主检出>` 的 `.dsh/`** ★（**第一自动候选**） | `<git-common-dir>/..` + `/.dsh/tda` \| `/.dsh/vendor` \| `/.dsh/qt/<版本>/<arch>` \| `/.dsh/ground` \| `/.dsh/lamb` | `git rev-parse --git-common-dir` 的父目录。**相对路径**按 anchor 解析成绝对；`.git` 是文件（worktree 的常态）由 git 自己认；**没有 git / 不是仓库 ⇒ 这条候选不存在**（不抛异常）；只在 anchor 就是它那棵 git 树的顶层时才算 |
| ③ | `<anchor>/.dsh/<子路径>` | anchor = 本测试树的仓库根 / 工作树根 | 单检出（没有 worktree）时它就是② —— 老规矩，保持 |
| ④ | 祖先链 | 从 anchor 往上逐级找 `<p>/.dsh/<子路径>` | 级数上限不变：`dsh_root.ANCESTOR_LOOKUPS = 6` |

★ **为什么主检出的排在 anchor 前面** ★：第三方资源**不能入库**，所以全机**只有主检出那一份**；
而工作树可以在**仓库外**（历史里真发生过：`git worktree add --detach ../verify-t05`、
`git worktree add .dsh/t05b-verify`），那时 anchor 与祖先链**碰不到**主检出 ⇒ 报告会以「寻址不到」的名义
红 / skip，而真正的原因是「你还没下载这份资源」。② 先把主检出问一遍，这种假红 / 假 skip 就没有了。

★ **覆盖仍高于自动候选** ★：② 只是**第一自动**候选，谁都压不过 ①（显式意图优先）——
`$MMDM_VENDOR_DIR` 指错仍然当场红，绝不会静默改用②那一份。

**测试缝（不必真建工作树）**：`tools/dsh_root.py` 的 `main_checkout()` / `git_main_checkout()` 是可传参的纯函数
（`runner=` 注入 git 调用），另外认一个**仅供测试**的 `$MMDM_DSH_ROOT=<目录>`（只替换②那一步，
不是资源覆盖、不参与红/skip 判定）。会失败的路径见 `tests/test_02_dsh_root.py`（主钉 + 反证：把②拿掉 ⇒ 主钉那几条全红）；「文档即契约」那一半（本文件「寻址顺序」一节的 3 条）在 `docs/verify/test_doc_dsh_layout_addressing.py` —— 判**文档**说法的判据默认不进全量。

## 1. (c) 的两半：可入库 / 不可入库

(c) 里的东西分两半，**判据是"派生素材能不能入库"**：

* **自造样机派生的真值 ⇒ 可入库**（票 28 就是样张：`.dsh/ground/collect2/{ikon,ikoff}-nocam/out/` ⇒ `assets/oracle/{ikon-nocam,ikoff-nocam}/`，普查 4→6，**并且从此换机器不再需要 `.dsh/`**）；
* **第三方模型派生的真值 ⇒ 依 ADR-（数字按政策移除） 只能留在仓库外**（`（已移除的本机第三方见证现场）`、miku 的采集）⇒ **永远不能变成依赖** ⇒ 它们的唯一出路是"**摘要化后删**"（数字 + 摘要值 + 复现命令写进 ADR/票面）。
* **★ 票 48 的两份先例（同一条路第二次走）★**：`.dsh/ground/collect/{sdef-skin,append-translate}/out/**`（**模型与动作都在库内**）
  ⇒ `assets/oracle/{sdef-skin,append-translate}/`，普查 6→**7** 骨骼级 / 7→**8** 顶点级；★ **入库改动为零** ★
  （两份 provenance 的 `model`/`motion` 路径本来就指 `assets/fixtures/` 的 basename、sha256 本来就命中 ⇒
  **没有** `ingest` 块 —— 对照票 28 的"只改一处"）。消费方 `tests/test_14_sdef_real_spherical_deform.py` /
  `tests/test_c3_append_translate.py` **已改为读库内** ⇒ 这两个 (c) 目录**可以删**了（t47 报告 §5(ii)-①②）。
* **★ 票 48：我们自己在 MMD 里手工产出的文件 ⇒ 可入库（ADR-0005 第 11 行的裁决）★**：
  `.dsh/ground/collect2/cam-authored{, -2}.vmd`（**我们自己**在 MMD 9.32 里手工导出的相机动作，416 B / 233 B；
  **0 骨 / 0 形态 / 0 IK** ⇒ 没有任何第三方内容）⇒ `assets/mmd-authored/`（该目录的 README 记
  作者 / 日期 / 工具与版本 / sha256，`tests/test_48_ingest_witnesses.py` 用**我们自己的读取器**逐段核 + 反证）。
  ★ **票 52 起：消费也完成了** ★ 那 7 个消费者（`test_04c` / `test_17` / `test_23` / `test_24` /
  `test_32` / `test_34` / `test_36`）已经改读**库内** `assets/mmd-authored/`（判据一个字没改：
  sha256 钉 + 逐段/逐帧断言全留；库内文件缺了是**红**不是 skip）⇒ 现场那两份**可以删**了
  （证据：仓库外模拟树 `.dsh/ground` 在、**少了那两份** ⇒ 相关模块全绿、`[SKIP-CENSUS]` 0 条；
  见票 52 票面 Comments 的原始输出）。★ **不能**放进 `assets/fixtures/`：那是**生成物**目录，
  `tests/test_02_fixtures.py::test_committed_assets_match_the_current_code` 断言**整树相等 + 非冻结文件逐字节相等**
  （而且 `manifest.json` / `README.md` 也是生成器写的）⇒ 手工文件进去会立刻红，而"为放一份见证去放宽判据"是本末倒置。

## 2. 当前库存（点名）

* **(a)** `.dsh/wt/*`（一堆已合分支的工作树，**待一次性清**）、`.dsh/*.log`、主树 `build/**`（`build/*.exe` 被陈旧守卫依赖，但它**可再生成**，所以说它是 (a) 而"可依赖"——守卫的职责就是发现它旧了）；★ `.dsh/spike` —— **曾是 spike 场地，本机已无**，而且**不是库的依赖**（全仓只有注释提到它；审计两臂都没有它而 skip 0，见 §4）⇒ 只归 (a) ★；
* **(b)** —— **两半都在这里**：
  * **判产品所需**（两份，同一条规矩）：`.dsh/tda/miku.pmx`（`tests/ground_truth.py` 已把它实现成"**红 + 打印 bowlroll 链接与目标路径**"，`ground_truth.py:346-347` —— 符合 §0.1）与 `.dsh/lamb/lamb-long.vmd`（票 50：`require_lamb()`，红的话里带下载链接 + **密码所在的视频**，同 §0.1）；
    ★ **`.dsh/lamb/` 库存点名（本机实测三份，标准件只有一个路径）** ★：**标准件** `.dsh/lamb/lamb-long.vmd`
    （1718144 B、sha256 `90d012e9…e2e0e2`）；**备用名** `.dsh/lamb/lamb足ボーン長い人用.vmd`（与标准件**逐字节相同**，
    下载包里的原名 —— 红的话里点名了它）；另一个变体 `.dsh/lamb/lamb足ボーン短い人用.vmd`（1718255 B、
    sha256 `98934aac…e36b9`，**不是**标准件，只是差一条骨键的短骨人用变体，`tests/test_50_lamb_witness.py` 顺带报它的结构）。
  * **工具链 / 参照源**：`.dsh/qt/6.11.2/msvc2022_64`（`$MMDM_QT_ROOT`）、`.dsh/vendor/{nanoem,bullet,alembic,imath,saba,saba-harness}`（取回命令、上游地址与 pin 见 §4 的表）；
* **(c)** `.dsh/ground/{collect,collect2,collect3,oracle,那两份第三方见证,**old-fixtures**}`。
  > ★ 票 52 状态点名 ★：`collect/{sdef-skin,append-translate}/out/**` 已被**消费**（⇒ `assets/oracle/`，消费者改读库内）
  > ⇒ 可删；`collect2/cam-authored{, -2}.vmd` 已入库到 `assets/mmd-authored/` **且消费者已改读库内**（票 52）
  > ⇒ 也**可删**（同一张尺子：仓库外模拟树里少了它们，相关模块全绿、0 skip）。

## 3. 三份 theta 采集的归属（2026-09-29）

| 采集 | 模型 | 动作 | 归属 |
|---|---|---|---|
| `single-leg-ik-theta10` | `assets/fixtures/single-leg-ik.pmx`（**入库**） | `assets/fixtures/single-leg-ik-near-reach-theta10.vmd`（**入库**） | **(c)，可入库**（像票 28 那两份一样） |
| `miku-leg-ik-theta3p75` | `.dsh/tda/miku.pmx`（**(b)**） | `assets/fixtures/miku-leg-ik-near-reach-theta3p75.vmd`（入库） | **(c)，不可入库**（ADR-0005） |
| `miku-leg-ik-theta6p40` | 同上 | 同上（`theta6p40`） | **(c)，不可入库** |

★ **三份现在都不是库的依赖**（审计确认：`tests/**`、`scripts/**`、`src/**` 里没有任何一条指向 `ground/collect/*-theta*`）：ADR-0011 补记 5 与票 44 里留的是**数字 + sha256 + 复现命令**；
仓库内的判据只有**镜像语义**的合成用例（输入全在库内）与既有 `test_04`/`test_42`（输入是入库的样机）。
★ 这也正是 tech lead 给票 44 实现轮钉的那条：**P2/C1/C2 写进票面当验收证据，不许写成跟踪用例** ★ —— 因为一份依赖 (b)+(c) 的跟踪用例**只能 skip**，而 skip 基线是 0。

## 4. 审计：缺 (b) 的工具链 / 参照源、缺 Qt、缺 `.dsh/spike` 时是"红"还是"skip"（2026-09-29）

**测法**（换机器模拟，票 28 的同一招）：整棵检出（除 `.git`/`.dsh`/`build`）拷到仓库外 `D:\aud-vendor-sim`，再拷主树的
`build/*.exe` 进去；**不碰主树的 `.dsh/`**。A 臂 = 仓库外**没有** `.dsh`；B 臂 = 把主树的 `.dsh/{vendor,ground,tda}`
用**目录联接**放回去。**两臂都没有 `.dsh/spike`**（本机本来就没有它）。原始输出全份：`D:\aud-vendor-logs\*.log`。

| 依赖方 | A 臂（没有 `.dsh`） | B 臂（`.dsh` 在） | 判定（按 §0.1） |
|---|---|---|---|
| `tests/test_02_vendor_verify.py` | 12 条：4 绿 + **7 skip**，rc=0 | 12 条全绿、skip 0 | **响亮 skip** ✔ |
| `tests/test_04_eval.py`（saba 交叉验证那 4 条） | **4 skip** + 1 条预存红（票 44 的 P1） | 4 条真跑、skip 0，只剩那 1 条预存红 | **响亮 skip** ✔ |
| `tests/test_26_saba_harness_recipe.py` | 8 条：7 绿 + **1 skip** | 8 条全绿、skip 0 | **响亮 skip** ✔ |
| `tests/test_out_of_tree_witness_oracle.py` | **1 skip** | 真跑、skip 0 | **响亮 skip** ✔ |
| `tests/test_13_gui_shell.py`（`.dsh/qt/**`，9 条） | **9 skip**（理由带 `<Qt>/bin` 的候选（票 47 当时是 3 条；现在是 8 条：`$MMDM_QT_ROOT` > 主检出 > 树根 > 祖先链，见 §0.2） + `fetch_qt.bat` + `build.bat` + `test.bat`） | — | **响亮 skip** ✔ |
| `tests/test_03_inspect.py` / `test_03_motion.py` | **红**（`AssertionError: 真值样本缺失: …\（仓库外的真值现场）`） | 18 + 23 条全绿、skip 0 | ★ 它们读的是 **(c)** ⇒ 另案（见下） ★ |

**结论 1**：缺 (b) 的**工具链 / 参照源** ⇒ **响亮 skip** —— 与 §0.1 第二条一致，**不是违规**。13 条（vendor）+ 9 条（Qt）
逐条都带「缺的是哪一份（具体路径）+ 找过的**全部**候选（标存在 / 不存在）+ 取回命令」，并进 `[SKIP-CENSUS]`。
★ **原先本表 (d) 行写的"缺失必红"是错的口径**（tech lead 2026-09-29 裁决撤销）★：它会把"**干净克隆算绿**"这条性质弄坏
（干净克隆 / 没装 Qt 的机器**本来就该绿** —— 能判的都判了，剩的是**响亮**的"这次没判"），而"不许藏住回归"的目的
已经由响声达成；把它改成红只会训练人**忽略红**。而且它牵动的远不止一处 —— 假如哪天要改，得同时动
`tools/vendor_refs.py:33-49,253-256`、`tests/test_02_vendor_verify.py` 的定位器单测、`tests/test_02_discipline_docs.py::TheNamedMechanismsExistTest`
（钉住两个定位器**都要有 skip 那条路**）、`docs/agents/test-disciplines.md:29-32,34`、`docs/build/vendor-refs.md:69-73,111-115`、
`THIRD_PARTY_NOTICES:485-486` 与 4 个 `third_party/*/README.md` ⇒ **本轮没有动它们，是对的**。

**结论 2**：`.dsh/spike/**` **不是库的依赖** —— 全仓只有注释提到它（`src/operators/physics_selftest_operator.cpp:1,4`、
`third_party/bullet-2.76/README.md:11,46`），**B 臂没有它也 skip 0** ⇒ 没有"红 vs skip"这回事；
按 §0 它归 **(a)**（历来如此；§2 里把它也列进 (d) 的那行已撤）。

**本轮另外发现 / 修掉的两件事**：

1. ★ **守卫有洞** ★：「`tests/test_02_vendor_verify.py::test_no_reference_anywhere_skips_with_every_candidate_and_the_fetch_command`」
   只盖了 `require()` 那条路，**盖不到** `vendor_site()` 那条（"vendor 根**整体**没找到"）⇒ 那条 skip 理由原先**没带取回命令**
   （违反 `AGENTS.md` 硬规矩②）。已补（只加文本、不动判据）。★ 纪律：**产生同一条消息的路可能不止一条 ——
   守卫要盖住"所有"产生它的路** ★（与"守卫会随系统演化而变空洞"同一家族）。
2. **(c) 的例外（另案，本轮未动）**：`tests/test_03_inspect.py` / `test_03_motion.py` 缺 `.dsh/ground` 时**红** ——
   它们是仓里唯一**真依赖 (c)** 的地方（在干净克隆上会红），而 `那份第三方模型见证` / `那份第三方动作见证` 依 ADR-（数字按政策移除） **不可入库** ⇒ 由 tech lead 另裁。

**取回途径**（查证自 `tools/vendor_refs.py` 的 `URLS`/`PATHS`/`FETCH_COMMANDS` 与 `docs/build/vendor-refs.md` §1/§2）：

| 参考源 | 落在 | 从哪来 | pin |
|---|---|---|---|
| nanoem | `<vendor 根>/nanoem` | `https://github.com/hkrn/nanoem.git` | commit `30acffaa29f5d2eb9e997d69418f2e4b97b5894f` |
| bullet | `<vendor 根>/bullet/bullet-2.76.tgz` | Wayback 的 `id_` 原始字节（`web.archive.org/web/20160101164118id_/http://bullet.googlecode.com/files/bullet-2.76.tgz`，6193578 B） | sha256 `99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3` |
| alembic | `<vendor 根>/alembic` | `https://github.com/alembic/alembic.git` tag `1.8.12` | `6f59e4d0c9012c67e242da510b31d96504db8e01` |
| imath | `<vendor 根>/imath` | `https://github.com/AcademySoftwareFoundation/Imath.git` tag `v3.2.1` | `fbcfb9833fe78277299080e8700fcf749a468bb0` |
| saba harness | `<vendor 根>/saba-harness/saba_dump.exe` | `cmd //c "tools\fetch_saba_harness.bat"`（按 `SABA_REV` 重建；配方在 `tools/saba_harness/`） | `29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332` |
| Qt（工具链） | `.dsh/qt/6.11.2/msvc2022_64` | `cmd //c "tools\fetch_qt.bat"` + `set MMDM_QT_ROOT=<根> && cmd //c "tools\build.bat"` | 见 `tools/verify_qt.py` |

一条命令取回前四份（**取回时就逐份核 pin**）：`cmd //c "tools\fetch_vendor_refs.bat"`；
CPython 的 embeddable 归档单独取（**取回时就核公布的 sha256**）：`cmd //c "tools\fetch_python_embed.bat"`（离线时用 `$MMDM_PYTHON_EMBED_ZIP=<本机那份归档>`）；
单独取一份：`<python> tools/verify_<name>_vendor.py --fetch`。
`<vendor 根>` = `$MMDM_VENDOR_DIR` > ★ `<主检出>/.dsh/vendor`（第一自动候选）★ > `<anchor>/.dsh/vendor` > 祖先链上的 `.dsh/vendor`（唯一实现：`tools/dsh_root.py`，见 §0.2）。
