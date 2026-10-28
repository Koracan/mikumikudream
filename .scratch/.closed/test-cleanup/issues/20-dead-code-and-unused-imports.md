# 20: 收掉这一族留下的死代码

**What to build:** 删掉这一波确认无读者的死代码：`tests/account_declaration_support.py` 的 `capped()` / `the_two_faces_that_must_differ()`；`tests/test_62_viewport_timeline_binding.py` 的 `actions` 家族、`hashlib` / `FIXTURE_BONES`（确认无读者）。`BATCH_NUMBERS` 仍被 test_177/178 用，留。

**Status:** done
**Type:** task
**Worktree:** `.dsh/wt/tc20`（branch `test-cleanup/20-dead-code`）
**Files:** `tests/account_declaration_support.py`、`tests/test_62_viewport_timeline_binding.py`。其它文件禁止改。
**Depends on:** 无

## Readings

### 删了什么，凭什么算死代码

AST 扫过 `tests/` + `tools/` 下全部 `.py`（`ast.Name` / `ast.Attribute` / `ast.Import` 三路），删前这些名字在各自定义处之外零出现：

| 名字 | 位置 | 删前的读者 | 删后 |
|---|---|---|---|
| `capped()` | `tests/account_declaration_support.py:47` | 只有定义行 | 0 |
| `the_two_faces_that_must_differ()` | `tests/account_declaration_support.py:57` | 只有定义行（票 07 删掉会话账那一族之后没有读者） | 0 |
| `actions()` | `tests/test_62_viewport_timeline_binding.py:342` | 只有定义行 | 0 |
| `ACTION_CELLS` / `ACTION_HEAD` / `ACTION_SIG` | 同上 :87 / :95 / :117 | 只被 `actions()` 的函数体读 | 0 |
| `import hashlib` | 同上 :7 | 只有 import 行，模块内一处 `hashlib.` 调用都没有（摘要一律按 `HEX64` 正则判） | 0 |
| `FIXTURE_BONES` | 同上 :26 | 只有赋值行 | 0 |
| `capped_of()` / `record_only_problems()` / `BATCH_NUMBERS` | — | 有读者（`record_only_problems` 用 `capped_of`；test_126 用 `record_only_problems`；test_177/178 用 `BATCH_NUMBERS`） | 留 |

### 哪一面覆盖没了、重新立的条件

- 没有一条判据被删。两侧跑同一份 AST 计数：`test_62` 改前改后都是 108 条 `assert*`、14 个 `test_*` 方法，名字逐一相同；`account_declaration_support.py` 两侧都是 0 条 assert（helper 不带用例）。
- `[OK] window action` 这一族行文，test_62 那份读者表没有被任何一条断言用过；同一行今天由 test_59 / test_60 / test_61 / test_63 / test_64 / test_65 / test_66 / test_82 / test_112 / test_115 / test_161 / test_193 各自解析并判，test_62 里那份是重复的解析器拷贝。重新立的条件：test_62 自己开始判动作行的那一天。
- `hashlib` / `FIXTURE_BONES`：模块内没有判据读它们（摘要是 `HEX64 = r"[0-9a-f]{64}"`，骨骼数是 `state_cells(...)["bones"]`），删掉不改变任何断言。同名的 `FIXTURE_BONES` 在 test_59 / test_60 / test_61 / test_64 各有自己一份且都有读者，未动。

### 反证

死代码没有产品面可改，所以反证放在两头：被删的确实零读者，留下的那份仍然咬人。

- 零读者（机械证据）：见上表的 AST 扫面；删后在进程里 `getattr(account_declaration_support, "capped")` 与 `"the_two_faces_that_must_differ"` 都不在了（AttributeError 面），`capped_of` / `record_only_problems` 还在。
- 留下的那份仍然咬人（喂坏读数）：`record_only_problems({"op": "render_display", "account_delta": 0}, "viewport")` → `[]`；把同一份读数的 `account_delta` 改成 1 → 1 行，点名 `render_display` 与 "wrote 1 line(s) to the SESSION ACCOUNT"；同一份 `raw` 给 500 字符时，消息里的那一截被 `capped_of` 截到 400 字符（整条 669 字符）。也就是说删掉的只是没有读者的那半边，test_126 读的那半边原样在。
- 进程级：import 之后 `capped` / `the_two_faces_that_must_differ` 不存在、`capped_of` / `record_only_problems` 在，两者合起来就是"删干净了"这条的反证面。

### 读数

- 树 `56013848`，分支 `test-cleanup/20-dead-code`，`mise run build` 之后 `build/mmdm.exe` sha256 `2b64bd7681d57e568e7d9bc24df38046fe4029abb62c88b10e0af22f80c264f6`（下面每一趟都用这同一份 exe）。
- 票面命令 `mise run test --no-build --pattern 'test_62*|test_126*|test_177*|test_178*|test_181*' -j 2`，五趟：
  - `20261026T145958Z-pattern-j2`：`cases=33 passed=33 failed=0 errored=0 skipped=0 unknown=0 => green`（33.5s）
  - `20261026T150054Z-pattern-j2`：`cases=33 passed=28 errored=5` —— 唯一红是 test_178 的窗口探针 `rc=3221225477`（0xC0000005）在 `setUpClass` 里崩，无 stdout，见未决
  - `20261026T150139Z-pattern-j2`：绿
  - `20261026T150614Z-pattern-j2`：绿
  - `20261026T150659Z-pattern-j2`：绿
  - `20261026T150911Z-pattern-j2`（提交之后，`dirty=no`）：`cases=33 passed=33 => green`
- `test_178*` 单跑四趟（`20261026T150243Z` / `150257Z` / `150311Z` / `150326Z`）：每趟 `cases=5 passed=5 => green`。
- `test_178*|test_62*` 并发复现三趟（`20261026T150417Z` / `150452Z` / `150525Z`）：每趟 `cases=19 passed=19 => green`。

### 未决

- `20261026T150054Z` 那一趟的 5 条 error：窗口探针（`mmdm_gui.exe`）`rc=3221225477` = 0xC0000005 访问违例，在 `setUpClass` 就崩，退出前没有一行输出。同一份 exe（sha256 同上）在另外四趟全绿，`test_178*` 单跑四趟、`test_178*|test_62*` 并发三趟也都绿，所以是偶发；本票只删测试侧的 Python 死代码，`src/`、exe、argv 与 env 都没动，那 5 条 error 与这次改动无关。要开产品票得先拿到那份 `mmdm_gui.exe` 的崩溃栈（WER dump 或 cdb 附加），触发条件今天还不知道。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_62*|test_126*|test_177*|test_178*|test_181*' -j 2` 绿（五趟里四趟绿，唯一一趟红是一次偶发的窗口探针 0xC0000005，见未决）。
- [x] `grep` / AST 扫面证明被删名字在 tests 里零读者（docstring 历史除外）。
- [x] 只改上述文件；提交并回报 branch + sha。
