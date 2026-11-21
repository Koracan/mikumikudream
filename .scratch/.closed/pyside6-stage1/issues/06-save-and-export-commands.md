# 06: 保存/导出两条命令

**What to build:** 保存工程在没有路径时弹保存对话框、有路径时直接保存；导出烘焙 VMD 一律弹保存对话框，不再出现“选文件”的对话框。

**Blocked by:** 04

**Status:** done

- [x] save_project 在 state.project_path 非空时直接保存，为空时打开保存对话框。
- [x] export_baked_vmd 一律打开保存对话框；原先保存模式被编码成 OpenFiles 的 bug 不再存在。
- [x] 取消或离屏不改会话；写出的文件能被判据核对。
- [x] 两条脚本不再调用 ask_path。

## 落地

- `b208943d`：`save_project.py` 在 `state.project_path` 非空时直接存（不再问），为空才走 `save_path('dialog.save-project.caption', 'dialog.filter.project', '*.project.json *.json')`；`export_baked_vmd.py` 一律走 `save_path('dialog.export-baked-vmd.caption', 'dialog.filter.motion', '*.vmd')`，没有任何条件分支，旧 kind 表把保存编码成 `OpenFiles` 的那个 bug 从结构上消失。
- `tests/test_109`（7 例，6 次冷启动）：答了那臂写出的 345 B 工程能被 `open_project` 读回并停在那个路径；第二次触发 `asked=[]`，证明有路径不问；导出答了那臂烘出 9398 B、`Vocaloid Motion Data` 头、84 条骨键（帧 0..40）与配套 manifest；取消与离屏都不留产物。
- 它顺手报了一个既有事实（不是本批引入）：`mmdm.invoke_operator` 在算子拒绝时抛异常而不返回 `error`，所以七个脚本里那句 `if answer['error']: print(...)` 是死代码，拒绝时用户看到的是 traceback 而不是算子那句话。本批保持与既有脚本同一写法；Stage 2 的 `@mmdm.command` 正是这条的收口（拒绝给裸文本、其余给 `failed: …`）。
