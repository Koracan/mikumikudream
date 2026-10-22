# 01 视口自己拿指针与按键：点手柄能拖，G / R 起模态拖拽

Status: resolved

## 症状

窗口里选中一根骨头之后手柄画在骨头上，但点它、拖它都没反应；按 G / R 也没有任何反应。预期与 Blender
一致：点手柄就抓住它拖，左键点骨头就是选中，G 平移、R 旋转、Esc 取消。

## 根因

两处，都在最后一公里，会话那一侧的状态机是齐的。

1. **控件没有会话。** `Viewport::mousePressEvent` 只在 `gizmo_ != nullptr` 时把像素交给
   `GizmoSession`，否则落到 `QRhiWidget` 的空实现上；而 `set_gizmo_session()` 只有 `--gizmo-probe`
   与 `--gizmo-window` 两个入口调用，用户真正开的那个窗口（`MainWindow`）从未调用它。手柄是
   `handle_provider` 画的（它读 `session_.gizmo()`），点击却掉进空实现 —— 于是连"点骨头选中"也不工作。
2. **窗口没有任何键盘路。** `src/` 里 `Qt::Key_` 出现 0 次，没有 `keyPressEvent`、没有快捷键、没有
   `setFocusPolicy`。G / R 不是"没生效"，是根本没有代码接收它们。

`--gizmo-window` 那一路一直能用（`grab` / `drag` 的 op 都真的走控件），所以既有判据一直是绿的：
它们判的是那两个入口，不是用户开着的那个窗口。

## 改了什么

- 视口拿到会话：`MainWindow` 构造时 `set_gizmo_session(&session_.gizmo())`，并把每条指针结果交回窗口
  （`set_gizmo_outcome_callback` → `AppSession::note_gizmo_outcome` → `apply_outcome`：状态栏、面板、
  重画走同一条路）。
- 一次点击的次序与 Blender 一致：手柄优先（命中就拖），手柄之外才是拾取骨头；只有左键走这条路。
- `GizmoSession` 多三条：`press_pointer`（手柄优先，否则拾取）、`begin_modal`（不需要手柄的模态拖拽）、
  `cancel_drag`（取消，什么都不写）。
- 视口拿焦点与指针追踪；`G` / `R` 起平移 / 旋转模态（起点是最近一次指针所在的像素），`X` / `Y` / `Z`
  切到轴约束，回车 / 左键确认，`Esc` 取消。
- 一次输入一条判词：左键不是导航，视口那一层就不为它记账；`MainWindow::navigate_view` 对没接住的事件
  直接返回。
- 探针多两条 op：`gizmo-mouse:<press|move|release>:<x>,<y>`（真的投递给控件）与
  `key:<g|r|x|y|z|escape|return|space>`（真的发给控件）。

## 判据

`tests/test_160_the_viewport_takes_the_pointer_and_the_gizmo_keys.py`，三次窗口启动：手柄拖拽写一个平移键、
空处按下不写、G / R 起模态并在确认时写、Esc 取消不写；反证都在同一次跑内。

## 已知边界（不假装有）

- 拖动过程里画面不逐帧跟随：编辑在松开 / 确认那一下才落笔（写回缝本来的形状）。
- 没有轴约束的屏幕指示、没有按键提示、没有局部 / 世界坐标切换、没有吸附、没有 hover 高亮。
- 焦点在别的面板上时 G / R 不进视口（点一下视口把焦点拿回来）。
