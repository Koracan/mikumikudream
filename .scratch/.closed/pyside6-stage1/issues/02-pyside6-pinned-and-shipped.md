# 02: PySide6 钉住并随便携包发出

**What to build:** 一份与宿主 Qt 同版本、abi3 的 PySide6 随产品走：开发机构建出的 mmdm_gui 与解压到任意目录的便携包都能 import PySide6，并和宿主共用同一套 Qt；版本不匹配在 configure 或打包期就红。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 校验器把 PySide6-Essentials 与 shiboken6 的版本钉到 Qt 的 pin（今天 6.11.2），ABI 为 abi3；不匹配时 configure 或打包期失败并点名。
- [x] 开发机上由 mise 任务取钉死的 wheel 并装进嵌入 CPython 前缀；不依赖机器上碰巧装过的包。
- [x] 便携包带上绑定与 shiboken；Python 运行时的 ._pth 能 import 它们；自带 Qt 副本剪掉或保留有一个明确结论（剪掉的那版先验证，跑不通退回整份）。
- [x] 开发版与便携包里的 mmdm_gui 都能 import PySide6，qVersion 是 6.11.2，QLibraryInfo 指向宿主或包内 Qt。
- [x] 第三方清单、许可正文与便携包 manifest 含 PySide6 与 shiboken。

## 落地

- 钉：`tools/verify_pyside6.py` 的版本从 `tools/verify_qt.py` 的 `QT_VERSION` 取（没有第二个字面量），ABI 必须 `abi3`，两个独立读数（dist-info 的 `METADATA` 与包自己写的 `__version__`）对账；configure 期由 `cmake/mmdm_python.cmake` 的 `mmdm_assert_pyside6_pin()` 调，打包期由 `tools/deploy_pyside6.py` 再判一次。反证：把一份 6.10.0 装进临时前缀，configure 与打包都点名包名、找到的版本与期望版本。
- 取回：`tools/pyside6_wheels.py` 记两份 wheel 的文件名、sha256 与字节数，`mise run fetch_pyside6` 原样解进 `$MMDM_PYTHON_ROOT` 的 site-packages（不经 pip，同一份 wheel 在哪台机器上都解出同样的字节）。
- 发：包里 `python/Lib/site-packages` 只带绑定的 Python 侧（38 个文件：`.pyd`、`pyside6*.abi3.dll`、shiboken 的 `.pyd`、模块 `.py`、`METADATA`/`WHEEL`/`licenses`），wheel 自带的 Qt 副本按 `PYSIDE6_DROPPED` 逐条剪掉，打包时两向核（表里每条都得命中、wheel 里每个文件都得有决定）。剪掉这一版成立：净化环境里包内解释器真的 import 到 PySide6 6.11.2 / shiboken6 6.11.2，`qVersion` 6.11.2，`QLibraryInfo` 前缀在包内——不需要退回整份 wheel。
- 合并后集成时抓到包内 stub 解释器（`python/python.exe`，mcp shim 用它）的两个缺陷，都已修且有判据：一是 CPython 找 `._pth` 是在它加载的 `python314.dll` 旁边找，而 DLL 在包根，`python/` 那份从来没被读过；没有 `._pth` 时路径配置按地标找 stdlib，`Lib` 目录压过 `python314.zip`，`test_16` 的两条判据因此 `Failed to import encodings`，现在一份搜索路径渲染成两处 `._pth`（包根与 `python/`），`import site` 只进包根那份。二是 `import site` 让包内 stub 不再与用户自己的 Python 包隔离（实验：往用户 site 种一个 marker，stub 能 import 到），现在 `python/sitecustomize.py` 关掉用户 site 并把 `sys.path` 只留包内，判据用临时 `APPDATA` 证明它 import 不到，反证 13 咬得住。
- 决定：不给 shim 加 `-s`。隔离规则只写在 `sitecustomize.py` 一处，覆盖每一个调用方式；残余是用户 site 里 `.pth` 的 import 行会在 `site` 早期、在我们的守卫之前执行，那一段发生在本产品任何代码运行之前，不在承诺面里。
- `._pth` 的三种读法（包根那份给 stub、`python/` 那份由 `src/host/python_host.cpp` 自己解析、产品不接受 `import` 行）写在 `docs/build/portable.md`。
