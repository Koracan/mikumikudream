# 11: 换工程之前先问一句

**What to build:** 当前会话是脏的时候，别默默把用户的工程扔了：先用 `mmdm_dialogs.choice` 问"保存 / 不保存 / 取消"，保存成功或选择不保存才继续导入，保存失败或取消就原样留着并说一句。三个按钮的文案同样走插件自己的 catalog。

**Blocked by:** 07, 10

**Status:** done

- [x] 脏会话弹问三选一
- [x] 取消后原会话不变
- [x] 保存成功后先存盘再导入
- [x] 保存失败后不导入

## 落地

读数（`tests/test_128_the_pmm_asks_before_it_replaces.py`，真窗口 + 控制端口，五问同一插件行）：

- 问题：`choice('plugin.mmd_pmm.replace.title', 'plugin.mmd_pmm.replace.question', [('save','plugin.mmd_pmm.save'), ('discard','plugin.mmd_pmm.discard'), ('cancel','plugin.mmd_pmm.cancel')])`。测试读到的四个 key 全在插件 catalog 里，按钮 id 顺序就是 save / discard / cancel。
- 取消：会话仍是那个脏的、单个 `single-joint-pendulum.pmx` 实例，既没存盘也没导入，状态行一句 `nothing was imported: the project that was open was kept as it was`。
- 保存成功：`save_project` 先落盘（`mmdm_dialogs.save_path` 给路径，文件确实出现），脏标记清掉之后才 `new_project` + 导入，落地的是 `.pmm` 里的 `collision-pair.pmx`，新会话 `project_path` 为空。
- 保存失败：保存对话框给的路径穿不过（父路径是个文件），存盘报错、脏标记还在 → 不导入，会话原样，状态行同一句 "nothing was imported"。
- 不保存：直接导入，落地 `collision-pair.pmx`、脏、路径空。
- 干净会话：一次都不问（`asked` 空），直接导入。

决定：

- 问在三件事之前：问在 `new_project` 之前，所以取消 / 保存失败时连新工程都没开，`undo` 历史与选中都还在。
- 保存走数据根的 `commands.the_commands.save_project()`（也就是 File 菜单那一行），不另开一条存盘路径；它成功与否的判据是存完之后 `state.dirty` 是否变假，而不是它有没有打印。
- 保存失败与取消说同一句：用户看到的是"什么都没导入、原来那个工程还在"，与失败原因无关；失败原因由 `save_project` 自己打到控制台（那是它的职责，不是插件的）。
- 无宿主的测试进程里 `mmdm_dialogs.choice` 会返回 `None`（"没人在"），按取消处理：自动化里不会悄悄替换脏会话。
- 窗口只起一次：测试的 `_CACHE` 以第一次建好的那支 port 为键，两个测试类共用同一个窗口；多点一次就要多一个 `mmdm_gui` 进程，runner 的冷启动预算（1）会把这个模块判成未判定。
- 插件 "什么都没说" 的那几支，状态行会停在上一句 notice 上（窗口的 notice 只在下一次 `say` 或发布时被替换）。这是窗口既有行为，不影响插件；测试只对真正说了话的两支判状态行。
