# 15c: 散文 needle 第三批（§5.2）

**What to build:** 按 `audit-03-remaining.md` §5.2，只改下列模块里点到的 needle：默认删；needle 里带具体值的改判那个值。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc15c`（branch `test-cleanup/15c-needles`）
**Files:** `tests/test_37_refuse_ik_solved_keys.py`、`tests/test_40_ik_grab_gui.py`、`tests/test_40_ik_graph_from_model.py`、`tests/test_48_ingest_witnesses.py`、`tests/test_60_file_actions.py`、`tests/test_63_export_baked_vmd.py`、`tests/test_68_export_progress.py`、`tests/test_75_preroll.py`、`tests/test_80_asset_policy.py`、`tests/test_84_api_json_documents.py`、`tests/test_84b_packaged_api_doc.py`、`tests/test_97_mcp_skeleton.py`、`tests/test_99_mcp_kill.py`、`tests/test_flag_scope_sinks_into_operators.py`。其它文件禁止改。
**Depends on:** 无

- 只做 §5.2 表里这些模块的 `删` / `改`；`test_40_ik_grab_gui` 的 `"0 taken over frame(s)"` 改成读 `taken_over` 计数；`test_84` 的 `"2 TAB separated fields"` 改判两个字段名。
- 不删 rc / status / 具名格 / 注入标记。

**Acceptance:**
- [x] `mise run build` 后按文件 pattern 跑绿（-j 2；可分两趟）。
- [x] 至少一条改写反证（taken_over 计数或字段名）。
- [x] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。

## Readings

树：branch `test-cleanup/15c-needles`；先 `mise run build`（`build/mmdm.exe` exe-sha256 `058b634bb24f21f178b3f733a3f1b1debb6f0900a93540a25053cfd6f54094b2`），另建了一次 `mise run portable-build`（理由见「未决」第二条）。之后每趟都是 `mise run test --no-build -j 2 --pattern ...`。分两趟：轻组 9 个模块（test_37 / test_40_ik_graph_from_model / test_48 / test_75 / test_80 / test_84 / test_84b / test_97 / test_flag_scope），窗口组 5 个（test_40_ik_grab_gui / test_60 / test_63 / test_68 / test_99；后四个起真窗口）。

### 绿读数

| 趟 | 组 | 读数文件（`build/test-results/`） | 计数 |
|---|---|---|---|
| 1（未建便携版） | 轻 | `20261026T152457Z-pattern-j2` | cases=84 passed=67 skipped=17（17 条全是 test_84b，缺 `build/portable-build`） |
| 1 | 窗口 | `20261026T152624Z-pattern-j2` | cases=51 passed=51 skipped=0 |
| 2（建了便携版之后） | 轻 | `20261026T153503Z-pattern-j2` | cases=84 passed=84 skipped=0 |
| 3 | 轻 | `20261026T153914Z-pattern-j2` | cases=84 passed=84 skipped=0 |
| 2 | 窗口 | `20261026T153947Z-pattern-j2` | cases=51 passed=51 skipped=0 |
| 3 | 窗口 | `20261026T154045Z-pattern-j2` | cases=51 passed=51 skipped=0 |

### 改写与反证

反证是一次性的、不入库：`build/test-tmp/t15c-counterproof/counterproof.py`。做法是拿产品真实输出 / 真实 dump 的副本，跑与用例里同一套判据；不动产品源码。

| 判据 | 真读数 | 合法重写（仍绿） | 改读数（红里点名什么） |
|---|---|---|---|
| taken over 条数（test_40_ik_graph_from_model L119） | `ik_graph_from_model` rc=0，日志 `... 1 chain link(s), 0 taken over frame(s))` | 同一句换成 `0 taken over frames`：绿 | 换成 `2 taken over frame(s)`：红 `deriving is not editing: the log reports 2 frame(s) taken over`；把条数删掉只说 `no frame taken over`：红 `the derive log does not report how many frames were taken over` |
| 接管计数格（test_40_ik_grab_gui L258 / L301） | `gizmo_dump` ik-off rc=1，dump 顶层 `ik_graph_taken_over=0` | 同一份 dump 的其它格换了照样绿（判的是这一格） | 副本改成 1：红 `the refused frame was handed to the takeover table anyway (ik_graph_taken_over=1)` |
| 字段名（test_84_api_json_documents L70） | 短行目录（`action.quit\ten` + 真目录）的拒绝：`line 1: got 2 TAB separated fields (expected 3: key<TAB>lang<TAB>text), ...` | `line 1: got 2 fields (it has to have 3: key<TAB>lang<TAB>text), ...`：绿 | 只说条数不点名字 `line 1: got 2 TAB separated fields (expected 3)`：红 `the rejection does not name the field 'key'; ... 'lang'` |

### 删掉 / 改掉的行（逐条）

位置都是改前的行号。

| 模块 | 位置 | needle | 动作 | 还在判的 | 没了的那一面 / 重新立的条件 |
|---|---|---|---|---|---|
| test_37_refuse_ik_solved_keys | L283 | `fold this segment into PURE FK` | 删 | rc=1、拒绝点名的算符 / 骨 / 索引 / 帧 / IK 骨、`SWITCHED ON`、`WHAT TO DO`、`translate handle`、三个算符名（fk_to_ik / ik_takeover / collapse）、`Nothing was written`、不留产物、源文件 sha 未变 | 拒绝里「该走哪条路」那句话不判；重新立：拒绝把该走哪条路做成答案里的一格。 |
| test_40_ik_grab_gui | L258 | `NOTHING was written` | 改 | 同一份 dump 的 `ik_graph_taken_over == 0`，外加原有的 takeover_refused / takeover_ik_off / `SWITCHED OFF` / 骨名 / 帧号 / edit 未尝试 / 两份摘要 / 图字节不变 / undo depth 0 | 措辞不判；同一件真事（拒绝没写进接管表）改由产品自报的那个计数判。 |
| test_40_ik_grab_gui | L301 | 同上 | 改 | 同上（rotate 那一臂：`ik_graph_taken_over == 0` + `ROTATE handle` + 图字节不变 + edit 未写） | 同上。 |
| test_40_ik_graph_from_model | L119 | `0 taken over frame(s)` | 改 | 从日志里取 taken over 的条数比 0；同一件数在图里仍由 `takeover.count == 0` 判 | 那句措辞不判；「日志也说了有几帧被接管」这一面留住了值。 |
| test_48_ingest_witnesses | L176 / L187 / L253 | `disagrees with the bookkeeping` / `does not match` / `holds nothing but camera keys` | 删 | 三条红路径各自的 problems 非空 / 退出码非 0 / 不留产物 | 三句判词不判；重新立：拒绝把成因做成答案里的一格。 |
| test_60_file_actions | L457 | `startswith("session:")` | 删 | 同一行 `[STATUS]` 的 `path=` 那格等于夹具模型路径、`[STATE-JSON]` 的 has_model=True、rc=0 | 状态栏那半句前缀不判；「这个动作把会话状态写回状态栏」由 path= 那一格判。 |
| test_63_export_baked_vmd | L398 / L409 | `could not be read` / `NOT on disk at all` | 删 | 读回只调用一次、红里点名那条路径 | 成因措辞不判；重新立：读回把「读不成」做成答案里的一格。 |
| test_68_export_progress | L484 | `progress callback threw` | 删 | feedback_thrown=1、session_callback_errors>=1、产物 sha 等于 CLI、rc=0、没有 `[FAIL]` | 那句命名文字不判。 |
| test_68_export_progress | L578 | `left a product behind` | 删 | verdict 的 ok 为 False、why 里仍有 `ok=1` | 判据自己那句判词不判。 |
| test_75_preroll | L364 | `no recorded use here exceeds 250` | 删 | rc=1、自报步数与上限那两句、不写 manifest、正好在上限那一跑跑满 limit 步、limit-1 那跑绿 | 用例那句话不判。 |
| test_80_asset_policy | L114 | `why it does not skip like the other assets` | 删 | 每个模块 rc≠0、拒绝里点名取回 URL、没有一个模块拿缺资产跳过 | 那句解释不判。 |
| test_84_api_json_documents | L70 | `2 TAB separated fields` | 改 | 拒绝点名 `line 1`，且点名 key 与 lang 两个字段名 | 「2」这个计数不再钉；重新立的是「拒绝要说出期望的字段名，而不是只数格子」。 |
| test_84b_packaged_api_doc | L353 | `name the language` | 删 | 不点名语言照样抛 ValueError | 那句异常文字不判；重新立：异常带一个具名的原因码。 |
| test_97_mcp_skeleton | L387 | `no live host is publishing a control port` | 删 | rc=2、stdout 空、拒绝点名找过的端口文件路径、没有端口文件冒出来 | 那句判词不判。 |
| test_99_mcp_kill | L517 | `nothing was running` | 删 | rc=1、exit_code=1、refused=False、ok=false、control.killed=None、这次答复与真杀那次不是同一句 | 那句判词不判。 |
| test_flag_scope_sinks_into_operators | L102 | `no effect` | 删 | rc=0、EXC=FlagScopeError、EXIT_CODE=2、RESULT_OK=False、BASES 里有 RuntimeError、`[FAIL]` 抬头、点名旗子与前提、result.log 恰好是那一行 | 措辞不判。 |

### 未决 / 备注

- 票面把 `"0 taken over frame(s)"` 记在 `test_40_ik_grab_gui` 名下，那句实际在 `test_40_ik_graph_from_model` L119。两个文件都按票面「读 taken_over 计数」落了：日志那句改判条数，grab_gui 那两处 `NOTHING was written` 改判同一份 dump 的 `ik_graph_taken_over` 格。
- `test_84b_packaged_api_doc` 的 20 条在缺 `build/portable-build` 时整块跳过（第一趟 17 skip 全是它）。为了让它真跑，本票建了一次便携版（`mise run portable-build`，产物在 `build/portable-build`）；没跑全量档与自检档。
- 这些模块里 §5.2 表没有点到的其它措辞仍在判（例如 test_60 L445 的 `startswith("failed:")` 与 L448 的 `does not exist`、test_40_ik_grab_gui L259 的 `SWITCHED OFF`、L300 的 `ROTATE handle`），本票不动。
- 每个模块的 docstring 加了一行 tombstone（票 15c），只记删 / 改了什么与重新立的条件。

