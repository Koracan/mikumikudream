# 07: 退出确认

**What to build:** 带着未保存改动退出时，弹出保存、放弃、取消三个按钮，文本来自 catalog 的当前语言；保存走已有保存行，放弃关闭，取消留下。

**Blocked by:** 04

**Status:** done

- [x] 有未保存改动时，退出显示三个按钮：保存、放弃、取消，文本来自 catalog 当前语言。
- [x] 保存走已有保存行并重新检查 dirty；放弃关闭；取消留下。
- [x] 没有未保存改动时直接关闭，不弹框。
- [x] 离屏时打印一句具名的话并留下窗口，不挂死。
- [x] 判据替换选择函数后能驱动三个分支。
- [x] 脚本不再调用 ask_choice。

## 落地

- `642af0a0`：`close_window.py` 读 `state.dirty`——干净就直接关（不问）；有未保存改动就走 `choice('dialog.quit.title', 'dialog.quit.question', (('save','dialog.quit.save'),('discard','dialog.quit.discard'),('cancel','dialog.quit.cancel')))`；`save` 走已有保存行（本批仍用 `trigger_action`）并重读 dirty，仍脏就留下并说一句；`discard` 直接关；`cancel` 静默留下；`None`（离屏或框被关掉）打印一句、留下窗口、退出码 0。问题与三个按钮的文字不再写在脚本里。
- `tests/test_108`（7 例，5 次冷启动）：干净那臂 `['trigger_action','state','close_window']` 且没问；save 那臂 dirty true→false 且工程文件字节变了；discard 关窗；cancel 与取消、离屏都留下；除 `close_window` 外没有多余调用。
- 它保留了「保存后仍脏」那句的代码路径，但本批没有臂能驱动它（保存失败会抛异常先跳出），已记录。
