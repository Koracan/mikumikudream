# 05: 导入/打开三条命令

**What to build:** 导入模型、导入动作、打开工程三条菜单命令各自弹出带正确过滤器的原生打开对话框；选中就调用对应算子，取消或离屏什么都不改。

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] 三条命令各打开带 catalog 过滤器的原生打开对话框。
- [ ] 选中的路径交给 add_model、open_motion、open_project；取消或离屏不改会话、退出码 0。
- [ ] 判据替换打开函数后能驱动三条命令并读到会话与文件结果。
- [ ] 这三条脚本不再调用 ask_path。
