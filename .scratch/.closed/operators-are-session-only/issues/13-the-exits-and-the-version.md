# 13: 出口与版本

**What to build:** 机读出口换号并去掉四个位格；随包文本、三份散文源、manifest 文案与器械自报的格式跟着改口；随包验收里那份逐字节对照重新成立。不写迁移说明。

**Blocked by:** 05, 06, 07, 08, 09, 11.

**Status:** resolved

- [x] 机读出口的 schema 号换了一号；出口里没有 ways、execution context、writes edit data、a reading，只有一格只读
- [x] 随包文本里每条算子仍然有名字、一句摘要、参数表与只读那一行；四栏一个都不出现
- [x] 随包文本与「用包里那个程序自己的出口重新渲染一份」逐字节相同（已有的那条对照）
- [x] manifest 文案不再承诺「每条算子报它的 ways」；开口那句说的是这一版有什么
- [x] 器械自报的格式行不再带 ways 与写编辑数据两栏
- [x] 描述退场管线的构建文档整份删除；三个渲染器的散文源里没有一句描述已不存在的位格
- [x] 没有新增一份变更记录或迁移说明

## Comments

做了什么：

- 出口换号 `mmdm.api/20 → mmdm.api/21`：产品一处（`src/cli/api_json.cpp` 的 `kApiJsonSchema`），判据侧跟着号走的三处（`tests/api_json_support.py` 的 `API_SCHEMA`、`tests/test_180_the_batch_is_reconciled.py` 的 `DELIVERED_API_SCHEMA` 与它那段 docstring、`tests/test_84_api_json_exit.py` 的 docstring）。`api_json.cpp` 那段 changelog 整段换成「这一版有什么」：四块（`exit_codes` / `python_module` 含可选的 `python_module_gui` / `operators` / `control_port`）与每块报的格，另加两句「一条名字只有一种实现，所以没有哪一半那一格；上下文无条件带会话，改不改会话只由 `readonly` 一格说」。没有一句迁移说明。
- 渲染器收口（`tools/api_doc.py`）：删掉 `ways:` 那一行、参数表最后一栏（连带 `ways_cell` 与 `API_DOC_NO_WAYS`）、`execution context:` 那一行；`api_doc_sections` 与 `operator_problems` 里对应的解析与三条两向对账（`context-drift` / `ways-drift` / `param-ways-drift`）一并删除。模块入口表那一栏的表头从 `needs an execution context` 改成 `needs the session`——出口仍报 `needs_context`，判的仍是它与表里那一格一致，改的只是那四个字本身（它是退场位格的名字，留在随包文本里会让人以为还有那一格）。
- 散文源与它们的渲染器：`tools/api_doc_internal_prose.md`（两处去掉 context line / ways；`--help` 那句改成指向旁边那份文档，因为帮助页里已经没有算子页）、`tools/api_doc_prose.md`（「这里不列它、`--help` 里也不列」改成「这份文档不列它」）、`tools/api_doc_internal.py` 的两处 docstring。
- 随包文本按打包那一趟重渲染（三份都由出口渲染，没有手改一个字）。
- manifest 文案：`tools/portable_common.py` 里 `docs/PYTHON-API-INTERNAL.md` 的那条 why 去掉 "the context line, the ways"。
- 器械自报：`docs/agents/instrument-self-report.md` 的 `DECLARATION`（cells 3→2）、`OPERATOR`（7 格→5 格：`name / visibility / readonly / answer_carries_data / params`）、`SESSIONDECL`（`context` → `live_session`，另加 `visibility`，cells 7→8），与读者 `tests/instrument_self_report.py` 的 `ROW_CELLS` 对齐；读者本身一个字节没改（07/08 已经把它改到新形状）。
- `docs/build/python-pin.md` 第 17 行的 `mmdm -b --python` 改成 `mmdm python <script.py> [-- args…]`（一个拼法）。
- `profiles/README.md` 删掉点名 `physics_selftest` 的那半句（那个名字全仓已无别处）。
- `docs/build/portable.md` 里「是否需要执行上下文」改成「只读那一格」。
- 复核过、没动的：`tools/skill_prose.md`（本来就没有描述四格的句子）；`docs/build/portable.md` 里的 `MikuMikuDream.exe python --script`（窗口那个入口的拼法仍在）；同两份文件里的 `--window-probe` 两处（写的是它被具名拒绝，是判据面，不是承诺）。
- 没有新增任何变更记录 / CHANGELOG / 迁移说明：`git status` 空，`git log --stat 2e4210a1..HEAD` 只有三条（claim、产品、文档），没有新增文件，也没有删除文件。

量到的数字（前后）：

| 读数 | 前 | 后 |
|---|---|---|
| `--api-json` 的 `schema` | `mmdm.api/20` | `mmdm.api/21` |
| `mmdm.exe --api-json` 的算子 | 56（可见 51 / 内部 5） | 56（可见 51 / 内部 5） |
| 包里那个窗口程序的算子 | 86（可见 54 / 内部 32） | 86（可见 54 / 内部 32） |
| 可见那半 / 内部那半的参数 | 98 / 43 | 98 / 43 |
| `PYTHON-API.md` 的行 | 987 | 771 |
| `PYTHON-API-INTERNAL.md` 的行 | 476 | 347 |
| `SKILL.md` 的行 / 指针 | 100 / 64 | 100 / 64 |
| 参数表的栏 | 6（`… help / ways`） | 5（`… help`） |
| 每个算子那一节的 `execution context:` 与 `ways:` 行 | 54 + 54（可见半）/ 32 + 32（内部半） | 0 / 0 |
| 四样在出口与三份随包文本里的计数 | — | 见下 |

- 计数用的读法：`str.count`。两份出口（`mmdm.exe` 与窗口那个程序）与三份随包文本里，`"ways"` 0、`ways:` 0、`| ways |` 0、`execution context` 0、`writes edit data` 0、`\bways\b` 0（出现的 "ways" 全是 "always" 的一部分）。
- `a reading` 在 PYTHON-API.md 里还剩 2 次，都在 “The two previews” 那段散文里当名词用（"which of a session's two previews a reading comes from" / "a reading taken there is not reproducible"），不是位格；没有为了 grep 归零去改写那两句话。两份出口与另外两份随包文本里 0 次。
- 票面的数与代码不符，按代码重新量：spec 说「那一份 `--api-json` 报 74 条」「84 条幸存算子」，这一版实际是 `mmdm.exe` 56 条、窗口那个程序 86 条（可见 54 / 内部 32）。差在 20 条无会话算子与 5 条同名两半（01–04、09 已做掉），不是这一票改的。

判据文件：改了哪些、为什么：

- 只改了「schema 号的期望值」这一件：`tests/api_json_support.py` 的 `API_SCHEMA`、`tests/test_180_the_batch_is_reconciled.py` 的 `DELIVERED_API_SCHEMA` 与它那段 docstring 里的一个数、`tests/test_84_api_json_exit.py` docstring 里的一个数。号变了，钉号的那几处必须跟着走。
- 没有删掉或改写任何一条判据来迁就产品，也没有在产品里为判据开新的观察口子；随包那条逐字节对照原样留着（`tools/check_portable_docs.py` 的 `check_api_doc` / `check_api_internal_doc` / `check_skill_doc`），没有换成「包含某个子串」。
- `tests/test_182_the_internal_operator_list_ships.py` 的夹具 payload 里 `"schema": "mmdm.api/17"` 是夹具自己的数、不是产品版本，没动。

验收（在工作树里跑的，读数照抄）：

1. `mise run build` → `[OK] D:\…\t13-exits\build\mmdm.exe`（rc 0）。
2. `./build/mmdm.exe --api-json` → `schema mmdm.api/21`，算子 56（可见 51 / 内部 5）；算子行只有 `name / summary / visible / readonly / answer_carries_data / params`，参数行只有 `name / required / help / values / type`。
3. `mise run portable-build` → rc 0（`build/portable-build/`）。
4. `mise run pack` → rc 0，`[OK] the zip is built: build\dist\MikuMikuDream-0.1.0-win64-portable.zip`（72 entries、30376111 bytes、sha256=`5e982602e9b76b1cddd18560c3770209eeb0d4e781c567ddf1e505c4ad062065`）。
5. 用包里那个程序自己的出口重新渲染一份再逐字节比（对 stage 树跑那三条已有判据，出口是包里 `MikuMikuDream.exe --api-json`，schema `mmdm.api/21`、86 条）：
   - `[OK] docs/PYTHON-API.md == that exit (byte for byte + both-way set check: 54 visible operators, 98 parameters, 2 module block(s) and not the deleted 'session' block)`
   - `[OK] docs/PYTHON-API-INTERNAL.md == that exit (byte for byte + both-way set check: 32 internal operator(s), 43 of their parameters, 54 visible operator(s) kept out of it)`
   - `[OK] docs/SKILL.md == that exit (byte for byte + the pointers both ways: 64 lines, one per section of docs/PYTHON-API.md, every range starting on that section's own heading)`
6. 每份文本的节数与一节原文：`PYTHON-API.md` 771 行、59 个 `###`（54 条可见算子各一节 + `invoke_operator` / `Exit codes` / `Refusals` / `ask_choice` / `ask_path`）、5 个组标题、54 行 `readonly:`、42 张参数表；`PYTHON-API-INTERNAL.md` 347 行、32 节、32 行 `readonly:`、20 张参数表；`SKILL.md` 100 行、2 个组标题、64 条指针、0 张表。包内 `docs/PYTHON-API.md` 的 `### open_project` 那一节原文：

   ```
   ### open_project

   open a project file as the session: open_project(path)

   | parameter | required | type | values | help |
   |---|---|---|---|---|
   | --path | yes | text | (any value) | the project file to open as the session |

   readonly: no
   ```

7. manifest 文案：包里 `manifest.json` 的 `text_files[].why` 里，内部那份现在是 "…the heading, the sentence, the parameter table and one line that says whether a call is readonly…"，不再有 "the context line, the ways"；`PYTHON-API.md` 那条的开口句仍是 "…which is the copy that reports every layer this version has"。
8. 快档（收尾）：`mise run test --tier fast -j 7` → `[RESULT] passed 1098, failed 0, errored 0, skipped 0, unknown 0`；`counts: cases=1098 passed=1098 failed=0 errored=0 skipped=0 unknown=0 => green`（`@bdb5db36`，`dirty=no`，`exe-sha256=610d7ab5…`）。
9. 随包那两条判据单跑（快档不消费包，所以另跑一趟；产物已在）：`mise run test --tier fast --no-build -j 4 --pattern 'test_06*|test_84b*'` → `[RESULT] passed 34, failed 0, errored 0, skipped 0, unknown 0`；`counts: cases=34 passed=34 failed=0 errored=0 skipped=0 unknown=0 => green`。
10. `mise run lint`（整树源码卫生，含 `src/` 的注释与 `fixtures/specs/`）→ 无命中。

与票面的偏差 / 边界外但必须有人做的事：

- 并行的是票 12，按派活那句话用 `-j 7`（文档里的缺省是 `-j 4`，机器 14 核，另一张票同时在跑）。
- 「模块入口表那一栏的表头」票面没点名，但它是唯一还把 "execution context" 写进随包文本的地方；改的只是措辞，判据与出口那一格都没动。
- 与票 12 重叠、我改过的文件：`tools/api_doc.py`、`tools/api_doc_internal.py`、`tools/api_doc_prose.md`、`tools/api_doc_internal_prose.md`（只动文案与「四格」那一面；`tools/prose_forms.py` 我一个字节没动，限定名那一面留给票 12）。
- 边界外、这一票没动但需要有人处置：`docs/adr/0001-physics-purpose-and-start.md` 第 9 行仍写 `bake --start 10`（那个入口 01 已退场）；`profiles/README.md` 第 1 行标题与正文里还有「票 05 拥有」「票 09 的 oracle」这类票号（不属于 `physics_selftest` 那一句）；`docs/build/portable.md` 两处 `--window-probe` 是判据面（写成「旧的形态被具名拒绝」），不是承诺，留着。

### 收尾整档里浮出来的一行（`test_210` 把 `SESSIONDECL` 读成 `SESSIONDE`）

- 整档那一趟（main `6e5e8b95`，`build/test-results/20261101T220619Z-full-j14.txt`）：`[RUN] tier=full jobs=14 elapsed=325.8s cases=1226 pass=1219 fail=3 error=4`，4 条 error 全出自 `test_210_the_status_line_and_the_star.TheStatusLineNamesItsCellsTest.setUpClass` 的 `read_declared_cells()` → `instrument.read(build/session_state_shape_test.exe)`，判词是 `this reader reads the tags … and this line starts with 'SESSIONDE': 'SESSIONDE'`。
- 抓到的原始字节：本树里用 14 路并发循环跑同一条读法（约 1600 次里 1 次）复现到同一件事，并留下了那一份 stdout —— `rc=0`、8296 字节、末尾是半行 `SESSIONDE`；完整的一份是 11007 字节 / 125 行，而它自己的头一行写着 `INSTRUMENT version=1 lines=124`。也就是说器械以 0 退出、自报「这次 124 行」，判据只拿到 104 行多一点。
- 三处都查过，没有一处按字节或按列宽截断：`tests/test_123_session_state_shape.cpp` 的 `add_row` 拼出整行、`std::printf("%s\n", …)` 一次写一整行；`tests/instrument_self_report.py` 的 `read` 只是 `subprocess.run(capture_output=True)`；`parse` 按 `splitlines()` 切。被切的恰好是标签，于是看起来像「格数不对」，实际是取读数的那条路丢了字节：机器忙的时候管道的一次写只落了一半，而进程照样 0 退出。这与产品无关，也与这一票改的 `SESSIONDECL` 格数无关（那一行只是恰好被切在标签中间）。
- 改成什么（不是重试）：`tests/instrument_self_report.py` 加 `capture(argv, cwd, env)`，把器械的两路输出收进临时文件再读回来；`read()` 与 `tests/test_123_session_state_shape.py` 的 `read_answers()` 都走它 —— 管道不再是读数的现场，读到的就是它写下的那一份字节。另外 `parse()` 先把「头一行说有几行」与「到手几行」对上，再逐行认标签：少了一截的读数现在说 `came up short`（说 124 行、到了几行），不再被误报成「有一行标签不认识」。
- 读数：`-j 14` 与 `-j 1` 各一趟 `--pattern 'test_210*'` 都是 `passed 7 / failed 0 / errored 0`（`20261101T222509Z-pattern-j14.txt` / `20261101T222529Z-pattern-j1.txt`）；14 路并发 60 秒约 3070 次读新读法，0 次短读数；读这支器械的那几族窄跑 `test_12*|14*|176*|210*|265*|320*|335*|351*` → `passed 128 / 0 / 0`；收尾快档 `20261101T223134Z-fast-j7` → `[RESULT] passed 1098, failed 0, errored 0, skipped 0, unknown 0`。
- 边界外但同形：`tests/` 里还有一百多处 `capture_output=True` 的直读（同一条运输方式）。这一次只改了共享的器械读数与它的一个同源读者；别处若丢字节，表现会是「JSON 解析不了」而不是这里这种「标签被切」，要不要一起换形状是另一件事。

