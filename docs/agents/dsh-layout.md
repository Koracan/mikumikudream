# `.dsh/` 的四种东西，以及"库能依赖谁"

> 由来：tech lead 问「`.dsh/` 下的文件应分清是一次性、第三方资源、还是入库前的缓冲；库只能依赖第三方那类」。
> 审计（`git grep -oh '\\.dsh/[a-zA-Z0-9_.-]*' -- tests scripts src tools`）显示**库实际依赖了四类**，所以分类要补一类。

## 0. 一张表

| 类 | 名字 | 例行 | **库可否依赖** | **缺失时** |
|---|---|---|---|---|
| **(a)** | **一次性**（用后即焚） | `.dsh/wt/**`（worktree）、`.dsh/spike/**`、`.dsh/*.log`（含集成日志）、主树 `build/**` | ★ **不可以** ★ | 无所谓（可再生成 / 已用完） |
| **(b)** | **不能入库的第三方资源** | `.dsh/tda/miku.pmx`（**目前只有它**） | **可以**（这是唯一允许的"外部事实源"） | ★ **报红 + 给出取回途径** ★（**不是 skip**） |
| **(c)** | **入库前的缓冲** | `.dsh/ground/**`（`collect*/`、`oracle/`、第三方真值）、将来的新采集 | ★ **不可以** —— 缓冲只能**被消费**（入库或摘要化）★ | 无所谓（库不该需要它） |
| **(d)** | **工具链 / 只读外部依赖**（原分类没有的名字） | `.dsh/qt/**`（Qt，`MMDM_QT_ROOT`）、`.dsh/vendor/**`（nanoem/bullet/alembic/saba-harness 参照树） | **可以**（构建与对照实验要它） | ★ **报红 + 给出获取途径** ★（**不是 skip**） |

**一句话**：**库只能依赖 (b) 与 (d)**；(a) 永远不许依赖；**(c) 必须被消费掉**（入库 ⇒ 变成库内资产；或"摘要化"⇒ 数字/sha256/命令写进 ADR 或票面，然后删）。

## 1. (c) 的两半：可入库 / 不可入库

(c) 里的东西分两半，**判据是"派生素材能不能入库"**：

* **自造样机派生的真值 ⇒ 可入库**（票 28 就是样张：`.dsh/ground/collect2/{ikon,ikoff}-nocam/out/` ⇒ `assets/oracle/{ikon-nocam,ikoff-nocam}/`，普查 4→6，**并且从此换机器不再需要 `.dsh/`**）；
* **第三方模型派生的真值 ⇒ 依 ADR-0005 只能留在仓库外**（`.dsh/ground/{hutao,tok.vmd}`、miku 的采集）⇒ **永远不能变成依赖** ⇒ 它们的唯一出路是"**摘要化后删**"（数字 + sha256 + 复现命令写进 ADR/票面）。

## 2. 当前库存（点名）

* **(a)** `.dsh/wt/*`（一堆已合分支的工作树，**待一次性清**）、`.dsh/*.log`、主树 `build/**`（`build/*.exe` 被陈旧守卫依赖，但它**可再生成**，所以说它是 (a) 而"可依赖"——守卫的职责就是发现它旧了）；
* **(b)** `.dsh/tda/miku.pmx`（**唯一**；`tests/ground_truth.py` 已经把它实现成"**红 + 打印 bowlroll 链接与目标路径**"，`ground_truth.py:346-347` —— 符合本表）；
* **(c)** `.dsh/ground/{collect,collect2,collect3,oracle,hutao,tok.vmd,**old-fixtures**}`；
* **(d)** `.dsh/qt/6.11.2/msvc2022_64`、`.dsh/vendor/{nanoem,bullet,alembic,saba-harness}`、`.dsh/spike`（后者曾是 spike 场地，见 §4）。

## 3. 三份 theta 采集的归属（2026-09-29）

| 采集 | 模型 | 动作 | 归属 |
|---|---|---|---|
| `single-leg-ik-theta10` | `assets/fixtures/single-leg-ik.pmx`（**入库**） | `assets/fixtures/single-leg-ik-near-reach-theta10.vmd`（**入库**） | **(c)，可入库**（像票 28 那两份一样） |
| `miku-leg-ik-theta3p75` | `.dsh/tda/miku.pmx`（**(b)**） | `assets/fixtures/miku-leg-ik-near-reach-theta3p75.vmd`（入库） | **(c)，不可入库**（ADR-0005） |
| `miku-leg-ik-theta6p40` | 同上 | 同上（`theta6p40`） | **(c)，不可入库** |

★ **三份现在都不是库的依赖**（审计确认：`tests/**`、`scripts/**`、`src/**` 里没有任何一条指向 `ground/collect/*-theta*`）：ADR-0011 补记 5 与票 44 里留的是**数字 + sha256 + 复现命令**；
仓库内的判据只有**镜像语义**的合成用例（输入全在库内）与既有 `test_04`/`test_42`（输入是入库的样机）。
★ 这也正是 tech lead 给票 44 实现轮钉的那条：**P2/C1/C2 写进票面当验收证据，不许写成跟踪用例** ★ —— 因为一份依赖 (b)+(c) 的跟踪用例**只能 skip**，而 skip 基线是 0。

## 4. 审计：`.dsh/vendor/**` 与 `.dsh/spike/**` 缺失时是"红"还是"skip"（2026-09-29，已核实）

**测法**（换机器模拟，票 28 的同一招）：整棵检出（除 `.git`/`.dsh`/`build`）拷到仓库外
`D:\aud-vendor-sim`，再拷主树的 `build/*.exe` 进去；**不碰主树的 `.dsh/`**。
A 臂 = 仓库外**没有** `.dsh`；B 臂 = 把主树的 `.dsh/{vendor,ground,tda}` 用目录联接放回去。
**两臂都没有 `.dsh/spike`**（本机本来就没有它）。

| 依赖方 | A 臂（没有 `.dsh`） | B 臂（`.dsh` 在） | 判定 |
|---|---|---|---|
| `tests/test_02_vendor_verify.py` | 12 条：4 绿 + **7 skip**，rc=0 | 12 条全绿、skip 0 | ★ 违规 ★ |
| `tests/test_04_eval.py`（saba 交叉验证那 4 条） | **4 skip** + 1 条预存红（票 44 的 P1） | 4 条真跑、skip 0，只剩那 1 条预存红 | ★ 违规 ★ |
| `tests/test_26_saba_harness_recipe.py` | 8 条：7 绿 + **1 skip** | 8 条全绿、skip 0 | ★ 违规 ★ |
| `tests/test_out_of_tree_hutao_oracle.py` | **1 skip** | 真跑、skip 0 | ★ 违规 ★ |
| `tests/test_03_inspect.py` / `test_03_motion.py` | **红**（`AssertionError: 真值样本缺失: …\.dsh\ground\hutao\hutao.pmx`） | 18 + 23 条全绿、skip 0 | 合规（但它们读的是 **(c)** `.dsh/ground`，不是 (d)） |
| `tests/test_13_gui_shell.py`（`.dsh/qt/**`，同属 (d)） | **9 skip**（理由里带 `fetch_qt.bat` 与全部候选） | （同左；Qt 是另一件事） | ★ 违规 ★（与下面第 2 条同一形状） |

**结论 1**：`.dsh/vendor/**` 缺失 ⇒ **skip（不是红）** ⇒ 与本表 (d) 行冲突。skip 理由本身是**合格**的
（缺的是哪一份 + 全部候选路径 + 取回命令都打了，符合 AGENTS.md ②），**但 (d) 行要的是"红"**。

**结论 2**：`.dsh/spike/**` **不是库的依赖** —— 全仓只有注释提到它
（`src/operators/physics_selftest_operator.cpp:1,4`、`third_party/bullet-2.76/README.md:11,46`），
两臂都没有它而 B 臂 skip 0 ⇒ 没有"红 vs skip"这回事。**§0 表把它归 (a) 是对的；§2 库存那行把它也写进 (d) 是笔误，应删。**

**本轮顺手修掉的一处小洞（与政策无关）**：上面第 7 条 skip 的理由原先**没带取回命令**
（② 的守卫 `test_no_reference_anywhere_skips_with_every_candidate_and_the_fetch_command`
只盖了 `require()` 那条路，盖不到 `vendor_site()` 这条路）⇒ 已在
`tests/test_02_vendor_verify.py` 补上两条取回命令（只加文本，不动判据）。

**为什么这一轮没改（政策面，票 6 的停车线）**：缺 (d) ⇒ skip 不是漂移，是**写在纸上、被守卫钉着的契约**：

* `tools/vendor_refs.py:33-49`（契约表：显式指定却不在 ⇒ 红；没显式指定而这一份不在 ⇒ skip）；
* `docs/agents/test-disciplines.md:29-32`（"vendor 参考源按'那一份参考源在不在'判 —— 缺一份就为那一份 skip"）
  与 `:34`（"没装 Qt 时 GUI 那 9 条会**响亮**跳过 —— 那不是回归"）；
* `tests/test_02_discipline_docs.py:107-118`（钉住两个定位器**都要有 skip 那条路**：`SkipTest` + `VendorRefUnavailable`）；
* `docs/build/vendor-refs.md:69-73,111-115`、`THIRD_PARTY_NOTICES:485-486`、`third_party/*/README.md`。

⇒ 要合规必须**改 tech lead 名下那份纪律文档与钉住它的守卫用例**（并让"干净克隆算绿"这条既有性质消失），
不是一处笔误。两条候选改法（**都未执行，等裁决**）：

* **甲（窄）**：只改 4 个依赖方 —— 把 `except VendorRefUnavailable: skipTest(...)` 换成
  `raise AssertionError(str(exc))`（异常消息里已经带"缺的是哪一份 + 找过的全部候选 + 取回命令"）；
  `tools/vendor_refs.py` 与 `test_02_vendor_verify.py` 里那个定位器单测保留 skip 语义（它测的是"定位器"本身）。
* **乙（宽）**：把 `tools/vendor_refs.py:253-256` 唯一那处 `raise VendorRefUnavailable` 改成 `VendorRefBroken`，
  并同步 `tests/test_02_vendor_verify.py` 的 skip 契约用例、`tests/test_02_discipline_docs.py:112`、
  `docs/agents/test-disciplines.md:29-32`、`docs/build/vendor-refs.md:111-115`、`THIRD_PARTY_NOTICES:485-486`
  与 4 个 `third_party/*/README.md`。

**获取途径**（查证自 `tools/vendor_refs.py` 的 `URLS`/`PATHS`/`FETCH_COMMANDS` 与 `docs/build/vendor-refs.md` §1/§2）：

| 参考源 | 落在 | 从哪来 | pin |
|---|---|---|---|
| nanoem | `<vendor 根>/nanoem` | `https://github.com/hkrn/nanoem.git` | commit `30acffaa29f5d2eb9e997d69418f2e4b97b5894f` |
| bullet | `<vendor 根>/bullet/bullet-2.76.tgz` | Wayback 的 `id_` 原始字节（`web.archive.org/web/20160101164118id_/http://bullet.googlecode.com/files/bullet-2.76.tgz`） | sha256 `99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3` |
| alembic | `<vendor 根>/alembic` | `https://github.com/alembic/alembic.git` tag `1.8.12` | `6f59e4d0c9012c67e242da510b31d96504db8e01` |
| imath | `<vendor 根>/imath` | `https://github.com/AcademySoftwareFoundation/Imath.git` tag `v3.2.1` | `fbcfb9833fe78277299080e8700fcf749a468bb0` |
| saba harness | `<vendor 根>/saba-harness/saba_dump.exe` | `cmd //c "tools\fetch_saba_harness.bat"`（按 `SABA_REV` 重建） | `29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332` |
| Qt（(d) 的另一半） | `.dsh/qt/6.11.2/msvc2022_64` | `cmd //c "tools\fetch_qt.bat"` + `set MMDM_QT_ROOT=<根> && cmd //c "tools\build.bat"` | 见 `tools/verify_qt.py` |

一条命令取回前四份（**取回时就逐份核 pin**）：`cmd //c "tools\fetch_vendor_refs.bat"`；
单独取一份：`<python> tools/verify_<name>_vendor.py --fetch`。
`<vendor 根>` = `$MMDM_VENDOR_DIR` > `<anchor>/.dsh/vendor` > 祖先链上的 `.dsh/vendor`（唯一实现：`tools/vendor_refs.py`）。
