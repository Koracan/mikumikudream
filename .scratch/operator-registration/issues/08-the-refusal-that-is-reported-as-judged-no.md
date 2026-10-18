# 08: 一次拒绝被报成"判定否"（文本说 refusing，答案那一格却说 judged no）

**What to build:** 把 12 处"这条路不收这个参数"的拒绝从算子的实现里搬进**它自己的 `flag_scope_error`**（文本
**逐字不变**），于是它们走"拒绝"那一档：`OperatorResult::refused = true`、退出码 2。同一票把这些参数的
`ways` 写成诚实的"它本来的那几条路"（12 处 + `dump_bones` 那六个已经在票 05 落地 + `motion_restore_record`
那三个要一并定下来怎么表达"哪条路都不履行"）。两者必须同一票落地：只搬声明不搬拒绝 = "声明说只有一条路、
而另一条路上没人拒它"（那就是收下不动）；只搬拒绝不改声明 = 声明继续说"两条路都收",而框架那一句永远不响。

**Why:** 这 12 处今天用的是 `fail()` / `fail_quiet()`：

```cpp
OperatorResult fail(const std::string& message) {
    OperatorResult result;
    result.ok = false;                                        // 判定否
    result.log.push_back(log_line(LogLevel::Fail, message));
    return result;                                            // refused 留在 false
}
```

于是答案读起来是"跑了但判定否"（rc=1），而它那一行文本的第一句是 "… is not accepted by the interactive
entry"、最后一句是 "refusing instead"、"so the file you named would be silently ignored"。**同一份答案里两格
在说反话**：它一个字节都没做，而答案说"跑了"。ADR-0024 那四值闭集里"拒绝 = 什么都没做 = 2"就是这一段。

票 05 只能把它写成"已知缺口"而不能顺手改：那一票的硬条件是**拒绝文本逐字节不变**，spec 还写着**退出码也
不变** —— 一次重构不许捎带改退出码，所以那一票选了 C（声明乐观、行为零变化），把这个缺口记成这张票。
它同时是票 05 那个"声明乐观"缺口的收口：诚实声明只有在"拒绝先于框架那句"时才不改变用户看得见的东西。

顺带一条同形状的观察（不在这张票的理由里，但同一处）：
`motion_restore_record` 的 `--model` / `--motion` / `--output` 在它**唯一**那条路上也是这样报的 —— 那三个
名字要不要留在参数表里（这套位说不出来"哪条路都不履行"），在这张票里一起定。

**Blocked by:** 无（本 feature 之外：01-07 的 frontier 不含它）。但落地时它会让机读出口里"参数的适用域"
那一格的值变化（`both` → 一条路），所以**排在 07 之后、与下一次涨号一起走** —— 名字、数字、身份可以改，
但要带版本。

**Status:** landed（落地：分支 `fix/refusal-reported-as-judged-no` 上的**一笔**提交 `676f9184`，从 main `caecdf62` 拉出。票面这一行是在 `git commit --amend` 里补的，所以这一笔最终的 sha 以 `git log -1` 为准（`676f9184` 是补这一行之前的那一次 amend）；集成后 main 上那一笔的 sha 由 tech lead 的合并给出 —— 本仓的票面记的是 main 上那一笔，自指的 sha 写不出来）

- [x] 12 处拒绝搬进各自的 `flag_scope_error`：文本逐字不变（整句从实现里搬过去，标点/大小写/空格一个字节没改）
  - `ik_takeover` `model` / `bindings` / `motion` / `frames` / `goal`（交互那条路）
  - `ik_takeover` `chain`（execute 那条路）
  - `motion_set_key` 与 `motion_delete_key` 的 `model` / `motion` / `output`（交互那条路）
  - 落地形态：`ik_takeover_flag_scope_error` / `motion_set_key_flag_scope_error`（值的组合那一条之后接上）/
    `motion_delete_key_flag_scope_error` / `motion_restore_record_flag_scope_error`（后者是这条票顺带定下来的
    那三个名字，见下一条）；三处共用一个 `not_accepted_by_the_interactive_entry(op, params)`，句子只有一份
- [x] 这 15 处的答案 `refused = true`、退出码 2；而"什么都没做"仍然成立（会话一格没动、盘上不留半个产物）
- [x] 这 15 个参数的 `ways` 写成诚实值（`kWayExecute` 或 `kWayInvoke`）；`motion_restore_record` 那三个
      文件参数用**新的一位 `kWaysNowhere`**（"哪条路都不履行"，与"这一格没写"那个哨兵分得开），
      机读出口报 `[]`；名字**留在**参数表里（删掉会把它换成"没有这个参数"，那是另一次措辞变化）
- [x] 判据按事实改（判的还是同一件事，只是今天被判的那个码是错的）：见下面"判据"一节
- [x] 机读出口里参数适用域那一格的值变了 ⇒ 与 `mmdm.api` 的涨号一起交付（`/6` → `/7`）
- [x] 反证：把某一处搬回去（改回 `fail()`）⇒ 该判据红并点名；把某个参数的 `ways` 改回两条路 ⇒
      那条"声明与实际不一致"的判据红并点名（两条原文见下）

## Comments

### 一句话

那 15 处"这条路不收这个参数"的拒绝从**实现**搬进了各自的**路的规则**（句子逐字节不变），于是它们从
"跑了但判定否"（rc=1）变成"拒绝"（rc=2）；同一票把这 15 个参数的 `ways` 写成诚实的，`motion_restore_record`
那三个文件参数用新的一位 `kWaysNowhere` 报成 `[]`；`mmdm.api` 因此从 `/6` 涨到 `/7`（`mmdm.control`
**不涨**）。除这 15 处的码与那一格的值之外，一个字节都没动：445 份冻结读数里只有 `api-json.out` 一份不同，
而它的 diff 只有 5 块（schema + 4 条算子的参数表）。

### 15 处：清单与那句原文（逐字搬，一个字节没改）

| # | 算子 | 参数 | 哪条路上拒 | 那一句（原文；`<>` 是真被替换掉的那两处） |
|---|---|---|---|---|
| 1 | `ik_takeover` | `model` | invoke | `ik_takeover: --model is not accepted by the interactive entry: the model, the motion and the constraint graph come from the SESSION (the graph is the session's own object -- ADR-0011's addendum says the session holds it, not the Scene and not the seam), and the product is the host's to save. The file you named would be silently ignored, so this refuses instead` |
| 2 | `ik_takeover` | `bindings` | invoke | 同上，`--bindings` |
| 3 | `ik_takeover` | `motion` | invoke | 同上，`--motion` |
| 4 | `ik_takeover` | `goal` | invoke | `ik_takeover: --goal is not accepted by the interactive entry, and that is the point of the channel: the goal point already lives in the IK bone's OWN key (MMD's own semantics: the target IS the world position of that bone), so a second copy in the request would be a second source of truth. Key the IK bone (motion_set_key on it) and take the frame over here; the mark this entry writes is the snapshot semantics (collapse takes the goal from that frame's own pose)` |
| 5 | `ik_takeover` | `frames` | invoke | `ik_takeover: --frames is not accepted by the interactive entry: one grab is ONE frame (the gesture's granularity is the frame the user is on). Range/whole-motion takeovers go through the headless entry, which owns the file` |
| 6 | `ik_takeover` | `chain` | execute | `ik_takeover: --chain belongs to the INTERACTIVE entry (one grabbed IK bone on one frame). The headless entry takes frames over for the WHOLE graph (which is what makes 'carry every intersecting constraint' a construction property); naming one chain here would be silently ignored, so this refuses instead` |
| 7 | `motion_set_key` | `model` | invoke | `motion_set_key: --model is not accepted by the interactive entry: the scene comes from the session and the product is the host's to save, so the file you named would be silently ignored -- refusing instead` |
| 8 | `motion_set_key` | `motion` | invoke | 同上，`--motion` |
| 9 | `motion_set_key` | `output` | invoke | 同上，`--output` |
| 10 | `motion_delete_key` | `model` | invoke | `motion_delete_key: --model is not accepted by the interactive entry: ...`（同一句，算子名与参数名替换） |
| 11 | `motion_delete_key` | `motion` | invoke | 同上，`--motion` |
| 12 | `motion_delete_key` | `output` | invoke | 同上，`--output` |
| 13 | `motion_restore_record` | `model` | invoke | `motion_restore_record: --model is not accepted by the interactive entry: the scene comes from the session and the product is the host's to save, so the file you named would be silently ignored -- refusing instead` |
| 14 | `motion_restore_record` | `motion` | invoke | 同上，`--motion` |
| 15 | `motion_restore_record` | `output` | invoke | 同上，`--output` |

1-12 是票面那 12 处；13-15 是本票顺带定下来的那三个（`motion_restore_record` 只有交互一条路，而那三个名字在
那条路上也被它自己按名拒）。**句子里那两处替换点**（`--<参数名>` 与 `<算子名>`）从前也是拼出来的（循环里的
`key`、以及 `bone_key_edit_operator_name(kind)`），搬过去之后仍然是同一处拼接，所以逐字节比的是**拼完那一行**。

一处事实（票面没写、动手时量到的）：实现里那个循环的第四个名字是 `output`，而 `ik_takeover` 的参数表里
**没有** `output` ⇒ 那一格从来不可达（`--output` 在参数表那一关就被拒成 `InvalidParams`，判据
`ik_takeover_probe` 里那条 `an undeclared flag is refused by the parameter table by name` 判的就是它）。
所以 `ik_takeover` 是 5 处而不是 6 处，搬过去的规则里也没有 `output` 这一格。

### 文本矩阵：改之前 / 改之后，逐字节

口径：交互那条路走**既有的窗口脚本入口**（`mmdm_gui.exe python --script …` 里的 `mmdm.invoke_operator`，
一个真会话：模型 + 动作 + 约束图），执行那条路走**命令行**（`mmdm.exe ik_takeover --chain …`）。
"改之前"那一份取自**动手前的同一个二进制**（首次 `mise run build` 之后、改任何一个字节之前）。
每一格读的是那一行 `[FAIL] …`（`exc.result['log']`，就是命令行印在 stderr 上的同一行）。

| # | 调用 | 那一行文本 | 类 / 码：改之前 → 改之后 |
|---|---|---|---|
| 1 | `invoke ik_takeover --model` | 逐字节相同 | `RuntimeError`（无 `exit_code`；进程码 1）→ `FlagScopeError`（`exit_code=2`） |
| 2 | `invoke ik_takeover --bindings` | 逐字节相同 | 同上 |
| 3 | `invoke ik_takeover --motion` | 逐字节相同 | 同上 |
| 4 | `invoke ik_takeover --frames` | 逐字节相同 | 同上 |
| 5 | `invoke ik_takeover --goal` | 逐字节相同 | 同上 |
| 6 | `ik_takeover --chain …`（命令行） | stderr 那行逐字节相同（stdout 见下面那一段） | rc=1 → rc=2 |
| 7 | `invoke motion_set_key --model` | 逐字节相同 | `RuntimeError` → `FlagScopeError`（2） |
| 8 | `invoke motion_set_key --motion` | 逐字节相同 | 同上 |
| 9 | `invoke motion_set_key --output` | 逐字节相同 | 同上 |
| 10 | `invoke motion_delete_key --model` | 逐字节相同 | 同上 |
| 11 | `invoke motion_delete_key --motion` | 逐字节相同 | 同上 |
| 12 | `invoke motion_delete_key --output` | 逐字节相同 | 同上 |
| 13 | `invoke motion_restore_record --model` | 逐字节相同 | 同上 |
| 14 | `invoke motion_restore_record --motion` | 逐字节相同 | 同上 |
| 15 | `invoke motion_restore_record --output` | 逐字节相同 | 同上 |

**结论：15/15 的文本逐字节相同**（把两份读数按那一行原文逐字比：`text identical: 14 of 14` 那 14 格 +
命令行那一行的 stderr 比出来 `CLI stderr identical: true`）；`LEFT_BEHIND` 在两臂上都是 `false`
（`model` / `motion` / `output` / `bindings` 四个路径都不存在：被拒的那一跑一个字节都没留）。

一处**必须说明的差别**（不是文本、是**流**）：`ik_takeover --chain …` 那一跑里，改之前那句话**同时**出现在
stdout 与 stderr 上（实现里的 `fail()` 先往 `std::cerr` 写一份，随后命令行又把"跑了但判定否"的答案写到
stdout —— rc=1 那一档两个流都写）；改之后它**只**出现在 stderr 上（拒绝那一档从不上 stdout，见
`src/cli/main.cpp` 里 `if (result.refused)` 那一条）。stdout 因此从"那一行"变成空串。这是"拒绝与判定否
分得开"本身的样子，不是措辞变化：**stderr 那一行逐字节相同**，而 stdout 上少掉的正是"跑了"那一句话。

### 码 1 → 2 的清单（本票的目的）

| # | 调用 | 改之前 | 改之后 |
|---|---|---|---|
| 1-5 | `invoke ik_takeover` + `--model` / `--bindings` / `--motion` / `--frames` / `--goal` | rc=1（`ok=false`、`refused=false`） | rc=2（`refused=true`） |
| 6 | `ik_takeover --chain …`（命令行） | rc=1，stdout+stderr 各一行 | rc=2，stderr 一行 |
| 7-9 | `invoke motion_set_key` + `--model` / `--motion` / `--output` | rc=1 | rc=2 |
| 10-12 | `invoke motion_delete_key` + `--model` / `--motion` / `--output` | rc=1 | rc=2 |
| 13-15 | `invoke motion_restore_record` + `--model` / `--motion` / `--output`（票面顺带那三处） | rc=1 | rc=2 |

### `[]` 的口径（"哪条路都不履行"）

`src/operators/registry.h` 多了一位 `kWaysNowhere = 1u << 3`，与"这一格没写"那个哨兵（`kWaysNotWritten = 0`）
**分得开**：后者是安装期要解读的东西（没有交互路的算子被填成它自己那几条路，有交互路的算子则必须写出来），
前者是一个**结论**，安装期原样留着，机读出口把它渲染成空数组。读它的人看到的是"没有哪条路收它"，
而不是"两条路都收"（`/6` 上那三条写的就是后者，那正是这一版修掉的缺陷），也不是"这个参数不在表里"
（它在表里，点名它会得到那一句具名拒绝）。`motion_restore_record` 的 `model` / `motion` / `output`
是这一版的三个 `[]` 格。

### 判据：改了哪些（`git grep` 的清单）

| 判据 | 改法 | 为什么 |
|---|---|---|
| `tests/test_32_invoke_identity.cpp` 的 `invoke refuses --output instead of silently ignoring it` | 期望从 `Ran && !ok` 改成 `FlagScopeRefused && refused && exit_code_for(...) == 2` | 票面点名的那一条：判的还是"有没有按名拒"，只是那个码从前判错了 |
| `tests/test_32_invoke_identity.cpp` 新增 `refused_here_and_not_declared_here(...)`（15 处 + 1 条"都没动"） | 一次调用同时读**两半**：路的规则按名拒它（`FlagScopeRefused`、`refused`、rc=2）**且**声明那一格不写着这条路 | 这是"声明与实际不一致"那条判据（反证②的归属地）：它由行为与声明对账，所以 `ways` 改回 `both` 与"搬回 `fail()`"各自红 |
| `tests/test_32_invoke_identity.py` 的 `EXPECTED_CHECKS` | 44 → 60 | 上面那 16 条检查；`tests/test_83_operator_declarations.py` 的 `UNIT_CHECKS` 同源同改 |
| `src/eval/ik_takeover_probe_operator.cpp` 那组状态判据 | `Ran && !ok` → `FlagScopeRefused && !refused.ok && refused.refused`（`--goal` 一条、`{model, motion, bindings, frames}` 四条、`--chain` 一条） | 票面点名的那一组；检查条数不变（`tests/test_27` 的 `PROBE_CHECKS = 45` 不动） |
| `tests/api_json_support.py` `API_SCHEMA` / `_one_ways_cell_problems` | `mmdm.api/7`；**参数**那一格允许空列表（`allow_empty`），算子那一格不许 | 空的参数格是这一版新的一种取值；空的算子格仍然是一条谁都调不起来的入口 |
| `tests/test_84_api_json_exit.py` 的 `TheWayCellsAndTheNewNumberArriveTogetherTest` | 钉 `mmdm.api/7`，旧号 `mmdm.api/6` 在整份字节里一个都不许出现 | 涨号与那两格一起判 |
| `tests/test_83_operator_declarations.py` 的两条脚本面判据 | `--model/--motion/--output` 那一臂的类从 `ContextRefusedError` 改成 `FlagScopeError`，短语从 "window" 改成 "not accepted by the interactive entry"；另加一条"不带那三个名字时缺窗口仍由上下文的规则答" | 冻结的顺序是"路的规则先于上下文的规则"，所以同一串参数今天先撞上路的规则；两条臂一起才证明"先问谁"真的是那个顺序 |
| `tools/api_doc.py` `ways_cell()` | 空列表渲染成 `[]`（`API_DOC_NO_WAYS`） | 随包 PYTHON-API 的参数表要能把"哪条路都不履行"写出来，且与"这一栏不在"分得开 |
| `src/cli/api_json.cpp` / `api_json.h` | 号 + 那段注释 | 出口的那一行 schema 与它的读者说明 |

`git grep` 找清单时读到的、**不**属于本票射程而没有动的：`ik_takeover_operator.cpp` 里 `--chain` / `--frame`
在**恢复**那条分支上的拒绝（"is not accepted by the RESTORE call …"）—— 那句在这一版仍然住实现里（恢复那条
分支不在票面那 12 处里），它的码也照旧。

### 反证（两条，原文）

① **把一处搬回 `fail()`**：`src/eval/motion_edit_operator.cpp` 里让 `motion_set_key_flag_scope_error` 对那三个
名字不再开口，并把那个循环搬回 `run_motion_edit_invoke`（`return fail(op + ": --" + key + " is not accepted …")`），
重建后 `mise run test -j 7 --no-build --pattern 'test_32*'`：

```
[RESULT] passed 24, failed 2, errored 0, skipped 0, unknown 0
[FAIL] test_32_invoke_identity.InvokeIdentityUnitTest.test_fixture_single_leg_ik: 56/60 检查通过
[FAIL] test_32_invoke_identity.InvokeIdentityUnitTest.test_the_models_own_motion_fixture: 56/60 检查通过
counts: cases=26 passed=24 failed=2 errored=0 skipped=0 unknown=0 => not green

（单跑器械，那四条红逐字）
[FAIL] invoke refuses --output instead of silently ignoring it, and it is a REFUSAL (rc=2, nothing was done):
[FAIL] the interactive entry refuses --model as a REFUSAL and the declaration does not claim that way either (rc=2, declared on that way=no): operator 'motion_set_key': refusing: --model is a parameter of the headless way (execute) and this call is on the interactive way (invoke), so it would be taken and silently ignored; nothing was done
[FAIL] the interactive entry refuses --motion as a REFUSAL and the declaration does not claim that way either (rc=2, declared on that way=no): operator 'motion_set_key': refusing: --motion is a parameter of the headless way (execute) and this call is on the interactive way (invoke), so it would be taken and silently ignored; nothing was done
[FAIL] the interactive entry refuses --output as a REFUSAL and the declaration does not claim that way either (rc=2, declared on that way=no): operator 'motion_set_key': refusing: --output is a parameter of the headless way (execute) and this call is on the interactive way (invoke), so it would be taken and silently ignored; nothing was done
56/60 检查通过
```

红的原因正是本票要修的那件事：声明已经诚实（那三个名字只有 execute），于是**框架那句通用的话**顶上来拒它 ——
落在 `InvalidParams`、答案是那句官话，而不是算子自己那句 "is not accepted by the interactive entry"。
判据点名到 `--model` / `--motion` / `--output` 三条。

② **把某个参数的 `ways` 改回两条路**：`src/eval/ik_takeover_operator.cpp` 里把 `model` 那一格改回
`kWayExecute | kWayInvoke`（规则照旧在 invoke 上按名拒它），重建后同一份器械：

```
[FAIL] the interactive entry refuses --model as a REFUSAL and the declaration does not claim that way either (rc=2, declared on that way=yes): ik_takeover: --model is not accepted by the interactive entry: the model, the motion and the constraint graph come from the SESSION (the graph is the session's own object -- ADR-0011's addendum says the session holds it, not the Scene and not the seam), and the product is the host's to save. The file you named would be silently ignored, so this refuses instead
59/60 检查通过
```

只红一条，而它点名 `--model`：行为那一半（路的规则拒了它）与声明那一半（declared on that way=yes）对不上 ——
这就是"声明乐观"。**源码恢复之后**同一份器械 60/60、`mise run test -j 7 --no-build --pattern 'test_32*'`
= `passed 26, failed 0`，随后快速档与全量档各一次全绿（见"两次读数"）。

（两处临时改动都按备份原样写回，并 `touch` 过那两个文件：Windows 的 `CopyFileW` 会**保留**源文件的
last-write time，所以只 `copy` 回去不会触发重编 —— 这一条记在这里，免得下一个人被"恢复了却还是红的"骗。）

### `--api-json` 的 diff 逐块

445 份冻结读数（`--api-json` / `--help` / `--version` / 未知算子 / 48 条算子的两套帮助 + 那条"未知参数"的拒绝）
逐文件比：**只有 `api-json.out` 一份不同**，`diff -u` 5 块，逐块都属于"schema"或"某条参数的 ways 值"：

| hunk | 属于哪一类 |
|---|---|
| `@@ -1,5 +1,5 @@` | schema：`mmdm.api/6` → `mmdm.api/7` |
| `@@ -346,13 +346,13 @@` | `ik_takeover` 的 6 格：`model` / `bindings` / `motion` / `frames` / `goal` → `["execute"]`，`chain` → `["invoke"]` |
| `@@ -436,9 +436,9 @@` | `motion_delete_key` 的 3 格：`model` / `motion` / `output` → `["execute"]` |
| `@@ -455,9 +455,9 @@` | `motion_restore_record` 的 3 格：`model` / `motion` / `output` → `[]` |
| `@@ -470,9 +470,9 @@` | `motion_set_key` 的 3 格：`model` / `motion` / `output` → `["execute"]` |

"没有别的差异"是**判出来的**：把两份解析回对象逐格对账（`schema` 与**参数 ways** 之外逐字节相等 = `True`，
算子 48 / 参数 240 两臂同数，值变了的参数恰好 15 个，空的恰好是 `motion_restore_record` 那三个）。
控制端口那一侧没有动：`mmdm.control` 停在 `/6`（信封字段一格没变）。

### ADR-0041 第七条补记

`docs/adr/0041-the-operator-layer-is-the-only-execution-unit.md` 末尾追加一条：`mmdm.api` `/6` → `/7`
（15 条参数的值 + 一种新的空数组；读 `/6` 的人把那三条读成"两条路都收"，而那正是这一版修掉的缺陷），
并写明 `mmdm.control` **不涨**（信封字段一格没变；变的是某几条请求答案里的 `exit_code` 从 1 变成 2，
那是 ADR-0024 早就规定的"拒绝 = 2"，不是协议形状变化）。

### 两次读数

- **快速档**：`build/test-results/20261018T015459Z-fast-j7.txt` —— `mise run test -j 7`，
  `#20261018T015459Z-fast-j7 fast … exe-sha256=155bd19c…`，
  `counts: cases=2841 passed=2841 failed=0 errored=0 skipped=0 unknown=0 => green`，退出码 0。
  上一票（07）是 2840，多的 1 条是本票在 `tests/test_83` 里加的那一臂（"不带那三个名字时缺窗口仍由上下文的
  规则答"）；`tests/test_32` 那一族加的是**同一条**判据里的 16 条检查（不是 16 条用例），所以用例数不涨 16。
- **全量档**：`build/test-results/20261018T020901Z-full-j7.txt` —— `mise run test --tier full -j 7`，
  `[RUN] tier=full jobs=7 elapsed=488.3s cases=3256 pass=3256 fail=0 error=0 skip=0 unknown=0`，退出码 0
  （`mise run readings -- verdict` 读回同一份：`=> green`）。**没有 skip**（`skip=0`），所以没有 skip
  原因要点名；打包那一相 `[STAGE] name=package ran=1 rc=0 elapsed=59.8s` 也绿（`portable-build` 先跑，
  包里那两份文本按新的出口重渲染 —— `mmdm.api/7` 与那三格 `[]` 都在里面）。
  全量档 = 快速档 2841 + 它自己那一族（窗口 / 打包 / 端口 / mcp / 便携包）415 条；两次读数的
  `exe-sha256` 都是 `155bd19c…`（同一份二进制）。
  两趟都是在**提交之前**的工作树上跑的（读数头里的 `dirty=yes` 说的是"工作树还没提交"，不是"代码与
  二进制不同"——`stale=no` 是运行器自己核对过的）。

