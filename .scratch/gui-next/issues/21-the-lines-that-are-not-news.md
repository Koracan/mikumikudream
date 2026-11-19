# 21: 三行不该出现的日志，与文本格的 I 形指针

**What to build:** 四件，都是"用户正常操作不该占异常注意力"这一类。

1. **每次打开文件选择都打一行 WARN**：
   ```
   [WARN] qt: qrc:/qml/Main.qml:215:5: QML FileDialog: Cannot set  as a selected file because it doesn't exist
   ```
   来源：`src/gui/window.cpp:467` `dialog->setProperty("selectedFile", QUrl())`。空值不该被设进去——没有记忆路径时就别设。
2. **取消文件选择打一行 FAIL**：
   ```
   [FAIL] mmdm_action_import_vmd: refusing: the 'open-motion' dialog came back with no path (the person cancelled), so there is nothing to hand on; nothing was done
   ```
   取消不是拒绝，更不是失败。人说不，是正常结果。它现在被当成算子拒绝（`ok:false` → `[FAIL]`），要改成自己的第三种收尾：**记得住、不算失败**（打印用 INFO 级，rc 0），句子里说清"人取消了，什么都没做"。脚本仍必须能分辨"导入成功"与"人取消了"。
3. **在应用外复制文本打一行 WARN**：`[WARN] qt: Retrying to obtain clipboard.`。别的进程占着剪贴板时 Qt 自己重试，与我们无关。消息处理器要有一张**窄**的"这不算新闻"表，每条写清为什么无害；不许放宽成"忽略所有 qt 警告"。
4. **文本输入态的指针应该是 I 形**：现在进入输入状态后指针仍是左右箭头（`PropertiesCell.qml:98` 的 `Qt.SizeHorCursor` 拖动层）。聚焦打字时必须是 `Qt.IBeamCursor`，未聚焦时才是左右箭头。

**Blocked by:** 20

**Status:** ready-for-agent

## 判据

1. 每种对话框各开一次（模型、动作、保存），日志里 **0 行** `Cannot set`；给日志原文片段（前后对照）。
2. 每种对话框各取消一次：**0 行** `[FAIL]`；出现的是 INFO 级那句，且答案里能读出"取消了"。再成功选一次，仍报成功。
3. 在窗口外复制一段文本（用别的进程，别动系统剪贴板的指针）后：**0 行** `Retrying to obtain clipboard`；应用内 Ctrl+C / Ctrl+V 仍工作（用 `window_key` 与一个文本格验证）。
4. 指针：`window_pointer` 的 move 答案里要有 `cursor` 一格（现在没有——这是本票要加的那格读数，加在 move 上，别新增算子）。聚焦的文本格答 `IBeamCursor`，未聚焦答 `SizeHorCursor`；两态各一条读数 + 截图（截图里没有指针，所以靠读数）。

## 不许碰

`Chevron.qml`（用户刚在上面调了常数：`thickness 1`、`implicitWidth/Height 10`）、属性格的手感与确认规则、时间视图五件、面板开合、算子表（不新增算子）。

