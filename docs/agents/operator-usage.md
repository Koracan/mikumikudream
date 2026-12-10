# 算子与 Python API

## 0. 用法

Python 侧怎么调住在 `tools/package_docs/api_doc_prose.md`：模块名 `mmdm`、`invoke_operator(name, **params)`、参数值怎么拼、四种拒绝、答案里的 `data`、sys.path 与内置脚本/插件、两种 preview、脚本里怎么用 PySide6 操作窗口。它同时是渲染包内 `docs/PYTHON-API.md` 的散文源：散文给骨架，逐条算子那几节由 `--api-json` 注入。

## 1. 窗口刷新

控件与视口不随算子调用立即刷新：脚本收尾时窗口发布一次，视口按窗口自己的拍子走。脚本中途要最新的控件调 `mmdm.window.refresh_widgets()`，要视口调 `beat`。

## 2. 取表

    mise run build
    ./build/mmdm_gui.exe --api-json > build/api.json      # Windows 上带 .exe
    ./build/mmdm.exe --api-json > build/api-cli.json

包内 `docs/PYTHON-API.md` 由 GUI 那一份渲染。两份表只差 `render_frame` 的 `device` 可取值：GPU 渲染器只在链了界面层的版本里，所以 `mmdm.exe` 那一份少一格。两份表都没有窗口自己的算子——窗口的事实走窗口对象的 Qt 面，不在表里。表来自这份二进制的注册表而不是源码扫描：怀疑它落后于 `src/` 就重建。GUI 启动前 Qt 要在 `PATH`（见 AGENTS.md），缺了它 DLL 加载失败且没有任何输出。

## 3. --api-json 的格式

手写 writer 拼的，缩进不统一：按 JSON 解析，不要按行切。

```jsonc
{
  "schema": string,   // "mmdm.api/<数>"：算子表的版本；只声明在顶层 CMakeLists.txt 的 MMDM_API_VERSION
  "version": string,   // 与 --version 同一个字面量
  "exit_codes": [exitCode],   // 四条固定顺序：0 跑通且判是 / 1 跑通且判否（脚本自己崩了也算这条）/ 2 被拒、什么都没做 / 3 没有这个名字
  "python_module": {
    "name": string,   // mmdm
    "entries": [{"name":string, "needs_context":bool, "summary":string}],   // needs_context = 要前端手里的 session 才跑得动
    "refusals": [{"exception":string, "base_class":string, "status":string, "exit_code":number}]   // 四种拒绝与它的退出码
  },
  "operators": [{
    "name": string,
    "summary": string,   // 整句
    "visible": bool,   // false = 内部/验收条目：可调用，包内 PYTHON-API.md 不列它
    "writes": [string],   // document / view / history；空 = 哪个值都不写（不是 undo 的一步、也不落盘）
    "data": {   // 这条答复里 data 那一格的声明
      "purpose": string,
      "shapeless": string,   // 非空 = 只有 console：那一格装的是这一跑打印的对象，没有可声明的键
      "one_key_two_kinds": string,   // 非空 = 键照旧声明与对账，只不判类型（同名键这里是数、那里是文本）
      "fields": [field]   // 空 = 这条答复没有 data 那一格；对象把它的键写在 field.fields 里
    },
    // name 不带 --，Python 侧直接做关键字；values 空 = 自由取值，switch 的 values 是 "true,false"
    "params": [{"name":string, "required":bool, "help":string, "values":[string], "type":string}]
  }],
  "control_port": {
    "requests": [{"type":string, "summary":string, "required":[string], "optional":[string], "skips_the_queue":bool, "why":string}],
    "response_fields": [{"name":string, "required":bool, "meaning":string}],
    "limits": {"max_request_bytes":number, "client_timeout_ms":number, "send_timeout_ms":number},
    "max_clients": number,
    "poll_interval_ms": number
  }
}

exitCode = {"name":string, "code":number, "outcomes":string, "meaning":string}
field    = {"name":string, "type":string, "optional":bool, "help":string, "fields":[field]}
```

`data` 那一格是声明：包内文档 `writes:` 之后那行 `data:` 由它渲染，字段名一个都不手写。这份声明就是答案自己的 writer，门把同一个函数对着真的 sink 跑一遍得到答案，所以声明与答案之间没有第二份事实可对；渲染出来的文档与声明是否一致由 `api_doc_problems` 对账，偏了报 `data-drift`。
