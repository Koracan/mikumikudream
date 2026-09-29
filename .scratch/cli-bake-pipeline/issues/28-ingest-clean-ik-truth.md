# 28: 把「干净 IK 真值」（collect2 的 -nocam 两份）入库到 assets/oracle/**

**Status:** done（2026-09-28 入库完成；分支 `impl/t28-ingest-clean-ik-truth`，基于 master `1779dda`。
五条必做 + 三条验收逐条落点、改了哪条计数钉子、反证红绿都记在下面的 `## Comments`。）



**交接**：2026-09-28 起交给**阶段 2**（`.scratch/gui-motion-editing/`）的实现者 —— 它要动的「记账面」
（`status.json` 普查数 + 几处计数钉子）与阶段 2 正在改的是同一片地。
交接文档（真值现状 + 采集资源准备指南）：`%TEMP%\mikumikudream-handoff-ticket28-truth-collection-2026-09-28.md`。

## 为什么记这一条

票 16 的前提被推翻后，**干净**的 IK 语义证据只在仓库外：

- `.dsh/ground/collect2/ikon-nocam/ikon-nocam.vmd`（MMD 里 左ひざ **移动** ⇒ IK 段被读到、双向可控）
- `.dsh/ground/collect2/ikoff-nocam/ikoff-nocam.vmd`（MMD 里 左ひざ **0.0000** ⇒ 遵守了帧 0 的 IK-off 键）

这两份的 `out/{oracle.jsonl,provenance.json}` 是**真实 MMD v9.32** 采集，并且与仓库样机 `assets/fixtures/ik-toggle-{on,off}-nocam.vmd` **逐字节相同**（各 386 字节，`cmp` 无声）⇒ 「那两份真值适用于仓库样机」靠的就是这条字节同一性（票 26 已把它钉成断言，但 `.dsh/ground/` 在仓库外，换机器会 **skip**）。

## 入库时要一起做的（缺一不可）

1. 目录与文件沿用票 19 的形状（`oracle.jsonl` / `provenance.json`），采样名不得与既有 7 份顶点级 / 4 份骨骼级冲突。
2. **`assets/oracle/status.json` 必须同步**：它逐条钉着 `collected` / `default_oracle_missing` / `collected_vertex_samples` 的 sha256；新增条目会改变普查数。
3. **计数钉子必须一起改**（它们是那类「样机集合长大」用例的基线）：至少 `tests/test_19_vertex_oracle_samples.py` 与 `tests/test_09_oracle.py` 里与样本数/普查相关的断言。
4. **必须如实标注这两份 provenance 的两代形状**：它们是 `/1`（当时采集器还没有 `switches` / `vertex_stream`）⇒ 读侧按 `/1` 判**未知**，不许把 `null` 当成「当时确实关着」。
5. 顺手记一句「顶点流晚 1 帧」的适用性：这两份是**骨骼级**采集、没有顶点流 ⇒ 该字段不适用，但要让读者知道**为什么没有**。

## 为什么现在不做

① 会同时动 `status.json` 与计数钉子，属**记账面**改动，单独做容易与别的票互相踩；② 与「帧 0 物理初值口径」那条未决语义无关，不阻塞里程碑 1；③ 现有引用（票 16 / 票 25 / plan §21.4）已经指向这些文件 ⇒ **证据没丢**，只是还没进仓库台账。

## 验收标准（派发时用）

- 入库后 `assets/oracle/status.json` 的普查数与新增条目一致，且**逐条 sha256** 钉住新文件；
- 一条**能红**用例：把某条 provenance 的 sha256 改 1 位 ⇒ 红；
- 换机器（`.dsh/ground/` 不存在）时，仓库内的**入库副本**仍然可用 —— 这正是入库的意义。

## Comments

### 2026-09-28 入库完成（subagent）

分支 `impl/t28-ingest-clean-ik-truth`，worktree `.dsh/wt/t28ik`，基于 master **`1779dda`**（没有 merge / push）。
> 派单里写的是 master = `f73aaa1`，实际 master 已经前进两个提交（`fd46ff4` / `1779dda`，都只改本票面的
> 交接文字）；本分支基于**当前** master。worktree 路径用了 `.dsh/wt/t28ik`（`.dsh/wt/t28` 已被另一张票
> 「t28-screenshot」占用）。

### 入库的东西

| 入库路径 | oracle.jsonl sha256 | provenance.json sha256 | 形状 |
|---|---|---|---|
| `assets/oracle/ikon-nocam/` | `885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b124eb97dcb4b7dff29296fc2` | `fe62f642afd1ea246af8384b3cb93b78456547b6fb83b4aa704f943f8af0da27` | 186 行（6 骨 × 31 帧）、`/1` |
| `assets/oracle/ikoff-nocam/` | `c5fdeb2e5b4388f1cae48fa82782e168ef54f3c1d01ade8951625bb8498a490d` | `2ee64b196a398a29ec3bae0e624a55a50d1a31a26f1f14042b5f2f33eba3f507` | 186 行（6 骨 × 31 帧）、`/1` |

* 目录名 == `provenance["sample"]` == `.dsh/ground/collect2/<run>`（1:1 可追溯，票 19 的约定）；
  名字与既有 4 骨骼级 / 7 顶点级都不冲突。
* `oracle.jsonl`：**逐字节复制**（`cmp` 无声）。
* `provenance.json`：**只改一处** —— `motion.path` 的 **basename**（采集现场的 `ikon-nocam.vmd` /
  `ikoff-nocam.vmd` → 仓库样机 `ik-toggle-{on,off}-nocam.vmd`）；`sha256` 字段**原样保留**，
  因为两份文件逐字节相同（各 386 字节，`cmp` 无声 ⇒ 同一个 sha256）。末尾追加一段 `ingest` 记账
  （源 provenance 的 sha256、原始路径、只改了哪一处、为什么、以及 `schema` 仍是 `/1` 不许升版）。
  **为什么必须改**：`tests/oracle_common.py` 的逐条 pin 门槛按 **basename** 在 `assets/fixtures/` 里解析
  ⇒ 留着采集现场的路径，仓库内的记账**只能报问题**（实测：verbatim 会让 `check_all_provenances` 报
  「样机目录里没有 ikon-nocam.vmd」）。「只改了一处」是**可机器核对**的：还原（`motion.path` 换回原值、
  删掉 `ingest` 块、按采集器自己的 `json.dumps(indent=2, ensure_ascii=False) + "\n"` 重放）之后
  sha256 == `ingest.source_provenance_sha256`（`tests/test_28_*` 每次跑都断言）。
* ★ **字节同一性自己验过**（没信交接书）：`.dsh/ground/collect2/ikon-nocam/ikon-nocam.vmd` 与
  `assets/fixtures/ik-toggle-on-nocam.vmd` 逐字节相同（各 386 字节，sha256 `996e163e…`）；
  `ikoff` 那份同理（`aabae791…`）。入库后这条证据**在仓库内**（`motion.sha256` == 仓库样机的 sha256）。

### 追记（同一分支的第 2 个提交）：`ingest` 块补一句「读侧规则刻意不动」+ 一处注释

tech lead 裁决（2026-09-28）：那处「只改 `motion.path` 的 basename」**批准**（理由：能红的 verbatim 不可行、
「只改一处」可机器核对、改动记在它自己的产物里），但要求 `ingest` 块**点名**「读侧规则（`tests/oracle_common.py`）
被刻意保持不动、没有改」。已照办：

* 两份 `provenance.json` 的 `ingest` 块各新增一个字段 `read_side_rule_untouched`（逐字：「**读侧规则刻意保持不动**：
  `tests/oracle_common.py`（逐条 pin 按 basename 在 `assets/fixtures/` 里解析）**一个字节都没改** ——
  这个差异被记在**数据侧**（本文件），不是靠改读侧消化掉；本票的边界也禁止碰它（越界要先报）。所以
  「仓库样机的 basename」是仓库内唯一能被仓库内门槛核对的形式。」）⇒ **provenance 的字节变了**：
  `fe62f642afd1ea246af8384b3cb93b78456547b6fb83b4aa704f943f8af0da27`（ikon）/
  `2ee64b196a398a29ec3bae0e624a55a50d1a31a26f1f14042b5f2f33eba3f507`（ikoff）；表与 `status.json`、
  `tests/test_28_*` 里的 `provenance_sha256` 已同步。**`oracle.jsonl` 一个字节没变**，
  「还原成源形状」仍然成立（`source_provenance_sha256` 不变 ⇒ 与上一提交的 diff 恰好是 `ingest` 里新增的一行）。
  下面 [1] 那段原始输出是**加这个字段之前**那次运行的真实记录，保留不动（历史留痕）。
* `tests/test_27_collect_semantics.py`：`LEGACY_V1_RUNS` 旁**只加注释**（说明「票 28 那两份也是 `/1`、但由
  `test_28` 钉住，**故意**不进这份「历史」清单；元组仍是 12 个名字、用例名不改）—— **没有动任何断言**。
* 复核（第 2 提交后）：`test_*oracle*.py` 37 OK ／ `test_27` 23 OK ／ `test_28` 13 OK，三个 pattern 都是
  `[SKIP-CENSUS] 跳过 0 条`；换机器模拟（仓库外、无 `.dsh/ground`）仍 `OK`、0 skip。

### 五条必做 / 三条验收的落点

| 票面要求 | 落点 |
|---|---|
| 必做 1 形状照票 19、名字不冲突 | `assets/oracle/{ikon-nocam,ikoff-nocam}/{oracle.jsonl,provenance.json}` |
| 必做 2 `status.json` 同步 | `collected_samples` 4 → 6 条（新增两条带 `provenance_sha256`）、`reason`（四份/870 → 六份/1242）、新增 `clean_ik_truth_note` |
| 必做 3 计数钉子一起改 | **只改了 1 条**（见下），逐条红→绿验过 |
| 必做 4 如实标注两代形状 | `status.json` 的 `clean_ik_truth_note` + `README.md` 的「票 28」节 + `tests/test_28_*`（断言 `/1`、文件里没有 `switches`/`vertex_stream`、读侧判 `UNKNOWN` **不是** `None`、想把 `/1` 升成 `/2` 会报问题）；两份的 `provenance_sha256` 钉在 `status.json` |
| 必做 5 「顶点流晚 1 帧」的适用性 | `README.md` 票 28 节第 4 条 + `status.json`：**骨骼级采集（`vertices: "none"`）⇒ 没有那条流，不是漏记** |
| 验收 a 普查数 + 逐条 sha256 | `tests/test_28_clean_ik_truth_ingest.py` 的**双向目录普查**（目录 ⇄ `status.json` ⇄ 实际字节/行数） |
| 验收 b 一条能红的用例 | 见下面 [3] / [4] / [4b] 三组独立反证（改样本数 / 改记账 sha256 / 改 provenance 字节） |
| 验收 c 换机器入库副本仍可用 | 见 [6]：把 `tests/`+`assets/` 拷到仓库外（那里**没有** `.dsh/ground`）跑 test_28 ⇒ `Ran 13 / OK`、**跳过 0**、只有两行 `[INFO]` |

### 普查前后数

* `collected_samples`：**4 → 6** 条；骨骼级样本 **870 → 1242**（+2 × 186）。
* `collected_vertex_samples`：7 条**未变**；`synthetic/` 未变；`collected` 仍是 `true`（没有再翻一次）；
  `default_oracle_missing` 仍是 `true`（`assets/oracle/oracle.jsonl` 仍然不存在）。
* `assets/oracle/README.md`：顶部普查（四份/870 → 六份/1242）、记账表 +2 行、两代形状表（12 → 14 份）、
  新增「★ 票 28：干净 IK 真值入库 ★」一节；顺带更正顶部那句过期的 manifest 摘要
  （`4bda8ad7…`(15 条) → 实测 `6c7dd0fe456bed7e6d95f6fdd921a131943b858e19f815fb97e3426c2bd04ecf`(34 条)，
  并写明它**只是诊断量**）。
* `docs/mmd-oracle-refresh.md`：`4 的「12 份」→「14 份（票 28 起）」，末尾追加 `8（干净 IK 真值在哪、怎么读）。

### 改了哪条既有钉子（旧 → 新 + 理由）★ 只有一条 ★

1. `tests/test_13_oracle_samples.py::OracleSampleFilesTest.test_collected_flag_does_not_imply_a_default_oracle`
   （原第 149-150 行）
   * **旧值**：`assertEqual(recorded, {s: v[0] for s, v in SAMPLES.items()})` = 恰好那 **4** 份骨骼级样本；
   * **新值**：新增常量 `NOCAM_SAMPLES`（票 28 两份的 oracle.jsonl sha256），断言
     `recorded == SAMPLES ∪ NOCAM_SAMPLES` = 恰好 **6** 份；
   * **理由**：`status.json` 的 `collected_samples` 按票面要求必须同步新增两条 ⇒ 这条「集合恰好相等」
     的钉子必须跟着改成 6。**没有放宽**：仍是**恰好相等**（少一条 / 多一条 / 任何一个 sha 变了都红），
     反证见 [3]/[4]。这两份自己的结构/形状/语义另有独立生产者
     （`tests/test_28_clean_ik_truth_ingest.py`），本文件只钉**集合**。

**没有改**（逐条看过）：`tests/test_19_vertex_oracle_samples.py`（它钉的是 `collected_vertex_samples`
那 7 份，本票不动顶点级）、`tests/test_09_oracle.py` / `test_09_oracle_vertices.py`（**没有**样本数/普查类
断言 —— 票面第 3 条点名它们，实测不成立）、`tests/test_27_collect_semantics.py` 的`LEGACY_V1_RUNS`
**断言没动**（它是按名字钉的 12 份历史清单；票 28 那两份**故意**不进这份清单 —— tech lead 裁决 ①：
它们是「一等公民」、由 `test_28` 逐条钉住，而这份清单钉的是票 27 之前那 12 份的形状不被悄悄改写；
按裁决**只加了一行注释**说明这个区分（见上面的追记），用例名 `test_the_twelve_...` 也没改）。

#### [1] 入库生成器（源 → `assets/oracle/`；含 pin 自检）

```
[OK] ikon-nocam 与源逐字节一致（oracle.jsonl 原样 / provenance 只有约定的一处改动 + ingest 记账）
[OK] ikoff-nocam 与源逐字节一致（oracle.jsonl 原样 / provenance 只有约定的一处改动 + ingest 记账）
[WROTE] ikon-nocam/oracle.jsonl  sha256=885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b124eb97dcb4b7dff29296fc2
[WROTE] ikon-nocam/provenance.json  sha256=9aad00f7b3afb90f87cce2e7b286f5c493e0a84d7129fe3e00fe50b2f4dd489e
        source provenance sha256 = 8a3a724d706eecce2b56ec2f6b54293e4bf2224cbd14c7a3a5edddcff30cf2f8
        pin check: OK
        schema: mmdm.oracle.provenance/1 | switches in file: False | vertex_stream in file: False
[WROTE] ikoff-nocam/oracle.jsonl  sha256=c5fdeb2e5b4388f1cae48fa82782e168ef54f3c1d01ade8951625bb8498a490d
[WROTE] ikoff-nocam/provenance.json  sha256=95460ae3939433275a51d8d59e584e999a4c4c16f48e72f9d64d30dd2cc75f74
        source provenance sha256 = ef1339979b7e6e668a6dc17e301c25247715b8e33714a8c0e8b781ae382eb6ed
        pin check: OK
        schema: mmdm.oracle.provenance/1 | switches in file: False | vertex_stream in file: False
```

（生成器是 `build/t28-ingest/make_ingest.py`，**只在 build/ 下跑、不进 git**；判据就是上面这些 sha256。）

#### [2] 窄跑（本树**先构建** `tools\build.bat` ⇒ `[OK] …\build\mmdm.exe`，rc=0；`run_all` 逐条打印 skip）

```
--- pattern=test_*oracle*.py
Ran 37 tests in 14.014s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 37 个用例全部通过
--- pattern=test_27_collect_semantics.py
Ran 23 tests in 2.686s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 23 个用例全部通过
--- pattern=test_28_clean_ik_truth_ingest.py
Ran 13 tests in 0.251s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 13 个用例全部通过
--- pattern=test_fixture_channel_discipline.py
Ran 16 tests in 0.148s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 16 个用例全部通过
```

其余窄跑（同一次会话，都 `OK` + `[SKIP-CENSUS] 0`）：`test_02_fixtures.py` 19、`test_19_vertex_oracle_samples.py` 7、
`test_13_oracle_samples.py` 8、`test_42_ik_chain_matches_real_mmd.py` 13、`test_41_fold_agrees_with_the_session.py` 10、
`test_08_h2.py` 23、`test_03_h2_window.py` 10。

#### [3] 反证（先红）：`status.json` 里 `ikon-nocam` 的 `samples` 186 → 187 ⇒ 普查必须红

```
AssertionError: Lists differ: ['ikon-nocam：记账 samples=187，实际解析出 186 行'] != []
'ikon-nocam：记账 samples=187，实际解析出 186 行'
Ran 13 tests in 0.097s
FAILED (failures=3)
```

#### [4] 反证（先红）：`status.json` 里 `ikon-nocam` 的 `sha256` 翻一位 ⇒ 计数钉子必须红

```
AssertionError: {'sin[354 chars]m': '085dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b1[103 chars]90d'} != {'sin[354 chars]m': '885dedc5eeb8ed4ccbb0dbc4e3eed0041b1fe99b1[103 chars]90d'}
Ran 8 tests in 0.160s
FAILED (failures=1)
```

#### [4b] 反证（先红）：入库的 `ikon-nocam/provenance.json` 翻一位 ⇒ `provenance_sha256` 钉子必须红

```
flipped one byte inside provenance.json; new sha256 = 835633037e14bf842d253fd67071abbe85d08a0b606fa9b2b88b251dad77fd97
AssertionError: Lists differ: ['ikon-nocam：provenance.json 的 sha256 与记账不一致（有人改过这份历史记账？）'] != []
```

#### [4c]/[5] 还原后转绿（三次改动都是**先备份、再改、再按字节还原**，还原后 sha 与改前相同）

```
after restore sha = d06ae3ae6cfd2bec7f5f5cbcbd051eaa5eed33ce195a90181d729556a827c7f8   （改前同值）
Ran 13 tests in 0.156s / OK   [SKIP-CENSUS] 跳过 0 条
Ran  8 tests in 0.143s / OK   [SKIP-CENSUS] 跳过 0 条
```

#### [6] 换机器模拟（把 `tests/` + `assets/` 拷到仓库**外** ⇒ 那里没有 `.dsh/ground`）

```
$ python tests/ground_truth.py --require collect2/ikon-nocam/ikon-nocam.vmd
[SKIP] 真值现场不在本机（干净克隆？采集流程见 docs/mmd-oracle-refresh.md）：要的文件是 ground/collect2\ikon-nocam\ikon-nocam.vmd。
       真值现场**没找到**；找过的候选（按查找顺序）：<anchor>/.dsh/ground …（8 条候选全部打印）

$ python -m unittest discover -s tests -p "test_28_clean_ik_truth_ingest.py"
Ran 13 tests in 0.218s
OK
[CENSUS] 骨骼级 6 份、共 1242 样本；顶点级 7 次；实际记账目录 14 个
[INFO] .dsh/ground/collect2/ikon-nocam/out 不在本机 ⇒ 只核对仓库内的链路（这正是入库要消除的那条依赖）
[INFO] .dsh/ground/collect2/ikoff-nocam/out 不在本机 ⇒ 只核对仓库内的链路（这正是入库要消除的那条依赖）
```

⇒ **入库副本在仓库外那台机器上照样能用**（13/13 绿、**0 skip**）；原先依赖 `.dsh/ground/collect2/` 的那条
字节同一性断言在干净机器上仍然是 `[SKIP]`（那是 `tests/test_fixture_channel_discipline.py` 的既有行为，
不是本票的边界），但**真值本身已经不需要它**了。

### 未证 / 没做（别当结论）

1. **「两份 oracle.jsonl 一个解了 IK、一个没解」的归因只做到「支持」**：`ikon-nocam/oracle.jsonl` 与既有的
   `single-leg-ik/oracle.jsonl` **逐字节相同**（同一个 sha256），而两次输入的差别在相机段与 IK 位 ——
   这**支持**「相机段挡住其后的 IK 段 ⇒ MMD 按默认解题」（票 24/25），但**单独证明不了**它
   （那需要同一动作 ± 相机段的单变量对照，票 25 做过）。README/status 里已按这个口径写「支持但不单独证明」。
2. **三处「12 份」的注释没改**（都不在本票边界）：`tests/oracle_common.py:40,212`（读侧实现 —— 越界要先报，
   而且它的**行为**按 `schema` 分支、不按份数）、`scripts/mmd_oracle_collect.py:191`、
   `tests/test_27_collect_semantics.py`（`LEGACY_V1_RUNS` 是名字白名单，两份新的不在里面 ⇒ 仍绿）。
   建议下一个人按「14 份」同步；**要不要把这两份加进 `LEGACY_V1_RUNS` 并改那条用例的名字**
   （`test_the_twelve_historical_runs_are_exactly_v1`）请 tech lead 裁 —— 本票的 `tests/test_28_*`
   已经把这两份的 `/1` 形状与字节钉住了。
3. **两处「与 `.dsh/ground/collect2/…` 逐字节相同」的话仍只指向仓库外**：`assets/fixtures/README.md` 与
   `src/fixtures/fixtures_operator.cpp` —— 两处都在本票**不许碰**的面里（样机字节冻结 / `src/**` 禁改），
   而且那句话本身**没说错**。建议后续补一句「已入库 `assets/oracle/{ikon-nocam,ikoff-nocam}`」。
4. **全量不在本树跑**（按派单：全量由 tech lead 在 master 上跑）。本树只跑了窄跑 + 本树构建。
5. 命名取舍：目录名用了采集现场的 run 名（`ikon-nocam` / `ikoff-nocam`），换来的是
   「目录名 == `provenance["sample"]` == `.dsh/ground/collect2/<run>`」这条 1:1 可追溯性（票 19 的既有不变量）；
   代价是「on/off 是哪个」要靠 `status.json` 的 `note` 与 README 的表。

### 边界

`src/**` 一字未动；`assets/fixtures/**` 一字未动（只做只读比对）；`docs/adr/**`、`AGENTS.md`、
`tests/run_all.py`、`tests/ground_truth.py`、`tests/oracle_common.py`、别人的票面都未动。
改动的面：`assets/oracle/{ikon-nocam,ikoff-nocam}/**`（新增）、`assets/oracle/status.json`、
`assets/oracle/README.md`、`tests/test_13_oracle_samples.py`（**一条钉子**）、
`tests/test_28_clean_ik_truth_ingest.py`（新增）、`docs/mmd-oracle-refresh.md`（`4 计数 + `8 追加）、本票面。



