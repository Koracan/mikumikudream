# 10: `src/fixtures/` 里还住着**第二份** sha256 实现

**Status:** done（`feat/dod-10-sha256-gets-a-common-home`；结尾有记录）

**登记来源：** 票 04 的回报（它试过、验证过、按判据裁决**整份还原**了）。

**问题：** `src/fixtures/fixture_specs.cpp` 自带一整份 sha256（struct + 64 个常量）＋ 包装 `sha256_hex()`，被 `fixtures_operator.cpp` 用来算写出的夹具文件的 sha。它**不在** `tools/check_sha256_implementations.py` 的扫描面里（那条守卫只扫 `tools/`/`tests/`/`scripts/` 的 *.py），也没有任何判据看着它 —— 而"全仓只有一份 sha256 实现"这句话当时只对 Python 面成立。

**为什么单独立票：** 把它接到 `src/report/sha256.cpp` 那份实现，要让 `mmdm_fixtures` 链 `mmdm_report`，于是 `mmdm_io_selftest.exe` 的构建图从 `{core, fixtures, io, operators}` 变成再加上 `eval/physics/report`（Bullet 也进来）—— 而 `tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS` 把那一格当成**有意的架构声明**，改了它当场红。票价更高的一问是：那条守卫要不要也认 C++ 面（今天它只认 Python）。

**怎么结的（两问都答在票面上）：** 那份实现**搬到了 `src/core/sha256.{h,cpp}`** —— 从字节算那 64 位是一个纯函数，不依赖任何上下文，core 是这个仓里**每个目标都已经链**的那个最底下的叶子；于是 fixtures 顺着 `mmdm_fixtures → mmdm_io → mmdm_core` 这条**本来就有的链**够到它，**构建图一个格都没变**，`SOURCE_DIR_OWNERS` 与 `tests/test_run_all_stale_guard.py::test_directory_census_forces_a_decision` 都没动、仍然绿。守卫那一问答"要"：`tools/check_sha256_implementations.py` 现在有两个面（Python 面 + C++ 面），第二个实现 / 另一个库的 sha256 / 那份算法的常量长出来当场红并点名 文件:行。

**Blocked by:** None

**已知的事实（票 04 实测）：** 把那三处调用改走共享实现之后，值**逐位相同**（`tests/test_02_fixtures.py` 拿 manifest 每一格的 sha 与 `tools/hashing.py` 逐条对账，全绿）；只在还原时消失了。

- [x] 二选一：**接走这份实现**（不是登记例外）。fixtures 那一份现在只是"喂一遍那唯一一份实现"的三行（`sha256_hex()` 里建一个 `Sha256`、喂那几个字节、取回那 64 位）；第二份 struct + 64 个常量整份消失。
- [x] 反证：改完之后喂一份夹具 ⇒ 值与 `tools/hashing.py` 独立算的、以及**旧值**（已提交的 `assets/fixtures/manifest.json`）逐位相同：51 格全同、零漂移（原始行在回报里）。

**换一份实现（SHA-NI / 系统实现 / 另一个库）要改的那一个位置：** `src/core/sha256.cpp` 里的 `Sha256::transform()` —— 对一块 64 字节做那 64 轮压缩的那一个函数（`update()` 只负责分块与填充，`hex_digest()` 只负责收尾）。换 SHA-NI 就是在这一个函数体里把 64 轮换成 `SHA256RNDS2` 那一族；换系统实现（BCrypt / OpenSSL…）则把这一个文件里 `update`/`hex_digest` 的壳换成调系统 API。**调用方一个字节都不用动**，而这句话今天是被判据看着的：`tools/check_sha256_implementations.py` 的 C++ 面上，第二份手写实现、另一个库的 sha256（`QCryptographicHash`/`EVP_sha256`/…）、那份算法自己的常量，任何一处长在 `src/core/sha256.{h,cpp}` 之外都是红的。

**记录（一行）：** 搬家（`src/report/sha256.*` → `src/core/sha256.*`，算法与值一个字节没动）＋ fixtures 第二份实现整份消失（`src/fixtures/fixture_specs.cpp` 只剩一处调用）＋ 两处 `QCryptographicHash` 换成同一份实现（`src/gui/screenshot.cpp`、`src/gui/viewport_cli.cpp`，与独立算的 sha 逐位相同）＋ 守卫扩到 C++ 面（真反证：把那份第二实现塞回去 ⇒ 3 行红并点名 `src/fixtures/fixture_specs.cpp:23/30/39`；拿走 ⇒ 绿）。

## Comments

- 落地：分支 `feat/dod-10-sha256-gets-a-common-home`（`082dec8`）已 fast-forward 进 main。
- 二选一里选了**接走**：`src/report/sha256.{h,cpp}` → `src/core/sha256.{h,cpp}`（core 是零依赖公共叶子，`mmdm_fixtures → mmdm_io → mmdm_core` 本来就在），fixtures 那份第二实现（struct + 64 常量）整份消失；`SOURCE_DIR_OWNERS` 与 CMakeLists **不必动**（那条有意的架构声明没被改宽）。
- **"换 SHA-NI / 系统实现要改几个位置" = 1**：`src/core/sha256.cpp` 的 `Sha256::transform()`。扫描证据：算法自己的常量只命中那一份；`src/` 与 `third_party/` 里别的 sha256 通道（`EVP_sha256` / `CC_SHA256` / mbedtls / Botan / CryptoPP / BCrypt…）零命中。
- 守卫扩到 **C++ 面**（C++ 侧**零豁免**）：第二份手写实现 / 另一个库的 sha256 / 那份算法自己的常量长在 `src/core/sha256.{h,cpp}` 之外就红并点名 文件:行。红→绿反证做了三次（塞回旧 fixtures 那份 ⇒ 红并点名 :23/:30/:39；拿走 ⇒ 绿）。
- 两处第三方实现按裁决收走：`src/gui/screenshot.cpp`、`src/gui/viewport_cli.cpp` 的 `QCryptographicHash` 改走同一份（截图产物属"被记账字节那一族"）。
- 复核（tech lead）：守卫 `rc=0`、自检档 `260/0`、快档在 base 红修好前只有那 5 条（**不新增红**）、夹具 51 格 sha 与 `tools/hashing.py` **及已提交旧值**逐位相同。
