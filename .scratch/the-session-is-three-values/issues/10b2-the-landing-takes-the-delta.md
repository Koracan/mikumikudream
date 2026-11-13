# 10b2: 落地点连 EditDelta 一起搬进新层

**What to build:** 一条写编辑数据的调用今天在新层上丢掉它写下的那一笔账。写门（`core/edit_data_write.h` 的 `write_a_bone_key` / `write_a_morph_key` / `write_a_controller_key` / `drop_the_controller_track_named` / `write_an_ik_switch` / `write_the_motion` / `write_the_graph` / `add_a_model` / `remove_a_model` / `move_a_model` / `write_a_camera_key` …）都交出一个 `EditDelta *out`，新层的实现也算出了它（`camera_family.cpp`、`gizmo_collapse.cpp`、`gizmo_takeover.cpp` 里那些 `EditDelta delta;`），却没有人把它交给史：旧的落地点 `LandTheEdit::take_the_edit(EditData edit, const EditDelta &delta)` 把它交给 `EditStack::note_the_delta_of_this_scope`，而新层的 `session::land(Session &&onto, Written &&)` 只搬值。于是新层写下的那一步在史那一侧没有账：收尾那次检查点（`operators_next/history_family.cpp` 读 `history.unclaimed_deltas()`）在新层上永远报 `"deltas":0`。

这一票把"这一次调用写下的账"变成答案的一部分并交给落地：答案带它写的那一串 delta（旧层的 `OperatorResult::the_edits` / `TheEditThisCall` 已经是这个形状：一条骨键之后丢掉同名的控制器轨是两笔），`land()` 在把值移过去之后把它们交给落定之后的 `EditStack`（`note_the_delta_of_this_scope` 是值上的一次追加，落定仍然是整份替换、仍然是移动式）。形状由实现者定（delta 作为答案的一格进 `Written` 包，还是作为 `AnswerCommon` 的一格由口交给落地），锁死的只有一条：delta 只有一条路，写门产出、答案携带、`land()` 交给史。

**Blocked by:** 10b

**Status:** ready-for-agent

- [ ] **先让 `deltas` 能变**（用户裁决 2026-11-13，这一条排在最前）：一条写编辑数据的调用落地之后，收尾那次检查点答案里的 `"deltas"` **非零**；今天它是常数 0（改前那一条读数一并贴出来，与改后并排）。这一条单独成立、不依赖"逐字相同"——它判的是"这一格是读数还是常数"
- [ ] 一笔 delta 只有一条路：`git grep -n 'note_the_delta_of_this_scope' -- src` 只剩实现 `EditStack` 的那一处、旧落地点那一处（11 之前还在）与 `land()` 那一处（贴读数）
- [ ] **再做逐字相同**：一条 `{document,view}` 写面的算子落地之后，史那一侧的账与旧层逐字相同：同一棵树的两份（改前 / 改后）各跑一次"`open_session` → `add_model` → `motion_set_key` → `state`"，比 `state` 的 `undo_depth` / `undo_cursor` / `history` 身份、`push_a_checkpoint` 答案里那一格 `"deltas":N`、以及那一步 `UndoEntry::serialized()`（label + 每条 delta 的文本）—— 两边逐字相同（贴两边的读数）
- [ ] 一步一层作用域仍成立：一次调用写下的那几笔 delta 落在这一层的那一格上，作用域收尾推一格；`push_the_checkpoint` 那条"值没换就不推、note 过的 delta 一起丢"的规则不变（反证：只写视图的调用之后 `deltas` 与 `depth` 都不动）
- [ ] 撤销 / 重做仍报得出它那一格：`undo` 的答案里 label 与 delta 数与旧层相同（贴两边）
- [ ] 一条调用落几笔的写（一条骨键顺带丢掉同名的控制器轨）在史那一格里是两笔，与旧层同形
- [ ] 旧层不长大：`TimelineSession::take_the_edit` 那一侧只减不增（旧宿主在 10b3 之前仍在用它的那一份，11 才删）
- [ ] 器械 `instrument done steps=442 failures=0` 逐字不变；fast 134 绿；full 196 绿（先 `mise run portable-build`）
- [ ] 没有为迁移留兼容口（别名、转发、兼容 accessor、临时打包结构、旧签名并存）

## Comments

为什么在 10b4 之前：三条写 `{document, view}` 的界面算子（`gizmo_mouse`、`properties_field`、`viewport_key`，写面锁死）落地时必须有这笔账。没有它，这三条要么把写面写成谎（声明写 document 而实际写在别人手里），要么继续走旧落地点——两条都被票面禁。

为什么 delta 不是"又一份状态"：它是这一次调用的返回值（`TheEdits` 这一串就是旧层的说法），落进 `EditStack` 的那一份是值的一部分（`UndoEntry::deltas`，与今天同形）。不新开格子、不缓存、不跨调用。

一处今天就能看见的洞（本票的由来）：`operators_next/history_family.cpp` 的检查点读 `history.unclaimed_deltas()`，而新层没有任何一路把 delta noted 进去；器械的史探针只读步数与标签，所以这个洞今天是绿的——它是"绿在看的那几格"的洞，不是"行为对"。

两条优先级（用户裁决 2026-11-13）：**先让 `deltas` 能变，再做逐字相同。** 顺序不能倒——"逐字相同"比的是两份读数，而今天那一格是常数；先做相同，两份读数会一起是 0，谁也证明不了什么。改前那一跑要留下，它与改后并排才是这一票的第一条读数。

今天的准确形状（`git grep` 在 `da753c25` 上）：

```
$ git grep -n 'EditDelta' -- src/operators_next
src/operators_next/camera_family.cpp:161:    EditDelta delta;
src/operators_next/gizmo_collapse.cpp:194:    EditDelta delta;
src/operators_next/gizmo_collapse.cpp:485:                EditDelta delta;
src/operators_next/gizmo_collapse.cpp:599:        EditDelta delta;
src/operators_next/gizmo_takeover.cpp:151:    EditDelta delta;
$ git grep -n 'note_the_delta_of_this_scope' -- src/session_next src/operators_next src/host_next
src/session_next/undo.cpp:193:void EditStack::note_the_delta_of_this_scope(const EditDelta &delta) { unclaimed_.push_back(delta); }
$ git grep -n 'unclaimed_deltas' -- src
src/operators_next/history_family.cpp:37:    const std::size_t noted = history.unclaimed_deltas();
src/session/timeline_digest.cpp:590:    const std::size_t in_flight = undo_stack_.unclaimed_deltas();
```

五处产出、一处定义、零处交付；读者有两处，一处是新层那个检查点（它因此永远读到 0），一处是旧层史摘要的"还在飞"那一格。这是"写门产出、没人交出去"的完整证据，也是这一票的起点。
