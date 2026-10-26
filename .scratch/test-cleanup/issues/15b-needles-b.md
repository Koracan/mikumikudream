# 15b: 散文 needle 第二批（§5.2）

**What to build:** 按 `audit-03-remaining.md` §5.2，只改下列模块里点到的 needle：默认删；needle 里带具体值的改判那个值。

**Status:** done（分支 `test-cleanup/15b-needles`；读数与删除理由见 `## Readings`）
**Type:** task
**Worktree:** `.dsh/wt/tc15b`（branch `test-cleanup/15b-needles`）
**Files:** `tests/test_186_the_probe_takes_a_script.py`、`tests/test_18_keyframing_loop.py`、`tests/test_190_the_row_model_reads_the_disk.py`、`tests/test_191_the_structure_view_selects_only.py`、`tests/test_19_vertex_oracle_samples.py`、`tests/test_28_clean_ik_truth_ingest.py`、`tests/test_20_project_file.py`、`tests/test_232_a_spec_writes_the_first_sample.py`、`tests/test_235_the_channel_discipline_moves_to_authoring_time.py`、`tests/test_27_invalid_params_exit_code.py`、`tests/test_13_gui_shell.py`、`tests/test_28_gui_screenshot.py`、`tests/test_29_tda_miku_full_character.py`、`tests/test_42_ik_chain_matches_real_mmd.py`、`tests/test_43_near_reach_motion.py`。其它文件禁止改。
**Depends on:** 无

- 只做 §5.2 表里这些模块的 `删` / `改`；`test_29` / `test_42` / `test_43` 的见证判词删，rc/具名格留；`test_235` 的 `"3 spec(s) read from"` 改判 spec 计数。
- 不删 rc / status / 具名格 / 注入标记。

**Acceptance:**
- [x] `mise run build` 后按文件 pattern 跑绿（-j 2；分两趟）。
- [x] 至少一条改写反证（spec 计数）。
- [x] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。

## Readings

### 绿读数

- `mise run build` -> rc 0，`build/mmdm.exe` sha256 `873d61afb29ddcaa4a0cf5b1939d09d99cc27de298641200da625ecc93a9751c`（下面每一趟都用这同一份 exe，树 `5ab54d16` + 本票改动）。
- 一趟 A（`test_186*`、`test_18_keyframing*`、`test_190*`、`test_191*`、`test_19_vertex_oracle_samples*`、`test_28_clean_ik*`、`test_20_project_file*`）：`20261026T151739Z-pattern-j2` -> `cases=49 passed=49 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 一趟 B（`test_232*`、`test_235*`、`test_27_invalid_params*`、`test_13_gui_shell*`、`test_28_gui_screenshot*`、`test_29_tda_miku*`、`test_42*`、`test_43*`）：`20261026T151828Z-pattern-j2` -> `cases=59 passed=59 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 反证之后 `test_235*` 单练回绿：`20261026T151916Z-pattern-j2` -> `cases=9 passed=9 => green`。
- 两趟合计 108 条用例；没有跑全量档，也没有跑自检档。
- 提交之后（树 `3c08dd22`，两趟的头部都是 `dirty=no`）同样两趟各跑一遍：`20261026T152117Z-pattern-j2` -> `cases=49 passed=49 => green`；`20261026T152226Z-pattern-j2` -> `cases=59 passed=59 => green`。exe 仍是 `873d61af…9751c`。

### 删了什么、留下的那一面

| 模块 | needle | 留下的那一面 |
|---|---|---|
| test_186 | L140 `"nothing was done"`、L143 `"no inline source"` | rc=2、拒绝点名那条路径、stdout 里没有 `[STEP]` |
| test_18_keyframing_loop | L285 `"correct verdict = miss"` | rc=1、注入标记 `MMDM_GIZMO_HIT_NEAREST`、`violation` 非空 |
| test_18_keyframing_loop | L378 `"data-path operator"` | rc=2、`keypose` 与 `gizmo_dump` 两个具名面 |
| test_190_row_model | L307 `morph_note` 与 L311 `empty_reason` 里的 `"no morph evaluation support"` | `morph_evaluation_supported is False`、morph 行存在 |
| test_191 | L232 同一句 | `refused is True` |
| test_19_vertex_oracle_samples | L95 `"does not match"` | `len(problems) == 1` |
| test_28_clean_ik_truth_ingest | L205 `"does not match"` | `problems` 非空 |
| test_20_project_file | L416 `"contradicts itself"` | rc 非零、拒绝点名 `ik_graph.<field>` |
| test_232 | L254 / L274 / L276 / L316 四条读数措辞 | 三次跑的 rc（0 / 1 / 1）、盘上字节不变、拒绝点名默认 spec 目录 |
| test_235 | L183 `"stop reading every segment behind it"` | 文件:行: 那一句拒绝、失败后输出目录空 |
| test_27_invalid_params | L334 `"unknown operator"` | rc=2 |
| test_13_gui_shell | L274 `"unknown operator"` | rc 非零、点名那条算子 |
| test_28_gui_screenshot | L596 `"cannot write"` | rc=1、点名那个路径、不留半个产物 |
| test_29_tda_miku | L74 `"explicitly given but not there"` | 下载地址、`MMDM_TDA_DIR` |
| test_42 | L256 `"is not there"` | 抛 `AssertionError` |
| test_43 | L365 `"the camera segment is not empty"` | `problems` 非空、注入前置（相机段非空） |

两条用例名跟着改了（名字里的 `by name` 那一半已经不在判据里）：test_27 的 `test_an_unknown_operator_name_for_help_is_refused_by_name` -> `..._is_refused`；test_42 的 `test_a_missing_capture_is_red_by_name` -> `test_a_missing_capture_is_red`。每个模块的 docstring 末尾加了一行票 15b 的 tombstone（删了哪一面、重新立的条件）。

### 哪一面覆盖没了、重新立的条件

- 这一批删掉的全是措辞面：拒绝 / 判词说了哪句话、答案里那一格填的是哪句散文。删了以后，"产品在这一点上说得出为什么"不再被判；rc、`refused` / `morph_evaluation_supported` / `violation` 这些具名格、盘上的字节与注入标记都留着。
- 重新立的条件（逐族）：产品把成因 / 判词做成答案里的一格机读 code（例如拒绝带 `code`、行模型的行带 `empty_reason_code`、loader 与 provenance 的问题带结构化的 `{path, want, got}`）——那时判那个格的值，不判句子。test_190 那一处另有一条：今天已不判"每条 morph 行的 `empty_reason` 都说得出为什么空"，只剩"有 morph 行、且这一层自报没有求值支持"。
- test_232 的四条读数今天没有替代面：不覆盖那次跑的读数与盘上字节由 rc 与字节读者判，"这条规格写的字节已经在盘上"这件事只剩"第二次跑 rc=0 且字节没变"。

### 改写与反证

改写只有一处：test_235 `test_the_three_controls_are_green_and_each_writes_its_motion`。`assertIn("3 spec(s) read from", log)` 改成从读数里取条数、与声明表里的份数比：

```python
read_counts = re.findall(r"(\d+) spec\(s\) read from", self.log)
self.assertTrue(read_counts, ...)
self.assertEqual(int(read_counts[-1]), len(DECLARED), ...)
```

期望值来自本模块自己手抄的 `DECLARED`（三份规格），不是产品自报的数。

- 反证一（判据侧期望值改坏）：把期望改成 `len(DECLARED) + 1` 单练 `test_235*` -> `20261026T151854Z-pattern-j2` 红：`AssertionError: 3 != 4 : the reading counted 3 specs, the committed spec dir holds 3`；还原后 `20261026T151916Z-pattern-j2` 绿（9/9）。
- 反证二（产品侧输入副本，产品源码没动）：把 `fixtures/specs` 里的两份规格复制进 `build/test-tmp/t235-counter-proof/specs`（少一份），对同一份 exe 跑 `generate_fixtures --spec-dir <副本> --output-dir <空目录>` -> rc 0，产品自报 `2 spec(s) read from`；同一条判据 `expected 3 / got 2` 会红。也就是说这条判据咬的是产品真的读了几份规格，不是那句话的拼法。
- 删掉的那些没有产品级反证可打：期望值只能是那句话本身，产品换一种同样正确的写法就红——这正是它们被删的理由。

### 未决

- test_18 的 `assertIn("keypose", ...)`、`assertIn("gizmo_dump", ...)` 与 test_232 的 `unknown field "difuse"` 那一句（文件、行号与字段名）没动：它们点的是入口名 / 文件与行号这类产品承诺里的标识符，不在 §5.2 的 needle 表里。
- 本票没有全量档读数：按票面只跑两趟窄跑 + 一次单模块；全量档留给收尾票。
