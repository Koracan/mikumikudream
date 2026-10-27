# 07: 候选姿态知道自己属于哪一个模型

**What to build:** 候选姿态多一个模型维度，于是两个模型的同号骨不会吃到同一份候选。会话仍只有一份候选；它按模型分格。

**Blocked by:** 05

**Status:** resolved

- [x] 一份两模型工程里选中第一个模型的某根骨、拖动：第二个模型的同号骨姿态一个字节没变（读数可判）
- [x] 反证：把模型维度去掉，同一条判据必须红
- [x] 一个模型也没有时拿着候选不崩：候选数报 0
- [x] 单个模型时与今天逐格相同（既有候选判据不红）

## 今天的样子

`GestureOverride` 没有模型字段（`src/eval/gesture_override.h:37-88`），`at(BoneIndex)` 只按骨下标匹配，求值把它叠到每一个模型上（`src/eval/skeleton_evaluator.cpp:741-742,780-781`）。今天没有第二个模型，所以这条缺陷一直是隐性的。

## 判不了什么

- 跨模型一次手势选多根骨不在这一批（spec 的"不在这一批"点名了）。

## Comments

### 做了什么

候选姿态的模型维度是**一格**：`GestureOverride::model`。一次手势只属于一个模型（跨模型的一次手势不在这一批），
所以这一格不是每条候选各带一份，而是整份候选带一份；判断"这一份候选是不是这个模型的"只有一处
`GestureOverride::belongs_to(model)`，求值与每一处读数都问它，没有人自己再比一遍。

- 求值（`skeleton_evaluator.cpp`）：`Runtime` 多了自己那个模型的下标，`prepare_frame` 只把这个模型的候选叠上去；
  别的模型一个字节也不读它（原来是无条件叠到每一个模型上）。
- 控制器那几格（`ik_apply.h/.cpp`、`selection.cpp`）：`controller_world_position` / `apply_controller_ik` /
  `bone_overlay_facts_of` / `pick_bone` 各多一格模型下标——控制器候选也按模型分，名字相同不算同一个控制器。
- 造候选的地方填这一格：gizmo 的骨拖拽与控制器拖拽（`model_index()`）、属性面板的数值格（`current_model()`）；
  keypose 那两处 `candidate.at(...)` 先问 `belongs_to` 再问骨。
- 读数：`state` 的 `candidate_poses` / `gesture_bones` 只报当前模型的候选（原来不看模型）。
- 反证缝：`$MMDM_GESTURE_IGNORE_MODEL=1` 让 `belongs_to` 对每个模型都为真（也就是修复之前那条路），
  打开时自己在 stderr 报一行说清这是测试注入。它是"把模型维度拿掉"的唯一一条缝。
- 越界与跨票那一格（05 的边界里，改了）：`preview_pose_component` 原来读 `scene.models[0]` / `results[0]`，
  候选有了模型维度之后读错模型就是读错数，所以它改成读当前模型那一格。

### 判据在哪

新模块 `tests/test_256_the_candidate_knows_which_model_it_belongs_to.py`（5 例，全绿）。一份两模型工程用产品
自己的存盘造出来（`timeline_dump --project-save`，再把 `scene.models` 那一段复制一份、换一份资产、给第二份
实例平移 -0.85），之后一次无窗口宿主（`PortOnAHostWithNoWindow`）跑完整串，每条断言只读产品自报的那几格与
盘上的字节：

1. 一 → `test_the_second_models_same_bone_does_not_take_the_first_models_candidate`：当前模型落到模型 1 读它整份
   骨世界矩阵；切回模型 0 的同一根骨（bone #1）握一个 px=1.5 的候选，模型 0 那根骨的世界 x 移动 1.5；再把当前
   模型切到 1，同号骨的整份世界矩阵与握候选之前逐位相同（任何一根骨动一个字节这条就红，红的答案点名哪几根动了）。
2. 二 → `test_the_candidate_count_is_the_current_models`：候选握在模型 0 上时答案报 `candidate_poses=1`、
   `gesture_bones=[那根骨的名字]`；当前模型切到 1 之后报 0 / 空；切回 0 又是 1（候选没被切换吃掉，也不是别人的）。
3. 三 → `test_no_model_at_all_reports_no_candidate`：`new_project` 之后答案报 `has_session=false`、
   `has_model=false`、`candidate_poses=0`，不崩。
4. 四 → `test_one_model_holds_the_candidate_the_way_it_always_did`：单模型那一臂候选数 1、名字是那根骨、世界 x
   移动 1.5；丢掉候选（撤销那一条门先清候选、再因为栈空报"没有可撤销的"）之后整份骨世界矩阵与握之前逐字节相同。
5. 反证 → `test_with_the_model_dimension_taken_out_the_same_reading_goes_red`：同一串手臂跑在
   `$MMDM_GESTURE_IGNORE_MODEL=1` 之上，第 1 条那台判据必须红（`assertRaises`）——红的答案点名模型 1 的
   哪一根骨动了、动到哪。

### 先红后绿

三份原始输出都是真跑，都是整份模块。

一、红（修复之前的产品：`src/` 那几处改动全部拿开、重编、跑模块）：

    $ mise run build && mise run test --no-build --pattern 'test_256*' -j 3
    [RESULT] passed 3, failed 2, errored 0, skipped 0
    [FAIL] ...test_the_candidate_count_is_the_current_models: AssertionError: 1 != 0 : the candidate belongs to model 0, and
      the answer says the current model (1) holds 1
    [FAIL] ...test_the_second_models_same_bone_does_not_take_the_first_models_candidate: AssertionError: model 0 holds the
      candidate and model 1 is the current model (the candidate belongs to model 0, whose bone #1 moved by 1): 1 bone(s)
      moved, starting with [(1, 'アンカー', [1, 0, 0, -0.850000024, ...], [1, 0, 0, 0.649999976, ...])]
    counts: cases=5 passed=3 failed=2 errored=0 skipped=0 unknown=0 => not green

  - 判什么：模型 1 的同号骨有没有吃到模型 0 的候选。期望它的世界矩阵逐位不变；实际它的世界 x 从 -0.85 变成 0.65
    （正好吃掉了模型 0 那个 1.5）。
  - 判什么：候选数按当前模型回答。期望当前模型是 1 时报 0；实际报 1。

二、红（把模型维度从产品里拿掉：`MMDM_GESTURE_IGNORE_MODEL=1`，修复之后的二进制）：

    $ MMDM_GESTURE_IGNORE_MODEL=1 mise run test --no-build --pattern 'test_256*' -j 3
    [RESULT] passed 3, failed 2, errored 0, skipped 0
    [FAIL] ...test_the_candidate_count_is_the_current_models: AssertionError: 1 != 0 : ...
    [FAIL] ...test_the_second_models_same_bone_does_not_take_the_first_models_candidate: AssertionError: ... 1 bone(s)
      moved, starting with [(1, 'アンカー', ...)]
    counts: cases=5 passed=3 failed=2 errored=0 skipped=0 unknown=0 => not green

三、绿（`mise run build` 之后，同一份模块与相邻面）：

    $ mise run test --no-build --pattern 'test_256*|test_257*' -j 3
    [RESULT] passed 15, failed 0, errored 0, skipped 0
    counts: cases=15 passed=15 failed=0 errored=0 skipped=0 unknown=0 => green

    $ mise run test --no-build --pattern 'test_256*|test_249*|test_253*|test_241*|test_243*' -j 3
    [RESULT] passed 55, failed 0, errored 0, skipped 0
    counts: cases=55 passed=55 failed=0 errored=0 skipped=0 unknown=0 => green

### 判不了什么

- "一个模型也没有、同时手里握着候选"这条路今天没有任何产品门能走到：装载失败不留下会话（`fresh` 是局部的），
  `new_project` 把会话整个丢掉，工程文件里 `scene.models` 空着被装载按名拒绝。所以第三组判的是那几格读数在
  没有会话/没有模型时的形状（0、不崩），不是"空场景里的候选"。候选里写着另一个模型那种情形由第 2 条判
  （当前模型读不到别人的候选，也就不会去 `scene.models[entry.model]` 里越界）。
- 指针拖动那条路本身（press/move/release）由 test_249 那一族判；本模块用属性面板那条手势造候选，它与拖动读写
  的是同一格候选（`GestureOverride`），本票判的是那一格的模型维度，不是哪条输入路径。
- 跨模型一次手势动多个模型的骨不在这一批（spec 的"不在这一批"点名了），所以候选只有一个模型那一格。
