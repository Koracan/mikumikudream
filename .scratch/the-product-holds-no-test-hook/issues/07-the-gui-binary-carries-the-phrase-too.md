# 07: 界面那一份产物也不许带着那句话

**Status:** claimed

`mmdm.exe` 的字节里已经零命中（票 05 的 379 判它，绿）。但交付的还有一份 `build/mmdm_gui.exe`，它里面仍有 3 处 `TEST INJECTION`，来自 `src/gui/shell.cpp` 的两行：

- `$MMDM_EXPORT_CANCEL_AFTER`（外部输入的模拟：让导出在某一步之后被取消）
- `$MMDM_WINDOW_HIDDEN_MS`（世界状态的模拟：让窗口隐掉一段时间）

两条都是**合法的外部模拟**，该做的是改措辞、不是删。

## 要做的

1. 把这两行的措辞改掉（`src/gui/shell.cpp`），不再自称 test injection，改成"这是对外部世界/外部输入的模拟，不是正常路径"的口径；名字不动（`test_114` 与别人引用它们）。
2. `test_114` 现在把 `$MMDM_WINDOW_HIDDEN_MS` 那行警告当成"这个开关真的生效"的证明——改成读另一件还在的事（例如产品自报的隐藏时长那一格，或那一跑里可判的行为），不许把判据变弱成"设了就算生效"。
3. 把票 05 的 `tests/test_379_the_artifact_claims_no_test_injection.py` 的 A 臂从"只读 `build/mmdm.exe`"扩成**两份产物**：`build/mmdm.exe` 与 `build/mmdm_gui.exe` 都不许出现那 14 个字节；红里点名文件与偏移。B、C 两臂照旧（外部伪造 + 换一种正确写法仍绿），但要对两份产物各判一次。
4. 收尾 `grep -rn 'TEST INJECTION' src` 必须**零命中**。

## 验收

`mise run build` 绿（两份产物都重建）；`test_379*`、`test_114*`、`test_377*`、`test_378*`、窗口族里读 `shell.cpp` 那几格的模块绿；`mise run lint` 绿。

## 判不了什么

产物里没有那句话，不证明产品里没有为判据存在的分支——那一条由各票的"删/留"表守；本条只是最后一道粗糙的边界。

## 残留（写完 Report 时一并列出）

`tests/` 里还有 15 个文件的清场清单列着已经删掉的名字（`MMDM_WINDOW_SYNC_HALF` / `MMDM_OPERATOR_READING_ARM` 等）——清不存在的环境变量是无操作，但那是历史清单。若这次顺手能清就清，别为它改任何判据。
