# 19: 两处漏网的注释：`tests/test_68_export_progress.py`（票 18 之后才出生）与 `tests/*.cpp`

**What to build:** 把 ADR-0019 的注释规矩补到最后两处没被扫到的地方：① 票 12 新建的 `tests/test_68_export_progress.py`（它出生在票 18 的分支基点之后 ⇒ 票 18 的清扫没覆盖它）；② `tests/*.cpp`（票 18 只扫 `tests/**/*.py`，且 **AST 证明罩不住 C++**）。

**Blocked by:** —（12 已合；18 一合这条就能动；两处都与 16/17 的文件不重叠）

**Status:** ready-for-agent

## 为什么

票 18 把 `tests/**/*.py` 的注释与 docstring 从 **10091 行清到 277 行**（其中 156 行是 `# noqa` / `# pragma` / shebang 这类**工具指令**，17 条是测试纪律 §1 要求的**期望值出处**留话），并用 AST 证明改动是纯文字。
我（tech lead）自己重跑了那条证明（`git show <base>:f` vs `git show <branch>:f`，去掉 docstring 节点后 `ast.dump` 逐字符比）⇒ **115 个文件全部相同、0 个不同**。

但它**明确登记了两处没扫到**（这是它对的地方 —— 不含糊地冒充"残留为零"）：

* `tests/test_68_export_progress.py`：票 12 新建，出生在票 18 的分支基点（17ad3f7）之后 ⇒ 从未被扫。
* `tests/*.cpp`：**10 行注释 + 3 行 printf 字符串**。字符串属产品输出（ADR-0019 决定 4，不归本类）；那 10 行注释要清，但**AST 证明不适用**（C++ 没有 Python 的 AST 那条路）。
* 顺带核一下 `tests/**/*.py` 改动后**新出现**的注释（票 17/16 之后也可能有新文件）—— 有就一并清。

## 交付物 / 验收

- [ ] `tests/test_68_export_progress.py`：按 ADR-0019 清（删历史/指向/复述；`src/operators/progress.h` 那种"为什么 thread_local / 进度不许进产物"如果写在测试侧，留**一句 why**，去掉票号）。证明：**AST 证明**（同上，`git show <base>:f` vs 改动后，去 docstring 后逐字符相同）+ 用例 id 清单不变 + 全量 `Ran` 同一个数。
- [ ] `tests/*.cpp`：只清**注释**（不许碰那 3 行 printf **字符串**）。证明：① `git diff -U0 tests/*.cpp` 过滤掉注释行后**零行**；② **编译产物的 sha256 与改动前逐字节相同**（先构建一次存下哈希，改完重建再比 —— 这是 C++ 这边的"AST 证明"替身）；③ 全量 `Ran` 同一个数。
- [ ] 残留如实报数：`grep -rn "票 [0-9]\|docs/\|\.scratch\|ADR-00" tests/`（把 `.py` 的运行时字符串、`test_*.cpp` 的 printf 字符串分开计数）与**逐文件前后行数**写进票面。
- [ ] 不许改 `src/**`、`docs/**`、期望值、阈值、用例名、用例集合；不许新增 skip；全量 ⇒ OK + `[SKIP-CENSUS]` 跳过 0 条。

## 纪律

1. 删，不改指；判准只有"读代码的人看不看得出来"（ADR-0019）。
2. 证明要**换了介质也成立**：Python 用 AST，C++ 用"注释过滤后的 diff 为空 + 产物 sha256 不变"。
3. 撞上真资产烘焙那条已知偶发（票 15）不许判成"环境性"：留现场、单独重跑、如实写。