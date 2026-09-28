# 嵌入的 CPython：pin 与三条链路的校验（票 02）

**Status:** 已实施（落地记录与原始输出见
`.scratch/gui-motion-editing/issues/02-discipline-skip-contract-cpython-pin-vendor-scripts.md` 的 `## Comments`）

**pin 的唯一来源**：`tools/verify_python_pin.py` 的 `PIN_VERSION` = **3.14.6**（显式到 patch 号）。
本文件刻意**不重复**那个版本号 —— 抄一份就多一个会漂的副本。

---

## 1. 为什么显式 pin，而不是"由环境决定"

嵌入的 CPython 决定了三样东西，全都不该由"这次跑在哪台机器上"决定：

1. **ABI**：`libs/python314.lib`、`include/Python.h` —— 换 minor 版本就链接不上；
2. **运行期 `sys.prefix`**（模块搜索路径）—— CLI 靠它 `import json` 之类的标准库；
3. **"同一个二进制在任何机器上行为一致"** 这个前提。

它同时是票面条目点名的债务：三条链路各写一份"钉死到某台机器绝对路径"，而**没有一处**检查
那个路径上到底装的是哪个版本。现在 pin 一份、三条链路共用。

---

## 2. 三条链路（+ 一条运行期证据）

| 链路 | 什么时候 | 不符时 |
|---|---|---|
| `tools/build.bat` | configure **之前** | `[FAIL]` + rc 5（缺解释器 / 缺校验器）或 rc 6（版本不符）；**不 configure** |
| `tools/test.bat` | build **之前** | `[FAIL]` + rc 1（缺解释器）/ rc 5（缺校验器）/ rc 4（版本不符）；**不 build、不跑测试** |
| `cmake/mmdm_python.cmake` | **configure 阶段**（由 `cmake/mmdm_common.cmake` 接入顶层的 `include(mmdm_common)`） | `FATAL_ERROR`，消息里带**找到的版本 / pin 的期望版本 / 从哪个路径来的**，并原样带出校验器的输出 |
| `tests/test_02_python_pin.py` | 每次跑测试 | 用例红；另有一条 `mmdm -b --python` 证明**编译期写死的那条 home 在运行期**就是 pin 的解释器（看行为，不看路径） |

`MMDM_PYTHON_ROOT` 的默认值仍然是本机路径（三条 `.bat` 各写一次，`tests/test_02_python_pin.py`
钉住三者一致），但它**不再是"设了就算"**：任何一次构建/测试都会先拿这个前缀去校验版本。
想换解释器：

```bat
set MMDM_PYTHON_ROOT=<另一个前缀>      rem 版本不符就红；要放行就得改 PIN_VERSION（唯一来源）
```

---

## 3. 会失败的路（先红 → 改回 → 绿）

| 反证 | 怎么造 | 期望 |
|---|---|---|
| pin 改错 | 把 `PIN_VERSION` 改成 `3.13.0` | `tools\build.bat` rc=6 点名；直接 configure ⇒ `FATAL_ERROR` 带三个信息；`cmake -P` 那条自动化用例红 |
| 前缀不存在 | `set MMDM_PYTHON_ROOT=<空目录>` | rc=5 点名那个 `python.exe` 路径，**不 configure** |
| 解释器跑不起来 | 前缀里放一个假的 `python.exe` | rc=6（把校验器的 rc 带出来），**不 configure** |
| 明确没前缀 | 直接 configure 且既不设 `MMDM_PYTHON_ROOT` 也不设 `Python3_ROOT_DIR` | `FATAL_ERROR`「找不到要校验的 CPython 前缀」 |

自动化版本在 `tests/test_02_python_pin.py`：`FailingPathsTest`（①②'）与 `ConfigureStageGuardTest`
（真的 `cmake/mmdm_python.cmake` + 一棵临时树 + 改坏 pin 的校验器副本，含**正控**：pin 不改必须绿）。
