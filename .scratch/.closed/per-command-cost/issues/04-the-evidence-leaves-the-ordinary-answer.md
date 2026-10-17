# 04: 摘要与产物字节退出常规答案

**What to build:** 编辑数据摘要与产物字节/sha256（"这次写回会写出什么"那一份证据）默认**不出现在任何常规答案里**；要它们就**点名**——按名字区分（状态走 `session state`，证据走一条专门的请求），不新增"请求里带一份可选清单"那第二份真相。

**Blocked by:** 03

**Status:** done（实现 `0584fe4`，验收证据见文末 ## Comments）

- [x] 普通命令的答案里**不再出现**摘要与产物 sha（集合判，不判措辞）
- [x] **点名的**请求拿得到它们，且与今天**逐位相同**（"GUI 写回 == 算子产物"那条判据改成点名取之后仍然绿）
- [x] 没被点名时那几格是**缺席**——是没有，不是上一次的旧值
- [x] CLI 与包验收里读这些格的地方跟着改，读到的数与点名请求一致
- [x] 反证：把"点名才给"改回"每条都给"，那条"普通答案里不带"的判据必须红
- [x] 红线：**不看**这些读数的既有判据一个字节都不许变（整跑确认）

## Comments

**收账（分支 `pcc/04-evidence`，实现 `0584fe4`；下面每一个数都带生产者）。**

### 形状：点名那条命令叫 `session evidence`，它的答案多出来三格

**名字与那三格（给 07 写文档用）：**

| 面 | 名字 | 说明 |
| --- | --- | --- |
| 会话命令 | `mmdm.session.evidence()` | 无参数；**点名**才产生证据 |
| 答案多出来的格 | `edit_digest` | `TimelineSession::edit_digest()` 的值（**一字未动**） |
| | `product_bytes` | 这份动作**此刻**编码成 VMD 的字节数 |
| | `product_sha256` | 那批字节的 sha256 |
| C++ 那一侧同一个读数 | `AppSession::evidence()` | 探针（`[GIZMO]` / `[NAV]` / `gizmo_dump`）点名读它 |
| 按需的产物编码器 | `edit_seam.h` 的 `product_evidence()` | **只有这一个**编码入口（与写回那一刻同一个 `encode_product` + `bytes_sha256`） |

- **声明只有一处**：`src/cli/embedded_python.cpp` 的 `session_command_decls()` 里一行 ⇒ 四个前端
  （`python` 入口 / 控制台 / 控制端口的 `run_script` / MCP 的 `session <名字>`）一次到位，
  `--api-json` 与包内那两份文档也从那一行渲染出来。
- **只有点名时那三格才在**：`session_state_json()` 多了一个 `const AppEvidence *` 参数，
  `run_session_command()` 只在 `command == "evidence"` 且这条命令真的答出来时传它。别的答案里
  一格都不带（连"那条点名请求自己"的信封 `state` 都不带 —— 那格是会话状态，证据不是状态的一部分）。
- **普通编辑不再编产物**：`apply_edit_request` / `apply_restore_request` 里那两段
  `encode_product` + `bytes_sha256` 删掉；`AppSession::finish()` 不再每条命令算一遍摘要；
  `AppOutcome::edit_digest` 与两个恒空的产物格、以及撤销那条路（`UndoOutcome`）上那两格恒空的
  产物读数一起删掉（恢复那条路也不编产物）。
  `wrote_edit`、缝的 before/after 摘要对（篡改探测的入口）**一字未动**。

### 1. 一次真跑：两条答案的格集与点名的值

生产者（工作树 `pcc-04-05`，`mise run build` 之后手工跑一次；醒着的机器：

```
PATH=<主检出>/.dsh/qt/6.11.2/msvc2022_64/bin:$PATH QT_QPA_PLATFORM=offscreen \
  ./build/mmdm_gui.exe python --script <那 13 行探针> \
  --model C:/Users/korac/.playground/tda/miku.pmx --motion C:/Users/korac/.playground/lamb/lamb-long.vmd
```

机器前提（脚本自己打出来的那一行）：`Windows-11-10.0.29683-SP0` / 14 cpu / `has_window=False`
（离屏）。原始输出（原样）：

```
PREMISE Windows-11-10.0.29683-SP0 14 cpu(s), platform=False
ORDINARY_CELLS ["bones", "commands", "end_frame", "frame", "from_project", "has_model", "has_motion", "has_session", "has_window", "model_name", "model_path", "motion_path", "physics", "profile", "project_path", "selected_bone", "selected_bone_name", "start_frame", "step_seconds", "substeps", "surface", "undo_cursor", "undo_depth"]
NAMED_CELLS ["bones", "commands", "edit_digest", "end_frame", "frame", "from_project", "has_model", "has_motion", "has_session", "has_window", "model_name", "model_path", "motion_path", "physics", "product_bytes", "product_sha256", "profile", "project_path", "selected_bone", "selected_bone_name", "start_frame", "step_seconds", "substeps", "surface", "undo_cursor", "undo_depth"]
NAMED_VALUES {"edit_digest": "922f2b9c775455baf916d59bb03cfd7d1e3403bca2543fee8f009cc9df41e418", "product_bytes": 1718148, "product_sha256": "45254aa350fc3b908b11a0bf611d9554fed411a64a898c7d7254abc6ed5e6ec7"}
AFTER_EDIT_CELLS ["bones", "commands", "end_frame", "frame", "from_project", "has_model", "has_motion", "has_session", "has_window", "model_name", "model_path", "motion_path", "physics", "profile", "project_path", "selected_bone", "selected_bone_name", "start_frame", "step_seconds", "substeps", "surface", "undo_cursor", "undo_depth"]
LOG_LAST "[OK] app-session edit_pose: change number (py = 12.3456789): bone #0 '操作中心' frame 5 written into the motion (through the operator 'motion_set_key' of the write-back seam: status=ok, wrote_edit=1, overwrote translation component; undo stack depth 1 / cursor 1) | has_session=1 ... physics=on substeps=2"
```

- 普通答案 24 格、点名答案 27 格，差**恰好**是那三格（判据按名字判集合，不判措辞）。
- 那一次编辑之后（`select_bone` / `set_frame` / `edit_pose` 三条命令），普通答案仍是 24 格，
  命令日志那一行里 `wrote_edit=1` 还在、`product … bytes sha256=…` **不在了**。

### 2. 判据：`tests/test_105_evidence_leaves_the_ordinary_answer.py`（快档，一台离屏窗口跑完整串请求）

```
mise run test --no-build --pattern "test_105_evidence_leaves_the_ordinary_answer.py" -j 4
```

⇒ **7/7 绿**（`build/test-results/20261009T122840Z-pattern-j4.txt`）。模块自己打出来的原始读数：

```
[MODULE] module=test_105_evidence_leaves_the_ordinary_answer cases=7 blocks=1 window_cold_starts=1 window_cold_start_budget=1
[T105] bracket one edit: mmdm.session.edit_pose('py', 12.3456789)
[T105]   duration_ms=424 queue.waited_ms=52 ok=True refused=False
[T105]   edit_digest              calls=2    ms=196.1835
[T105]   evaluation_replay        calls=2    ms=98.4137
[T105]   motion_encode            calls=0    ms=0.0
[T105]   viewport_assembly        calls=5    ms=76.1713
[T105]   state_and_log            calls=15   ms=0.0467
[T105]   outline_and_live_range   calls=2    ms=1.9287
[T105]   motion_encode calls in this bracket = 0; undo_depth 0 -> 1
[T105] bracket the evidence named: import json
[T105]   duration_ms=137 queue.waited_ms=66 ok=True refused=False
[T105]   motion_encode            calls=1    ms=33.6175
[T105]   motion_encode calls in this bracket = 1; undo_depth 1 -> 1
[T105] the named request answered: {"edit_digest": "922f2b9c775455baf916d59bb03cfd7d1e3403bca2543fee8f009cc9df41e418", "product_bytes": 1718148, "product_sha256": "45254aa350fc3b908b11a0bf611d9554fed411a64a898c7d7254abc6ed5e6ec7"}
[T105] the named request: 12619 bytes sha256=20f1ffdfb3bc59baf47b0a0c33aed1e097bc09878b7478171c713799264fee71
[T105] the operator path:   12619 bytes sha256=20f1ffdfb3bc59baf47b0a0c33aed1e097bc09878b7478171c713799264fee71 (build/test-tmp/t105-evidence-leaves/cli-product.vmd)
```

- **普通编辑不再编码产物**：`edit_pose` 那个括号 `motion_encode` 差 **0**；同一括号里
  `edit_digest` 差 2、`evaluation_replay` 差 2、`undo_depth` 0→1 —— 所以这 0 不是"什么都没发生"。
- **点名就要付这笔钱**：同一台窗口上 `mmdm.session.evidence()` 那个括号 `motion_encode` 差 **1**
  （33.6 ms，与改造前缝里那一遍 24–31 ms 同量级）。
- **点名读到的产物 == 算子那条路产出的字节**：同一份**可复现**夹具
  （`assets/fixtures/shrinkable-tail.vmd`；真资产里那份长动作重编码是 1718148 字节而源文件 1718144
  —— 算子按名字拒绝它，所以这条判据用仓里那份逐字节可复现的）、同一组参数，会话那一侧点名读到
  12619 字节 `20f1ffdf…`，命令行那一侧写出的文件也是 12619 字节 `20f1ffdf…`。
- **没点名 ⇒ 缺席**：点名之后再去问一条普通命令，那三格**没有**（不是上一次的读数）。

### 3. `motion_encode` 那个括号：改造前 / 改造后（同一台机器、同一串 op）

| | `motion_encode` 在那个括号里 | 同括号的 `duration_ms` | 结果文件 |
| --- | --- | --- | --- |
| 改造**前**的形状（把缝里那两段编码临时放回去） | calls=**1** ms=30.845 | 467 | `build/test-results/20261009T123019Z-pattern-j4.txt` |
| 改造后 | calls=**0** ms=0.0 | 424 | `build/test-results/20261009T122840Z-pattern-j4.txt` |

两遍都是同一台窗口上"读一次相位累计 → 跑 `mmdm.session.edit_pose('py', 12.3456789)` → 再读一次"
的差，机器前提同上（醒着的机器 / `Windows-11-10.0.29683-SP0` / 14 cpu / 离屏）。改造前那一跑里
`tests/test_105` 只红一条，正是"普通编辑不编码产物"那条（它点名了那个括号与两个数）。

### 4. 反证（**真做**：把证据塞回每一条答案 → 重建 → 跑 → 贴红 → 还原 → 重建）

**4(a) 把"点名才给"改回"每条都给"**（`run_session_command` 无条件算一次证据、无条件把它传给
`session_state_json`）：`tests/test_105` **3 绿 4 红**
（`build/test-results/20261009T123307Z-pattern-j4.txt`）：

```
[FAIL] …test_an_ordinary_answer_carries_neither_the_digest_nor_the_product: an ordinary session command's
        answer carries edit_digest, product_bytes, product_sha256: the evidence about the edit data … is
        supposed to be **absent** from an ordinary answer and produced only when a request names it
[FAIL] …test_the_evidence_is_absent_after_it_was_not_asked_for: the ordinary answer asked after the
        evidence was named carries edit_digest, product_bytes, product_sha256: …
[FAIL] …test_an_ordinary_edit_encodes_no_product: one edit: the whole-motion encode ran 1 time(s) inside
        this bracket; this bracket is supposed to run it exactly 0 ({"calls": 1, "ms": 28.0713})
[FAIL] …test_putting_the_evidence_back_into_every_answer_turns_that_criterion_red: the control arm is red
        to begin with: ["an ordinary session command's answer carries edit_digest, product_bytes,
        product_sha256: …"]
```

还原之后同一条命令 **7/7 绿**。**永久的那条反证臂**也在模块里
（`test_putting_the_evidence_back_into_every_answer_turns_that_criterion_red`：同一个判据函数喂给
"普通答案 ∪ 那三格"必须红，并逐格点名；控制臂先自证两条真实读数本来是绿的）。

**4(b) 另一条反证（同一次改造里做掉的那一臂）**：把缝里那两段编码放回去 ⇒
`test_an_ordinary_edit_encodes_no_product` 红（§3 那一行）。

### 5. 既有判据的重锚（**如实记：只动了一条**）

| 判据 | 动不动 | 为什么 |
| --- | --- | --- |
| `tests/test_104_edit_digest_once.py` | **动了** | 它读的就是这一格：`test_one_real_edit_computes_the_digest_a_pair_of_times` 里那句 `motion_encode >= 1` 改成 `== 0`（并点名"常规编辑命令不再替谁编产物"），docstring 里那半句跟着改；"真的改了"由同一括号里的 `evaluation_replay >= 1` 与 `undo_depth` 0→1 兜着。另一条 `test_writing_the_same_value_again_encodes_no_product` 的断言一字未改（它在两种形状下都是 0），只改了那句注释。 |
| `tests/test_61_outliner_and_properties.py`（`[GIZMO]` 的 `conclusion_digest` / `digest_same`） | 不动 | 探针改成**点名**读摘要，读到的数与原来逐位相同 ⇒ 40/40 绿 |
| `tests/test_66_viewport_navigation.py`（`[NAV]` 的 `digest=`） | 不动 | 同上 ⇒ 35/35 绿 |
| `tests/test_33_write_back.py` / `test_17_undo` / `test_18_keyframing_loop` / `test_16_selection` / `test_40_ik_grab_gui`（`gizmo_dump` 的 `edit.product_sha256` / `undo_product_sha256`） | 不动 | 探针**点名**要那一份读数（`fill_probe_product_evidence`，时机 = 这条 op 跑完、下一条之前），值逐位相同 ⇒ 22/22、20/20、22/22、32/32、12/12 绿 |
| `tests/test_102_command_phases.py` | 不动 | 它判的是六相按名字读得到 + 同量级；两个括号各自仍有相在动 ⇒ 6/6 绿 |
| `tests/test_91_console_and_executor.py`（声明表 ↔ 模块方法集） / `test_84_api_json_exit.py`（出口 ↔ 声明表 ↔ 文档 ↔ SKILL 指针） | 不动 | 新命令走的是同一份声明表，判据双向判 ⇒ 61/61、103/103 绿 |
| `tests/test_92_control_port.py` / `test_97/98/99`（MCP） | 不动 | 154/154、29/29、33/33、23/23 绿（MCP 的 `session <名字>` 从 `--api-json` 读表，所以新名字自动可用） |
| `tests/test_71_comments_carry_no_ticket_or_doc_pointer.py` | 不动 | 新注释里没有票号 / 文档指针（改过一版：一句话里的"当时"命中了那条判据的禁用词表，换掉了） |

**`tools/check_portable.py` 与包验收**：搜过它读的每一格 —— 它只读窗口探针 `[STEP]` 行里的
`upload=`（**视口装配**的指纹，那是另一张票的事）与清单里各文件的 sha256，**不读**摘要与产物
sha256（`grep -n "GIZMO|conclusion_digest" tools/check_portable.py` 零命中）。所以这一票没动它，
也没有一条包内判据因为这一票要改锚。

### 6. 四个前端各一次真跑（`evidence` 真的够得着）

- **`python` 入口**：§1 那一跑（`mmdm.session.evidence()` 交回 27 格）。
- **控制台**（窗口探针的 `console:` op，与控制台面板同一份执行器）：

  ```
  [STEP] window op 2 console:import json, mmdm; print('CONSOLE_EVIDENCE', json.dumps(sorted(mmdm.session.evidence().keys()))) ok=1 status=ok action=console command=console
  [CONSOLE] window op 2 … CONSOLE_EVIDENCE ["bones", "commands", "edit_digest", "end_frame", … "product_bytes", "product_sha256", …]
  ```
- **控制端口 `run_script`**：`tests/test_105` 那一整串请求都走它（键集、两个括号、产物对账）。
- **MCP 包装程序**（包形状那棵树 + `MMDM_DATA_DIR` 指到那台离屏窗口的数据根，实测）：

  ```
  $ mmdm-mcp help evidence
  {"schema":"mmdm.mcp.help/1","name":"evidence","source":"…\mmdm.exe --api-json","help":[{"kind":"session","name":"evidence","summary":"the evidence about this session's edit data, produced now because this request names it: …","params":[]}]}
  $ mmdm-mcp session evidence          # rc=0：这条命令真的跑了（从 --api-json 那份表里解析出来的）
  $ mmdm-mcp py --                     # 同一个会话上读那三格
  NAMED {"edit_digest": "e2f21a09f1ff87c616e8856002eebef754f1a7be98e066b0892d58bb4b2e4ffe", "product_bytes": 74, "product_sha256": "db769b24fdd61d0254fff1574846e846c32baf4992a2ac937f2f983e0a5487e1"}
  ```

  这一枚 `e2f21a09…` 与同一状态下窗口探针 `[GIZMO]` 行里 `gizmo_digest=conclusion_digest=e2f21a09…`
  （§6 第一段那次 console 跑里 op 0 那一行）**逐位相同** —— 两条独立的路读到同一份数据。
  **边界如实记**：包装程序那条 `session <名字>` 的答案里，端口信封那一格 `state` 是**会话状态**
  （证据不是状态的一部分，所以不在里面 —— 上面那次实测里那一格是空的）。这与既有那条
  `session screenshot` 是同一个形状（那条命令的 bytes/sha256 也只在它自己的答案里）。
  要经包装程序读那三格就用 `py` 那一条动词（上面那一行）。
- **`--api-json` → 包内文档**：`./build/mmdm.exe --api-json` 里 `session` 那一节多一行
  （`{"name": "evidence", "params": [], "summary": "the evidence about this session's edit data, …"}`），
  会话命令从 18 条变 19 条；同一次渲染出来的文档那一节与 SKILL 的指针行跟着动
  （`## Session commands -> 57-207`）—— 两向对账由 `test_84`（103/103）钉着。

### 7. 复跑（三条档）

```
mise run build            -> [OK] build/mmdm.exe
mise run test             -> passed 2155, failed 0, errored 0, skipped 0, unknown 0
                             tier=fast jobs=8 elapsed=160.7s perf=6
                             build/test-results/20261009T125950Z-fast-j8.txt
mise run test --tier self-test -> passed 217, failed 0, errored 0, skipped 0, unknown 0
                             build/test-results/20261009T130209Z-self-test-j8.txt
```

（2155 = 票 03 合入后的 2148 + 本票新模块那 7 条。自检档是因为这一票动了
`tests/run_all_collect.py` 的冷启预算表。本票那一条的 `[MODULE]` 行：
`module=test_105_evidence_leaves_the_ordinary_answer cases=7 blocks=1 window_cold_starts=1
window_cold_start_budget=1`。）

### 8. 红线

* **不动产品字节**：本票只改"这份数据算过了没有 / 谁在什么时候编产物"，没有一处碰编码器与写盘；
  编码器与 sha256 实现仍是 `edit_seam.cpp` 的 `encode_product` / `bytes_sha256`（一份）。
* **摘要的值与算法不动**：`edit_digest()` 一个字节没动（§1 那一枚与 `[GIZMO]` 探针那一枚一致）。
* **`wrote_edit` 与篡改探测不动**：缝的 before/after 摘要对原样留着，`test_33` / `test_16` 里那两条
  `MMDM_EDIT_BYPASS=direct-write` 的探测在快档里照样绿（本票没有一处碰它们）。
* **不看这些读数的判据一个字节都没变**：见 §5 那张表（除了点名的那一条）。

### 9. 没做 / 边界

* **全量档没跑**（`--tier full`：包内 `test_15` / `test_84b` / `test_93` 那几条需要
  `mise run portable-build` + 打包那一趟）。包内那份 PYTHON-API / SKILL / CONTROL-PORT 是**生成**的，
  这一票的机械改动（声明表多一行）已经在仓这一侧被 `test_84` 两向对账过；包里那一份要等打包。
* **没动的东西**：视口装配 / 活范围 / 大纲（05）、世界要不要重放（06）、包内那几段散文（07）。
* **`session.evidence` 在"没有会话"时**是既有的具名拒绝（`no session yet` 那一句，走
  `run_session_command` 那条公共入口），不进 `evidence_command` 自己那一支。
