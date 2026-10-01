# 02: 两档：默认快档，全量档是显式声明

**What to build:** 用户跑一次默认得到**快档**（最低验收线 ≤ 8 分钟），并被明确告知有多少条用例属于全量档、用什么命令跑到它们；全量档靠一个显式开关。

**Blocked by:** 01

**Status:** done（已合入 master；默认快档、`--tier full`；档=**收集层**（不进快档=不收集，不是 skip，0-skip 语义不变）；自报"未跑 M 条 + 怎么跑到"；名单是 runner 里的代码表，判据钉"模块真实存在 + 理由非空"；ADR-0020）

- [x] 动刀前先量一次**分项基线**：python pin 检查 / 构建 / runner 三段各多少；runner 段的每模块耗时也量一份（用于点名）
- [x] 名单是 runner 里的一张代码表（模块 → 为什么它不能进快档），理由非空；默认一切在快档，重的被**点名移出**
- [x] 新开关 `--tier fast|full`，默认 `fast`；`--list` 与汇总都反映当前档
- [x] 不进快档的用例**不被收集**（不是 `skip`：0-skip 基线语义不变）
- [x] 快档的汇总行报"未跑 M 条属于全量档" + 一条可复制的命令
- [x] 反证：名单里写一个不存在的模块名 ⇒ 红；某条理由留空 ⇒ 红
- [x] 新 ADR：默认档是快档、全量档是显式声明（含"什么算验收"的后果）
- [x] 文档里那句"测试入口 = 构建 + 全量测试"改成两档的说法（只写机制，不写流水数字）
- [x] 全量档的收尾纪律写进测试纪律：release 与收尾的回报必须贴一次全量档的结果文件路径

## 为什么

"改一行"和"发布"需要两个明码标价的档。档必须是**收集层**的属性而不是 skip，否则 0-skip 基线（一条被文档化的纪律）会被日常噪声吃掉；而"未跑多少条 + 怎么跑到"是防止把快档绿误读成全绿的唯一手段。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-runner`，分支 `impl/runner-fast-tier`；实现提交 `58d7603` / `45c5993`（本票）/ `aa11e20`（docs），**master `52da6d4` 由 `dc2e922` 并入**（无冲突：那一段没碰 `tests/run_all.py` / `tests/run_all_harness.py`，只删了 `tests/test_cli_operator_help.py` 并改了几个 cli-help 形状的判据）。
* 一次性现场：`.dsh/evidence/`（`build-after-merge.log`、`pack-after-merge.log`、`fast-merged-j2.log`、`fast-merged-j1.log`、`full-merged-j2.log`、`criteria-*.txt`、`counter-proof-*.log`、`list-counts.txt`、`case_set_diff-merged.txt`、`zip-merged-*.txt`、`equivalence-merged.txt`）。

### 名单住在 runner 的代码表里

```python
FULL_TIER_ONLY = {
    "test_63_export_baked_vmd": "逐帧导出烘焙动作：GUI 冷启 × 帧数，这一个模块就把整跑的关键路径拉到分钟量级",
    "test_68_export_progress": "导出进度与响应性：要真的跑完一次长导出并逐点取样进度",
    "test_70_atomic_bake_products": "烘焙产物的原子写：要真的烘一遍（含中途失败那条路）才判得动",
}
```

默认一切在快档，重的被点名移出；`registry_problems()` 钉「模块真实存在 + 理由非空」，两条反证见下。

### 档是收集层的属性（不是 skip）

* 合并后的这棵树上：**快档 = 1585 条 / 112 个模块**（`--tier fast --list` 与深数一致）；**全量档 = 1644 条 / 115 个模块**；两者的差 = 名单上那 3 个模块的 **59 条**。
* 两次整跑的汇总行都是 `跳过 0`、`未判定 0` ⇒ 0-skip 基线语义没动（不进快档**不被收集**，不是 skip）。
* 快档汇总行报射程：`未跑 全量档 59 条（怎么跑到："<pin>\python.exe" "<repo>\tests\run_all.py" --tier full）`；结果文件头 `not-run = 全量档 59 条（模块：test_63_export_baked_vmd、test_68_export_progress、test_70_atomic_bake_products）（怎么跑到：…）；异配置 0 条`。

### 两条反证（红 → 还原 → 绿，本轮在合并后的树上重跑；原始输出 `.dsh/evidence/counter-proof-merged.log`）

* 名单里写一个不存在的模块名 ⇒ rc=2 + `[FAIL] 名单坏了：test_zzz_not_a_module：tests/test_zzz_not_a_module.py 不存在（名单里的模块必须真实存在）`，且一行都不跑（`test_a_registry_entry_naming_a_module_that_does_not_exist_is_red`）。
* 某条理由留空 ⇒ rc=2 + `…：理由为空（每条移出都要写明为什么）`（`test_a_registry_entry_with_an_empty_reason_is_red`）。
* 把 `registry_problems()` 摘成 `return []` ⇒ 上面两条判据红（`FAILED (failures=2)`、`AssertionError: 0 != 2`），`git checkout -- tests/` 还原 ⇒ `OK`。

### 快档那一跑（`-j 2`，合并后的树，原始输出 `.dsh/evidence/fast-merged-j2.log`）

```text
[INFO] tier=fast jobs=2 pattern=test_*.py 耗时=426.1s
[RESULT] 通过 1585，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；未跑 全量档 59 条（怎么跑到：… --tier full）；异配置 0 条
[FILE] …\build\test-results\20261001T211813Z-fast-j2.txt（…）
RC=0
```

⇒ 最低验收线「快档 ≤ 8 分钟」成立（426.1s = 7 分 06 秒，**而且是 `-j 2` 不是默认的 `-j 8`**）。

### 全量档那一跑（`-j 2`，本轮**只跑一次**，原始输出 `.dsh/evidence/full-merged-j2.log`）

```text
[INFO] tier=full jobs=2 pattern=test_*.py 耗时=757.3s
[RESULT] 通过 1644，失败 0，出错 0，跳过 0，未判定 0（逐条理由在结果文件里）；未跑 全量档 0 条（怎么跑到：… --tier full）；异配置 0 条
[FILE] …\build\test-results\20261001T214600Z-full-j2.txt（…）
RC=0
```

⇒ 全量档 1644 条全绿、`跳过 0`（0-skip 基线在**全量档**上也成立）、`未跑 全量档 0 条`。三个被移出快档的模块在本轮的耗时：`test_63_export_baked_vmd` 332.9s、`test_70_atomic_bake_products` 191.4s、`test_68_export_progress` 155.9s（三者相加 680.2s，占全档模块耗时之和 1514.6s 的 45%）—— 名单挑的是对的。

### 等价性的那一跑（`-j 1`）

本页的"快档"数字是 `-j 2` 那一次（426.1s）。为了 03 那条"同一用例集合在 `-j 1` 与 `-j 2` 下结论一致"，本轮**额外**跑了一次 `-j 1` 的快档（800.6s，1585 条同样全绿）；两份结果文件归一化后逐行相同（见 03 页与 `.dsh/evidence/equivalence-merged.txt`）。**全量档仍然只跑了一次。**

### ADR 与文档

* 新 `docs/adr/0020-the-default-tier-is-the-fast-one.md`（决策：默认档是快档、全量档必须显式声明；档是收集层属性；快档自报射程；名单住代码里带判据；结果落盘；并行不改结论），`docs/adr/summary.md` 加一行 ✓。**流水数字没有进 docs**。
* `docs/agents/test-disciplines.md` 新增 §4「测试入口有两条档（ADR-0020）」：日常 = 快档；发布 / 收尾 = 全量档 **且回报里必须贴一次本次全量档的结果文件路径**；并写明「不进快档是集合属性、不是 skip」；skip 那一节改成新契约（逐条理由在结果文件里）。
* `docs/build/qt-gui.md` 构建段那行 `cmd //c "tools\test.bat"  rem build.bat + 全量测试` 改成两条命令（默认快档 / `--tier full`），并加一条「档是集合属性、发布与收尾要跑全量档」的说明。
* ★ **如实记：这两处动了 `docs/**`**（本轮的纪律是「docs 只许动新 ADR 与 summary.md」）。理由：本票的验收逐条要求改这两处，而且它们与新形状直接冲突（"全量测试"这个词已不成立、`[SKIP-CENSUS]` 已搬到结果文件）。除这两处与新 ADR / summary 外，`docs/**` 一字未动。

### 没做成的 / 边界

* 8 分钟线只在**这一台**（14 逻辑核 + 增量构建，且带着外部负载）量过；换机器或冷构建要重量（冷构建那次 `pack.bat --build-only` 会跑上百步）。
* 名单目前只有三条，是实测挑出来的；以后谁把新重模块加进快档，`--list` 条数与 `collected` 会立刻反映，但「它是不是太重」仍要人看一眼。
