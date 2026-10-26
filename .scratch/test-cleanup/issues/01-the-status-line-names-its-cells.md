# 01: 状态行只判"有哪些"，删掉同义反复与散文

**What to build:** 按 `audit-03.md` §2.1 的第 4、5、8、9、16 条改 `tests/test_210_the_status_line_and_the_star.py`。

**Status:** resolved
**Type:** task
**Worktree:** `.dsh/wt/tc01`（branch `test-cleanup/01-status-line`）
**Files:** 只改 `tests/test_210_the_status_line_and_the_star.py`。`src/`、其它 `tests/*` 一律不动。
**Depends on:** 无

- 删 `bare_fragment_problems`、`test_the_status_line_carries_no_bare_fragment` 与它的两个 doctored 自检。产品 `shell.cpp:1072 the_cells_the_status_line_says` 只保留 `kStatusLineCells` 里的 name=value 片段，形状按构造成立。
- `test_a_refused_command_is_in_the_status_line_verbatim`：删掉 `statusbar == "failed: " + step["message"]` 的整句相等；保留 `failed:` 起头与"状态行点名缺失路径"这个值；删掉 `"file not found"` 的散文片段。
- `test_a_held_candidate_is_not_an_edit`：删 `candidate_poses == len(held)`（`app_session.cpp:576` 同一份源）；保留 `gesture_bones == [dragged]`、标题/ dirty / undo 的行为。
- `TheStarIsNotInTheCatalogTest`：删掉扫 `window.title` 目录文本的那条；在 `test_the_edit_wears_the_star_and_the_save_takes_it_away` 里改成在渲染出来的标题上数星——编辑后恰好一颗、装载/存盘后零颗。

**Acceptance:**
- [x] `mise run build`（工作树里）后 `mise run test --no-build --pattern 'test_210*' -j 2` 绿。
- [x] 产品级反证至少两条：把一份标题改成两颗星 → 新判据红；把拒绝消息换一句同义话但保留路径 → 绿。
- [x] 删掉的判据在票的 `## Readings` 里写清：删的是哪一面覆盖、重新立的条件。
- [x] 只改上述文件；没有新产品开关；没有新测试文件。
- [x] 提交到分支，回报 branch + sha + 原始读数。

## Readings

### 改了什么（只改 `tests/test_210_the_status_line_and_the_star.py`）

- 删 `bare_fragment_problems` 与 `test_the_status_line_carries_no_bare_fragment`，连同它的两个 doctored 自检。
- 原 `test_a_refused_command_is_in_the_status_line_verbatim` 改名 `..._with_the_path`：删整句相等，删 `"file not found"` 片段；留 `failed:` 起头与"点名那个缺失的路径"。只为整句相等服务的 `self.step` 一并删掉（它没有第二个调用者）。
- `test_a_held_candidate_is_not_an_edit`：删 `candidate_poses == len(held)`；`gesture_bones == [dragged]`、标题 / dirty / undo 都留（`candidate_poses` 只剩 `[T210-drag]` 那行读数里的一个值）。
- `test_the_edit_wears_the_star_and_the_save_takes_it_away`：不再比整串标题（`clean` / `clean + STAR`），改成在渲染出来的标题上数星 —— 装载、两个显示开关、存盘之后 0 颗，编辑之后恰好 1 颗；另加"这一步没有标题读数"这条前提（原来由整串相等隐式兜住）。
- 删 `TheStarIsNotInTheCatalogTest` 与它用的 `test_82_i18n_catalog` 导入。
- 模块 docstring 按留下的四条重写，末尾一段记这次削掉的四件事与重新立的条件。

### 删掉的覆盖 / 重新立的条件

| 删掉的判据 | 为什么不能泛化 | 重新立的条件 |
|---|---|---|
| 状态行"每一段都是 name=value"（`bare_fragment_problems` + 两个 doctored 自检） | `shell.cpp` 的 `the_cells_the_status_line_says` 按构造只留 `kStatusLineCells` 里的 name=value，散文进不来；这条判的是打印端自己 | 产品把"这一行有哪几段"做成自报的格（例如每段一个 kind） |
| 状态行与判词逐字相等 | `the_status_text_of` 就是 `"failed: " + outcome.message`，而答案里的 `message` 也是同一份 `outcome.message`：同一份源的两个渲染 | 状态行的判词与答案的判词由两个独立维护的来源给出 |
| `"file not found"` 这个成因短语 | 措辞不是产品面；"点名了哪个文件"才是 | 产品把拒绝的成因做成具名格（`reason=`） |
| `candidate_poses == len(gesture_bones)` | `app_session.cpp` 里 `state.candidate_poses = gesture_bones.size()`，同一份源 | 候选姿态数有独立来源 |
| 扫 i18n 目录里 `window.title` 两行有没有星 | 目录文本里有没有某个字符，是散文内容判断 | 已就地重新立：在渲染出来的标题上数星。同一件真事（译文里混进一颗星 -> 编辑后的标题两颗）仍被拦住，见下面的反证 |

### 读数

构建（工作树里）：`mise run build` -> rc=0，`[OK] .../build/mmdm.exe`。

改前（先把改好的文件存到 `build/scratch-01/test_210.new.py`，`git checkout --` 回原文件，产品 exe 一个字没动）：

    $ mise run test --no-build --pattern 'test_210*' -j 2
    [RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0
    counts: cases=9 passed=9 failed=0 errored=0 skipped=0 unknown=0 => green
    [FILE] build/test-results/20261026T133858Z-pattern-j2.txt

改后（副本放回去，同一份 exe），四趟：

    20261026T133650Z-pattern-j2.txt  counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green
    20261026T133808Z-pattern-j2.txt  counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green
    20261026T133821Z-pattern-j2.txt  counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green
    20261026T133915Z-pattern-j2.txt  counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green

用例数 9 -> 7：少的两条正是 `test_the_status_line_carries_no_bare_fragment` 与 `TheStarIsNotInTheCatalogTest.test_the_window_title_rows_carry_no_star`。

### 反证（把捕获的读数改坏，产品源码没动）

驱动 `build/scratch-01/counter_evidence_v2.py`（`build/` 不进 git）：把模块里的 `titles` / `statuses` 换成"读同一跑、改一处"的版本，再跑真实用例，跑完还原。

1. 编辑那一步的 `[TITLE]` 读数改成两颗星（`MikuMikuDream *` -> `MikuMikuDream * *`，即译文里混进一颗）：

        RESULT two-star red=True
        FAIL: ...test_the_edit_wears_the_star_and_the_save_takes_it_away
        after one edit the title is 'MikuMikuDream * *' and it carries 2 star(s), not exactly one
        not one reading of this run carries the star => the arms above spin on nothing

2. 拒绝那一步的状态行换成同义的另一句、只保留缺失路径（`failed: there is nothing at <path>`）：

        RESULT other-wording green=True

   同一份读数上逐条读被删掉的两个臂与留下的那个臂（`build/scratch-01/deleted_arms_210.py`，两份读数：这一跑的真实状态行、以及那份同义副本）：

        the product's real status bar: failed: opening model '<path>' failed:cannot read model '<path>':file not found: <path>
        --- the real answer
          deleted arm  statusbar == 'failed: ' + answer: green
          deleted arm  'file not found' in statusbar:     green
          kept arm     starts with failed: and names the path: green
        --- a legal synonym with the path kept
          deleted arm  statusbar == 'failed: ' + answer: red
          deleted arm  'file not found' in statusbar:     red
          kept arm     starts with failed: and names the path: green

   真实状态行逐字等于 `"failed: " + step["message"]` —— 这正是那条相等臂同义反复的样子；同义的一句让两个被删的臂都红、留下的臂仍绿。

3. 两句正控（未改坏的读数）在上面两个用例上都是绿：`RESULT baseline star green=True`、`RESULT baseline refusal green=True`。

### 未决

- 快档没跑：派单只要 `--pattern 'test_210*'`，并要求不开整档。受影响模块隔离跑了四趟全绿。
- `test_a_save_that_is_refused_leaves_the_star_alone` 仍比 `clean + STAR`（相对比较，`clean` 是这一跑自己读的，票里没点名它）：它没有跟着改成数星，因为那不是这张票的范围。
