# 10b2 报告：落地点收下 `EditDelta`

分支 `stageii/10b2-the-landing-takes-the-delta`，基线 `c2f7a9b6`（开工先 `git merge main` 一次，把那两条裁决拿进来）。

两个提交：`3f9d7d15` 写门产出、答案携带、`land()` 交付这三处的一次改动；`c0b35ba7` 器械多读那一格（下面第六节的红绿与第二笔的证据都要它）。旧树一个字节没动：`git diff --numstat c2f7a9b6 HEAD -- src/core src/session src/operators src/gui src/cli src/control src/eval src/bake src/io src/physics src/report src/fixtures src/cpu_render` 零行。

## 一、一条路：产出、携带、交付

三处，各一份，中间没有第三个搬运点。

| 那一处 | 文件 | 它是什么 |
| --- | --- | --- |
| 产出 | `src/operators_next/write_gates.h/.cpp` | 这一层**唯一**调用写门的地方：`WrittenEdit` = 值 + 这一笔的 delta + 拒绝理由；十二个包装函数（骨键、形态键、控制器键、丢同名控制器轨、IK 开关、整份动作、镜头键、镜头轨、整份文档、加/删/挪模型）都是"调门、把 delta 收在结构里、把值和账一起交回" |
| 携带 | `src/operators_next/answer.h` | `using WriteAccount = std::vector<EditDelta>;` 与 `AnswerCommon::deltas`：这一次调用写下的那一串账随答案走（旧层 `OperatorResult::the_edits` 那一格的对应物） |
| 交付 | `src/session_next/landing.h` | `land()` 把三格移过去之后，把答案那一串 delta 交给**落定之后**的 `EditStack` |

读数两条：

```
$ git grep -n 'EditDelta' -- src/operators_next
src/operators_next/answer.h:64:using WriteAccount = std::vector<EditDelta>;
src/operators_next/write_gates.h:18:    EditDelta delta;

$ git grep -n 'note_the_delta_of_this_scope' -- src
src/session/timeline_controllers.cpp:202:        undo_stack_.note_the_delta_of_this_scope(deltas[index]);
src/session/timeline_digest.cpp:576:    undo_stack_.note_the_delta_of_this_scope(delta);
src/session_next/landing.h:72:                landed.history_.note_the_delta_of_this_scope(delta);
src/session_next/undo.cpp:193:void EditStack::note_the_delta_of_this_scope(const EditDelta &delta) { unclaimed_.push_back(delta); }
```

第一条正是票面要的"两处"：携带那一处（`answer.h`）与产出那一处（`write_gates.h`）——交付的那一处不在 `src/operators_next` 里，它在 `landing.h:72`。

第二条有四条调用点，票面点名的三条都在：实现（`undo.cpp:193`）、旧落地点（`timeline_digest.cpp:576`，11 之前还在）、`land()`（`landing.h:72`）。第四条 `timeline_controllers.cpp:202` 是旧层自己的控制器那一路（一串写里前几笔自己 note、最后一笔走 `take_the_edit`），它在这张票之前就在，这一票没有碰它，11 会把它连同旧层一起删。这是票面那行读数与我这一份之间唯一的差。

被换掉的是 34 处写门调用，十个文件：`edit_writes.cpp` 4、`key_writes.cpp` 3、`record_writes.cpp` 6、`value_writes.cpp` 4、`camera_family.cpp` 1、`scene_family.cpp` 3、`loaders_family.cpp` 8、`gizmo_collapse.cpp` 3、`gizmo_takeover.cpp` 1、`values.cpp` 1。今天 `git grep -n 'write_a_bone_key(\|write_a_morph_key(\|…' -- src/operators_next` 只剩 `write_gates.cpp` 里那十二行（每个门一处），别处零处——写门在这一层只有一个入口。

## 二、先让 `deltas` 能变（改前 / 改后）

改前是同一支 exe 的基线跑（`/tmp/instrument_before.txt`），改后是 `/tmp/instrument_green3.txt`。

| 器械里的那一行 | 改前 | 改后 |
| --- | --- | --- |
| `edit-writes step=40 push_checkpoint` | `"deltas":0` | `"deltas":10` |
| `gesture-writes step=16 undo 'edit_pose'` | `"deltas":0` | `"deltas":1` |
| `gesture-writes step=21 undo 'edit_camera'` | `"deltas":0` | `"deltas":1` |
| `gesture-writes step=26 undo 'edit_morph'` | `"deltas":0` | `"deltas":1` |
| `graphs step=37 undo 'ik_takeover'` | `"deltas":0` | `"deltas":1` |
| `graphs step=42 undo 'collapse_controllers'` | `"deltas":0` | `"deltas":8` |

十条那一行量的是"这一段脚本到收尾时压进去的那一格背了几笔"：脚本里到那个检查点为止写了十处（一条骨键、一条曲线、一个控制器值、一条 keypose、一条镜头键、删一条镜头键、关物理、换档、一条形态键、一条模型），十笔都进了那一格。

新增的第 19 台探针（`tests/probes/probe_the_account.cpp`）排在最后，所以它在派生存储里留下的东西与它推进的计数器不改变上面任何一台的读数（实测：整份器械读数除六条 `deltas` 单元格、这台探针的 23 步、以及最后那行总数之外，与基线逐字相同；`elapsed_ms` 与一句 Windows 的 `The system cannot find the path/file specified` 按惯例归一）：

```
probe=account host=new view_identity=16b2295… edit_identity=dd3072a7… history_cell=dd3072a7… models=0 depth=0 cursor=0
step=3  reading name=push_checkpoint  text={"checkpoint":true,"label":"add_model","deltas":1,"undo_depth":1,"undo_cursor":1}
step=5  reading name=push_checkpoint  text={"checkpoint":false,"label":"nothing-moved","deltas":0,"undo_depth":1,"undo_cursor":1}
step=6  account when=a-view-only-call depth_before=1 depth_after=1 deltas=0 checkpoint=no
step=9  reading name=push_checkpoint  text={"checkpoint":true,"label":"motion_set_key","deltas":1,"undo_depth":2,"undo_cursor":2}
step=10 account when=motion_set_key checkpoint={"checkpoint":true,"label":"motion_set_key","deltas":1,"undo_depth":2,"undo_cursor":2}
step=11 account when=the-cell entry=entry[label='motion_set_key',deltas=1,delta[kind=bone_key,model=0,bone='全ての親',frame=10,track_created=1,had_key=0,has_key=1,before={…},after={…}],…]
step=13 account when=state undo_depth=2 undo_cursor=2 edit_identity=9572ca0b… history_cell=9572ca0b…
step=15 account when=undone label=motion_set_key deltas=1
step=23 account when=after-the-delete morph_tracks=1->0
probe=account done steps=23 failures=0
instrument done steps=465 failures=0
```

`step=5/6` 是反证的另一半：只写视图的那一次调用 `checkpoint:false`、`deltas:0`、深度 1 → 1——**这个数不是"有调用就加一"**。"值没换就不推、note 过的 delta 一起丢"那条规则这一票一个字没动（`history_family.cpp` 与 `undo.cpp` 都没碰）。

## 三、红证（把交付那一行拿掉）

把 `landing.h` 里 `landed.history_.note_the_delta_of_this_scope(delta);` 那一行换成 `(void)delta;`、重建、跑器械；再放回去、重建、再跑。两行原文：

```
# 拿掉交付那一行
./build/shadow_tree_runs.exe ; echo exit=$?
[FAIL] the checkpoint of one added model carries the one delta that add wrote
[FAIL] the checkpoint of one bone key carries the one delta that key wrote
[FAIL] the step an undo takes back names the call and the one delta it carried
[FAIL] the checkpoint of one morph key carries the one delta that key wrote
[FAIL] one call that takes a key and its emptied track away carries two deltas
probe=account done steps=22 failures=5
instrument done steps=464 failures=5
[FAIL] instrument: 5 step(s) reported failure
exit=2

# 放回去
./build/shadow_tree_runs.exe ; echo exit=$?
[ ok ] a call that writes the view alone notes no delta and pushes no step
probe=account done steps=23 failures=0
instrument done steps=465 failures=0
exit=0
```

五条红的正是"写文档的调用 deltas 非零"那五条；而只写视图那一条**没有红**——它不是靠"有调用"过日子的。

## 四、与旧层逐字相同

同一串调用，两边各跑一次：`open_session` → `add_model`（`assets/fixtures/chain-hang.pmx`）→ 推一格 → `motion_set_key`（frame 10，translation (1,2,3)，rotation (0,0,0,1)）→ 推一格 → `state` → `undo`。

旧层（产品 `./build/mmdm.exe python …`，旧树未改）：

```
push_checkpoint(label=add_model)      {"checkpoint": true, "label": "add_model",      "deltas": 1, "undo_depth": 1, "undo_cursor": 1}
push_checkpoint(label=motion_set_key) {"checkpoint": true, "label": "motion_set_key", "deltas": 1, "undo_depth": 2, "undo_cursor": 2}
state   {"undo_depth": 2, "undo_cursor": 2, "edit_identity": "484a658be4521d4b7e7304953e0673139ecfc77af9635e1604d9209db2ae72ae",
         "history_cell_identity": "484a658be4521d4b7e7304953e0673139ecfc77af9635e1604d9209db2ae72ae"}
undo    ["[OK] undo 'motion_set_key':1 deltas; depth 2 -> 2, cursor 2 -> 1 (one step = one scope: a call, or a whole script)"]
```

新层同一串（上面 `step=3 / step=10 / step=13 / step=15`）：

| 那一格 | 旧层 | 新层 |
| --- | --- | --- |
| `add_model` 那一格 `deltas` | 1 | 1 |
| `motion_set_key` 那一格 `deltas` | 1 | 1 |
| `undo_depth` / `undo_cursor`（两次检查点之后） | 1/1，2/2 | 1/1，2/2 |
| `undo` 的 label | `motion_set_key` | `motion_set_key` |
| `undo` 的 delta 数 | 1 | 1 |
| 值与游标那一格同一 | 是 | 是 |

两处要说清的：

1. **值身份那两串 hex 不同**（旧 `484a658b…`，新 `9572ca0b…`）。**旧层不是逐字节的 oracle。** 在"末尾那两格"这件事上我们**故意**修了旧层（旧层让 `end_record` / `end_live` 停在读进来的数上，新层每次写都把 `the_value_with_its_ends_settled` 走一遍），所以同一段编辑历史在两层得到的值身份不同——那是修的痕迹，不是回归。证据在这一票自己的读数里：新层 `undo` 落回来的值是 `6dd65ff6f247660143be7b21052e84a640e8639932173b7ff13bdab13579da83`，正是旧层 `add_model` 之后那一份值——两层的值在写之前是同一份，只有"写完之后把末尾算进文档"这一步不同。这一句已经同时写进 `spec.md` 的"产品在这一轮变了什么"，作为给后来人的警告：凡是以"与旧层逐字相同"为判据的票，先问这一处我们改过没有。
2. **`UndoEntry::serialized()` 的文字旧层读不到。** 产品的读数面上没有那一格（窗口那侧有一处 `session/gizmo_session_ops.cpp:759` 的 `undo_top`，它不在命令行答案里）。两层用的是同一份实现：旧层 `TimelineSession::undo_stack_` 的类型就是 `session_next/undo.h` 的 `EditStack`（`src/session/timeline.h:797`），`serialized()` 与 `edit_delta_text()` 各只有一处（`undo.cpp:185`、`:152`）——所以那个字节串是它的两个输入（label、deltas）的函数，而这两个输入上面已经逐条比过；新层那一串原文在 `step=11`。

## 五、一步一层作用域

- 一次调用写下的那几笔落在这一层那一格上：脚本作用域里写完再显式推检查点，那一格背 2（`step=21/22`），收尾推一格（`undo_depth` 2 → 3）。
- 只写视图的调用：`deltas=0`、`checkpoint:false`、深度不动（`step=5/6`）。
- `push_the_checkpoint` 的"值没换就不推、note 过的 delta 一起丢"没有第二份：`history_family.cpp:37-42` 与 `undo.cpp:195` 这一票一行没动。

## 六、一条调用落两笔

新层：`delete_key` 删掉一条形态轨上唯一的键，那一笔是两笔。那一格的原文（`step=22` 的 `entry`）：

```
entry[label='delete_key',deltas=2,
      delta[kind=morph_key,model=0,morph='テスト押上',frame=20,track_created=0,had_key=1,has_key=0,
            before={frame=20,weight=0.5,raw_name={absent}},after={frame=0,weight=0,raw_name={absent}}],
      delta[kind=motion_load,model=0,source='',bone_keys=0,morph_keys=0]]
```

第二笔不是记账条目：它说的是模型 0 的**整份动作那一格**被换了（`kind=motion_load`，换完只剩 0 条骨轨、0 条形态轨）。旁证是同一台探针下一步的量：那一次调用前后 `morph_tracks=1->0`（`step=23`）——轨真的离开了动作。所以两笔是对的：一笔是那条键，一笔是丢掉空轨。

旧层同一个 `delete_key` 只让出一笔：旧层的形态删除不丢空轨（删完它的 `row_model` 还列着 `morph:0`），它只写了键那一笔。这是"两边各写了几笔"的差别，不是这一票的路的差别——改之前新层那一次调用也照样丢轨、照样改值，只是账上是 0。要不要让旧层也丢空轨是旧层那一段行为的事，不在这一票射程里。

## 七、热点文件：动了的每一行的理由

`answer.h`（5 行）：

| 行 | 理由 |
| --- | --- |
| `#include "core/edit_delta.h"` | 答案那一格现在是 `EditDelta` 的序列，这个类型由它自己的头说，不靠 `session_next/undo.h` 顺带 |
| `using WriteAccount = std::vector<EditDelta>;` + 两行注释 | 这一格的类型只写一次：`AnswerCommon`、`WrittenEdit` 的调用点、`land()` 的读者都借这一个名字，别处不再写 `std::vector<EditDelta>` |
| `AnswerCommon::deltas` + 那句注释里多出来的 "what it wrote" | 账是答案的一半，与"读了什么、说了什么、盘上留了什么"同住；它不是任何一份值的格，所以住在答案上而不是 `Written` 包里 |

`landing.h`（15 行，两处）：

| 行 | 理由 |
| --- | --- |
| `the_account_of<Given>`（含注释） | `land()` 在会话层，够不到算子层的 `AnswerCommon` 类型；它靠"答案身上有没有 `deltas` 这一格"认出账，与它今天靠 `cells` 认出写过的格同一条路子（`the_pack_of`），会话层因此不 include 算子层 |
| `land()` 里那三段（构造 `landed` → 把账交给 `landed.history_` → `return landed`） | 交付只能在值落定之后：`note_the_delta_of_this_scope` 是对值的一次追加，先交它再移值，追加就丢了。落定仍然是整份替换（三格照样移动过来），只有 `unclaimed_` 那一串追加了一笔——它是值的一部分，不是第二份状态 |

`undo.*`、`session.h`：这一票一行没动。

## 八、注释：每一处的理由

| 文件 | 注释 | 为什么非写不可 |
| --- | --- | --- |
| `write_gates.h` | `WrittenEdit` 上面那段 | "这个结构为什么存在"看不出来：一个值 + 一笔账 + 一句拒绝，读者会当成三个无关的格子。它说的是这一票的机制本身：这一层只有这一处调门 |
| `write_gates.h` | `note_the_write` 上面那段 | 签名是 `(WriteAccount&, WrittenEdit&)`：为什么取引用只有这句说得清——取值会把值一起搬走，调用方那一份成空壳（第一版就这么写坏过，器械当场段错误） |
| `write_gates.cpp` | `the_write` 上面那段 | 十二个包装同一个形状，模板一句话说清"门往这个结构里写" |
| `answer.h` | `WriteAccount` 上面那段 | 它不是值的格，是这一次调用的返回值：不写，读的人会当它第四份值 |
| `landing.h` | `the_account_of` 上面那段 | 同上：这是"答案身上有没有账"的探测，与 `the_pack_of` 成对 |
| `landing.h` | `land()` 里那两行 | 交付必须排在落定之后、且是追加：这条顺序就是整个形状 |
| `edit_writes_internal.h` | `an_answer` 上面那行 | 两个重载（收值 + 账 / 收一次写），不点名"答案里那两格是什么"就分不清 |
| `edit_writes_internal.h` | 两个"轨空了就离开动作"的声明上面 | 它们顺带把账记进别人那一格（出参），签名里只看得见 `WriteAccount &` 一个词 |
| `values.cpp` | `the_value_with_its_ends_settled` 里那两行 | 这一处**故意**不记 delta：不写清楚，下一个"每处写门都要记账"的人会补上它，于是每一笔写都多背一格项目末端的账，与旧层立刻不再逐字相同 |
| `loaders_family.cpp` | 装载那三个助手上面两行 | 同上，反向：装载是照文件造一份值，不是改手上这一份，所以那一串写门调用不记账 |
| `probe_the_account.h/.cpp` | 文首与两处 | 器械的每一份探针都是这个形状（这一族读什么、为什么排在最后、第二笔为什么是第二笔） |

没有一处注释点名票号或文档；没有 TODO、FIXME、欠账；字符串字面量全英文，没有新增 CJK；最大的一份 `src/operators_next/write_gates.cpp` 96 行、探针 129 行，全在 1500 行以内。

## 九、代价与差别（写明白，不留欠账）

1. **装载那一路不记账。** `loaders_family.cpp` 里造文档的六处写门调用仍交 `nullptr`：装载是照文件造一份值（`open_session` / `new_project` / `open_project`），不是改手上这一份；旧层那一路是把历史关着推过去的（`src/session/timeline.cpp:440` 那句"装载这一路历史是关着的，所以这几笔不压格"）。`open_motion` 与 `open_camera` 两处记账（它们改的是手上这一份值），与旧层 `take_the_edit` 那两处一致。
2. **末尾那两格不记账。** `the_value_with_its_ends_settled` 那一笔项目写不记账：它是这一笔写自己的算术；记了它，每一笔写都会多背一格，而旧层没有那一格。
3. **器械自己那几扇门不记账。** `instrument_rewrite_the_camera_source` 手搭一份 `EditData`（没有门可调），所以 `step=11/13` 那两条 `undo` 仍报 `"deltas":0`：没有门就没有账，不是漏。
4. **旧层 `timeline_controllers.cpp:202` 还在**（见第一节），11 连同旧层一起删。

## 十、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build`（提交前最后一跑，含 pre-commit 格式化之后） | exit 0，0 warning |
| 2 | `mise run lint` | exit 0 |
| 3 | `git grep -n 'EditDelta' -- src/operators_next` | 两行：`answer.h:64`、`write_gates.h:18` |
| 4 | `git grep -n 'note_the_delta_of_this_scope' -- src` | 四条调用点（+ 声明两行）：`undo.cpp:193`、`timeline_digest.cpp:576`、`landing.h:72`、`timeline_controllers.cpp:202`（旧层控制器那一路，本票未碰） |
| 5 | `./build/shadow_tree_runs.exe` | `instrument done steps=465 failures=0`（基线 442；多出的 23 步是 `probe=account`） |
| 6 | 红绿（第三节） | 去掉交付：`instrument done steps=464 failures=5`、exit 2；放回：`steps=465 failures=0`、exit 0 |
| 7 | `mise run portable-build` | exit 0，`[OK] build/portable-build/mmdm.exe` |
| 8 | `mise run test --tier fast --no-build -j 4` | `counts: cases=134 passed=134 failed=0 errored=0 skipped=0 unknown=0 => green`（`@c0b35ba7`，`build/test-results/20261113T042536Z-fast-j4.txt`） |
| 9 | `mise run test --tier full --no-build -j 8` | `counts: cases=196 passed=196 failed=0 errored=0 skipped=0 unknown=0 => green`（`@c0b35ba7`，`build/test-results/20261113T043053Z-full-j8.txt`） |
| 10 | `./build/mmdm.exe --api-json` | 72 条 |
| 11 | GUI 111 | **这条判据在本票不适用**：这棵树里没有单独的 GUI 用例集（`grep -rn 'mmdm_gui.exe' tests` 只有支持文件与打包那几条），窗口那一侧的用例住在 fast / full 两档里（fast 里就有 26 条窗口冷启一类的用例）。窗口那侧由 fast / full 覆盖，我没有为了对上这一条去造一个数 |
