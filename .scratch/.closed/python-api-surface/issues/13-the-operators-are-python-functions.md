# 13: 算子就是 Python 函数，签名就是签名

Parent: ../spec.md

**What to build:** `mmdm.ops` 上的每一条算子是模块初始化时按注册表生成的**真 Python 函数**：`inspect.signature` 给出带注解的签名，返回值注解是真的 `TypedDict` 类，闭集参数是 `Literal`，docstring 只留散文（summary、每条参数一句、它写什么）。类型只在一处派生：同一个生成器既喂运行时，也喂随包 `mmdm/ops.pyi`。

**Blocked by:** 12

**Status:** resolved

背景：今天算子对象是 C 造的 `PyCFunction`。CPython 对 C 函数不给注解（`inspect._signature_fromstr` 遇注解直接 `ValueError: Annotations are not currently supported`，`PyCFunction` 没有 `__annotations__`），于是签名只能是名字与默认值的文本、答案只能是散文。要真签名真答案，函数必须由 Python 的 `def` 造出来；仍守 ADR 0028（由注册表建立，不扫源码、不另写名单）。

- [x] `inspect.signature(mmdm.ops.set_frame)` 返回带注解的签名；`__annotations__` 与 `typing.get_type_hints` 给出真类型（`int` / `Literal[...]` / `TypedDict` 子类）
- [x] 每条算子的返回值注解是真的 `TypedDict` 类（嵌套按声明的答案形状生成；今天 0 个可选键、0 条 shapeless 之外的情形不需要 `NotRequired`）
- [x] 可选参数注解写成 `<类型> | None = None`，必填参数无默认值；拼错名字/漏传必填由 CPython 报 `TypeError`（C 里手写的点名检查随之删除）
- [x] docstring 只剩散文：summary、每条参数一句、它写什么；答案形状不再以文字重复
- [x] `mmdm.ops.__all__` 仍是 63 个可见名，`dir()` 的公开名仍是那 95 个；私有名字（`_call`、`_typing`、`_...Answer`）以下划线开头
- [x] 随包 `mmdm/ops.pyi` 由**同一个生成器**产出（stub 形态：函数体 `...`、不含 `_call`），`tools/package_docs/ops_stub.py` 那份渲染器删除，打包判据改跟
- [x] 导出 `--api-json` 的形状不变（逐字节）：注解不进导出
- [x] 三档全绿；`one_call_cost` 基准读数贴出来（上限 20 us）

## Comments

分支 `pas-13`，基于 `0c500b2a`。提交：

- `8f8dd3fa` docs: claim ticket 13
- `12762e3f` io: one declared shape read as a tree, and the generator that renders it
- `23803a49` host: mmdm.ops is that source exec'd, with one _call to the door
- `ae749be6` cli, tools: the package's ops.pyi is the same generator's stub form
- `4fbd8bab` tests, docs: the signature is a signature
- 本行所在的提交：docs: resolve ticket 13

**先按实验做，后来合进了主分支。** 当时的顾虑是"每调用 0.3–0.5 us 换注解"；实测不是这样：纯调用只 +0.1 us
（`_no_op` 0.60 → 0.70），真实算子臂反而快 0.3–1.2 us（旧路径要先按名字扫关键字）。贵的是进程启动 +55 ms，
而控制端口上它**每个宿主进程只付一次**（第一个 import mmdm 的请求；之后每趟往返与旧版一样，往返本身由端口
50 ms 的轮询主导）。短脚本一进程一跑是它真正的代价，换来的是运行时真签名真类型，于是决定合并。

合并提交：`40804a59`（实验分支 `experiment/ops-as-python-functions` 已并入 main；合并时 `tools/package_docs/ops_stub.py`
随票 14 的那份渲染器一起删掉，stub 改由同一个生成器写出）。

### 被换掉的那个东西

| | 旧：C 造函数 | 新：Python `def` |
|---|---|---|
| 函数对象 | 每算子一份 `PyMethodDef` + `PyCFunction_NewEx`，`METH_VARARGS\|METH_KEYWORDS` | 模块初始化时 exec 一份按注册表生成的源码：95 个真 `def` |
| 参数怎么收 | `PyArg_ParseTupleAndKeywords`（格式串一张，参数必须排成必填在前） | 解释器按 `def` 的签名绑定；函数体 `return _call(name, (值, ...))` 按声明顺序逐格交值 |
| 拼错名字 / 漏传必填 | 两处手写的点名检查（`names_the_declaration`、`names_the_required_ones`） | CPython 自己的 `TypeError` |
| 注解 | 没有：`PyCFunction` 没有 `__annotations__`，签名只能是名字与默认值的文本 | `__annotations__` / `inspect.signature` / `typing.get_type_hints` 全部成立 |
| 答案 | 散文一句 | 每条算子一个私有 `TypedDict`，按声明的答案形状嵌套；列表里装对象的再生成一个 |
| 闭集参数 | 无 | `_typing.Literal['export', 'real-time']` |

### 读数

| 项 | 读数 |
|---|---|
| `mise run build` | OK（`mmdm.exe` 与 `mmdm_gui.exe` 都重链） |
| `mise run lint` | 绿（source hygiene + qml backend calls） |
| `./build/mmdm.exe --api-json` | sha256 `672bbc9e9d2083380f05d02763c19a52c4362a8ab539b30b19e7c64f5ae149ff`，与主检出那份基线逐字节相同 |
| `mise run test --tier fast -j 12` | 730/730 绿 |
| `mise run test --tier self-test -j 12` | 392/392 绿 |
| `mise run test --tier full -j 12` | 799/799 绿 |
| 包内 `python_scripts/mmdm/ops.pyi` | 127006 字节；`check_portable` 判"== 这个程序现在打印的那份"绿 |
| `mise run portable-build` + `pack_portable.py --stage-only` + `check_portable.py --root build/dist/stage/<包名>` | 绿（399 个文件，归档 sha256 `8e927c0b…`） |

签名、注解与 help 的原文（临时脚本在 build/，未提交）：

```
inspect.signature(mmdm.ops.set_frame)
(frame: int) -> mmdm.ops._SetFrameAnswer

mmdm.ops.set_frame.__annotations__
  frame  -> <class 'int'>                       type
  return -> <class 'mmdm.ops._SetFrameAnswer'>  _TypedDictMeta

typing.get_type_hints(mmdm.ops.set_frame)
  frame  -> <class 'int'>
  return -> <class 'mmdm.ops._SetFrameAnswer'>

inspect.signature(mmdm.ops.set_preview)
(name: Literal['export', 'real-time']) -> mmdm.ops._SetPreviewAnswer

inspect.signature(mmdm.ops.motion_set_key)
(name: str, frame: int, translation: list[float] | None = None, rotation: list[float] | None = None,
 interpolation: dict[str, list[float]] | None = None, model: str | None = None) -> mmdm.ops._MotionSetKeyAnswer

mmdm.ops.set_frame.__module__ / __name__ / __qualname__
mmdm.ops  set_frame  set_frame
```

help 的前 12 行（summary 是一整段，这里只为排版折了一行，文件里的原文不折）：

```
Help on function set_frame in module mmdm.ops:

set_frame(frame: int) -> _SetFrameAnswer
    scrub the session to a frame. It writes the view (where the cursor stands, and the candidate pose a cursor
move drops) and brings the world to that frame; the start frame is the only bound, so a frame past the last key
is a legal frame, and a frame before the start frame is refused by name rather than silently clamped. Its data
answers the frame, the start frame, the last frame the keys reach, whether the view moved (written, or no_op
when it already stood there) and what the world read cost: hit, substeps, world_builds, came_from_frame and
walked_frames

    frame: the frame to scrub to, as a whole number
```

报错的三句（都是 CPython 自己的句子，没有一处手写）：

```
set_frame()        TypeError: set_frame() missing 1 required positional argument: 'frame'
set_frame(fram=0)  TypeError: set_frame() got an unexpected keyword argument 'fram'. Did you mean 'frame'?
set_frame(None)    TypeError: set_frame() requires 'frame' and None means this call did not give it
```

`mmdm.ops.__all__` 63 个；模块里唯一的非 Python 函数是 `_call`，其余 95 个名字都是 `def`。

### 性能

`mise run bench one_call_cost --rounds 7 --calls 51`。旧 exe 是主检出的 `build/mmdm.exe`（sha256 `032031d1…`），
新 exe 是本工作树（`ac3ebb3b…`），同一台机器、同一份 miku.pmx + lamb-long.vmd，背靠背各跑一次：

| 臂 | 旧 median | 新 median | 差 |
|---|---|---|---|
| `_no_op`（空调用，纯调用路径） | 0.60 us | 0.70 us | +0.10 us |
| `set_frame`（1 个参数） | 5.40 us | 5.10 us | −0.30 us |
| `_select_key`（3 个参数） | 10.50 us | 9.30 us | −1.20 us |
| `motion_set_key`（6 个参数） | 15.20 us | 14.80 us | −0.40 us |

紧接着再来一对：`_no_op` 0.60 → 0.70、`set_frame` 2.30 → 2.10、`motion_set_key` 15.80 → 15.50（重活那几条臂噪声大，
两对都稳的只有空调用那条）。上限 20 us 那条门（`set_frame`）离得还远。

口径：纯调用开销 +0.1 us/调用（多一层 Python 调用与一次元组构造）；而关键字绑定从
`PyArg_ParseTupleAndKeywords` 换成解释器自己的绑定之后，真实算子臂反而快了 0.3–1.2 us。
"约 +0.3–0.5 us/调用"的估计在这台机器上没有重现。

进程启动：`mmdm python <只 import mmdm 的脚本>` 的 median 111 → 167 ms（+55 ms；其中约 23 ms 是 `import typing`，
其余是编译并执行那份约 2000 行、95 个 `def`、164 个 `TypedDict` 的源码）。这是这份实验最实在的代价。

### 偏差（代码里没有第二份说明，都在这里）

1. 两个参数名在 Python 侧换了拼法：`_generate_fixtures` 声明的是 `output-dir`、`spec-dir`，而连字符做不了
   Python 形参名，所以签名与 docstring 写作 `output_dir`、`spec_dir`。值是按位置交给 `_call` 的，没有名字对照表；
   `--api-json` 里仍是 `output-dir`/`spec-dir`（逐字节口径）。12 个测试模块的调用点跟着改成下划线。
2. 答案类型用 `_typing.TypedDict('_MoveModelAnswer', {...})` 的函数式写法，不是 `class ...:` 的类体写法：
   `move_model` 声明了一个叫 `from` 的键，类体里写不出来。`typing.is_typeddict`、`__required_keys__`、
   `get_type_hints` 一样成立。
3. 包内 `ops.pyi` 列 95 条（含 32 条下划线开头的内部算子），不是只列 63 条承诺面：它就是模块自己那份源码的
   stub 形态，只差函数体（`...`，且不含 `_call`）。一处事实、一个生成器、一个差异。
4. 118 个基元列表里有 40 个的元素类型读成 `list[_typing.Any]`：声明期的 sink 只在答案真的写下一个元素时才记下
   它的种类（`move_model` 的 `order` 在声明期是空数组），这里不猜。
5. `tests/operator_call_support.observe` 现在只包 Python 函数（旧包装器会把 `_call` 也包成"算子"、把它的每次
   调用记进调用列表），并透传位置参数；`test_173` 钉的 "missing required" 改成钉 CPython 自己那句。
6. `tools/package_docs/ops_stub.py` 删除；它那张"类型名 → Python 注解"的表搬进 `api_doc.py`（导出里没有注解，
   文档那面必须自己有一份）。
7. 文档：`api_doc_prose.md` 的"怎么调"加一句（散文 57 行，上限 60）；ADR 0028 里"`.pyi` 是同一份
   `--api-json` 的渲染"改成"同一个生成器的 stub 形态"；`docs/build/portable.md` 记一句 `ops.pyi` 走 `--python-stub`。
8. 打包装箱取 stub 用的是包内命令行程序（`mmdm.exe --python-stub`）：GUI 那枚前端没有这个开关，而本票的开关
   按票面只加在 `src/cli`。两份程序在本构建里注册同一张 95 条的表。
