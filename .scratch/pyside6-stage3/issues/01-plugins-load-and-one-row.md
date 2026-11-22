# 01: 插件从数据根里长出来

**What to build:** 窗口启动后按目录名顺序扫描 `<数据根>/plugins/*/plugin.py`（数据根没有再看 exe 旁），import 每个插件并调它的 `register(host)`。宿主给作者三样东西：`api`、`add_menu_row(...)`、`add_catalog(path)`。加了行之后，File 菜单里多出可点的一行，objectName 是 `mmdm_plugin_row_<插件名>_<name>`；点下去在命令作用域里跑插件给的函数，成功静默，失败在状态行写一行、traceback 进 stderr。一个插件的任何失败不带走窗口、不带走别的插件。这一票的行文字先用 label 原文，翻译留给下一票。同时把"插件"写进词汇表与一条 ADR。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 一份一次性数据根里放 `plugins/probe/plugin.py`，启动窗口后 File 菜单多一行，objectName 与文字都按约定
- [ ] 点这一行，插件函数跑过（写出的文件或打印可读），状态行不动
- [ ] 插件函数抛异常：状态行 `failed: …`，traceback 进 stderr，窗口仍在，别的行还能点
- [ ] `register` 抛异常：该插件的行不存在，状态行点名插件目录
- [ ] 没有入口的目录、点开头的目录、非法目录名被跳过，窗口正常
- [ ] 同名插件同时存在于数据根与 exe 旁时数据根那份生效，stderr 点一句
- [ ] 改插件文件后重启生效，不重启不变
- [ ] 插件目录里的兄弟模块能用普通 `import` 拿到
- [ ] 词汇表新增"插件"词条并去掉 `内置脚本` 的 avoid 项；一条 ADR 记插件边界（插件是任意 Python、失败隔离不是沙箱）
