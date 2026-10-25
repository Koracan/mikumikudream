# 09: 状态行只说四格，未存盘在标题栏一颗星

**What to build:** 会话状态那份结构一个字不动，但显示到状态行时按一份字段名清单过滤：只留撤销深度、撤销游标、物理开合、预览模式，再加上这一条命令的结果（失败那一句与产物摘要），前缀保留。工程未存盘时标题变成"标题 + 空格 + 星"，存盘后恢复，只在值变化时重设标题，星不进翻译目录——**星只认"工程未存盘"，与候选姿态无关**。"物理 Profile 来自哪"与"装载到第几帧"今天只存在于状态行里，补进会话状态那份机读答案（additive），好让状态行敢把这两格交出去。两处原先从状态行读格子的既有判据挪到它们的真出处。词汇表新增一条"未存盘"。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 状态行只剩那四格与这一条命令的结果；失败时仍然原样说出那一句判词
- [x] 前缀保留，脚本那几条读状态行的正则仍然命中
- [x] 会话状态那份机读答案多出"Profile 来自哪"与"装载到第几帧"两格，现有格一个都没改意思
- [x] 原先从状态行读"有模型"与"Profile 来源"的两条判据改成读它们的真出处之后仍然绿
- [x] 编辑一次：标题出现星；存盘后星消失；只翻一个显示开关不产生星
- [x] 拖一根骨但不落笔：没有星（候选姿态不是编辑）
- [x] 词汇表新增"未存盘"一条，索引摘要加一句

## Answer

- 状态行只有一处写法：`MainWindow::the_cells_the_status_line_says()` 只从 `describe_state()` 那一份 k=v 里挑 `kStatusLineCells`（`undo_depth` / `undo_cursor` / `physics` / `preview`）。四处写状态行的地方（`the_status_text_of` 与 `apply_outcome`、指针那条路的拖动帧、同步缝的两处）现在都走 `write_the_status_line` / `write_the_session_status_line`，没有第二份渲染。
- 标题：`the_window_title()` 是 `window.title` 加（`dirty` 时）一个空格加星；`the_title_follows_the_save_point()` 只在标题真的变了才 `setWindowTitle`；`retranslate_ui` 也走它，所以星不因语言切换而掉。星不进翻译目录（`i18n/catalog.tsv` 的 `window.title` 行原样）。
- 机读状态多两格：`load_end`（紧接 `end_frame`）、`profile_origin`（紧接 `profile`），都是 `WithTheSession`；值取自 `AppState::load_end_frame` / `AppState::profile_origin`，都是既有的那一格，没有第二处比较。
- 探针每一步多一行 `[TITLE] window op N title='...'`（与 `[STATUS]` 同一处印），是标题那一格唯一的读数。
- 词汇表新增"未存盘"（消费者只有关闭窗口那一问与标题栏那颗星）；ADR-0051 的决定里加一条"读者不是第二处住址"；`docs/adr/summary.md` 那一行加同样一句。

## Comments

### 命令与读数

构建（每次改完源码都先 build）：

    $ mise run build
    [INFO] build
    [OK] build\mmdm.exe

窄跑（先红 → 再绿）。三条注入各改一处、重编、跑本模块、跑完从副本改回去：

1) 状态行那份名单多印一格（把 `has_model` 加进 `kStatusLineCells`）：

    [FAIL] test_210_...TheStatusLineSaysFourCellsTest.test_a_successful_line_names_exactly_the_four_cells:
      op #11 prints ['has_model', 'undo_depth', 'undo_cursor', 'physics', 'preview'] where the status line
      says only ['undo_depth', 'undo_cursor', 'physics', 'preview']:
      'session:has_model=1 undo_depth=1 undo_cursor=1 physics=on preview=real-time'
    counts: cases=8 passed=7 failed=1

2) 星的条件换成"有会话就有星"（`session_.state().has_session`）：

    [FAIL] ...TheStarFollowsTheSavePointTest.test_the_edit_wears_the_star_and_the_save_takes_it_away:
      not one reading of this run carries the star => the arms above spin on nothing
    [FAIL] ...TheStarFollowsTheSavePointTest.test_a_save_that_is_refused_leaves_the_star_alone:
      after the refused open the title is 'MikuMikuDream *', not 'MikuMikuDream * *'
    counts: cases=8 passed=6 failed=2

3) 星的条件换成"脏或有候选"（`dirty || gesture_bone >= 0`）—— 这条钉的是"拖了没落笔 ⇒ 没有星"：

    [FAIL] ...TheStarFollowsTheSavePointTest.test_a_held_candidate_is_not_an_edit:
      the read after it: the title is 'MikuMikuDream *'; a candidate pose is not an edit
      (expected 'MikuMikuDream')
    counts: cases=8 passed=7 failed=1

改回去之后（`mise run test --pattern 'test_60*|test_65*|test_210*' --no-build -j 3`）：

    [RESULT] passed 41, failed 0, errored 0, skipped 0, unknown 0
    counts: cases=41 passed=41 failed=0 errored=0 skipped=0 unknown=0 => green

两条挪了出处的判据：把它们的旧版（`git show HEAD:...` 落回原位、旧版先拷到 `build/test-tmp/t210-scratch/`）对着新二进制跑一遍，是红的，原样输出：

    [FAIL] test_60_file_actions.ErrorSurfaceTest.test_a_successful_command_puts_the_session_state_back_into_the_status_bar:
      AssertionError: 'has_model=1' not found in 'session:undo_depth=0 undo_cursor=0 physics=off preview=export'
    [FAIL] test_65_physics_in_the_window.TheBuiltinFallbackIsTheSameProfileTest.test_the_fallback_is_named_and_not_silent:
      AssertionError: 'profile_origin=builtin-default' not found in
      'session:undo_depth=0 undo_cursor=0 physics=on preview=export'
    counts: cases=33 passed=31 failed=2

改成读机读会话状态（脚本最后一步 `mmdm.invoke_operator('state')['data']`）之后转绿（上面那 41 条跑里）。

新模块 `tests/test_210_the_status_line_and_the_star.py` 自己的两跑读数（原样）：

    [T210-status] 12 line(s); each says ['undo_depth', 'undo_cursor', 'physics', 'preview']
    [T210-cells] physics 'off' -> 'on'; undo '0'/'0' -> '1'/'1'; preview 'export' -> 'real-time'
    [T210-star] titles: ['MikuMikuDream', 'MikuMikuDream', 'MikuMikuDream', 'MikuMikuDream', 'MikuMikuDream',
                 'MikuMikuDream *', 'MikuMikuDream', 'MikuMikuDream', 'MikuMikuDream', 'MikuMikuDream',
                 'MikuMikuDream', 'MikuMikuDream']
    [T210-drag] gesture_bone=1 undo_depth='1' dirty='0' title='MikuMikuDream'
    [T210-catalog] window.title rows: [('en', 'MikuMikuDream'), ('zh', 'MikuMikuDream')]

带宽一点的窄跑（探针 / 状态行 / 机读状态那几族）：

    $ mise run test --pattern 'test_13|test_59*|test_112*|test_126*|test_185*|test_192*|test_195*|test_196*|test_198*|test_141*|test_105*|test_188*|test_194*|test_199*|test_15_timeline|test_36*|test_62*|test_64*' --no-build -j 3
    [RESULT] passed 209, failed 1  -> 就地改 test_126 那一条之后 test_126*|test_112* 19/19 绿

### 偏差（tech lead 必须知道的两处）

- `src/gui/the_catch_up_seam.cpp` 也直接写状态行（两处），不在这一票的文件边界里，但它是除 `shell.cpp` 之外的第二份渲染：留一处"整份会话状态"就与这一票的形状冲突。改动只有两行（改成调 `write_the_session_status_line()`，`has_session()` 那个守卫留在原处），没有别的。
- `tests/test_126_the_account_and_the_front_end_record.py` 里 `test_the_status_bar_can_be_read_for_the_most_recent_thing` 从状态行读 `account_lines=` —— spec 的 Testing Decisions 只点了"有模型"与"Profile 来源"那两条，这是第三条。按"要红的既有判据按新期望就地改"就地改成读那四格（keypose 之后撤销深度与游标从 0 变 1），不删用例、不留兼容分支。

### 判不了的一件事

标题"只在值变化时重设"没有读数：产品把同一个标题重设一百次，外面看不出来。这一票不立那条判据。

### 快档

    $ mise run test --no-build -j 3        # 全快档（提交之后、重编之后的那一次）
    [RUN] tier=fast jobs=3 elapsed=459.5s cases=1548 pass=1548 fail=0 error=0 skip=0 unknown=0
    counts: cases=1548 passed=1548 failed=0 errored=0 skipped=0 unknown=0 => green

（提交时 pre-commit 的 clang-format 动过 `src/gui/shell.cpp` 的排版，只动空白与换行：重编之后
`test_210*|test_60*|test_65*|test_126*|test_67*|test_82*` 56/56 又跑了一遍绿，然后再跑一次全快档，读数在上。）
