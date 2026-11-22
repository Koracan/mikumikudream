# 11: 覆盖前问保存

**What to build:** 导入是整盘替换，所以当前工程是脏的先问一次：保存 / 放弃 / 取消。"保存"走与退出同一条路，存不成或取消就不导入，当前会话原样。

**Blocked by:** 07

**Status:** done

- [x] 脏工程 + 取消：会话一个字节没变，状态行说没导入
- [x] 脏工程 + 保存：先存成功，再导入
- [x] 脏工程 + 保存失败（例如路径只读）：不导入，状态行点名原因
- [x] 干净工程：不问，直接导入
- [x] 三个按钮的文案来自插件自己的 catalog

## 落地

读数（`tests/test_128_the_pmm_asks_before_it_replaces.py`，真窗口 + 控制端口，同一插件行上六个臂）：

- 问题：`choice('plugin.mmd_pmm.replace.title', 'plugin.mmd_pmm.replace.question', [('save', 'plugin.mmd_pmm.save'), ('discard', 'plugin.mmd_pmm.discard'), ('cancel', 'plugin.mmd_pmm.cancel')])`。测试读到的四个 key 全在插件 catalog 里，按钮 id 顺序就是 save / discard / cancel。
- 取消：会话仍是那个脏的、单实例的 `single-joint-pendulum.pmx`；把它存成工程，与"同样建法、从未点过导入行"的对照臂存出来的工程逐字节相同（`cancel-after.project.json` 与 `same-setup.project.json` 相等）；状态行一句 `nothing was imported: the project that was open was kept as it was`。
- 保存成功：`save_path` 给的路径确实写出文件，脏标记清掉之后才 `new_project` + 导入，落地的是 `.pmm` 里的 `collision-pair.pmx`，新会话 `project_path` 为空。
- 保存失败：保存对话框给的路径穿不过（父级是个文件）→ 存盘报错，脏标记还在 → 不导入，会话原样（与对照臂存出来的工程逐字节相同），状态行带着原因：`nothing was imported: the project was not saved: operator 'save_project' failed: saving project '…\a-file.txt\project.json': the DIRECTORY to write into does not exist …`。
- 干净：一次都不问（`asked` 空），直接导入。
- 按钮：四个 key（title / question / 三个 label）都在插件 catalog 里。

决定：

- 问在 `new_project` 之前：取消 / 保存失败时连新工程都没开，`undo` 历史与选中都还在。
- 保存走数据根的 `save_project.save_project()`（File 菜单那一行跑的就是这个函数），不另开一条存盘路径；成功与否的判据是它返回 `None` 且存完之后 `state.dirty` 变假，不是它有没有打印。
- **保存失败那一格**：状态行是 `nothing was imported: the project was not saved: <原因>`，一行、没有 traceback；原因就是 `save_project` 算子自己的拒绝文本（实测 `operator 'save_project' failed: saving project '<path>': the DIRECTORY to write into does not exist …`）。为拿到这段文本，`src/python_scripts/save_project.py` 把正文提成 `save_project()`（存成了返回 `None`，否则返回问题文本），`main()` 只在被当程序跑时打印 `nothing was saved: <问题>`；File 的 Save 行与 `close_window` 仍走 `_the_script`，行为不变（`test_109` 绿）。插件走同一个函数，所以"保存这条路"仍然只有一份实现。
- 无宿主的测试进程里 `mmdm_dialogs.choice` 返回 `None`（"没人在"），按取消处理：自动化里不会悄悄替换脏会话。
- 窗口只起一次：测试的 `_CACHE` 以第一次建好的那支 port 为键，两个测试类共用同一支；多点一次就要多一个 `mmdm_gui` 进程，runner 的冷启动预算（1）会把这个模块判成未判定。
- 插件"什么都没说"的那几支，状态行会停在上一句 notice 上（窗口的 notice 只在下一次 `say` 或发布时被替换）。这是窗口既有行为，不影响插件；测试只对真正说了话的两支判状态行。
