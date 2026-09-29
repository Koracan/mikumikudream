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

## 4. 待查（审计发现）

`tests/test_02_vendor_verify.py` 依赖 **(d)** `.dsh/vendor/**`（经 `tools/vendor_refs.py` 定位），其文件头记载
「`.dsh/vendor/` 与 `.dsh/spike/` 在一次清理里被删掉过」⇒ **需要核实：二者缺失时该用例是"红"还是"skip"**。
按本表：**(d) 缺失 ⇒ 必须红 + 给出获取途径**；若是 skip，应改（`tests/test_03_*.py` 里还留着本机绝对路径的注释，一并核）。
