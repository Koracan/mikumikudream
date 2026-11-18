# 算子与 Python API

## 用法：读 `tools/api_doc_prose.md`

Python 侧怎么调都写在那儿：模块名 `mmdm`、`invoke_operator(name, **params)` 的形式、参数值怎么拼、
退出码、四种拒绝、答案里的 `data`、两种 preview。它同时是打包时渲染包内 `docs/PYTHON-API.md` 的散文源：
骨架与这些散文在这里，逐条算子那几节由 `--api-json` 注入。所以别在散文源里找某个算子的条目，去取表。

## 窗口刷新

窗口的控件和视口不会随算子调用立即刷新。刷新控件（`refresh_widgets`）与刷新视口（`beat_viewport`）各是一条算子。`refresh_widgets` 只会在一次脚本收尾时被自动调用各一次；`beat_viewport` 固定 33ms 被自动调用一次。脚本中需要最新的控件或视口，就自己调这两个算子。

## 取某份可执行文件的算子表

```sh
mise run build                                  # -> build/mmdm.exe, build/mmdm_gui.exe
./build/mmdm_gui.exe --api-json > build/api.json
./build/mmdm.exe --api-json > build/api-cli.json
```

- 用哪个程序：`mmdm_gui.exe` 报这一版全部层（窗口、面板、结构那几条也在里面），是 `mmdm.exe` 的超集；
  包里那份 `docs/PYTHON-API.md` 由 GUI 那一份渲染，所以"有没有这个算子、参数怎么拼"以 GUI 为准。
  命令行那一份没有窗口层，无窗口的 session 上也确实调不到那几条。
- 两份的 `schema`、`exit_codes`、`python_module`、`control_port` 逐字相同，只有 `operators` 不同。
- `--api-json` 只接受单独一个参数，后面再跟东西按 rc=2 拒绝；成功 rc=0，不建窗口、不跑算子。
  GUI 启动前 Qt 要在 `PATH`（见 AGENTS.md），缺了它 DLL 加载失败且没有任何输出。
- 表来自这一份二进制的注册表而不是源码扫描：怀疑它落后于 `src/` 就重建，别拿旧 JSON 下结论。
- 不把算子表抄进文档：`--api-json` 是唯一的现场，抄一份就多一份会过期的副本。

按 `name` 取一条、或列全部对外可见的：

```sh
python -c "import json;d=json.load(open('build/api.json'));print([o['name'] for o in d['operators'] if o['visible']])"
python -c "import json;d=json.load(open('build/api.json'));print([o for o in d['operators'] if o['name']=='motion_set_key'])"
```

## `--api-json` 的格式

一个 JSON object，键按固定顺序：`schema`、`version`、`exit_codes`、`python_module`、`operators`、`control_port`。
它是手写 writer 拼出来的，缩进不统一（有的条目整条占一行），所以按 JSON 解析，不要按行切。

- `schema`：形状号。认它再解析：键名或含义变了，这个数才会变；号只声明在顶层 `CMakeLists.txt` 的 `MMDM_API_VERSION`。
- `version`：这份构建的版本字符串，与 `--version` 同一个字面量。
- `exit_codes`：四条 `{name, code, outcomes, meaning}`，跨前端同一张表：`judged_yes` 0、`judged_no` 1、
  `refused` 2、`no_entry` 3。
- `python_module`：`{name, entries[], refusals[]}`。`entries` 每条 `{name, needs_context, summary}`
  （`needs_context` 为 true = 这条要前端手里的 session 才跑得动），`refusals` 每条
  `{exception, base_class, status, exit_code}`。
- `operators`：按 `name` 排序的数组，每条
  - `name`、`summary`（整句，末尾自带调用形状）、`visible`。`visible` 为 false 是内部/验收条目：
    注册且可调用，包内 `docs/PYTHON-API.md` 不列它（那是 `docs/PYTHON-API-INTERNAL.md` 那一半）。
  - `writes`：`[]` 或 `document` / `view` / `history` 的组合。空数组 = 这次调用哪个值都不写，
    因此不是 undo 的一步、也不落盘。
  - `data`：这条算子答复里 `data` 那一格的形状，`{purpose, shapeless, one_key_two_kinds, fields[]}`。
    `fields` 每条 `{name, type, optional, help, fields[]}`，`type` 取 `int` / `number` / `bool` /
    `string` / `list` / `object`；对象把它的键写在 `fields` 里，列表把每个元素对象的键写在 `fields` 里
    （元素是普通值时为空）。`optional` 为 true = 这条答复可能不写这个键，缺了不算漂移。
    `fields` 为空 = 这条答复没有 `data` 那一格。`shapeless` 非空 = 那一格装的是这一跑打印出来的对象，
    没有可声明的键（只有 `console` 是这样，理由写在那一格）；`one_key_two_kinds` 非空 = 键照旧声明与
    对账，只不判类型（同名键在这条算子的一种答案里是数、在另一种里是文本）。
  - `params[]`：声明顺序，每条 `{name, required, help, values, type}`。`name` 不带 `--`，Python 侧直接拿它做
    关键字（`output-dir` 这种带横线的走 `**{"output-dir": ...}`）。`type` 取 `text` / `integer` / `number` /
    `switch` / `integers` / `numbers`，就是 Python 侧传值要符合的类型。`values` 是闭集，空数组 = 自由取值，
    其中可能含 `"None"`（"留空"的拼写）。
- `control_port`：`{requests[], response_fields[], limits, max_clients, poll_interval_ms}`。
  `requests` 每条 `{type, summary, required[], optional[], skips_the_queue, why}`，
  `response_fields` 每条 `{name, required, meaning}`，`limits` 是三个上限数字（请求字节数、两个超时毫秒）。

`summary` 与 `help` 就是每一条算子的人话说明，包里 `docs/PYTHON-API.md` 的逐条小节与它们逐字相同。

`data` 那一格是**声明**：包的文档里 `writes:` 那行之后那行 `data:` 由它渲染，字段名一个都不手写。自检
路径上（环境变量 `MMDM_DATA_CHECK`）门口还会把答复真写出来的键路径与它逐层对一遍：多一个没声明的、少一个
声明过的、或者同名键的取值类型不对，都会以 `data-drift` 点名到算子与那一条路径；正常跑不开那条路。
