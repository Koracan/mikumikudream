# 10b4: 界面层开一棵影子树（`src/gui_next/` → `mmdm_gui_next.exe`）

**What to build:** 界面层**重写**，不是"改签名"。开一棵影子树：`src/gui_next/` 里的实现只认识新三层（`session_next` / `operators_next` / `host_next`），编成第二个可执行文件 `mmdm_gui_next.exe`，与旧 `mmdm_gui.exe` 并存一段时间；两枚都活着，读数逐字比，然后切换、删旧。

**为什么是重写而不是改签名（技术负责 2026-11-13 的裁决，推翻他先前的"12,467 行不动"）**：这一轮的实测已经证明**形状比行数更阻碍迁移**——`src/session` 两万行原地改签名的三天几乎没有进展，同样规模整层重写一晚完成。界面层那 23 个文件、82 处借条引用同样是"为算子提供服务、本质依赖旧形状"的东西；把它们"留着不动"等于把旧形状的血管留在新层里。窗口该长什么样（菜单、面板、对话框、控件层级）是**知识**，代码要重写。

**Blocked by:** 10b3（宿主面搬进 `host_next`）、10b1（视口装配）、10b2（delta 落地）

**Status:** ready-for-agent

## 判据（全都能机读，不需要新的仪器）

- [ ] `mmdm_gui_next.exe --api-json` 的名字集合与 `mmdm_gui.exe` **逐条相同**（72 + 39 = 111，按名字与写面对比，摘要可为空）
- [ ] `--self-test` 输出与旧那枚逐字相同（Qt 版本、平台、窗口尺寸、label 尺寸那几格）
- [ ] `--smoke-test` 输出与旧那枚逐字相同（窗口尺寸、关键控件数、菜单项、顶层控件数）
- [ ] `python --script` 跑同一份脚本：`[STEP]` 行与 `[STATUS]` 行逐字相同（含一条被拒的调用之后状态行那两句话）
- [ ] 影子树**零** include `src/gui`、`src/session`、`src/operators`、`src/control` 的头（`git grep` 输出为空）
- [ ] `mmdm_gui_next` 只链 `host_next`/`operators_next`/`session_next` 与库层；**不链** `mmdm_session`/`mmdm_operators`/`mmdm_control`（贴链接行）
- [ ] 旧的 `mmdm_gui.exe` 这一票期间仍然能编、能跑（两个可执行文件并存）
- [ ] 没有为迁移留下的兼容口；旧 `src/gui` 一行不改（它是下一票要删的东西）

## Comments

**顺序**：先读数后切换。这一票结束时**不改产品**（产品仍是 `mmdm_gui.exe`），只是让第二枚可执行文件存在并且读数逐字相同。切换与删旧 `src/gui` 是 10c。

**分几步做（同一张票，按窗口的区块切，每块自己一组读数）**：读与状态行 → 时间线面板 → 视口输入与 gizmo → 对话框与菜单动作。每块做完就与旧那枚比一次，别攒到最后一起比。

**窗口的知识从哪来**：`src/gui` 的读数、`docs/` 里的界面说明、以及旧那枚二进制自己的 `--smoke-test` 输出（它是当前行为的金标准）。**不要**把 `src/gui` 的文件照抄过来——照抄会把旧形状一起抄进来，那正是这一票要避免的。
