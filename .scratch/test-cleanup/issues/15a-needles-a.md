# 15a: 散文 needle 第一批（§5.2）

**What to build:** 按 `audit-03-remaining.md` §5.2，只改下列模块里点到的 needle：默认删；needle 里带具体值的改判那个值。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc15a`（branch `test-cleanup/15a-needles`）
**Files:** `tests/test_04c_camera.py`、`tests/test_05_instance_transform.py`、`tests/test_08_h2.py`、`tests/test_08b_fk_to_ik_snapshot.py`、`tests/test_107_nothing_replays_unless_someone_names_it.py`、`tests/test_11_cli_closure.py`、`tests/test_11_rest_vs_pose.py`、`tests/test_130_quit_with_save_prompt.py`、`tests/test_133_the_first_windowless_host.py`、`tests/test_141_a_run_keeps_no_window.py`、`tests/test_141_the_flag_matrix_of_the_plain_commands.py`、`tests/test_15_timeline.py`、`tests/test_16_selection.py`、`tests/test_178_the_camera_move_does_not_skin.py`、`tests/test_17_undo.py`。其它文件禁止改。
**Depends on:** 无

- 只做 §5.2 表里这些模块的 `删` / `改`；§5.2 里这些模块的 `留`（`test_c3_append_translate` 的值）不在本票。
- 删的是措辞 / 判据自己的话；改写的是带值的 needle（如 `"0 camera keyframes"`、`"[driver] operator=... ok=True"`、`"[FAIL] question ..."`、`"skin count"/"batch digest"`）——改成读具名格或值。
- 不删 rc / status / 具名格 / 注入标记。

**Acceptance:**
- [x] `mise run build` 后按文件 pattern 跑绿（-j 2；可分两趟）。
- [x] 至少两条改写反证（计数 / 两格名）；删的行在票里逐条列出。
- [x] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。

## Readings

树：branch `test-cleanup/15a-needles`，先 `mise run build`（`build/mmdm.exe` exe-sha256 `69c0e319585ce9c8283c30dce26fdc0ae1efb894b711ae78f5c59d5cd4af1bba`），之后每趟都是 `mise run test --no-build -j 2 --pattern ...`。轻的一组 = 9 个不开窗口的模块，窗口组 = 6 个开真窗口的模块（含 test_107 / test_130 / test_133 / test_141_a_run / test_16 / test_178）。

### 绿读数（每档三趟，加一趟定稿）

| 趟 | 组 | 读数文件（`build/test-results/`） | 计数 |
|---|---|---|---|
| 1 | 轻 | `20261026T150234Z-pattern-j2` | cases=87 passed=87 |
| 1 | 窗口 | `20261026T150343Z-pattern-j2` | cases=100 passed=99 failed=1（test_178，见下） |
| 2 | 轻 | `20261026T150618Z-pattern-j2` | cases=87 passed=87 |
| 2 | 窗口 | `20261026T150722Z-pattern-j2` | cases=100 passed=100 |
| 3 | 轻 | `20261026T150826Z-pattern-j2` | cases=87 passed=87 |
| 3 | 窗口 | `20261026T150927Z-pattern-j2` | cases=100 passed=100 |
| 定稿（tombstone 之后） | 轻 | `20261026T151359Z-pattern-j2` | cases=87 passed=87 |
| 定稿（tombstone 之后） | 窗口 | `20261026T151505Z-pattern-j2` | cases=100 passed=100 |
| test_141_the_flag_matrix 单跑 | — | `20261026T151219Z-pattern-j2` | cases=9 passed=9 |
| test_178 单跑 | — | `20261026T150510Z-pattern-j2` | cases=5 passed=5 |

第一趟窗口组的红是这次改写自己打出来的，记在这里：test_178 的反证原想判"这一拍没传顶点字节"，实际读数 `uploaded_vertex_bytes=768`——帧换了，整条流照旧上传，被跳过的只有蒙皮。改判 `skin_count=0` 与"这一拍的 `conclusion_batch_sha256` 仍是换帧那一份"之后转绿。

### 改写与反证

反证脚本是一次性的、不入库：`build/test-tmp/t15a-counterproof/counterproof.py`。做法是改捕获读数——拿产品真实输出 / 真实清单，再把副本里的那一格改掉，跑与用例里同一套判据。

| 判据 | 真读数 | 改读数 | 结果 |
|---|---|---|---|
| 相机条数（test_04c_camera） | `camera_dump` rc=1，拒绝里 `0 camera keyframes`，同一份 VMD 头 `camera_count=0` | 把 0 改成 3 / 把句子换成 `no camera keys` | 绿 / 红（`the refusal reports 3 camera keyframes while the file carries 0`）/ 红（`does not say how many`） |
| 前端两格（test_11_cli_closure） | 真 collapse 前端打出 `[driver] operator=collapse ok=True log_lines=13` | `operator=bake` / `ok=False` | 绿 / 红 / 红 |
| 区间两端（test_107） | `timeline_dump --end 5 --scrub 6` 的拒绝：`not in [start, end] = [0, 5]` | 高端改成 3 / 去掉 `= [0, 5]` | 绿 / 红（`ends before 5 (reads 3)`）/ 红（`does not name the two ends`） |
| 物理那一格（test_141_the_flag_matrix） | `bake --physics off` 清单里 `operators[0].params.physics="off"` | 换成一次 `--physics on` 的清单 | 绿 / 红（`the manifest records physics 'on', wanted 'off'`） |

### 删掉 / 改掉的行（逐条）

位置都是改前的行号。

| 模块 | 位置 | needle | 动作 | 还在判的 | 没了的那一面 / 重新立的条件 |
|---|---|---|---|---|---|
| test_04c_camera | L439 | `0 camera keyframes` | 改 | rc=1、不留产物 | 整句改判条数：从 VMD 头读 `camera_count` 与拒绝自报的条数比（读侧 vmd_layout / 写侧产品）。 |
| test_05_instance_transform | L118 | `non-uniform scale` | 删 | rc≠0、`[FAIL]`、`scale (1, 1, 2)`、不留产物 | 成因词不判；重新立：拒绝给出具名的 code 格。 |
| test_05_instance_transform | L202 | `[OK] rest data unchanged` | 删 | rc=0、rest 的四格（snapshot_changed / file_changed / 两个 max_abs_diff） | 见证的检查名不判；四格已经说出同一件事。 |
| test_08_h2 | L149 | `assertNotIn("not executed")` | 删 | `h2.status`、`executed`、`synthetic`、`assertNotIn("NOT_EXECUTED")` | 报告里"没有那句话"这一面没了；重新立：产品把 NOT_EXECUTED 的枚举值进清单（清单里那一格仍在判）。 |
| test_08_h2 | L205 | `exit code policy: H1 and H2` | 删 | rc=1、`h2.status=NOT_EXECUTED`、`ok=False` | 政策那句话不判；重新立：政策进清单的一格。 |
| test_08_h2 | L206 | `not executed`（报告文字） | 删 | 同上 | "报告说清了为什么红"这一面没了；重新立：报告给 `not_executed_reason` 一类具名格。 |
| test_08b_fk_to_ik_snapshot | L714 | `was removed` | 删 | rc≠0、盘上没有产物、没有 `.partial` | 拒绝的成因不判；重新立：拒绝给出具名的 code 格。 |
| test_11_rest_vs_pose | L175 | `[FAIL] repeat(fresh stepper, bit-identical)` | 删 | rc≠0、`differing > 0`、`ok=False` | 见证的检查名不判。 |
| test_11_rest_vs_pose | L182 | `[FAIL] rest data unchanged` | 删 | rc≠0、`rest.changed == rest.bones`、`rest.max_abs_diff == 1.0` | 同上。 |
| test_11_rest_vs_pose | L185 | `[FAIL] skin() bind snapshot equals the live rest data` | 删 | `bind_snapshot.max_vertex_delta > 0` | 同上；重新立：见证把检查名做成答案里的格子。 |
| test_130_quit_with_save_prompt | L572 | `[FAIL] question (Save before quitting?)` | 改 | 从 `[FAIL]` 行里取检查名、只要求是 `question`；rc=0、那一行 `[FAIL] window op 4`、问句队列缺失与两条驱动路径的那几句 needle、QUIT 读数 | 句子的措辞不判（"Save before quitting?" 这句话本身不再钉）。 |
| test_133_the_first_windowless_host | L838 | `nothing was done` | 删 | rc=2、stdout 空、stderr 里点名旗子 / 值 / 找过的候选 | 共享的 refusal helper 少判一句措辞；它的所有调用者都还在判 rc=2 与 stdout 空。 |
| test_141_a_run_keeps_no_window | L184 | `no request op named` | 删 | `refused=True`、`exit_code=2`、拒绝里点名那个算子、拒绝里报出 status 的 served 名单 | "它是被拒而不是空值"这一面由 `refused` / `exit_code` 判；成因句不判。 |
| test_141_a_run_keeps_no_window | L459 | `outside the driven range` | 删 | rc=1 | 这句拒绝的成因不判；同一族里另外两条（`--inject_input_change 'bogus' is not one of ...`、`--inject_input_frame needs --inject_input_change`）本票不动，仍在判。 |
| test_141_a_run_keeps_no_window | L465 | `were both given` | 删 | rc=1 | 同上。 |
| test_141_the_flag_matrix | L77 | `no effect` | 删 | rc=2、拒绝点名那个旗子、点名它要什么、不留产物 | 措辞不判。 |
| test_141_the_flag_matrix | L151 | `physics off` | 改 | rc=0，且 `manifest.json` 的 `operators[0].params.physics == "off"` | 偏离审计表：审计写"删"，但产品本来就自报这一格（`bake_operator.cpp:1278`），按 spec §5"能用产品已声明的读数重判"改成读那一格；只把措辞换成同样正确的写法时仍绿。 |
| test_15_timeline | L363 | `edit data` | 删 | rc=1、`edit_unchanged=False`、两份摘要不同、`edit_records_after=1`、`wrote_edit` 的帧是 2 | 措辞不判。 |
| test_15_timeline | L367-368 | 回到第 2 帧数值不同那句 | 删 | `frame_mismatch` 至少一条 | 那句判词不判；`frame_mismatch` 这一格仍在判。 |
| test_15_timeline | L378 | `the frame cache handed back the data of ANOTHER frame` | 删 | rc=1、`cache_mismatch`、两份摘要相等、注入标记那行 | 同上。 |
| test_15_timeline | L424 | `is not in [start, end]` | 删 | rc=1 | 区间端点那一面在本模块不再判；同一句拒绝的端点值现在由 test_107 判（本票改的那一条），这里不重立。 |
| test_16_selection | L314 | `correct verdict` | 删 | rc=1、答案点名 `MMDM_PICK_IGNORE_MARKER` | 判据自己的话（"判对了"）不判；命中与否由 rc 与具名格判。 |
| test_16_selection | L324 | `correct verdict` | 删 | rc=1、答案点名 `MMDM_PICK_NEAREST_BONE` | 同上。 |
| test_16_selection | L521 | `is NOT the same result` | 删 | rc=1、答案里有 `transform_sha256` | 措辞不判。 |
| test_16_selection | L585 | `interactive entry`（算子日志） | 删 | 写回那一组格（attempted / operator=motion_set_key / operator_found / status / ok / wrote_edit / changed / product_bytes / product_sha256 / product_error）、不绕过、栈不脏 | "这次写回走的是交互入口而不是 CLI 那条路"这一面没了；重新立的条件：产品给一格写明写回走的入口（今天只有日志里那句话）。 |
| test_178_the_camera_move_does_not_skin | L245 / L246 | `skin count` / `batch digest` | 改 | 反证仍要红，另外直接读两格：`skin_count=0`、`conclusion_batch_sha256` 仍是换帧那一份 | 判据自己的判词不判。 |
| test_17_undo | L431 | `the scrub WROTE EDIT DATA` | 删 | rc=1、`edit_unchanged=False`、`undo_depth=0`、`undo_record_calls=0` | 判词不判；重新立：那条判据给具名的 code 格。 |
| test_17_undo | L542 | `there is nothing to ` | 删 | rc=1、`ok=False`、depth / cursor / top 都是空 | 同上。 |

### 未决 / 备注

- test_141_the_flag_matrix 的 L151 由"删"改成"读清单里的 physics 格"（理由见上表）。若审计口径要严格照表删，把那条 `assertEqual(said.get("physics"), "off")` 去掉即可。
- test_15_timeline L424 与 test_107 的越界拒绝是同一句产品文案；端点值只在 test_107 判（本票改的那条）。要在 test_15 重立，必须先让那句文案里的两个端点来自可以说清的上游（今天只有产品自报）。
- 每个模块的 docstring 都加了一行 tombstone（票 15a），只记删/改了什么与重新立的条件。
- 本票只跑了上面那些 pattern，没有跑快档与全量档；窗口那几组的绿只是本机这四趟的读数。
- 反证脚本在 `build/test-tmp/` 下，不入库。
