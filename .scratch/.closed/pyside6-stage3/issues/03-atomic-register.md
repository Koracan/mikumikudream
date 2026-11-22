# 03: 坏掉的注册不留半截

**What to build:** `register` 是原子的：宿主记下这次注册加过的行与追加过的 catalog，异常时全部撤回，插件等于没出现；已经加载的插件不受影响；没有禁用清单，也没有"上次失败就不再加载"的记忆。

**Blocked by:** 01

**Status:** done

- [x] 一个插件先加一行、再抛异常：那一行不存在，状态行点名插件与原因
- [x] 一个插件先 `add_catalog`、再抛异常：追加的表不生效（别的插件的 key 查不到它）
- [x] 两个插件，第一个坏掉，第二个照常加载并可用
- [x] 失败信息里点名插件目录与最后一行的异常文本；traceback 在 stderr
- [x] 坏插件不会让窗口少掉自己的七条命令

## 落地

读数（`mise run test --tier fast -j 4 --pattern 'test_122*'`，2026-11-22）：

- `test_122`：4 cases 全绿，1 次窗口启动。坏插件 `atomic` 先 `add_catalog`（key `plugin.atomic.only`、`plugin.atomic.row`）再加一行后抛异常：`mmdm_i18n.tr("plugin.atomic.only")` 读回 key 本身，`tr("plugin.later.row")` 读回 `Later Row`；`atomic` 的行不在。
- 目录名排在后面的 `later` 照常加载：行在、文字 `Later Row`、enabled 为真；点它跑出 `ran.txt`，状态行不动。
- 状态行：`failed: plugin 'atomic' at …\plugins\atomic: could not be loaded: the atomic register exploded`；stderr 有 `Traceback` 与同一条异常。
- 窗口自己的七条命令（import_pmx / import_vmd / open_project / save_project / export_baked_vmd / edit_start_frame / quit）全部 enabled，`commandsReady` 为真。
- 回归：`test_120` + `test_121` 共 18 cases 全绿。

决定：

- `mmdm_i18n.add_catalog(path)` 返回它追加的那张表作为 handle；`drop_catalog(handle)` 按对象身份从 `_added_tables` 里删掉恰好那一张。`tr` 仍然只遍历这张表清单，没有第二份查找路径。
- `PluginApi` 记 handle；`_load_one` 只在 register/import 的异常路径上逐个 drop，所以先加载好的插件保留自己的表。
- 失败句从 `_report` 出：`plugin '<名字>' at <目录>` 加异常文本的最后一条非空行；`mmdm.command` 照旧把整条 traceback 写 stderr。`add_rows` 也拿到目录，所以行插入失败与注册失败同形。
- 行本来就在 `register` 返回之后才创建，撤回只需要动 catalog；没有加禁用清单或失败记忆。
