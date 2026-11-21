# 03: commands 对象 + File 菜单

**What to build:** File 菜单变成静态 QML；新建、导入模型、导入动作、打开、保存、导出、退出各自落到显式方法，七条命令由 data root 的 Python commands 对象执行；退出仍然问保存/放弃/取消并按选择关窗；commands 模块坏掉时窗口仍能启动，六条数据命令变灰，C++ 行可用。

**Blocked by:** 01, 02

**Status:** ready-for-agent

- [ ] File 菜单的每一行都能从 QML 触发，行为与旧菜单一致；label、菜单标题、快捷键文字由翻译 pass 填。
- [ ] 七条命令的 slot 在 `@mmdm.command` 里调用 Stage 1 脚本的 `main()`；对话框替换后仍能驱动保存/导出/起始帧等流程。
- [ ] 退出行的保存走 `commands.save_project()`，关窗走 PySide6 的窗口句柄；不再调 `close_window` 算子。
- [ ] `commands` import 失败时窗口启动、`commandsReady` 为 false、六条数据命令的 `enabled` 为 false、失败写 stderr 与状态行。
- [ ] 切换语言后 File 的标题与行文字更新。
