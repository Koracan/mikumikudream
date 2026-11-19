# 21: 三行不该出现的日志，与文本格的 I 形指针

**What to build:** 四件，都是"用户正常操作不该占异常注意力"这一类。

1. **每次打开文件选择都打一行 WARN**：
   ```
   [WARN] qt: qrc:/qml/Main.qml:215:5: QML FileDialog: Cannot set  as a selected file because it doesn't exist
   ```
   来源：`src/gui/window.cpp:467` `dialog->setProperty("selectedFile", QUrl())`。空值不该被设进去——没有记忆路径时就别设。
2. **取消文件选择打一行 FAIL**：
   ```
   [FAIL] mmdm_action_import_vmd: refusing: the 'open-motion' dialog came back with no path (the person cancelled) …
   ```
   **「导入模型」这类不该是一个算子**，它是一条内置 Python 脚本，组合现成的算子：先 `ask_path` 拿路径，没拿到就**根本不调导入算子**——算子没被调用，自然没有失败。所以不需要任何新字段、不需要"第三种收尾"。
   - `ask_path` 的「人取消了」是**正常答案**：`ok` 为真、`data.path` 为空串（对话框如实回答了「没选东西」）。
   - `action_table.cpp` 里所有用 `ArgFrom::Path` 的行改成 `Landing::Script`，脚本放在 `src/python_scripts/`，照 `save_project.py` 的形状：ask → 判空 → 调算子 → 打印。
   - 随之变死的代码删掉：`ask_for_a_path` 的取消分支；`ArgFrom::Path` 若无人再用就连枚举与分派一起删；`the_chosen_path_is_usable` 若只被它用也删（「这条路径能不能用」是导入算子自己的判断，不该有第二处）。
3. **在应用外复制文本打一行 WARN**：`[WARN] qt: Retrying to obtain clipboard.`。别的进程占着剪贴板时 Qt 自己重试，与我们无关。消息处理器要有一张**窄**的"这不算新闻"表，每条写清为什么无害；不许放宽成"忽略所有 qt 警告"。
4. **文本输入态的指针应该是 I 形**：现在进入输入状态后指针仍是左右箭头（`PropertiesCell.qml:98` 的 `Qt.SizeHorCursor` 拖动层）。聚焦打字时必须是 `Qt.IBeamCursor`，未聚焦时才是左右箭头。

**Blocked by:** 20

**Status:** ready-for-agent

## 判据

1. 每种对话框各开一次（模型、动作、项目、保存），日志里 **0 行** `Cannot set`；给日志原文片段（前后对照）。
2. 每种对话框各取消一次：**0 行** `[FAIL]`；出现的是脚本自己那句「nothing was imported: the person cancelled」。再成功选一次，仍报成功。给四条（每种一个）日志片段。
3. 在窗口外复制一段文本后：**0 行** `Retrying to obtain clipboard`；应用内 Ctrl+C / Ctrl+V 仍工作（用 `window_key` 与一个文本格验证）。
4. 指针：`window_pointer` 的 move 答案里加一格 `cursor`（形状名）。聚焦的文本格答 `IBeamCursor`，未聚焦答 `SizeHorCursor`；两态各一条读数（截图里没有指针，只能靠读数）。

## 不许碰

`Chevron.qml`（用户刚调过常数：`thickness 1`、尺寸 `10`）、属性格的手感与确认规则、时间视图五件、面板开合、算子表里与这四件无关的行。

