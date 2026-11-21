# 06: 保存/导出两条命令

**What to build:** 保存工程在没有路径时弹保存对话框、有路径时直接保存；导出烘焙 VMD 一律弹保存对话框，不再出现“选文件”的对话框。

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] save_project 在 state.project_path 非空时直接保存，为空时打开保存对话框。
- [ ] export_baked_vmd 一律打开保存对话框；原先保存模式被编码成 OpenFiles 的 bug 不再存在。
- [ ] 取消或离屏不改会话；写出的文件能被判据核对。
- [ ] 两条脚本不再调用 ask_path。
