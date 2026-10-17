# 07: 包内文本说清常规答案里有什么

**What to build:** 面向 agent 的那三份文本（随包生成的 SKILL / PYTHON-API / CONTROL-PORT）说清两件事：**常规答案里有什么**（点名的读数不在里面，别去猜某一格什么时候在）、以及**两种预览的分工**（看的是实时预览、交付与判据读的是导出预览）。

**Blocked by:** 04、05

**Status:** done（实现与读数见 ## Comments）

- [x] 三份文本各说清"常规答案不带摘要、产物 sha、上传指纹与活控件读数，点名才有"
- [x] 三份文本各说清两种预览的分工，以及"要一份可复现读数就先切到导出预览"
- [x] 判据：把文档里那段示例**原样**喂给 `py` 必须跑通（照既有的"文档自己被执行一遍"的先例）
- [x] SKILL 仍然只是指针（不长出第二张表）；那条双向判据继续绿
- [x] 只判"该说的那一句在不在"与"示例跑得通"，**不判措辞**
- [x] 反证：把那句摘掉，判据必须红

## Comments

**这一票不动 src/**：只改三份文本的**散文源**（生成器读它们）、`api_doc.py` 里那一段导语与一个读法，外加一条新判据模块与它那笔窗口预算。出口（`--api-json`）一个字节没动，所以"文档 == 二进制"那条机械对账的两向都原样成立。

### 1. 改了哪几处（生产者：文件名 + 那一段的名字）

| 面 | 文件 | 改了什么 |
| --- | --- | --- |
| 散文源（SKILL） | `tools/skill_prose.md` | `## Where the interfaces are written down` 那一段里多两段话（常规答案里有什么 / 两种预览的分工）；指针那一节一个字没动，也没有表 |
| 散文源（控制端口） | `tools/control_port_prose.md` | `## What a response looks like` 那一节末尾多两段话（同两件事）；九节骨架、八张表、marker 一个不动，散文里仍**一个数字都没有** |
| 渲染器 + 导语 | `tools/api_doc.py` | `API_DOC_SESSION_LEAD` 多两段话与**一段原样可跑的示例**（逐字喂给 `py` 的就是它）；`api_doc_module_example` 里那段读围栏块的代码抽成 `_fenced_example`，新增 `api_doc_session_example`（同一份读法、同一批常量） |
| 判据 | `tests/test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py`（**新**，7 条） | 见 §3 |
| 窗口预算 | `tests/run_all_collect.py` 的 `WINDOW_COLD_START_BUDGETS` | 一行：`test_108_...: (1, ...)` —— 这一段示例要在**一台真的离屏窗口**的会话上跑一遍（模块源码里那句 `WINDOW-MODULE:` 声明与它成对，反向那一半由 `cold_start_budget_problems()` 钉着） |

### 2. 三份文本新说的那两段（渲染出来的原文，逐字）

#### SKILL（`docs/SKILL.md`，仍只有简介 + 指针，没有表）

```
An ordinary answer carries the session's state, and the readings that cost something are not in it:
the digest of the session's edit data, the bytes of the motion it would write back and their sha, the
fingerprint of the batch the viewport would upload, the readings the panels hold, and how long each
phase of the work has taken so far are absent. They appear only in the answer that names them - a cell
nobody named is absent, never the copy of an earlier answer, so do not guess when a cell will be there.
Naming them means: `mmdm.session.evidence()` for the digest and the product bytes with their sha,
`mmdm.session.appearance()` for the upload fingerprint with its frame and its vertex and index counts,
and the control port's own `widgets` and `phases` requests for the panel readings and the phase
accumulations (that wire has a document of its own beside this file, `./CONTROL-PORT.md`).

A session shows one of two previews, and which one it is decides what a reading means. The real-time
preview is the one you look at: the world goes on from the state it has, so it is what the person
editing sees, and it is not reproducible. The export preview is the one delivery and criteria read:
the same reading comes back bit for bit. The shortest path to a reproducible reading is therefore to
switch the session to the export preview first and then ask for it - `--preview` names the mode when
the session is opened, and `export` is what a session runs unless it is asked for the other.
```

#### PYTHON-API（`docs/PYTHON-API.md`，`## Session commands` 的导语；下面那段示例判据真的跑过）

```
An ordinary answer carries that state and nothing else that costs something: the digest of the
session's edit data, the bytes of the product this session's motion would write back and their
sha, the fingerprint of the batch the viewport would upload, the readings the window's panels
hold, and how long each phase of the work has taken so far are absent from it. They appear only
in the answer that names them, and a cell a request did not name is absent too - not an empty
value and not the copy of an earlier answer - so do not guess when a cell will be there: name it.
mmdm.session.evidence() produces the edit-data digest and the product's byte count and sha;
mmdm.session.appearance() produces the upload fingerprint, the frame it is for, and its vertex
and index counts; the readings the panels hold and the phase accumulations are the control port's
own on-demand blocks (the widgets request and the phases request).

Which of a session's two previews a reading comes from is the mode the session is in, and the two
are not interchangeable. The real-time preview is the one you look at: the world continues from
the state it has and no scrub resets it, so it is what the person editing sees, and a reading
taken there is not reproducible. The export preview is the one delivery and criteria read: the
world runs from the start frame to the frame you ask for, so the same reading comes back bit for
bit. The shortest path to a reproducible reading is therefore to switch the session to the export
preview first and then ask for it: --preview names the mode when the session is opened (export or
real-time, and export is the one a session runs unless it is asked for the other), and the mode is
how the session is looked at - it is not part of the edit data and does not travel in a project
file.

The script below prints the cells an ordinary answer carries, and then the cells that naming
those two reads adds to them - exactly the difference the two paragraphs above are about:

```python
import mmdm

ordinary = set(mmdm.session.state())
print(sorted(ordinary))
print(sorted(set(mmdm.session.evidence()) - ordinary))
print(sorted(set(mmdm.session.appearance()) - ordinary))
```
```

#### CONTROL-PORT（`docs/CONTROL-PORT.md`，`## What a response looks like` 末尾；散文源里零个数字）

```
What an answer carries is the session's own state, and nothing else that costs something: the digest
of the session's edit data, the bytes of the product this session would write back and the sha of
those bytes, and the fingerprint of the batch the viewport would upload are absent from every answer
here. They are produced only when a request names them, and a request names them through the script it
runs (the session commands the Python API document beside this one lists: mmdm.session.evidence() and
mmdm.session.appearance()). A cell nobody named is absent - not an empty value and not the copy of an
older answer - so an answer never has to be compared with the one before it to know which cells are
real. The readings the panels hold and the phase accumulations are the two on-demand blocks above
(the widgets request and the phases request), and they are absent from every answer that is not the
one request which asks for them.

Every reading above is read from the preview the session is in. The real-time preview is the one you
look at: the world continues from the state it has and no scrub resets it, so it is what the person
editing sees, and a reading taken there is not reproducible. The export preview is the one delivery
and criteria read: the world runs from the start frame to the frame you ask for, so the same reading
comes back bit for bit. The shortest path to a reproducible reading is therefore to switch the session
to the export preview first and then ask for it - the mode is named when the session is opened, and
export is what a session runs unless it is asked for the other.
```

**边界（如实记）**：这条缝上**没有**"切模式那条会话命令"，也没有模式那一格 —— 那是另一族。三份文本说的都是**今天就有**的：两个预览名字与它们的语义（`--preview export|real-time`，票 02 落的）与"模式在开会话时点名"。所以最短路径写成"先把会话切到导出预览、再点名"，机制写的是"开会话时点名"，**没有**承诺一条还不存在的切换命令，也没有把实时预览写成已实现的常驻行为。

### 3. 判据：`tests/test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py`（快档，7 条，一笔窗口预算）

```
mise run test --no-build --pattern "test_108*" -j 4
```

⇒ **7/7 绿**（`build/test-results/20261009T150432Z-pattern-j4.txt`）。

**判"该说的那一句在不在"**：一份文本按**段**切，六条 claim（三份文本各判一遍）每一条要求在**同一段**里同时带上（a）那些**名字**（`evidence` / `appearance` / `widgets`+`phases` / `real-time`+`export` —— 事实），（b）表达那个意思的说法**之一**（同义词表）。判据不锚一整句话、不锚句子顺序、不锚句子出现次数；名字那一半是集合判，说法那一半收着一张同义词表（换一种说法照样绿），而**摘掉那一段就必须红**（§4 真跑过）。

**判"示例跑得通"**：从**渲染出来的那一份文档**里读出两段示例（`## The module` 那段两行脚本 + `## Session commands` 导语里那段点名示例），逐字（只补一个文件收尾换行）喂给包装程序的 `py`，跑在同一台离屏窗口的会话上；点名那一段印出来的三行必须**正是**这次会话**自己**答的三个格集 —— 那三个格集判据另经控制端口读一遍（同一台会话、同一个模块里），所以"印一个常数"过不了这一关。

```
[MODULE] module=test_108_the_packaged_texts_say_what_an_ordinary_answer_carries cases=7 blocks=1 window_cold_starts=1 window_cold_start_budget=1
[BLOCK] module=test_108_the_packaged_texts_say_what_an_ordinary_answer_carries block=whole-module pid=82576 rc=0 elapsed=6.0s cases=7
[T108] the premise: this offscreen window drives the session (data=.../build/test-tmp/t11-control-port/t108-docs)
[T108] the example the module section shows : ['import mmdm', 'print(mmdm.session.state()["frame"])']
[T108] the example the session section shows: ['import mmdm', '', 'ordinary = set(mmdm.session.state())', 'print(sorted(ordinary))', 'print(sorted(set(mmdm.session.evidence()) - ordinary))', 'print(sorted(set(mmdm.session.appearance()) - ordinary))']
[T108] this session answers naming ordinary   with 24 cell(s): bones, commands, end_frame, frame, from_project, has_model, has_motion, has_session, has_window, model_name, model_path, motion_path, physics, profile, project_path, selected_bone, selected_bone_name, start_frame, step_seconds, substeps, surface, undo_cursor, undo_depth, world_frame
[T108] this session answers naming evidence   with 27 cell(s): ... edit_digest ... product_bytes, product_sha256 ...
[T108] this session answers naming appearance with 28 cell(s): ... upload_fingerprint, upload_frame, upload_indices, upload_vertices ...
[T108] the example printed: [[... 24 格 ...], ["edit_digest", "product_bytes", "product_sha256"], ["upload_fingerprint", "upload_frame", "upload_indices", "upload_vertices"]]
[T108] docs/CONTROL-PORT.md: 337 line(s), 78 paragraph(s)
[T108]   ok   the edit-data digest and the product's bytes are produced only when a request names them <- What an answer carries is the session's own state, ...
[T108]   ok   the batch of bytes the viewport uploads is produced only when a request names it <- ...
[T108]   ok   the live widget readings and the phase accumulations are the two on-demand blocks <- ...
[T108]   ok   a cell nobody named is absent, not the copy of an earlier answer <- ...
[T108]   ok   one preview is the one you look at, the other is the one delivery and criteria read <- Every reading above is read from the preview the session is in. ...
[T108]   ok   the shortest path to a reproducible reading is the export preview first, then the reading <- ...
[T108] docs/PYTHON-API.md: 638 line(s), 184 paragraph(s)  /  docs/SKILL.md: 100 line(s), 12 paragraph(s)（同一个形状，六条全 ok）
[T108] the counter-proof arm (a script that reads the absent cell): ... rc=1 ... traceback KeyError: 'product_sha256'
```

三条常驻控制臂（不用重建就能红的那一臂）：①那段示例的控制组（两段示例本来是绿的，`example_problems` 先自证）；②同一条判据喂给"读一格常规答案里没有的格"的脚本必须红并点名 `product_sha256`（上面那一行原始输出）；③claim 表喂给"把那一段摘掉"的文本必须红并点名那条 claim（每条 claim × 每份文本，18 次注入）。

### 4. 反证（**真跑**：三份散文源各摘一次 → 跑 → 贴红 → 还原 → 转绿）

生产者：`python build/test-tmp/pcc07-docs/red_run.py`（摘那两段的注入 + 跑模块 + 还原都是它做的；源文件在内存里留了备份，`finally` 里写回）。三次注入各 **rc=1**，红的都点名了那一条 claim；还原之后同一条命令 **7/7 绿**。

```
#### injection skill -> rc=1
    FAIL: test_every_claim_is_said_in_every_one_of_the_three_texts ...
    AssertionError: Lists differ: ['docs/SKILL.md: nothing in docs/SKILL.md ...'] != []
    [T108]   MISS the edit-data digest and the product's bytes are produced only when a request names them <- (no paragraph says it)
    [T108]   MISS the batch of bytes the viewport uploads is produced only when a request names it <- (no paragraph says it)
    [T108]   MISS the live widget readings and the phase accumulations are the two on-demand blocks <- (no paragraph says it)
    [T108]   MISS a cell nobody named is absent, not the copy of an earlier answer <- (no paragraph says it)
    [T108]   MISS one preview is the one you look at, the other is the one delivery and criteria read <- (no paragraph says it)
    [T108]   MISS the shortest path to a reproducible reading is the export preview first, then the reading <- (no paragraph says it)
#### injection api -> rc=1
    FAIL: test_the_document_really_shows_two_fenced_examples ... AssertionError: unexpectedly None : the document shows no fenced example under '## Session commands'
    FAIL: test_every_claim_is_said_in_every_one_of_the_three_texts ... ['docs/PYTHON-API.md: nothing in docs/PYTHON-API.md ...']
    [T108]   MISS ... （六条同上，文本换成 docs/PYTHON-API.md）
#### injection port -> rc=1
    FAIL: test_every_claim_is_said_in_every_one_of_the_three_texts ... ['docs/CONTROL-PORT.md: nothing in docs/CONTROL-PORT.md ...']
    [T108]   MISS ... （六条同上，文本换成 docs/CONTROL-PORT.md）
#### restored, all three -> rc=0
    Ran 7 tests in 3.427s
    OK
```

摘掉 SKILL 那两段之后判据的**完整判词**（unittest 会把长判词截断，这里原样打出来；生产者 `python build/test-tmp/pcc07-docs/full_red.py`）：

```
docs/SKILL.md: nothing in docs/SKILL.md says "the edit-data digest and the product's bytes are produced only when a request names them" (no paragraph carries all of 'evidence' + any of 'absent', 'not in', 'not part of', 'does not carry', 'carries no', 'leaves it out', 'not there', 'missing', 'nobody named' + any of 'name', 'named', 'names it', 'asks for', 'ask for', 'by name', 'on demand', 'on-demand') - that sentence has to be there
docs/SKILL.md: nothing in docs/SKILL.md says "the batch of bytes the viewport uploads is produced only when a request names it" (no paragraph carries all of 'appearance' + ...)
docs/SKILL.md: nothing in docs/SKILL.md says "the live widget readings and the phase accumulations are the two on-demand blocks" (no paragraph carries all of 'widgets', 'phases' + ...)
docs/SKILL.md: nothing in docs/SKILL.md says "a cell nobody named is absent, not the copy of an earlier answer" (no paragraph carries any of 'absent', ... + any of 'previous', 'older', 'earlier', 'last time', 'copy of', 'before' + ...)
docs/SKILL.md: nothing in docs/SKILL.md says "one preview is the one you look at, the other is the one delivery and criteria read" (no paragraph carries all of 'real-time', 'export' + ...)
docs/SKILL.md: nothing in docs/SKILL.md says "the shortest path to a reproducible reading is the export preview first, then the reading" (no paragraph carries all of 'export' + any of 'first', 'before' + ...)
#### tools/skill_prose.md restored
```

### 5. 机械对账：动过的都核对过，一个也没黄

| 判据 | 读数 |
| --- | --- |
| `api_doc.api_doc_problems(payload, text)`（出口 ↔ 文档，两向） | `[]` |
| `skill_doc.skill_doc_problems(payload, doc, skill)`（SKILL 仍是**指针**：名字两向、区间、逐节摘要、**没有表**） | `[]` |
| `control_port_doc.control_port_doc_problems(payload, text)`（九节骨架 / marker / **散文里零个数字** / 每张表 / 协议号一处 / 文档里每个数字都是出口报过的） | `[]` |
| `tests/test_84_api_json_exit.py`（`--api-json` ↔ 渲染 ↔ SKILL 指针那一族，快档里） | 全绿（快档 2181/0） |
| 包内那三份的判据（`test_84b` / `test_93` / `test_15`） | 全量档，本票**没跑**（它们要 `mise run portable-build` + 打包那一趟）；这一票没动任何清单 / 白名单 / 分发逻辑，包内那三份是**同一次渲染**的产物 |

### 6. 跑法（三条命令的原始收尾）

```
mise run build  -> [OK] build/mmdm.exe
mise run test   -> passed 2181, failed 0, errored 0, skipped 0, unknown 0
                   tier=fast jobs=8 elapsed=173.1s perf=5
                   build/test-results/20261009T150950Z-fast-j8.txt
mise run test --no-build --pattern "test_108*" -j 4 -> passed 7, failed 0 (build/test-results/20261009T150432Z-pattern-j4.txt)
```

（2181 = 票 06 合入后的 2174 + 本票新模块那 7 条。**没跑** `--tier full` 与 `--tier self-test`：这一票没动测试机器 / 构建入口，也没动包；本票新增的窗口预算表那一行由自检档的 `test_run_all_cold_start_budget.py` 管，而那一条判据在这一票里没有改动。）

### 7. 红线 / 边界

* **不动产品字节**：一个字都没动（PMX / VMD / ABC / bake manifest 全没碰），本票只改文本与判据。
* **不动 `src/`**：三次真跑与全部判据都不需要碰源码（`git diff --stat` 只有 `tools/` 那三份、`tests/run_all_collect.py` 与那份新模块）。
* **不承诺没有的**：实时预览的常驻循环 / 模式那一格 / 切模式那条会话命令都不在下笔范围内；文本说的是两个预览的**语义**（票 02 落的 `--preview`）与"模式在开会话时点名"。
* **SKILL 没长出第二张表**：它多出来的是两段话，指针那一节与判据（`_table_problems`）一个字节没动 ⇒ `skill_doc_problems` 空。
* 本票新增的读数只住在测试与散文源里；`mise run clean` 会清掉 `build/test-tmp/pcc07-docs/` 那几份中间产物（注入脚本与渲染出来的三份文本），它们不是交付物。
