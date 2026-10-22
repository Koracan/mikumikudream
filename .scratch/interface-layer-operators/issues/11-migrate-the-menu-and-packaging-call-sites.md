# 11: 迁移第四批调用点（菜单、动作、打包验收与文档）

**What to build:** 菜单动作、面板开关、i18n 点击、打包验收里那条"真的点一遍窗口"、以及两份构建文档里提到那条文法的地方，全部改成脚本里的算子调用；文档里不再有第二套动词表。

**Blocked by:** 07.

**Status:** ready-for-agent

- [ ] 打包验收那一路仍能证明"包里那个程序真的把窗口点了一遍"
- [ ] 面板开关那一档"会话账 0 行、前台记录 1 行"改由"做一次恰好一行"那条统一判词判，不再有特殊档
- [ ] 构建文档里不再出现第二套动词；出现的地方改成算子名 + 参数
- [ ] 反证：把某个菜单项接到空 lambda，判据红并点名那个动作；把它接错到另一条算子，也红

## Comments

实现面：分支 `il/11-migrate-call-sites`（基于 `b923baa6`）。名下 13 处 `window_probe --op` 的调用点改成"落一份
脚本 + `--script`"，脚本落在 `tmp_root.tmp_dir("<模块>")` 下；判词、期望值、反证一律没动。改动文件：
`tests/test_115_menu_face.py`、`tests/test_121_the_digest_operator.py`、
`tests/test_126_the_account_and_the_front_end_record.py`、`tests/test_131_the_old_face_is_deleted.py`、
`tests/test_161_the_menu_turns_the_display_switches.py`、`tests/test_67_help_is_visible.py`、
`tests/test_82_i18n_catalog.py`、`tests/test_91_console_and_executor.py`、
`tests/test_15_packaged_acceptance_extended.py`、`tests/test_06_portable_package.py`、
`tools/check_portable_window.py`、`tools/check_portable.py`、`docs/build/portable.md`、`tests/window_ledger.py`。
`docs/build/qt-gui.md` 无可改：它一次也没提那套方言（只在 `[I18N]` 那条读数里点了入口名）。

判据跟着输入形态走的那几处（逐处）：

- `[STEP]` 的 `op` 那一格：从 `(\S+)` 改成读到 `ok=` 之前为止（脚本里它是算子名加参数，不是退役动词）。
  它后面的每一格（ok / status / action / command / account_* / record_* / upload* / state / message）一个字节
  未动。判据不再拿这一格当把手：test_126 按"第 i 条调用 = 第 i 行读数"对，其余按 action / command / 索引点名。
- test_91 的 `TheCodeFeedingVerbLivesBehindTheInternalEntryTest` → `TheCodeFeedingOperatorLivesBehindTheInternalFaceTest`：
  "拒绝文本给出完整语法"那一族换成"入口帮助报的参数集合 == 入口声明"（`gui_entries_support.declared_params_of`
  对 `rendered_params`，带"从声明里抽掉一条"的反证）；另一条改读 `--api-json`：console 这条算子在 Internal
  那一半，面向用户的条目清单与其它条目的 `--help` 里都没有它。
- test_126 的"面板开关那一档：会话账 0 行、前台记录 1 行"那一段删掉（删的是 `trigger_column_problems` 那张
  手抄的"每条该几行"表与它判的两条断言：`test_the_windows_own_business_grows_the_account_by_zero`、
  `test_the_column_check_goes_red_when_a_window_action_grows_the_account`），改由票 02 那条统一判词
  `account_declaration_support.accounting_line_problems`（读 a_reading：做一次恰好一行）判；它的反证改成
  "一次调用写了两行"必红并点名。同一件事今天由 `accounting_line_problems` 兜（test_183 是它自己的判据）。
- test_67 的"未知动作名按名被拒"改读算子面自己那句拒绝（点名 + 印出它认得的整张名单；rc=1 而不是解析期的 2）
  —— 那句话原来是方言解析那一步说的，`--op` 退役之后没有了。

另有两处产品缺陷（各一个 commit，tech lead 授权）：

1. `src/gui/session_executor.cpp` 的 `run_builtin_script()`：内置脚本跑完要把外层那份会话 access 还回去。
   症状：`mmdm_action_save_project` 是唯一 `landing=script` 的菜单项（`[MENU]` rows=23 operator=19 script=1
   window=3），脚本里经它跑一次内置脚本之后外层绑定被清成 nullptr，后面每一条调用都 `ctx == nullptr` 被拒。
   这就是打包那条窗口路径（导入→擦洗→存工程→回 0→读工程→再擦洗→新建）第 5 步起全断的原因。
2. `src/gui/console_panel.cpp` 的 `ConsolePanel::run()`：外面已经有一层 access 时，那段代码就跑在那一层上。
   症状：从脚本里经 `console` 驱动会话，那条算子被自己"一次调用恰好一行"判词拒掉（own=2），而判词注释
   写着"它跑的代码再落到会话上的那些行是那段代码自己的调用落的"——实现与意图不一致。用户手点控制台时
   `outer == nullptr`，行为逐字节不变。
3. 顺手把同一件事的另一半收回来：借出去那份 context 的前台名（"谁在问"那一格）在那一段里仍旧是 `console`
   （`SessionAccess` 多两格、只有窗口那一份绑定实现），否则上一笔会把它变成外层的 `window_probe` ——
   账按最外层算是对的，前台名不该跟着换：脚本没有去 `set_frame`，是那段代码去的。实测那段代码读到的
   state 文档从 `'surface': 'window_probe'` 变成 `'surface': 'console'`，两行账照落。

读数（都在 `build/test-results/`）：

- 快档 `-j 3`，`test_115/121/126/131/161/67/82/91` + `test_183/66/59` = 215/215 绿
  （`20261022T203441Z-pattern-j3`）；上面第 2、3 笔之后 `test_129/91/183/184/107` = 115/115 绿；
- 打包档 `-j 3`，`test_06 + test_15` = 74/74 绿（`20261022T204000Z-pattern-j3`；窗口路径那 8 条调用在
  净化环境里真的点了一遍，那几行读数一行没缩水）；
- 反证（改坏产品、不改判据）：把 `mmdm_action_view_grid` 接成 `appearance` ⇒ test_161 红并点名
  "mmdm_action_view_grid: it runs appearance instead of render_display"（`20261022T202513Z-pattern-j3`）；
  把 `mmdm_action_view_reset_physics` 接成一条读数 `appearance`（"点了却什么都没做"）⇒ 产品自己那条
  "恰好一行"判词当场拒掉它（"declared a doing ... wrote 0 accounting line(s)"），test_115 红
  （`20261022T202950Z-pattern-j2`）。复原之后两族全绿。

窗口预算一个数都没动（没有合并或拆分启动，四个模块的冷启计数与预算逐条相等）；理由里只把 test_126 那两条的
"op 串"改成"脚本"。
