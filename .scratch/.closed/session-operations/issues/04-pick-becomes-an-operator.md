# 04: `pick` 成为算子

**What to build:** 在视口里点一下的那个选择动作有一条算子名，参数是两格数值；窗口里那条路径改走它。行为与今天逐字相同：命中选骨、点空清选择，账仍记会话账。

**Blocked by:** 03

**Status:** done

- [x] 算子存在、用户可见、参数是两格数值；机读出口报得出它
- [x] 窗口里那处路径走算子，不再直调会话操作
- [x] 行为逐字相同：命中 / 未命中的结论、账上那一行、状态文档里的选择格（同一跑里对照）
- [x] 反证：参数少给一格、或给一段非数值文本 → 具名拒绝、什么都没做（退出码是「拒绝了」那一档）

## Comments

### 做了什么

一、**表里多了一行**（`src/session/session_decls.cpp`，位置在 `select_bone` 与 `select_model` 之间 ——
表序就是机读出口与帮助的顺序）：

- 名字 `pick`；两格参数 `x` / `y`，都是 `ParamType::Number`、都 `required`、都在 `kWayInvoke`
  那一条路上（说明里各写清那一对像素是"视口控件自己的像素、原点在左上"）；
- `doc` 一句英文（用户会在帮助与文档里看到它）："click one viewport pixel: the bone under it becomes
  the selection, and a click that hits no bone clears the selection: pick(x, y)"；
- `kind=Action` / `context=Session` / `creates_the_session=false` / `face_note` 空 /
  `face_kind=Interactive`：与 `set_frame` 那一档同形（必填的两格数值 ⇒ 需要一份现成的会话）；
- 最后一格是 `gui::kPickRow`（新符号，`src/session/session_rows.h` / `.cpp`）。

二、**那一行的两个实施格**（`src/session/session_rows.cpp`）：`refusal_pick` 的第一句是
`before_touching_the_session("pick")`（没有会话 ⇒ 那一句具名拒绝），`run_pick` 的第一句就是
`refusal_pick` —— 同一段判定、两个问法，所以"拒绝 = 什么都没做"在这一行上也成立。随后把
`AppSession::pick` 交回来的结论折成 `OperatorResult`（log 一行 + 数据那一半照旧是那份状态文档）。
**结论那一句与人读的文本一个字节都没动**：它仍然写在 `AppSession::pick` 里
（`src/session/app_session_edit.cpp` 这一票没有改它的任何一行）。

三、**窗口那处改走算子**（`src/gui/shell.cpp` 的 `MainWindow::run_window_op`）：
`case WindowOpKind::Pick` 不再直调 `session_.pick(...)`，改成
`console_binding_->run_the_operator("pick", {{"x",…},{"y",…}}, …)` + 把答案折成一份 `AppOutcome`。
两格数值写成参数文本用的是 `mmdm::json::number`（`%.9g`：仓库里"一个数写成文本"的那一份，也是结论
里印像素用的那个写法），读回来仍是同一对 float32，所以结论里印出来的像素逐字不变。

四、**一处折叠**（`src/gui/session_executor.h` / `.cpp`，新函数 `fold_the_answer`）：
"一条算子的一次调用 -> 一份 `AppOutcome`"从 `run_the_operator_row` 里抽出来，成为**唯一**一处 ——
跑过了 = 结论那一句是答案自己的 log（`one_line_verdict` 那一个读法）、状态与视图是那一跑自己的状态；
没跑（注册表里没有 / 参数不对 / 上下文规则不许）= 一句具名拒绝、这一下记在前端记录里。菜单那一行与
窗口那条逐 op 的路现在读同一份（票 05 会再用它）；原来散在两处的拼法与那两句 `state` / `views`
赋值收敛到它。

五、**删掉那份第二来源**（`src/session/app_session.cpp`）：`the_session_is_the_one_it_acts_on` 里
"没有会话名字、但真的改了会话"的名单里那句话与 `pick` 一起删了 —— 它现在是表里 `kind=Action` 的一行，
"它真的动了会话"由那一行说。行为不变（两条路都判一行**会话账**）。

### 行为逐字相同（同一跑里对照，真跑过）

同一个探针跑两次（改动前：`case WindowOpKind::Pick: outcome = session_.pick(...)`；改动后：走算子），
op 串 = 开模型 + 开动作 + `pick:349,642`（命中）+ `pick:5,5`（点空）+ `select:1` + 再点一次 +
`select:0` + 再点一次；另一次跑 `pick:10,10`（没有会话）。两趟的 `[STEP]` 行 diff：

```
$ diff -u before.txt after.txt
@@ -9,4 +9,4 @@   （前 9 行 = 8 条带会话的 op，逐字相同；只有最后一条不同）
-[STEP] window op 0 pick:10,10 ok=0 status=refused action=pick command=pick account_delta=0 account_lines=0
-   record_delta=1 record_lines=1 … state=has_session=0 … message=viewport pick (10, 10): there is no session
-   yet (first new project / import a model) - picking wants the bone world positions computed by the evaluator
+[STEP] window op 0 pick:10,10 ok=0 status=refused action=pick command=pick account_delta=0 account_lines=0
+   record_delta=1 record_lines=1 … state=has_session=0 … message=pick: refusing: the interactive context
+   carries no scene (ctx.scene == nullptr), so there is no session to act on and nothing was done
```

- **命中 / 点空 / 再点**：`message=`（结论那一句，含 pixel 与 candidates / hit / t）、`state=`
  （`selected_bone=` / `selected_name=` 那两格就在里面）、`action=pick` / `command=pick`、
  `account_delta=1` / `record_delta=0` 与累计 `account_lines` —— 八条 op **逐字相同**。
- **一次点击恰好留一行账**：命中与点空都是 `account_delta=1 + record_delta=0`；没有会话那一下是
  `account_delta=0 + record_delta=1`（和、恒为 1），与改动前逐字相同。
- **账上那一行**：`compose()`（`AppSession::finish`）这一票没有动，账行 = `[OK] pick: <message> | <state>`；
  原文经控制端口读回来是
  `[OK] pick: selected bone #1 '支点'(a viewport pick and an outline row click land on the SAME selected_bone
  and the same verdict); pixel (349, 642): candidates 4 bones / hit 1 bones, verdict bone, t=26.5536804 |
  has_session=1 … selected_bone=1 selected_name='支点' …`（与探针那一行里的 `message=` + `state=` 同一份字节）。
- **唯一的差异是"没有会话"那一句**（见下面"判断"第一条）。

### 反证（都真跑过，读数抄在下面）

1. **少给一格参数**（只给 x）：`rc=2 refused=True data=False account_lines=0 selected_bone=-1`，
   那一句是 `operator 'pick' requires --y`。什么都没做（账 0 行、选择格 -1）。
2. **一段非数值文本**（`y='abc'`）：`rc=2`，那一句是框架那一处拼的
   `operator 'pick': refusing: --y must be a number (got 'abc'); nothing was done`（`param_text_problem`
   / `not_this_type`），什么都没做。
3. **点了但会话里什么都没变**（没有会话、两格参数都合法）：`rc=2`（"拒绝了"那一档），
   `pick: refusing: the interactive context carries no scene (ctx.scene == nullptr), so there is no session
   to act on and nothing was done` —— 是**拒绝**，不是"跑了但判定否"（1）。这也是"窗口那处真的走了
   算子"的行为证据：这一句只可能出自算子那一面（改动前是会话实现自己那句）。
4. **判据那一侧**（同一个判定函数喂坏输入）：
   - `test_142` 的两个数：把 `OPERATOR_COUNT` 写回 46 → 红两条并点名
     `47 distinct names come out of 48 declarations` / `the registry reading covers 47 entries and the
     registry has 46`；改回 47 转绿。
   - `test_27` 的名字集合：控制臂 `sorted(registry) == sorted(OPERATOR_NAMES)` → `True`（47 / 47）；
     反证把 `pick` 从那份清单里摘掉 → `False`，并点名 `['pick']`。
   - `test_64` 那一臂的"缺什么"：控制臂 `("carries no scene", "no session to act on")` 都在答案里 → 空；
     反证喂**旧**那一串 `("there is no session yet",)` → 缺 `['there is no session yet']`。

### 验收计数

- `CMAKE_BUILD_PARALLEL_LEVEL=12 mise run build`：绿。两个 exe（`build/mmdm.exe` / `build/mmdm_gui.exe`）
  与四个 C++ 器械（`motion_edit_invoke_identity_test` / `operator_answer_carries_data_test` /
  `operators_install_test` / `session_state_shape_test`）都在。
- `mise run test --no-build -j 12`（快档整档）：**2907 cases / 2907 passed / 0 failed / 0 errored /
  0 skipped / 0 unknown => green**（读数：`build/test-results/20261018T094733Z-fast-j12.txt`）。
  这一趟里被我改过判据的三个模块（test_27 / test_64 / test_142）全绿。
- `build/mmdm.exe --api-json`：`schema=mmdm.api/7`（**号没动**，按分工留给票 11）、`operators=47`，
  `pick` 那一条：`{"name": "pick", "summary": "click one viewport pixel: …: pick(x, y)", "visible": true,
  "ways": ["invoke"], "requires_context": true, "context_requirements": ["window", "session"],
  "writes_edit_data": false, "answer_carries_data": true, "params": [{"name": "x", "required": true,
  "ways": ["invoke"], "type": "number"}, {"name": "y", "required": true, "ways": ["invoke"],
  "type": "number"}]}`。
- `build/mmdm_gui.exe --api-json`：`schema=mmdm.api/7`、`operators=49`（47 + 界面层那两条），里面有
  `pick`。
- `build/mmdm.exe --help pick`：`usage: mmdm pick --x <value> --y <value>`，两行参数都是 `number` `required`；
  全局清单第 77 行有 `pick`。命令行那个前端没有交互路 ⇒ `mmdm pick --x 1 --y 1` 是 `rc=3`
  （`operator 'pick' has no headless execute()`），与这一族别的行同形。

### 判断（需要复核的）

1. **"没有会话"那一句换了**（唯一一处行为差异，且不在票面"逐字相同"的三样里）：以前是
   `AppSession::pick` 自己那句 `viewport pick (x, y): there is no session yet …`，现在是这一族那句
   `pick: refusing: the interactive context carries no scene …`。原因是框架那条上下文规则排在那一行
   自己的 `refusal` 之前（`kNeedsSession` 问的是上下文里有没有场景），而 `pick` 现在和 `set_frame` /
   `toggle_physics` 是同一族 —— 这正是"同一条动作在四个前端上拒绝码与措辞逐字相同"那条承诺。
   票 10/11 把菜单那条路搬到算子面时，`toggle_physics` 那一臂也是这样搬的（`tests/test_65` 的注释里
   写着同一句话）。对应判据 `tests/test_64_window_input_parity.py` 那一臂已改到新事实（仍判 refused /
   `command=pick` / 恰好一行账落在前端记录里 / 缺的是"没有会话可动"），反证见上面第 4 条第 3 点。
2. **`AppOutcome::pick_*` 那几格成了死数据**（`pick_attempted` / `pick_hit` / `pick_bone` / …）：
   它们仍由 `AppSession::pick` 写在它自己那份 `AppOutcome` 上，而窗口那一份是从答案折回来的，不再带
   它们。今天仓库里没有第二读者（`grep pick_` 只命中 `app_session.h` 与 `app_session_edit.cpp`），所以
   是死数据、不是行为变化；删它是改 `AppOutcome` 的对外形状，单独一次改动，本票没动。
3. **"改红的"对照没有基线**：这棵树没有改动前的快档读数（spec 把那一趟留给收尾那一票），所以上面
   "全绿"的射程是"改动之后这一趟"，不是"这次只改红了 N 条"。为了替代它，本票把改动前后的行为对照
   做成了同一台机器上的两趟探针（见"行为逐字相同"那一段），并逐条给出我动过的三个判据模块的反证。
4. **窗口那处的接口选择**：用的是窗口自己那一份 `console_binding_`（`WindowSessionAccess`，surface =
   "console"），与菜单那一行、控制台、探针走同一条 `run_the_operator`（那一处借上下文、跑之前 / 跑完
   那两件窗口杂务都在它里面）。surface 那一格只进答案里的状态文档，而窗口这条逐 op 的路读的是会话
   自己的 `state_text()`，所以窗口读数一个字节都没变（上面那 8 条 op 的 `state=` 就是证据）。
