# 10: `src/fixtures/` 里还住着**第二份** sha256 实现

**Status:** open（欠账，未开工）

**登记来源：** 票 04 的回报（它试过、验证过、按判据裁决**整份还原**了）。

**问题：** `src/fixtures/fixture_specs.cpp` 自带一整份 sha256（struct + 64 个常量）＋ 包装 `sha256_hex()`，被 `fixtures_operator.cpp` 用来算写出的夹具文件的 sha。它**不在** `tools/check_sha256_implementations.py` 的扫描面里（那条守卫只扫 `tools/`/`tests/`/`scripts/` 的 *.py），也没有任何判据看着它 —— 而"全仓只有一份 sha256 实现"这句话今天只对 Python 面成立。

**为什么单独立票：** 把它接到 `src/report/sha256.cpp` 那份实现，要让 `mmdm_fixtures` 链 `mmdm_report`，于是 `mmdm_io_selftest.exe` 的构建图从 `{core, fixtures, io, operators}` 变成再加上 `eval/physics/report`（Bullet 也进来）—— 而 `tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS` 把那一格当成**有意的架构声明**，改了它当场红。票价更高的一问是：那条守卫要不要也认 C++ 面（今天它只认 Python）。

**Blocked by:** None ｜ **Status:** open（本次 feature 不做，交给它自己的一票）

**已知的事实（票 04 实测）：** 把那三处调用改走共享实现之后，值**逐位相同**（`tests/test_02_fixtures.py` 拿 manifest 每一格的 sha 与 `tools/hashing.py` 逐条对账，全绿）；只在还原时消失了。

- [ ] 二选一：接走这份实现（连同 `SOURCE_DIR_OWNERS` 那条声明与它的判据一起改），或者把这份实现登记成**有理由的例外**（并说明它为什么不必是第二份）。
- [ ] 反证：改完之后喂一份夹具 ⇒ 值与 `tools/hashing.py` 独立算的逐位相同（旧值当参照）。
