# 01: 守卫硬化：真值定位与 provenance 门

**What to build:** 让「看起来绿」不可能发生——把因为写死工作树深度而永远跳过的用例救回来，让 provenance 硬门槛在缺字段时失败而不是空转。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] tests/ 里所有 dirname(dirname(ROOT))/ground 这类写死深度的定位统一走一个多候选 helper
- [x] test_24_camera_interp_byte_order 与 test_io_vmd_curve_semantics 的全部用例在仓库根上**真实运行**（实测这 13 个断言补上路径后全绿），不再 skip
- [x] provenance 门在输入路径/哈希缺失时**红**，并打印它找过的字段与文件；不再出现 exists=None 就静默跳过
- [x] 采集脚本把「是否做过物理重置」与输入文件哈希写进 provenance
- [x] 元级反证：把真值目录改名后，相关用例必须红；确需跳过时必须打印原因与它找过的所有路径
- [x] 全量测试的 skip 数从 10 降到 5（只剩 saba harness 那 5 条），且每条 skip 都带原因与路径


## Comments

### 票 01 的落地（2026-09-29，分支 `impl/t01-guards`）

**唯一真值定位实现**：新增 `tests/ground_truth.py`。候选顺序 = ① `$MMDM_GROUND_DIR`（显式目录）
→ ② `<anchor>/.dsh/ground` → ③ 从 anchor 逐级往上找 `<p>/.dsh/ground` → ④ 历史上的
`dirname(dirname(anchor))/ground`（只当最后一名候选，兼容旧布局）。**删掉了 9 份各写一遍的副本**：
`test_05_physics.py:32`、`test_06_bake.py:48`、`test_07_abc.py:38`、
`test_07_export_abc.py:43`、`test_08_h1.py:439`、`test_c3_append_translate.py:149`、
`test_fixture_channel_discipline.py:96`、`test_24_camera_interp_byte_order.py:62`、
`test_io_vmd_curve_semantics.py:34`；另外 `test_18` / `test_03_inspect` /
`test_03_motion` / `test_14` / `test_04_eval` 里的本机绝对路径与「相对 cwd」路径也一并改走它
（`expected_path()` / `dsh_dir()`）。静态守卫：新增
`tests/test_ground_truth_location.py::NoHandRolledGroundLocatorTest`（按 AST 判调用，注释/文档里
提旧写法不算违规）。

**跳过 vs 红**（三条都有会失败的路径，共 9 条元级用例）：
① `$MMDM_GROUND_DIR` 设了却**不是一个目录** ⇒ **红**；② 现场在而这次要用的**具体文件**不在 ⇒ **红**；
③ 现场**整体**不在（干净克隆）⇒ skip，理由里带它找过的**全部候选**。★ 自己写、自己漏：`require()`
一开始漏实现了 ①，被 `test_explicit_ground_dir_that_does_not_exist_is_red` 当场抓成 skip
（先红 → 补上 → 转绿）。★

**run_all 的 skip 普查**：`[SKIP-CENSUS]` 打印总数 + 逐条「用例名 :: 原因」，rc 语义不变
（skip 不是失败，但必须被数出来）。

**provenance 门**：`oracle_common.provenance_pins()` 不再用 `if path or sha` 把字段不全的记录
**悄悄丢出记账**（那正是"门槛空转成绿"的形态）；新增 `check_provenance_inputs()`（只判 /2）与
`diagnostics_for_provenance_gate()`（打印它**找过的字段**与解析出的**文件**，`test_13` 每次跑都打）。
读侧仍同时接受 `/1` 与 `/2`。

**采集器**：`collector_sha256` 改成**自己算自己**（算的是**在跑的那份副本**；候选 = 配置里的
`collector_path` → 与配置同目录 → `<base>/mmdbridge_scripts/` → `__file__`；一处都没有就报错
并列出找过的候选），并记下 `collector_path`；新增 `physics_reset`（**布尔**，没写/不是布尔一律记
`false` 并 WARN，**不许用 null 冒充**）；`model_path` / `motion_path` 的 sha256 **必填**，
读不了就报错、且**发生在写盘之前**（一个字节都不写）。现有 `/2` 形状与 12 份 `/1` 历史记账**未动**；
`docs/mmd-oracle-refresh.md` 同步了这份 provenance 契约。

### 验收（原始输出见分支报告）

1. `cmd //c "tools\test.bat"` ⇒ `Ran 502 tests`（484 → +18 条新用例，用例数只增不减）、
   `OK (skipped=5)`、`[OK] tests`；5 条 skip 全是 saba harness，逐条带原因与路径。
2. 13 个用例（`test_24` 的 8 条 + `test_io_vmd_curve_semantics` 的 5 条）在全量日志里
   **13/13 `ok`、0 skip**（脚本统计见报告）。
3. **元级反证**：`MMDM_GROUND_DIR=<真值根>` ⇒ 绿（rc=0，5/5）；`MMDM_GROUND_DIR=<空目录>` ⇒
   **红**（rc=1，2 条 FAIL，错误信息里列出它找过的所有候选）——「把真值目录改名/搬走」的等价效果，
   **没有动** `<repo>/.dsh/ground`（别的 worktree 正在并行用真值）。
4. **采集器反证**：把 `collector_sha256` 改回「抄 config」⇒ `test_27` 3 条红（含钉版那条：
   `collector_sha256='000…0' 不等于在跑的那份副本的 sha256`）+ `test_09_oracle` 1 条红；
   改回后两模块转绿，且文件与备份**逐字节相同**（sha256 `4e1947f7d0997a6aeaf2562f4b18134721ed54c18754fec82ae7bcf4b0e76acc`）。
