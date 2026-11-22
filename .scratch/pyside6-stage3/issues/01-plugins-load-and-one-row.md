# 01: 插件从数据根里长出来

**What to build:** 窗口启动后按目录名顺序扫描 `<数据根>/plugins/*/plugin.py`（数据根没有再看 exe 旁），import 每个插件并调它的 `register(host)`。宿主给作者三样东西：`api`、`add_menu_row(...)`、`add_catalog(path)`。加了行之后，File 菜单里多出可点的一行，objectName 是 `mmdm_plugin_row_<插件名>_<name>`；点下去在命令作用域里跑插件给的函数，成功静默，失败在状态行写一行、traceback 进 stderr。一个插件的任何失败不带走窗口、不带走别的插件。这一票的行文字先用 label 原文，翻译留给下一票。同时把"插件"写进词汇表与一条 ADR。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 一份一次性数据根里放 `plugins/probe/plugin.py`，启动窗口后 File 菜单多一行，objectName 与文字都按约定
- [x] 点这一行，插件函数跑过（写出的文件或打印可读），状态行不动
- [x] 插件函数抛异常：状态行 `failed: …`，traceback 进 stderr，窗口仍在，别的行还能点
- [x] `register` 抛异常：该插件的行不存在，状态行点名插件目录
- [x] 没有入口的目录、点开头的目录、非法目录名被跳过，窗口正常
- [x] 同名插件同时存在于数据根与 exe 旁时数据根那份生效，stderr 点一句
- [x] 改插件文件后重启生效，不重启不变
- [x] 插件目录里的兄弟模块能用普通 `import` 拿到
- [x] 词汇表新增"插件"词条并去掉 `内置脚本` 的 avoid 项；一条 ADR 记插件边界（插件是任意 Python、失败隔离不是沙箱）

## 落地

读数（`mise run test --tier fast -j 7 --pattern 'test_120*'`，2026-11-22）：

- `QQuickMenu.insertItem(index, item)` 实测可用：File 菜单的 count 8→9，插到 0、`mmdm_action_new_project` 之后与末尾，`itemAt` 读回的顺序都与请求一致。MenuItem 不是 `QQuickAction`；`setParent(menu)` 之后 `findChild` 才找得到它。点击一个 MenuItem 会触发 Python 槽。
- `test_120`：9 cases 全绿，4 次窗口启动（数据根两次：第一次改插件文件并在同一跑里切语言，第二次是重启；exe 目录副本两次：两个根同名一次，宿主模块坏掉一次）。
- 状态行读数：注册失败 `failed: plugin 'zz_broken': could not be loaded: the register exploded`；运行失败 `failed: plugin 'boom': row 'boom' failed: the run exploded`；宿主导入失败 `failed: the plugins module at …/mmdm_plugins.py could not be imported: RuntimeError: the plugin host is broken`；非法目录名 `plugins: skipped directory 'bad-name' at …`；两个根同名 `plugins: 'probe' at … is not loaded: the same name under the data root at … is the one loaded`。

决定：

- 行在 `register` 返回之后才创建，所以 `register` 抛异常时不会留下半截行；catalog 仍立即转给 `mmdm_i18n`，撤回留给下一票。
- 没有入口、点开头与 `__pycache__` 的目录静默跳过；非法目录名在 stderr 点名。
- 行的 text 就是 label 原文；`retranslate()` 现在按 label 重写一遍，接下一票的翻译。
- 三处失败都走 `mmdm.command` 的失败出口（一行 `failed: …` 加 stderr 的 traceback），异常链的最后一层点名插件目录。
- 同名与宿主失败两条判据把 exe 需要的文件复制到 `build/test-tmp/` 下的临时 exe 目录再启动，不往共享的 `build/` 里放插件。
- `src/python_scripts/` 原有的整份拷贝把 `mmdm_plugins.py` 带到 exe 旁；本票不加仓库根的 `plugins/`，也不改打包。
