# 02: 骨自己回答这一门手势成不成立

**What to build:** 立一处判定：这一门手势对这一根骨成不成立。平移读**能平移**，旋转读**能旋转**；两条手势入口与属性面板的数值输入共读它。视口点选仍读**可操作**，两者不合并。求值、付与、IK、物理写回、VMD 编码、烘焙一律不看这两个位。

一次手势选中的一组里夹着不能动的骨：候选只落在能动的那几根上，答案点名跳过了哪几根；能动的那几根一根都没有时整条拒绝并点名，一个字节都不写、撤销栈不动。

**Blocked by:** 无

**Status:** resolved

- [x] 一根 `movable=false` 的骨上按 g：候选数为 0，答案点名它是"不能平移"，撤销栈两格不动
- [x] 一根 `movable=true` 的骨上按 g：与今天逐格相同（既有判据不红）
- [x] 一组里三根不能平移、两根能：候选只落在能的那两根，答案点名跳过的那三根
- [x] 一组里全都不能平移：整条拒绝并点名，候选 0，一个键都没写
- [x] 属性面板的平移数值格对 `movable=false` 的骨同样不成立（同一处判定，不是第二份）
- [x] 求值与交付不变：同一条动作在改前改后求出的姿态逐位相同；导出的 VMD 逐字节相同
- [x] 视口的标记形状与这条判定同源：画成圆的就是按 g 不动的

形状由 0031 定下：这两位只锁编辑面、不锁求值（`docs/adr/0031-operating-constraints-lock-the-editing-surface-only.md`）。理由与代价在那一份里，票里不复述。

## 今天的样子

`Bone::movable` / `rotateable` 从 PMX `0x0004` / `0x0002` 读进来（`src/io/pmx_reader.cpp:226-227` → `src/core/scene.h:65-66`），全仓只有五处读者：inspect、摘要、标记形状、fixture 词表、selftest。`src/eval/**`、`src/physics/**`、`src/bake/**`、`gizmo*` 一处都没有。今天按 g 照移，回车照写一条带 position 的键，导出照写进 VMD。

## 判不了什么

- 真资产上这两个位的分布（绝大多数骨 `movable=false`）是资产事实，不是本票的判据；样机用 fixture DSL 造，一根 `movable=false`、一根同样但两个位都为真，其余逐字段相同。
- "真实 MMD 拖动这种骨会怎样"本仓没有证据，所以这一条只判我们自己的编辑面，不判与 MMD 一致。

## Comments

### 做了什么

判定落在 `src/session/selection.h` 的三个函数上，与"可操作"那一条并排（`the_bone_can_be_handled` 一处、它的两个读者
是画与点）：`the_bone_can_be_translated`（读 `Bone::movable`）、`the_bone_can_be_rotated`（读 `Bone::rotateable`）、
`the_gesture_applies_to(bone, the_gesture_rotates)`（平移那一门读前一位、旋转那一门读后一位）。三个读者：

- `GizmoSession::begin_drag`（`src/session/gizmo_session_ops.cpp`）：按 g / r 的模态入口、指针按下就拖的那条路、
  抓手柄那条路都从这里过。选中的一组里对之不成立的那几根不进 `drag_bones_`，名字留在 `GizmoOpResult::skipped`；
  一根都不剩时整条拒绝（`gesture_scope_refusal_text` 点名全部），撤销栈一格不动。
- 属性面板的落笔（`GizmoSession::edit_pose_component`）与打字预览（`AppSession::preview_pose_component`）：
  这一格是平移还是旋转由 `PoseComponentDecl::rotation` 说，成不成立问同一个 `the_gesture_applies_to`，
  两处都在写任何东西之前拒绝。面板那一路搬进了新文件 `src/session/gizmo_session_panel.cpp`：加完这一处
  `gizmo_session_ops.cpp` 就过了 1500 行，按概念拆——面板的数值格是编辑面自己的一个入口，与指针手势不是一件事
  （拆的是位置，不是行为：那段函数原样搬走）。
- 标记形状：`bone_overlay_facts_of` 与拾取里那两处 `marker_shape_of(bone.movable)` 换成
  `marker_shape_of(the_bone_can_be_translated(bone))`，于是"画成圆"与"按 g 不动"读的是同一处（`bone_overlay.h` 的
  `marker_shape_of` 与 `gpu_render/render_core.cpp` 那一处读者一个字节没动）。

跳过的名字走两条出口：`GizmoOpResult::skipped`（`gizmo_dump` 的每个 op 多一格 `"skipped":[...]`，脚本用户读它）
与窗口那条答案的 message（`AppSession::note_gizmo_outcome` 在原有那句后面接一句 "this gesture does not apply to N
of the selected bones (their own bits forbid it): 'a', 'b', 'c'"），另有一行 `[INFO] gizmo:` 说明候选覆盖了哪几根。
没有新增状态格：候选名单与选中名单本来就是同一件事的两个既有读数（选中减候选就是跳过的那几根），所以没立第三格。

顺带修了一处既有的破形：`GizmoSession::press` 在拾取成功之后就把 `ok` 置了真，`begin_drag` 拒绝时那一格没人翻回来，
于是"手势没起来"的答案说 ok=true、`move` 随后报"没有拖拽在进行"。现在 `begin_drag` 拒绝时 `press` 把 ok 置假。
（这条路径以前没有判据走过，是这张票第一次让它现形。）

求值、付与、IK、物理写回、VMD 编码、烘焙一处没动：`src/eval/**`、`src/physics/**`、`src/bake/**`、`src/export/**`
在这个提交里零改动。

### 判据在哪

新模块 `tests/test_249_the_bone_decides_whether_the_gesture_applies.py`（9 例，全绿；一次离屏窗口 + 三次 CLI 读数）。
样机用 `tests/bone_overlay_models.py` 的 fixture DSL 写字节：一对骨（`square` = `MOVE|ROTATE|VISIBLE|OPERABLE`、
`circle` = `ROTATE|VISIBLE|OPERABLE`）同一位置、同一父骨、其余逐字段相同；五根一组（`moves`/`moves2` 能平移，
`turns`/`turns2` 只能转，`neither` 两个位都为假），位置各不相同。

1. 一 → `test_a_bone_that_cannot_be_moved_refuses_the_g_gesture`：`circle` 上按 g，答案是拒绝且点名 `circle`，
   `candidate_poses=0`、`gesture_bones=[]`，撤销栈的深度与游标一格不动，`row_model` 的键帧不变，盘上导出的字节
   与改之前逐字节相同；接下去那一下指针移动也被拒且一格候选都不留。
2. 二 → `test_a_bone_that_can_be_moved_takes_the_gesture_and_the_return_writes_what_the_panel_says`：`square` 上
   同一串：候选只它一根、世界位置动了、`circle` 的世界位置一格没动，回车写一条键、撤销游标 +1，写出来的键
   与属性面板读到的那七个数逐个相等（同一个数，两处读数），且不等于动作里作者自己那一条键。
3. 三 → `test_the_panels_numbers_read_the_same_bit_as_the_gesture`：面板的 `px` 格在 `circle` 上打字与落笔都被拒
   （点名它、撤销栈不动、一个键都没写），在 `square` 上成立（落笔恰一条撤销项）；`rx` 格在 `circle` 上成立
   （它只能转）；两个位都为假的那根上 `px` 与 `rx` 都被拒。同一条骨上"按 g 成不成"与"平移那一格成不成"同一个答案。
4. 四 → `test_evaluation_and_delivery_do_not_read_the_two_bits`：同一份动作里那一对骨求出的世界位置逐位相同
   （且等于资产里它自己的静止位置加动作里作者写下的那条键），导出的 VMD 里两条键记录除名字外逐字节相同。
5. 五 → `test_a_group_of_five_keeps_only_the_two_that_can_be_moved`：五根全选中按 g，答案说成、并点名
   `turns`/`turns2`/`neither`；候选恰好是 `moves`/`moves2` 两根，世界位置也只有这两根动；Esc 之后候选 0，
   键帧、`dirty`、导出字节都不动。
6. 六 → `test_a_group_where_none_can_be_moved_is_refused_whole`：只选那三根不能平移的再按 g，整条拒绝并点名三根，
   候选 0，键帧不动，`dirty` 仍是假（一个字节都没写）。
7. 七 → `test_the_marker_shape_and_the_verdict_are_one_reading`：`gizmo_dump` 的拾取读数里每根骨的 `shape` 与它
   "平移那一下成不成"逐根一致（方 ⟺ 成），两份样机各读一遍；两份样机把同一根骨投到同一像素，于是"形状变了"
   不可能是两幅不同的图画出来的。
8. 八（产品级反证）→ `test_the_same_gestures_turn_around_when_one_bit_is_flipped`：同一份骨架里只把"可被移动"
   这一个位逐根翻过来（旋转那一位一根不动），平移的答案逐根相反（`[T,T,F,F,F]` → `[F,F,T,T,T]`，
   跳过的名字跟着换），旋转的答案一根都没变。若实现是照骨号或名字而不是照位，这一条必红。
9. 反证 → `test_the_judgements_turn_red_on_bad_readings`：把第 1、2、5 条那几台判据逐格喂坏读数（不拒绝、不点名、
   撤销栈动了、留下候选、候选多一根少一根、该动没动、不该动却动了、拖动的跳过名单空着）各红一次，正控那一次必须绿。

### 先红后绿

三份原始输出（都是真跑；产品从 `git stash` 里换回 HEAD 那一份再换回来，仓里最后没有留下注入的字节）：

一、红（产品 = HEAD，也就是"今天的样子"）：

    $ git stash push -- src && mise run build && mise run test --no-build --pattern test_249_... -j 4
    [RESULT] passed 2, failed 7, errored 0, skipped 0, unknown 0
    [FAIL] ...test_a_bone_that_cannot_be_moved_refuses_the_g_gesture: the pointer move after that refusal:
        the refused move left 1 candidate pose(s)
    [FAIL] ...test_a_group_of_five_keeps_only_the_two_that_can_be_moved: the g gesture on the group of five:
        'neither' moved ([6, 10, 0] -> [3.33531237, 7.33531189, 0]) although this gesture does not apply to it
    [FAIL] ...test_a_group_where_none_can_be_moved_is_refused_whole: the pointer move after that refusal:
        the refused move left 3 candidate pose(s)
    [FAIL] ...test_the_marker_shape_and_the_verdict_are_one_reading: flipped bone #1 'moves2': the marker is drawn
        as 'circle' and the translate gesture says ok=True: the shape and the verdict are the same reading
    [FAIL] ...test_the_panels_numbers_read_the_same_bit_as_the_gesture: AssertionError: True is not False :
        [OK] viewport pointer_grab at pixel (0, 0): a modal drag was started on bone #1 'circle' ...
    [FAIL] ...test_the_same_gestures_turn_around_when_one_bit_is_flipped: the rotate drag on 'neither' of the
        flipped copy: the drag says it skipped None where the bones this gesture does not apply to are ['neither']
    [FAIL] ...test_the_judgements_turn_red_on_bad_readings: the control reading is judged red:
        ['good: the gesture was not refused (the answer says ok=True, "[OK] viewport pointer_grab at pixel
        (560, 300): a modal drag was started on bone #4 'neither' ...')]
    counts: cases=9 passed=2 failed=7 errored=0 skipped=0 unknown=0 => not green

  绿着的两条正是两只正控：`test_a_bone_that_can_be_moved_...`（能平移的骨上今天也照移，所以它红不了）与
  `test_evaluation_and_delivery_do_not_read_the_two_bits`（求值与交付两版都一样）。判的是"这一门手势对这根骨成不成立"，
  期望是"不能平移的那一根不动、跳过的三根被点名"，拿到的是"照移、留下一到三格候选、名字一个字都没有"。

二、绿（产品 = 本提交）：

    $ git stash pop && mise run build && mise run test --no-build --pattern test_249_... -j 4
    [RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0

三、同一条命令的原始读数（模块自己印的那几行，从读数文件里摘）：

    [T249] circle refused: "... refusing to start a translate gesture: not one of the selected bones says
        'can be moved' in its own bits ('circle'), so this gesture would move nothing; NOTHING was written ..."
    [T249] square: panel {'px': 4.135081, 'py': -0.63508, 'pz': -0.5, 'rw': 0.92388, 'rx': 0, 'ry': 0,
        'rz': 0.382683} key ((4.135080814361572, -0.6350803375244141, -0.5), (0.0, 0.0, 0.3826834559440613,
        0.9238796234130859))
    [T249] group: "[OK] viewport pointer_grab at pixel (700, 340): a modal drag was started on bone #1 'moves2' ...
        this gesture does not apply to 3 of the selected bones (their own bits forbid it):
        'turns', 'turns2', 'neither'"
    [T249] still refused: "... not one of the selected bones says 'can be moved' in its own bits
        ('turns', 'turns2', 'neither'), so this gesture would move nothing; NOTHING was written ..."
    [T249] pair world {'circle': [-0.5, 12, -0.5], 'square': [-0.5, 12, -0.5]}
        record ((1.5, 2.0, -0.5), (0.0, 0.0, 0.3826834559440613, 0.9238796234130859))
    [T249] shapes ['square', 'square', 'circle', 'circle', 'circle'] -> ['circle', 'circle', 'square', 'square', 'square']
    [T249] translate ok control [True, True, False, False, False] flipped [False, False, True, True, True]

配套的窄跑（都在这棵工作树上、`--no-build -j 4`）：test_16_selection 12/12、test_17_undo 9/9、
test_116 4/4、test_160 5/5、test_197 7/7、test_203 9/9、test_220 4/4、test_221 2/2、test_231 3/3、
test_243 17/17、test_247 9/9、test_61 9/9、test_62 14/14、test_38 2/2、test_19_ik_grab_key_space 2/2、
test_192 8/8、test_200 8/8、test_201 8/8、test_202 8/8、test_239 15/15、test_65 14/14、
test_run_all_cold_start_budget 5/5、test_run_all_blocks 18/18。整档与全量档由调度者收尾。

### 判不了什么

- 窗口那一路的"跳过哪几根"只有一句人话（答案的 message）：没有逐骨的格子。候选名单与选中名单已经是同一件事的
  两个既有读数，再立一格就是第三份，所以这里判的是那两个名单，外加"跳过的每个名字都出现在答案里"。
  要判"答案只点了跳过的、没点别的那几根"，得先有逐骨的那一格（`gizmo_dump` 的 `skipped` 是给脚本用户的那一格，
  它在窗口那一路读不到）。
- 点选仍然读"可操作"、不读这两位：这一条本模块只当背景（样机里 `neither` 两个位都为假却仍被点得中，见第七条
  的两份形状读数）；"点得中却不能动"这个组合是 test_202 / test_220 那一族在读的。
- 单根骨那一炉没有"时间"与"机器忙闲"的读数：判的是形状、候选名单、撤销两格、键帧与盘上的字节。
- 真资产上这一条会把一大批骨头从"照移"变成"不动"（miku.pmx 206 根里只有 25 根能平移）：判据用的是自己写的样机，
  资产事实不是判据。
- 模态手势从"指针最后停的地方"起手，本模块先用一次没有手势的移动把指针放到起点。那一下移动本身是被拒的
  （没有手势在进行），这是产品既有形状，不是本模块造出来的读法（test_203 同一处用法）。

### 合入 03/04 之后暴露的这条接缝问题

这一张票的第三条判据（属性面板的数值格）在主检出上红过一次（主检出 62665472，含 01 / 02 / 03+04 / 16）：

    [FAIL] ...test_the_panels_numbers_read_the_same_bit_as_the_gesture:
        the refused px field of bone #1 moved the undo stack's undo_cursor (0 -> 1)

产品没坏，坏的是 `properties_field` 这条接缝。03 把回车收进了键位表、04 让窗口在焦点控件之前收下"手势那一族"键
（`MainWindow::eventFilter` 读 `the_row_is_a_gesture_key`），于是 `PropertiesPanel::commit` 往那一格发的
合成回车（`QCoreApplication::sendEvent(edit, &press)`）先被窗口看到；而这条接缝从没把键盘交给那一格，
`focusWidget()` 还是视口 → `the_key_arrived` 判"焦点不在文本输入框" → 回车走了 keypose → 选中那一根骨被写下一帧键，
撤销游标 +1。真实用户那一路键盘本来就在那一格里，窗口随即把键让回去，所以产品本身没坏。

修法就是让这条接缝走用户那一条路：`PropertiesPanel::commit` 发那一下之前先 `box->setFocus(Qt::OtherFocusReason)`
（"在这一格里按回车"的前提），窗口那条过滤器看到 `focus_is_a_text_input` 就把键让回控件，落笔回到面板自己的
`editingFinished` → 会话的 `edit_pose`。窗口这一侧一个字节没动，没有给面板开特例。`blur` 与 `cancel` 不需要
（一个发的是 FocusOut、一个只丢候选，一个键都不发）。

这条修法自己也有读数：面板落笔之后 `window_key key=g` 的答案是 `focus=mmdm_prop_px`、
`focus_is_a_text_input=true`、`keymap_consulted=false` → 键归输入框、手势没起来（与 test_247 / test_195 判的是同一格）。
于是本模块那几臂"按 g"先把键盘交回视口（`window_focus mmdm_viewport`，答案里 `focus` 那一格印出来当 premise），
不再依赖面板刷新时把控件重建、焦点自己掉回窗口。

先红后绿（都在这棵工作树上；产品那一个文件的改动从 `git stash` 里换回来）：

    # 红：合入之后的树，properties_panel.cpp 那一行换回 HEAD
    [FAIL] ...test_the_panels_numbers_read_the_same_bit_as_the_gesture: the refused px field of bone #1 moved
        the undo stack's undo_cursor (0 -> 1)
    counts: cases=9 passed=8 failed=1 errored=0 skipped=0 unknown=0 => not green

    # 绿：把那一行装回去
    [RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0
    counts: cases=9 passed=9 failed=0 errored=0 skipped=0 unknown=0 => green

合入之后一起跑的窄跑（-j 4）：test_249 9/9、test_195 14/14、test_250 10/10、test_251 7/7、test_247 9/9、
test_16_selection 12/12、test_17_undo 9/9、test_116 4/4、test_197 7/7、test_201 8/8、test_202 8/8、
test_61 9/9、test_run_all_cold_start_budget 5/5。

判不了什么（这一半）：面板的 `blur` / `cancel` 两格在"键盘停在那一格上"时的形状没有判——它们不发键，这一条红
从来不在它们身上；另有一条本文没判的、与本票无关的既有形状：`window_focus` 紧跟在 `window_key` 之后调第二次时
会报"这一次调用写了两行账"（一次调用一行账那条判词），留给 04 的读者。

### 越界与跨票

- `tests/window_ledger.py` 多两行（本模块的冷启动预算 1 与它的 [window-run] 理由）：这在边界之外，但没有它 runner
  会拒跑整趟。同表里既有的那些模块一个字节没动。
- 三条既有判据被产品改动打断了，都是"在一次拖拽里用了一根不能平移的骨"。改的都是同一件事（选哪根骨 / 哪个像素），
  判的形状与判词没有变：
  - `tests/test_16_selection.py`：按下像素 `(640,300)` → `(640,343)`（miku.pmx 上那是 `腰パーツ親`，能平移；
    原来那一像素是 `上半身`，不能平移），`HeadlessEqualsGuiTest.OPS` 与 `WriteBackSeamTest` 的两串拖拽之间各加一条
    `cancel`（一条候选会把标记挪走，同一个像素在第二条手势里就落到另一根骨上）。
  - `tests/test_17_undo.py`：同一个像素换法（两处 `640,300` → `640,343`，`TransactionBoundaryTest` 用它拾骨与取手柄）。
  - `tests/test_116_edits_read_the_pose_before_physics.py`：`PANEL_BONE` 从 128（`右髪４`，不能平移）换成 153
    （`腰パーツ親`，能平移）——面板那一路的平移格在这根上照旧成立。
- `src/gui/properties_panel.cpp` 多三行（`commit` 里那句 `box->setFocus` 与它上面两行注释）：这是 03/04 合进来
  之后那条接缝唯一的修法，走的是面板自己的落笔路径。窗口那一侧（`src/gui/shell.cpp`、`src/gui/keyboard_seam.cpp`、
  `keyboard_seam` 的接口）一个字节没动，没有给面板开特例。
- 给后面的契约：`gizmo_dump` 的每个 op 多一格 `"skipped":[...]`（名字数组，没有跳过的是空数组）。谁按"op 的格子只有那些"
  去数会数到这一格；今天没有这样的判据。另外 `press` 在手势被拒时现在报 ok=false（以前报 ok=true 加一句 error）。
- 这里有一个将来要拍板的形状问题：真资产上"能平移"的骨只占少数，于是同一个视口里"按 g 会动"的骨只剩那么几根。
  这是 0031 认下的代价，不是这张票要改的；但"视口里是否该把不能平移的骨的手柄也收起来"没有人回答过，今天照画。
