# 06: 属性视图：界线 d 的五条语义

**What to build:** 属性格子用 Qt Quick Controls 的输入控件重建，语义对上界线 d：打字即预览（不即时单位化）、确认才归一化并把结果写回四格、相机角度按取模折进 [−180,180]、形态权重按夹取进 [0,1]、固定轴骨的投影在打字期间就成立、距离带负号与角度换算照旧、问题行照旧。每个格子仍可按名字被找到。

**Blocked by:** 02

**Status:** resolved

- [x] 界线 d 的五条逐条成立（读数可复现：四元数模长、角度折叠值、权重夹取值、投影在打字期间成立）
- [x] 确认后写回四个旋转格子，且只产生一次撤销
- [x] 距离与角度的符号、单位与今天一致；问题行判词逐字不变
- [x] 格子名字与语义不变，`window_focus` 点得到
- [x] 七步脚本的「在格子里打字」一步跑通，截图进票面
- [x] 票面含「有意为之 / 框架机械工作」清单

分支 `gui-next/06-the-properties-cells`。三处提交：格子与 `properties_field`（`aa2ad891`）、键盘入口
（`a8334207`）、票面。

## 做法

- `PropertiesPanel` 不再是 QWidget：它守着一张格子表（`PropertiesModel`，一格一行：component / page / value /
  text / enabled / label），QML 从它上面取三份按页过滤的视图画出四个页面。旧的公开表面（`live_fields`、
  `field_text`、`type_into`、`show_the_confirmed`、`selected_morph`、`the_components`、`as_stored`、
  `the_angle_folded`、`is_a_camera_component`、`minimum_width`）逐字保留，因为 `widgets`（票 08）与
  `properties_field` 都读它们。
- 格子是 Qt Quick Controls 的 `TextField`（`qml/PropertiesCell.qml`），objectName 仍是 `mmdm_prop_<component>`，
  在 `Component.onCompleted` 里登记进命名项花名册，所以 `window_focus` 点得到。
- 打字 → `PropertiesPanel::cell_edited` → 窗口的 `land_a_field(..., "typing")` → `properties_field`；回车（格子的
  `Keys.onReturnPressed`）与失焦（`editingFinished`）→ `cell_confirmed` → `land_a_field(..., "commit")`。
- `properties_field` 与它的帮手从旧树的 `src/gui/interface_viewport.cpp` 搬进新的 `interface_properties.{h,cpp}`
  （window.cpp 里本来没有这条算子；它只有调用方 `land_a_field`，那一段一行未动）。
- `window_focus` / `window_key` 两条按裁决落在 `interface_window.cpp`，声明面逐字照抄旧树；`window_key` 只把一次
  按键交给持有焦点的那一件并如实回报，不解释按键含义（按键表与接收端是票 07 的）。

## 界线 d 的读数

离线跑（`QT_QPA_PLATFORM=offscreen`）与真窗口跑（`windows`）读到的数一样；每一条都同时在旧 exe
（`build/mmdm_gui.exe`）上跑过同一段脚本作对照。脚本：
`.dsh/scratch/gui-next/round2/g06-cells-by-value.py`（每个值一扇新窗，因为格子的「全选」只发生在窗口里第一次拿到
键盘时）、`g06-fixed-axis-read.py`、`g06-problem-line.py`、`g06-boundary-d.py`。

1. 打字即预览、不单位化、不写回、不产生撤销（骨 センター，append-keys.vmd 第 12 帧，rx 里打 `0.5`）：
   - 打字期间画面：`[0.5, 0, 0, 1]`，模长 **1.118033988749895**（没被单位化）；格子里的字仍是 `0.5`。
   - 撤销：打字前 `cursor/depth = 2/2`，打字后 **2/2**（一次都没动）。
2. 确认才归一化并写回四格：回车后画面 `[0.44721359, 0, 0, 0.89442718]`，模长 **0.9999999877**；
   四格的字 **rx 0.447214 / ry 0.000000 / rz 0.000000 / rw 0.894427**（一次确认写四个格子，不是只写打的那个）。
3. 撤销：确认后仍是 **2/2**（候选是视图状态，不是编辑）；于是整件事的那一次撤销来自写键那一步——
   `keypose` 之后 **3/3**。旧树在同一次回车里同时跑了 `keypose`（读数 3/3，但四格被键的姿态覆盖成 0.000000 /
   1.000000），新树按界线 b「enter 在格子里只持有候选」不写键，四格保住归一化后的数。
4. 相机角度按取模折进 [−180, 180]（每值一扇新窗，`mmdm_prop_camera_angle_x`）：
   - 打 `200`：打字期间画面 **200.000001°**（3.49065852 rad），回车后 **−160.000009°**，格子显示 **−160.000000**。
   - 打 `-200`：打字期间 **−200.000001°**，回车后 **160.000009°**。
   - 打 `540`：打字期间 **540.000001°**，回车后 **−180.000005°**，格子显示 **−180.000000**。
5. 形态权重按夹取进 [0,1]（形态 テスト押上）：打 `5` 时格子显示 **5**（不写回），画面已经是 `weight = 1`；
   回车后格子显示 **1.000000**，`weight = 1`。
6. 固定轴骨的投影在打字期间就成立（`g06-fixtures/fixed-axis.pmx`：给 content-rich.pmx 的 bone 1 补了一条
   轴 `(0, 0.6, 0.8)`，用 `g06-make-fixed-axis.py` 生成，逐字节落在 scratch 里）：
   - 打 `0.3` 进 rx（还没回车）：`projection = true`，`fixed_axis [0, 0.600000024, 0.800000012]`，
     **kept 0° / dropped 33.3984989°**，候选旋转 `[0,0,0,1]`。
   - rx、ry、rz 各打 0.5：**kept 55.4539012° / dropped 0°**，日志一行
     `properties_field: bone #1 turns only around its fixed axis (0, 0.600000024, 0.800000012): the typed rotation was
     projected onto it, 55.4539012 deg kept and 0 deg of swing dropped`。
   - 同一段脚本在旧 exe 上的读数逐字相同（同一组数、同一句日志）。
7. 距离带负号、角度按每弧度多少度换算：相机页「距离」格 `45.000000` 对应存储 `-45`（`as_stored` 取负）；
   角度格是度、存储是弧度（`as_stored` 除 180/π），读数里 200 度 ↔ 3.49065852 rad 即同一处换算。
8. 问题行判词逐字不变：四个旋转格都打 0 再回车，面板上那行就是
   `properties_field: refusing: the four rotation cells hold the zero quaternion, which is no rotation at all; nothing
   was held`——与旧 exe 的同一句逐字相同（脚本 diff 过）。

## 格子名字与七步

`window_focus widget=mmdm_prop_px` 答 `{"focus": "mmdm_prop_px"}`；十七个名字仍是 `mmdm_prop_<component>`
（`px,py,pz,rx,ry,rz,rw,morph,camera_look_at_x/y/z,camera_angle_x/y/z,camera_distance,camera_fov,
camera_perspective`），四个页面仍是 `mmdm_prop_bone_page / transform_page / morph_page / camera_page`，两条线仍是
`mmdm_prop_pose_line / morph_line / camera_line`，状态行仍是 `mmdm_properties_state`，问题行是
`mmdm_prop_problem_line`。

七步（`python .dsh/scratch/gui-next/round2/with_window_lock.py -- python
.dsh/scratch/gui-next/round2/seven_steps.py build/mmdm_gui_next.exe windows --shots g06-seven --shot g06-seven/step6.png`）：

```
STEP1 open          1.51s pid/port/data root
STEP2 import_pmx    0.19s add_model content-rich.pmx ok
STEP3 select_bone   0.13s selected bone #1 '左足'
STEP4 scrub_frame   0.13s open_motion append-keys.vmd then set_frame 12
STEP5 play          skipped（票 05 的那一步还没进 WALKED）
STEP6 type_in_cell  0.38s window_focus mmdm_prop_px → key 5 → properties → key return → properties
STEP7 close         0.45s 0
EXITCODE: 0 (0x0)
```

`steps.json` 里第 6 步的读数是：焦点 `mmdm_prop_px`（`window_focus` 答 `{"focus":"mmdm_prop_px"}`）、按键被格子
接住（`accepted: true`）、回车之前 `properties` 已经读到候选把 5 带进画面、回车之后同一格显示 `5.000000`。
截图 `g06-seven-shot/step6.png`：属性页 px 格是 `5.000000`，状态行 `candidate_poses=1`、`undo_depth=2`。

`seven_steps.py` 的那两处改动（`.dsh` 不进 git，所以把 diff 抄在这里）：

```diff
-WALKED = ("open", "import_pmx", "select_bone", "scrub_frame", "close")
+WALKED = ("open", "import_pmx", "select_bone", "scrub_frame", "type_in_cell", "close")
@@
-        "type_in_cell": lambda: (walk.operator("focus_cell", "'window_focus', widget='mmdm_prop_px'"),
-                                 walk.operator("type_5", "'window_key', key='5'"),
-                                 walk.operator("confirm", "'window_key', key='return'"))[-1],
+        "type_in_cell": lambda: {
+            "focus": walk.operator("focus_cell", "'window_focus', widget='mmdm_prop_px'"),
+            "typed": walk.operator("type_5", "'window_key', key='5'"),
+            "before_the_confirm": walk.operator("picture", "'properties'"),
+            "confirm": walk.operator("confirm", "'window_key', key='return'"),
+            "after_the_confirm": walk.operator("picture_after", "'properties'"),
+        },
```

## 其它读数

- 快档：`mise run test --tier fast` → `counts: cases=92 passed=92 failed=0 => green`。
- 算子表：`api-compare.py build/mmdm_gui.exe <树>/build/mmdm_gui_next.exe` →
  `operators: old=114 new=89`、`only in the new front end: 0`、`declared differently: 0`
  （少掉的 25 条是 03/07/08/09 还没落地的算子；新落地的三条声明面与旧树逐字相同）。
- 截图（全部来自窗口自己的 `screenshot` 算子，没有一张整屏）：`g06-seven-shot/step6.png`、
  `g06-cells/camera_200_typing.png`、`g06-cells/camera_200_confirm.png`、`g06-cells/camera_minus200_confirm.png`、
  `g06-cells/camera_540_typing.png`、`g06-cells/camera_540_confirm.png`、`g06-cells/pose_typing.png`、
  `g06-cells/pose_confirm.png`、`g06-d-win/morph_typing.png`、`g06-d-win/morph_after_confirm.png`、
  `g06-problem/problem_line.png`。
- 未撞到票 03 的视口死锁：本次所有真窗口都是 `with_window_lock.py` 下一次一扇、关窗退出码 0；没有跑过
  `render_display`，所以那条按票 03 处理，与本票无关。

## 有意为之

- 打字期间不写回格子：`show_a_number` 跳过持有键盘的那一格，四个旋转格是同一个数，所以其中一格持有键盘时四格
  一起冻结（旧树同一条闸门，只是闸门读的是 QWidget 的焦点，这里读的是 QML 交上来的焦点）。
- 确认才写回四格：`show_the_confirmed` 绕过那道闸门（这是一次确认，不是一次刷新），旋转格一次写四个数。
- 回车只是「候选 + 归一化 + 写回四格」，不写键：界线 b 说格子里 enter 只持有候选，写键的是 keypose。旧 QWidget 版
  的同一个回车还会把 `mmdm_action_keypose` 的快捷键也跑一遍（于是四格被键的姿态覆盖、撤销 +1）。这里按界线 b 让
  两者分开，读数是「打字 0 次撤销、确认 0 次、写键 +1 = 整件事一次撤销」。
- 焦点落进格子时全选格子的字（`selectAll`）：Qt Quick Controls 的 TextField 不会自己全选，而界线的「光标与选择
  行为以 Qt Quick Controls 为准」把这条划在 1:1 之外。不这么做，往一个显示 `0.000000` 的格子里打 `5` 会得到
  `50.000000`（旧 QWidget 版按 `window_focus` 打就是插在光标处，读数 200 → 2000）。读数里凡是对旧 exe 的
  「打字期间的角度」不一致之处，根都在这条（200 vs 2000、−200 vs −200），确认之后的折叠值与它无关。
- 六个小数、`QString::number(value, 'f', 6)`：旧 QDoubleSpinBox 的小数位数就是六位，格子的字是这一层算出来的。
- 语言：面板里的 `tr` 一律写 `mmdm::gui::tr`（不写就在 QObject 子类里落到 `QObject::tr`，属性页的状态行与两条
  线会显示成键名——这一条在实现过程中真的出现过，截图抓到 `prop.state.model` 才修掉）。
- 形态的「这一格属于哪个形态」在格子持有键盘时冻结（旧树读的是 QLabel 的 tooltip，这里是一个字段）。

## 框架的机械工作（不复刻）

- QDoubleSpinBox 的上/下箭头、`setDecimals/setRange/setSingleStep`：Qt Quick Controls 的 TextField 没有步进器，
  本票也不需要——格子的语义是「打字 + 确认」，步进不是界线内的东西（旧树也没有把 step 用起来：`properties_field`
  的 `step` 相位留着，面板从不发它）。
- `QLineEdit::setValidator(nullptr)`：QML 的 TextField 本来就没有校验器，非数字的字能进格子、由门的判词回答。
- QVBoxLayout 的布局协商、`QSizePolicy`、`QScrollArea`：QML 的 Column / ScrollView。
- `findChild<QLineEdit*>()`、`objectName()` 反查格子：一份带 component 列的表 + 一份命名项花名册。
- `QCheckBox::setChecked` 的「读回来」：QML 里 `Connections onChanged` 把开关按读数的值放回去（旧树是一句
  `setChecked`）。
- 面板不再是 QWidget：`body()` 这个访问器没人用了（旧的 `window.cpp` 用它做停靠区），新树返回模型与四个属性。

## 边界

- `interface_operators.cpp` 加了一行 `register_the_properties_calls()`（+ 一个 include）：注册口只有那一处，
  报告给 tech lead。`interface_window.cpp` 只增不改（170 行新增、0 行改动），是裁决里点名授权的两条算子。
- `window.cpp` 一行未动：它里面本来就没有 `properties_field`（只有调用方 `land_a_field`），所以这次没有可搬的
  算子实现；`properties_field` 与帮手直接落在新的 `interface_properties.cpp` 里。
- `i18n/catalog.tsv` 未动：属性格子的键（`prop.*`）本来就在目录里，逐字复用。

## 合并时要做的一件事（票 03 落地后才发现）

本票的基线是 `d31fb353`。此后 main 上的票 03（`5c21aeb5`）把 `properties_field` 连同它的帮手也搬进了
`src/gui_next/interface_viewport.cpp`，与本票的 `interface_properties.cpp` 重名：`Registry::add` 是 emplace，先注册的
先赢，于是 `register_the_viewport_calls()` 里那一份会静默盖掉本票这一份（两份都是从旧树逐字搬来的，读数一样，但
「一处事实一处来源」要求只留一份）。合并时请删掉 `interface_viewport.cpp` 里这三段（本票没有动那个文件）：

- 帮手：`struct ThePoseHeld` 到 `show_the_confirmed_pose` 结束（`5c21aeb5` 上大约 96–215 行；同段的
  `a_number_of` 在 574/662/780 行还有别的用处，必须留下）；
- 算子：`add_operator(a_call_with_data("properties_field", ...` 到它的 `}));`（大约 917–1062 行）；
- `register_the_viewport_calls()` 里如果有为它单独加的 include（`gui_next/properties_panel.h` 视口自己不用），一并去掉。

留下来的那一份就是本票的 `interface_properties.cpp`（它由 `register_the_properties_calls()` 注册）。
