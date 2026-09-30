# 嵌入的 CPython：pin 与三条链路的校验

- pin 的唯一来源：`tools/verify_python_pin.py` 的 `PIN_VERSION`（本文件刻意不重复那个版本号）。
- 换解释器：`set MMDM_PYTHON_ROOT=<另一个前缀>` —— 版本不符就红；要放行只能改 `PIN_VERSION`（唯一来源）。

## 三条链路（+ 一条运行期证据）

| 链路 | 什么时候 | 不符时 |
|---|---|---|
| `tools\build.bat` | configure 之前 | `[FAIL]` + rc 5（缺解释器 / 缺校验器）或 rc 6（版本不符）；不 configure |
| `tools\test.bat` | build 之前 | `[FAIL]` + rc 1（缺解释器）/ rc 5（缺校验器）/ rc 4（版本不符）；不 build、不跑测试 |
| `cmake/mmdm_python.cmake` | configure 阶段（由 `cmake/mmdm_common.cmake` 接入顶层 `include(mmdm_common)`） | `FATAL_ERROR`，消息带找到的版本 / pin 的期望版本 / 从哪个路径来的，并原样带出校验器的输出 |
| `tests/test_02_python_pin.py` | 每次跑测试 | 用例红；另有 `mmdm -b --python` 证明编译期写死的那条 home 在运行期就是 pin 的解释器 |

`MMDM_PYTHON_ROOT` 的默认值仍是本机路径（三条 `.bat` 各写一次，由该用例钉住三者一致），但设了不算数：任何一次构建 / 测试都会先拿这个前缀去校验版本。

## 会失败的路（先红 → 改回 → 绿）

| 反证 | 怎么造 | 期望 |
|---|---|---|
| pin 改错 | 把 `PIN_VERSION` 改成 `3.13.0` | `tools\build.bat` rc=6 点名；直接 configure ⇒ `FATAL_ERROR` 带三个信息；`cmake -P` 那条自动化用例红 |
| 前缀不存在 | `set MMDM_PYTHON_ROOT=<空目录>` | rc=5 点名那个 `python.exe` 路径，不 configure |
| 解释器跑不起来 | 前缀里放一个假的 `python.exe` | rc=6（把校验器的 rc 带出来），不 configure |
| 明确没前缀 | 直接 configure 且既不设 `MMDM_PYTHON_ROOT` 也不设 `Python3_ROOT_DIR` | `FATAL_ERROR`「找不到要校验的 CPython 前缀」 |

自动化版本在 `tests/test_02_python_pin.py`：`FailingPathsTest`、`ConfigureStageGuardTest`（真的 `cmake/mmdm_python.cmake` + 一棵临时树 + 改坏 pin 的校验器副本，含正控：pin 不改必须绿）。
