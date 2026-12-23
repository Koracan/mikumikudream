# 算子与 Python API

## 0. 用法

Python 侧怎么调由算子自己说：`help(mmdm.ops.<名字>)` 给签名、每条参数一句、写什么，以及 `Returns:`——答案形状的平铺 Python 类型表达式。普通命令成功时答 `None`，读数直接答标量、列表或带键对象，被拒绝仍抛异常。对象带固定键集合，缺值为 `null`（Python `None`）；空集合 `[]` 与 `null` 不混用；多项共同有无的对象整体可空。`state()` 顶层 `model` 是 `None` 或 `{index, identity, name, path, bones, has_motion}`。散文在 `tools/package_docs/skill_prose.md`，随包只剩 `docs/SKILL.md` 与 `docs/CONTROL-PORT.md`。

## 1. 窗口刷新

控件与视口不随算子调用立即刷新：脚本收尾时窗口发布一次，视口按窗口自己的拍子走。脚本中途要最新的控件调 `mmdm.window.refresh_widgets()`，要视口调 `beat`；`beat` 答这一拍批次的键，把上次答的键作为 `held` 传回可跳过重装视口已持有的批次。

## 2. 取表

    mise run build
    ./build/mmdm_gui.exe --api-json > build/api.json      # Windows 上带 .exe
    ./build/mmdm.exe --api-json > build/api-cli.json

随包 `docs/SKILL.md` 的算子清单由 GUI 那一份渲染。两份表只差 `render_frame` 的 `device` 可取值：GPU 渲染器只在链了界面层的版本里，所以 `mmdm.exe` 那一份少一格。两份表都没有窗口自己的算子——窗口的事实走窗口对象的 Qt 面，不在表里。表来自这份二进制的注册表而不是源码扫描：怀疑它落后于 `src/` 就重建。GUI 启动前 Qt 要在 `PATH`（见 AGENTS.md），缺了它 DLL 加载失败且没有任何输出。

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
    "refusals": [{"exception":string, "base_class":string, "when":string}]   // 一种拒绝与它在什么情况下抛
  },
  "operators": [{
    "name": string,
    "summary": string,   // 整句
    "visible": bool,   // false = 内部/验收条目：可调用，包内 SKILL.md 的清单不列它
    "writes": [string],   // edit_data / view / history；空 = 哪个值都不写（不是 undo 的一步、也不落盘）
    "data": shape,   // 这条答复的声明；根 type 为 none 时成功答 None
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
shape = {
  "name": string,       // 只有对象字段带；根与列表元素不带
  "type": string,       // object / list / string / int / number / bool / null / none / any
  "nullable": bool,     // 值本身可以是 null
  "element": shape,     // 仅 type = list：元素的形状
  "fields": [shape]     // type = object 的字段，按声明顺序；其它类型为空
}
```

`data` 来自算子写入 `DeclaringSink` 的结果，`--api-json`、`help()` 的 `Returns:` 和答案类的 `__doc__` 都从这棵树渲染，所以声明与答案之间没有第二份事实。`nullable` 的对象、列表或标量在 Python 侧写作 `T | None`；对象字段固定，缺值为 `null`（Python `None`），空集合 `[]` 与 `null` 不混用。
