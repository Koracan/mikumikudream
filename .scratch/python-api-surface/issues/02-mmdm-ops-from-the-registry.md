# 02: mmdm.ops 从注册表生成

Parent: ../spec.md

**What to build:** 脚本可以按名调算子：mmdm.ops.set_frame(frame=7)。成功时拿到的是算子的 data 本身；算子说了不抛 mmdm.OperatorError；参数名拼错、必填漏传、类型不对由 CPython 报 TypeError；没有那个名字报 AttributeError。模块由注册表在初始化时建立，docstring 取 summary、每条参数的 help 与一句它写什么；__all__ 是可见那 63 个名字。打包时由同一份 --api-json 渲染 .pyi。invoke_operator 与四个旧异常类照旧，两条路并存。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 脚本能按名调到每一条已注册的算子，参数就用它声明的 Python 类型
- [x] 成功调用返回 data 本身，没有 ok 与 error 两个键
- [x] 算子说了不抛 OperatorError；参数错抛 TypeError；名字不存在抛 AttributeError
- [x] docstring 首句是导出的 summary，每条参数的说明来自导出的 help
- [x] .pyi 与模块出自同一份导出，没有第二处名字清单
- [x] invoke_operator 与旧异常类的行为未变，现有用例全绿
- [x] 实现完成时人工核对一次：公开名与导出的可见名逐个对上（不写成判据）
## Comments

分支 pas-02（基于 fdd6497b）。提交：

- ab2f75c4 ticket 02: claimed
- cb1d9b40 host: mmdm.ops is the registry's projection
- 924a7dec docs: an ADR for the generated module
- 8dcf13a7 host: mmdm.ops carries the registry names as they are（审阅后去掉模块侧的下划线嫁接）
- 本行所在的提交：ticket 02: resolved

新文件：

- src/host/python_ops_module.{h,cpp}：PyInit_mmdm 里按 operators::Registry 逐个造出 mmdm.ops；每条算子一个
  PyCFunction（共享 dispatcher，self 是写着这条声明的胶囊，名字不用再查第二张表），ml_name 与 ml_doc 都从声明
  拼出；__all__ 只收可见名；mmdm.OperatorError 在这里造出来挂到 mmdm 上（RuntimeError 的子类，没有
  exit_code、不挂 .result）。sys.modules["mmdm.ops"] 与 mmdm.ops 属性同时就位。
- src/host/python_params.{h,cpp}：原来住在 python_module.cpp 里的那一条参数转换（kind_of / put_one_parameter /
  params_from_kwargs）原样搬出来，两条表面共用一条；“不接受”写成一句话交给调用方，旧表面报
  InvalidParamsError（连 .result 照旧），新表面报 TypeError。python_module.cpp 1082 -> 480 行。
- tools/package_docs/ops_stub.py：随包 mmdm/ops.pyi 的渲染与判据，只列可见名。

读数（本工作树，全部自己跑过）：

- mise run build -> [OK] build/mmdm.exe
- mise run test --tier fast -j 6 -> passed 717, failed 0, errored 0, skipped 0 => green
- mise run test --tier self-test -j 6 -> passed 392, failed 0, errored 0, skipped 0 => green
- mise run lint -> 通过（源码卫生 + qml 调用）
- mise run pack -> [OK]，包里有 python_scripts/mmdm/ops.pyi（4971 字节），清单 text_files 收它并带 why，
  check_tree 全绿；拿包内那个 exe 自己的 --api-json 重渲染，包里的 stub 逐字节相同（63 条签名 / 129 个参数）
- 一次性人工核对（.tmp/accept.py，未提交）：
  * dir(mmdm.ops) 的公开名 == 导出的 95 个算子名，逐个相等、差集空；__all__ == 63 个可见名；可见名无一带下划线
  * mmdm.ops.set_frame(frame=7) -> {'frame': 7, 'start_frame': 0, 'max_key_frame': 0, ...}，data 本身，无 ok/error
  * mmdm.ops.nonexistent_name -> AttributeError
  * mmdm.ops.set_frame(noframe=1) -> TypeError: set_frame() got an unexpected keyword argument 'noframe'
  * mmdm.ops.set_frame() -> TypeError: set_frame() missing required keyword argument: 'frame'
  * mmdm.ops.fail_on_purpose() -> mmdm.OperatorError（hasattr(.result)=False、hasattr(.exit_code)=False）
  * 95 条 __doc__ 的首句与导出 summary 逐条相等（不一致 0 条）
  * mmdm.ops 下没有 call、没有 invoke_operator
  * mmdm.invoke_operator("set_frame", frame=7) 仍是 {data, error, ok} 三键，四个旧异常类都在
  * import mmdm.ops 可用（__name__=mmdm.ops，__package__=mmdm），help(mmdm.ops.set_frame) 与 pydoc 都出得来
- 反向读数（.tmp/stubcheck.py，未提交）：stub 判据在缺文件 / 少一个名字 / 参数类型不对 / 改成 _ 名 / CRLF
  五种造例上各自报红。

偏差与决定：

1. 函数的 Python 名字就是注册表里那个名字，内部条目也照原样（fail_on_purpose、no_op …）；下划线属于注册表那
   一次改名（票 08），本票不预支。__all__ 仍只收 63 个可见名。
2. 参数形状交给解释器，但 CPython 对 C 函数的两句话不点名（"function takes at most N keyword arguments"、
   "function missing required argument 'x' (pos 1)"），所以调用前先扫一遍关键字名与必填项，报的就是 CPython
   自己那两句；PyArg_ParseTupleAndKeywords 仍是取值与位置数量那一层，值的类型判定走注册表那一条转换。类型
   判错的句子沿用共用转换的原文（里面带 "--frame"），去掉 -- 是票 10/11 的事。
3. 算子抛 C++ 异常（fail_on_purpose）在新表面上是 mmdm.OperatorError，旧表面仍是 RuntimeError：新表面只有
   “算子说了不”这一类。
4. .pyi 不进 tools/portable/portable_common.py 的 PACKAGE_TEXT_FILES（那个文件不在本票边界内）：
   pack_portable.py 在 place_text_files 末尾写它，并把 why 写进清单的 text_files；check_portable_docs.py 的
   check_text_files 把 stub 路径并进白名单集合，check_api_doc 末尾调新增的 check_ops_stub（同一份 payload，
   不重跑 exe）。check_portable.py 一行没改就把它跑起来了。
5. 已知观感问题：help(mmdm.ops) 的模块列表把每条函数标成 "method of builtins.PyCapsule instance"（self 是
   胶囊）；help(mmdm.ops.set_frame) 本身正确（"built-in function set_frame in module mmdm.ops"）。换 self 会
   丢掉“按名字不用查表”这件事，先留着。
