# 12: 可见性就是名字本身

Parent: ../spec.md

**What to build:** 删掉 `OperatorVisibility` 与 `OperatorDeclaration::visibility`：可见性由名字是否以 `_` 开头决定，一处派生、两处读（`--api-json` 的 `visible` 格与 `mmdm.ops.__all__`）。注册表里的名字一个字节都不改，导出的形状一个字节都不改。

**Blocked by:** 08（下划线已进注册表）、11（表面已收口）

**Status:** resolved

背景：票 08 把 32 个内部条目的下划线放进了注册表名字里，而 `OperatorVisibility` 还留着同一件事的第二份副本；两份可以不一致（改名时漏翻一格），是同一条事实的两处来源，只能留一处。留名字：Python 的下划线约定、`__all__`、两份文档的措辞、每一处调用点都写在名字里；枚举只是它的副本，而且只被两个输出读。

- [x] `enum class OperatorVisibility` 与 `OperatorDeclaration::visibility` 消失；`Operator(name)` 是唯一构造，注册助手不再收可见性参数
- [x] 可见性只有一处派生（一个按名字判的函数），导出与 `mmdm.ops.__all__` 都读它
- [x] 两份 `--api-json` 与改动前逐字节相同（`schema`、`visible` 格、95 条、63/32 全同）
- [x] `dir(mmdm.ops)` 与 `__all__` 与改动前相同
- [x] docs 的「可见性」词条说清楚：可见性就是名字的前下划线；不记历史
- [x] fast / self-test / full 三档全绿

## Comments

分支 `pas-12`，基于 `f6c63ca7`。提交：

- `822c9fec` docs: claim ticket 12
- `6e721298` operators: visibility is the leading underscore
- 本行所在的提交：docs: resolve ticket 12

读数（本工作树，全部自己跑过；三档跑在同一份 `build/mmdm.exe`，exe-sha256 `032031d1…`，`dirty=no`）：

| 档 | 读数 | 用时 | 结果 |
|---|---|---|---|
| `mise run build` | — | — | OK（`mmdm.exe` 与 `mmdm_gui.exe` 都重链） |
| fast -j 12 | `20261211T030503Z-fast-j12` | 48.6s | 723/723 绿 |
| self-test -j 12 | `20261211T030744Z-self-test-j12` | 144.6s | 392/392 绿 |
| full -j 12（先自己 portable-build） | `20261211T032152Z-full-j12` | 288.1s | 792/792 绿 |
| `mise run lint` | — | — | 绿（源码卫生 + qml 调用 100 处） |

导出不变量（与主检出 `build/` 下的两份只读基线逐字节比，`cmp` 无输出）：

| 导出 | sha256 | 与基线 |
|---|---|---|
| `build/mmdm.exe --api-json` | `672bbc9e9d2083380f05d02763c19a52c4362a8ab539b30b19e7c64f5ae149ff` | 逐字节相同（基线同名，270677 字节） |
| `build/mmdm_gui.exe --api-json`（Qt 在 PATH） | `17a6ddf66d4460a6a195c220880c6a5ec10c959b8ba647752c7d3ccfee00fc65` | 逐字节相同（基线同名，270684 字节） |

两份都是 `mmdm.api/2`、95 条、visible 63 / 内部 32；基线的 sha256 跑前跑后一致（`672bbc9e…`、`17a6ddf6…`），没被覆盖。

手工核对（`build/check_ops.py`，未提交；`./build/mmdm.exe python build/check_ops.py`）：`dir(mmdm.ops)` 的 95 个名字与基线 JSON 的 95 个名字逐个相等；`__all__` 63 条与基线的可见名逐个相等；`_` 开头的 32 个名字一个都不在 `__all__` 里；差集三个方向都是空。

`grep -rn 'OperatorVisibility' src` → 0 处。

偏差与取舍：

1. `is_a_promised_name` 的实现在新文件 `src/operators/operator.cpp`（票面举的例子；此前没有这个文件，`src/operators/CMakeLists.txt` 是 `GLOB *.cpp`，不需要改构建）。声明在 `operators/operator.h`，读它的只有 `api_document.cpp` 的 `"visible"` 格与 `python_ops_module.cpp` 的 `__all__` 收集。
2. 删参数后编译器发现 `edit_writes.cpp` 里那个只补 `Visible` 的转发重载 `a_write(name, run)` 与被删了可见性参数的通用重载撞成同一签名，于是把这个转发重载整条删掉（它存在的唯一理由是补那一个实参）。
3. 99 处 `OperatorVisibility` 的删法：按名字做的机械替换（助手签名里的形参、调用点的实参、`{name, visibility}`），随后 clang-format 23.1.3 过一遍改动文件，再逐行读 `git diff`。机械替换漏下的那个重载由编译器点名，不是靠 grep。第 100 处是 `operator.h` 里的定义本身。
4. docs 多改了三处，都是同一事实在被删概念上的过期副本：`docs/glossary/operator-layer.md` 的**算子**词条里那份声明清单去掉了“可见性”（它已不是声明里的一格）；`docs/adr/0004` 的“一张注册表声明名字、参数表、可见性与…”同样去掉；`docs/adr/0024` 的“由一条 Internal 的读数回答”改成“由一条内部的读数回答”。不记历史。`tools/package_docs/api_doc_prose.md` 末段已经写“名字以 `_` 开头的是内部”，与改动一致，一个字没动。
5. GUI 那份导出：这个 bash 交给原生子进程的 PATH 里，Windows 加载器找不到 Qt，`/d/...` 形式的 PATH 前插会以 `0xC0000135` 失败；改用 `build/run_gui_api.py`（未提交）以 Windows 形式把 `<qt>/bin` 前置后 `subprocess` 启动同一个 `build/mmdm_gui.exe --api-json`，rc=0。
6. 没有新写注释（`operator.cpp` 里也没有）：函数名与一行实现已经说得清。
7. 临时脚本都落在 `build/`（`remove_visibility.py`、`run_gui_api.py`、`check_ops.py`），没有提交。
