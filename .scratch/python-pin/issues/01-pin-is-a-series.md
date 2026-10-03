# 01 CPython 的 pin 是**系列**（3.14），不是 patch（3.14.6）

**类：** 工具链/测试（不动产物字节 ⇒ 不是 B 类，但收尾要跑一次字节墙证明没误伤）
**档位：** 必须做（用户指令：*小版本不应有破坏性更新，钉上只是麻烦*）
**状态：** 开工

## 症状与证据

- pin 的唯一来源是 `tools/verify_python_pin.py` 的 `PIN_VERSION = "3.14.6"`（`:50`，文件头 `:23-32` 解释"为什么钉 patch"）。
- 三条链路在**用之前**过它：`tools/build.bat:70`（对 `MMDM_PYTHON_ROOT` 那份解释器）、`tools/test.bat`、`tools/fetch_vendor_refs.bat:22`，另有 `cmake/mmdm_python.cmake` 在 configure 阶段把不一致变成 `FATAL_ERROR`。
- **实测代价**：PATH 上的解释器是 mise 的 3.14.7（`C:/Users/korac/AppData/Local/mise/installs/python/3.14.7/python.exe`），而 `MMDM_PYTHON_ROOT` 默认是 3.14.6 那份安装（`tools/build.bat:49`）⇒ 用 `mise run test` 跑全量档会有 **约 30 条 pin/ABI/打包用例红**（判官实测），必须显式换成 3.14.6 那份解释器才绿。这就是"钉 patch 只是麻烦"的代价。
- 自己的注释已经承认 PATH 与嵌入解释器是不同 patch（`tools/build.bat:44`）——"同一个二进制在任何机器上行为一致"这个前提要的是 **ABI 系列**，不是某个 patch。

## 要做的事

1. **pin 改成系列**：`PIN_VERSION` → `PIN_SERIES = "3.14"`（名字改了要全文改到位），比较只比 `major.minor`：
   - `tools/verify_python_pin.py`：`--print-pin` / `--expect` / 诊断消息都按系列；**报告里仍然如实打出实际解释器的完整版本**（那是事实，不是判据）。
   - `tests/test_02_python_pin.py`：断言"在跑的解释器**系列** == pin 系列"（patch 任意），并**保留一条真的会红的臂**：`--expect 3.13`（或把 pin 临时改成 3.13）必须红、话里同时点名实际版本与期望系列。
   - `cmake/mmdm_python.cmake`：`MMDM_PYTHON_ABI` 仍从 pin 算（结果仍是 `"3.14"`）；configure 阶段的不一致消息按系列说。
   - 全文搜 `3.14.6` 找同类判据（`tests/test_01_python_home.py` 的 ABI 断言、打包消费模块那几条）；**每条改成系列比较或改成"打事实"**，逐条在回报里点名。
2. **随附的运行时是事实，不是 pin**：便携包随附的是官方 embeddable 包 `python-3.14.6-embed-amd64.zip`（sha256 `df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c`）。**继续随附同一份**（发布物的可复现性靠它自己的哈希，不靠 pin）：
   - `tools/fetch_python_embed.bat` / 校验脚本里的"归档 sha256 + 大小"**保留**（这是那份归档的身份）。
   - "DLL 自报的版本"那条校验改成**比系列**（`3.14.x` 都行，`3.13` 要红）。
   - `docs/build/portable.md` 与 `THIRD_PARTY_NOTICES` 里把两件事分开写清楚：**兼容性 pin = 3.14 系列**；**我们随附的那一份 = 3.14.6（事实，带哈希）**。
3. **不许放松的东西**（这三样仍然要钉）：ABI 系列（`python314.dll` / `libs/python314.lib`）、架构（64 位）、以及"运行库版本不旧于工具集"那条既有规则（`tests/test_09` 那类）。

## 验收（要贴原始输出）

1. **同一套用例在两种解释器下都绿**：`C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe`（3.14.6）与 `mise` 的 3.14.7 各跑一次**受影响的模块**（至少 `test_02_python_pin.py`、`test_01_python_home.py`、打包/ABI 那几块），贴 `[RESULT]`；再跑一次 `mise run test`（快档，0 fail）证明"日常那条路不再需要换解释器"。
2. **红臂**：把 pin 系列改成 `3.13`（或 `--expect 3.13`）⇒ 相应的校验**红且点名两个版本**；还原后绿。反证三问齐。
3. **构建仍然过**：`mise run build`（configure 阶段的 pin 校验要过）。
4. 字节墙 `--check` 全绿（证明没误伤产物）。
5. 回报里逐条列出：改了哪些文件、每条断言从"比 patch"改成什么、以及**还有哪些地方仍然比 patch**（如果有，说明为什么）。

## 边界

归本票：`tools/verify_python_pin.py`、`tools/*.bat` 里与 pin 有关的行、`cmake/mmdm_python.cmake`、`tests/test_02_python_pin.py`、`tests/test_01_python_home.py` 与其它断言 patch 的测试、`docs/build/portable.md`、`THIRD_PARTY_NOTICES`。
**不碰**：`src/**` 的产品语义、`.scratch/physics-structure/**`、其它 feature 的票面文字（`.scratch/portable-zip/spec.md` 里的 pin 说法可以在回报里点名，由判官决定要不要改票）。

## Comments

- **已交付并并进 master**：`da60ebb`（pin 改系列）、`b76678f`（运行时对账改系列）、`b9e1ee8`（产物文档把"兼容性 pin"与"随附哪一份"分开写）、`07b10d7`（回退那条判据不再拿"跑测试的解释器"当编译期 home 的代理）→ merge `b9f12c8`。
- **判官在主检出独立复验**：真链路 `verify_python_pin.py --root <3.14.6 那一份>` ⇒ `[OK] 找到 3.14.6（系列 3.14）== pin 的系列 3.14`；`--expect 3.13` ⇒ `[FAIL]` 且同时点名两侧；**mise 的 3.14.7 跑同一校验器也是 OK**；`mise run build`（走 `build.bat` + cmake configure 的 pin 检查）✔；5 个 pin/ABI/打包模块在 **3.14.6 与 3.14.7 下都绿**（13/8/5/21/12）。
- **这就是本票的存在理由**：`mise run test`（PATH 上是 3.14.7）现在 **通过 1760 / 0 失败 / 0 跳过** —— 日常那条路不再需要换解释器。
- 仍然钉着的：ABI 系列、架构、"运行库不旧于工具集"；随附的 embeddable 归档仍是 `3.14.6` 那一份（哈希与大小是**那份归档的身份**，不是判据）。
- **判官留下的事实**：ADR 不需要动（这是工具链口径）；但别的 feature 的票面文字仍按旧口径写着"必须等于 pin（3.14.6）"（`.scratch/portable-zip/spec.md:37/55/122`、`.scratch/gui-motion-editing/issues/02-*.md:51`）—— 收尾时一并改口径。

