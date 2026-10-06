# 嵌入的 CPython：pin 与三条链路的校验

- pin 的唯一来源：`tools/verify_python_pin.py` 的 `PIN_SERIES`（**系列** = major.minor，本文件刻意不重复那个字面量）。
- 判据只比**系列**：同一个系列里换 patch 放行（patch 是事实，报告里照原样打出），**系列**不符就红。
- 换解释器：`set MMDM_PYTHON_ROOT=<另一个前缀>` —— 系列不符就红；要放行只能改 `PIN_SERIES`（唯一来源）。

我们**随附**的那一份是另一件事，而且是**事实**不是 pin：官方 embeddable 归档 `python-3.14.6-embed-amd64.zip`，
身份是它自己的 sha256（`tools/python_embed.py` 的 `SHIPPED_VERSION` / `PUBLISHED_SHA256`）。

## 三条链路（+ 一条运行期证据）

| 链路 | 什么时候 | 不符时 |
|---|---|---|
| `mise run build` | configure 之前 | `[FAIL]` + rc 5（缺解释器 / 缺校验器）或 rc 6（系列不符）；不 configure |
| `mise run test` | build 之前 | `[FAIL]` + rc 1（缺解释器）/ rc 5（缺校验器）/ rc 4（系列不符）；不 build、不跑测试 |
| `cmake/mmdm_python.cmake` | configure 阶段（由 `cmake/mmdm_common.cmake` 接入顶层 `include(mmdm_common)`） | `FATAL_ERROR`，消息带**找到的完整版本** / **pin 的期望系列** / 从哪个路径来的，并原样带出校验器的输出 |
| `tests/test_02_python_pin.py` | 每次跑测试 | 用例红；另有 `mmdm -b --python` 证明编译期写死的那条 home 在运行期跑的是 pin 那个**系列**的解释器 |

`MMDM_PYTHON_ROOT` 声明在 `mise.toml` 的 `[env]` 里，唯一一份（`tests/test_02_python_pin.py` 钉住没有第二处抄写）：没显式给时取 mise 解析出来的那份工具 python（`[tools] python`）—— 仓库里不写死任何一台机器上的路径；显式给的仍然优先。但给了不算数：任何一次构建 / 测试都会先拿这个前缀去校验**系列**。

## 会失败的路（先红 → 改回 → 绿）

| 反证 | 怎么造 | 期望 |
|---|---|---|
| pin 改错（系列） | 把 `PIN_SERIES` 改成 `3.13` | `mise run build` rc=6 点名（找到的完整版本 vs 期望的系列）；直接 configure ⇒ `FATAL_ERROR`；`cmake -P` 那条自动化用例红 |
| 前缀不存在 | `set MMDM_PYTHON_ROOT=<空目录>` | rc=5 点名那个 `python.exe` 路径，不 configure |
| 解释器跑不起来 | 前缀里放一个假的 `python.exe` | rc=6（把校验器的 rc 带出来），不 configure |
| 明确没前缀 | 直接 configure 且既不设 `MMDM_PYTHON_ROOT` 也不设 `Python3_ROOT_DIR` | `FATAL_ERROR`「找不到要校验的 CPython 前缀」 |

自动化版本在 `tests/test_02_python_pin.py`：`FailingPathsTest`、`ConfigureStageGuardTest`（真的 `cmake/mmdm_python.cmake` + 一棵临时树 + 改坏 pin 的校验器副本，含正控：pin 不改必须绿）。
