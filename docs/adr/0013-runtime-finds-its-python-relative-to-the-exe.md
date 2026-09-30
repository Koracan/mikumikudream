# 运行期相对 exe 定位嵌入的 CPython，编译期的 home 降级为回退

`MMDM_PYTHON_HOME` 过去是**唯一**的解释器 home，而且是**编译期**写死的一个绝对路径（构建机上那台 Python 的安装前缀）。
包被拷到别的机器上之后，那条路径不存在 ⇒ CLI 的 `-b --python` 找不到标准库。这不是"打包时多拷一个文件"能修的：
问题不在缺文件，而在"exe 认为自己的运行时在哪"。

**决定**：运行期**先**按 exe 自己所在目录找 `<exe 旁>/python/`（包内布局），找到就用它；
只有当它不在、或者它与编译期那一套 ABI 对不上时，才**回退**到编译期的 `MMDM_PYTHON_HOME`，
并且回退必须**可见**（打一条点名那条路径的 WARN）。两侧 ABI 不一致时报错，而不是挑一个。

## Considered Options

- **把 `python314.dll` 与标准库拷到 exe 旁边**（不用子目录）：加载器天生找得到，不需要任何解析逻辑。
  但 exe 目录会与 Qt 的 DLL、许可文本、清单混在一起，而且"运行时在 `python/` 里"这条布局是 spec 定下的。
- **`/DELAYLOAD:python314.dll`**：让 DLL 在"第一次用到 CPython"那一刻加载，好让运行期先登记搜索目录。
  **实测走不通**：`LINK : fatal error LNK1194: 无法延迟加载 python314.dll，原因在于数据符号 __imp_PyExc_RuntimeError 的导入`
  —— `/DELAYLOAD` 只适用于**函数**导入，而 CPython 的 C-API 里有一大批**数据符号**（`PyExc_*` / `Py_True` / `Py_None`），
  我们的 `mmdm.cpp` 确实要用 `PyExc_RuntimeError`。⇒ `python3XX.dll` 必须在进程启动时就被加载器找到。
- **干脆不用 `._pth`**：自己按 home 拼 `Lib/` + `DLLs/`。那是 **stock 布局**的名字；官方 embeddable 包用的是
  `python3XX._pth` + `python3XX.zip`，硬拼 stock 名字会把"换一个运行时"变成"改一段 C++"。

## Consequences

- 包内布局被这条决定钉住：**`python3XX.dll` 放在 exe 旁边**（加载器找得到），**标准库与 `python3XX._pth` 留在 `python/` 里**。
  子目录里的 DLL 是给了 dll 搜索的，不是 exe 的导入表能找的。
- 编译期的 `MMDM_PYTHON_HOME` 仍然要烘进二进制：它既是**回退路径**，也是"exe 是照哪一套 ABI 编出来的"这个期望值的来源。
  期望值取自**那个目录里的文件名**（`python3XX.dll`），不是另抄一份版本号。
- "解压即用"这条判据落在新出口 `mmdm --python-info` 上：它打印选中的 home、来源（portable/baked）、ABI、
  以及**按顺序找过的全部候选**（含不存在的那些），并且**不加载 CPython** —— 于是它在"连运行时都找不到"的机器上照样跑得出结论。
- ★ **`._pth` 必须被读，不是可选优化** ★：设了 `config.home` 之后 CPython 会**绕过** `._pth` 去算 stock 布局，
  得到空的 `sys.path`，初始化死在 `Failed to import encodings module`。可行的顺序与 CPython 自己的 `Py_Main` 同序：
  先 `config.home`，再 `PyConfig_Read()`，然后按官方语义读 `._pth` 并**追加** `module_search_paths`，最后才 `Py_InitializeFromConfig()`。
  三条实测证据（同一份 embeddable 包、同一个 exe）见 `src/cli/embedded_python.cpp` 的 `prepare_python_config()`。
- 用户仍然可以用 `$MMDM_PYTHON_HOME` 覆盖（开发机的既有行为不变）；发布包**不**依赖任何环境变量。
