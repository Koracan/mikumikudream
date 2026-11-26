# 让计划成为控制器的唯一来源

Status: resolved
Type: task

## 背景

票 13 把"生成控制器"当成派生量删掉之后，没有任何东西会建控制器轨道（只有 `ik_key` 第一次写值时建），而结构视图的控制器组、视口的控制器标记、读取与拖拽三条路都以"动作里已写下的轨道"为源。刚打开的模型上极向量于是完全不存在，链的目标行点得中却拖不动。

## 做什么

按 `spec.md`：三个面都改成按计划枚举与读取。

- 行：`src/operators/row_model.cpp` 的控制器组按计划枚举，行身份里的号是它在计划里的位置。
- 标记与拾取：`src/session/selection.cpp` 的叠加层与拾取候选同源。
- 读：`read_controller_value` 在计划里有、轨道没有时回答捕获位置与零偏移。
- `src/session/row_model.cpp` 里那份同样拼行、只有声明没有调用者的 `build_row_model` 删掉：它是同一件事的第二份实现，会与新的枚举打架。

## 判据（`assets/fixtures/arms-without-ik.pmx`）

- 结构视图里有 `controller:left_elbow_pole`（右臂同理），且认得出来；
- 视口的候选里数得出控制器标记，位置在捕获点上；
- 选中极向量那一行按 g，拖拽起得来、动得了，且不写一条键；
- 拖完再 `ik_key` 写一帧，轨道被建出来，读数就是写下的值；
- 全程没有"先建控制器"这个动作。

## Answer

五条都在真窗口里量过了（`build/mmdm_gui.exe` + 控制端口）：

- 刚 `add_model` 完（一个键都没写）：控制器组里是 `controller:1 left_elbow_pole` 与 `controller:3 right_elbow_pole`，两臂的目标仍各只有自己那一行；`select_row` 点得中，选中项就是那个名字。
- 视口的候选从 22 变成 26（22 根骨 + 4 个非骨控制器：两臂的目标与极向量），两个极向量各占一个能点中的像素。
- 选中极向量那一行按 `g`：`{"key":"g","gesture":"translate","ok":true}`；把指针挪 60/30 像素，极向量的标记从 (688,428) 走到 (1028,620)；拖的全程与松手之后，控制器行与链的目标帧都是空的——一条键也没写。
- 再 `ik_key(chain="left_arm_ik", frame=0, goal=[1.5,-3,0])`：轨道被建出来，`goal_keys` 变成 `[0]`，`goal_world` 就是写下的那个点。
- 全程没有任何"先建控制器"的调用。

判据侧：`tests/test_101_the_graph_leaves_the_edit_data.py` 加了一条（一个键都没写时极向量也有自己那一行、点得中）。同一个夹具上旧产物量到 0 行控制器，所以这条在老产品上是红的。
