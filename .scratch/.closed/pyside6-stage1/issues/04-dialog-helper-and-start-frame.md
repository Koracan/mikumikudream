# 04: 对话框助手 + 设置起始帧

**What to build:** 设置起始帧这条菜单命令自己弹一个原生整数框，初值是会话当前的起始帧；确定就写，取消或离屏什么都不改。七个脚本共用的原生对话框助手在这一票里成形。

**Blocked by:** 01, 02, 03

**Status:** done

- [x] 菜单行打开一个原生整数框，初值等于 state.start_frame，范围 0 到整数上限。
- [x] 确定调用 set_start_frame 并写入；取消不调算子、不改会话、退出码 0。
- [x] 离屏时打印一句具名的话并立即返回，不挂死。
- [x] 助手提供打开、保存、整数、选择四种对话框；标题、标签、按钮从 catalog 取；transient 父窗指向主窗。
- [x] 判据能替换助手的整数函数、触发菜单行、读到写入后的 start_frame。
- [x] time_start 仍在，但这条脚本不再调用它。

## 落地

- `64d2e726`：`src/python_scripts/mmdm_dialogs.py` 的四个函数 `open_path / save_path / integer / choice`，标题、标签、按钮、过滤器名全从 `mmdm_i18n.tr` 取，全部以主窗作为 transient 父窗（外壳是 QML、没有 QWidget，所以设的是它 `QQuickWindow` 的原生句柄），取消/关闭返回 `None`。离屏守卫在四个函数内部：平台是 offscreen 时打印一句具名英文并立刻返回，不建控件、不进事件循环。`QInputDialog` 手工构造（静态版改不了按钮文字）。
- `set_start_frame.py` 改成：读 `state.start_frame`、问整数（0..2^31-1）、只在有答案时调 `set_start_frame`；取消或离屏打印一句、返回、退出码 0；没有 `int()` 解析、没有成功路径的 print；末尾直接调 `main()`。`time_start` 仍在表里，这条脚本不再调它。
- 顺带收掉票 03 的第二个缺口：`program_script_directory_on_path()` 把 `<exe 旁>/python_scripts` 放进每个脚本的 `sys.path`，数据根下的用户脚本与控制端口的脚本都能 `import mmdm_i18n` / `mmdm_dialogs`。
- 顺带修一个宿主缺陷：`run_python_script` 起解释器时没有加入 `python_host.cpp` 已有的记账，于是 `mmdm_gui python x.py` 里一旦触发菜单脚本行就撞 `PyImport_AppendInittab() may not be called after Py_Initialize()`；现在它与 `PythonHost` 同一套 join/leave 记账，最后一个离开者才 finalize。
- 判据：`tests/test_106` 替换 `mmdm_dialogs.integer` 后触发菜单行——答 37 就写 37、答 None 就一个算子都不调（`called` 只有 `trigger_action` 与 `state`），真离屏两句话、会话不变、退出码 0。
- 真窗证据：`QInputDialog` 标题「起始帧」、值 120（= `state.start_frame`）、范围 0..2147483647、按钮「确定/取消」、transient 父窗是主窗；Esc 会话不动，确认 37 经算子写入。
- 已知限制：原生 `QFileDialog` 无法被程序接受（`selectFile`/`accept` 对原生框是空操作），所以打开/保存的真窗证据停在标题、过滤器、模式、transient 与 Esc；接受那条路由 05/07 的判据用替换函数覆盖。
