# 20: 测试入口的陈旧守卫：到底哪些文件算「构建输入」

**What to build:** 把 D3/D7 的陈旧守卫从「按后缀猜」改成「从构建系统本身推导」，并逐个文件类型给出结论；
顺手加一条 census 用例，src/ 出现新后缀时必须有人来做决定。

**Blocked by:** 无

**Status:** resolved（E7/E9，分支 chores-bd）

## 结论（逐类）

| src/ 下的文件 | 算构建输入吗 | 判据 | 为什么 |
| --- | --- | --- | --- |
| `*.cpp` / `*.h` | 是 | 与 exe 比 mtime | 各层 CMakeLists 用 `file(GLOB ... CONFIGURE_DEPENDS "*.cpp")` 收源文件；头经 MSVC depfile 参与编译。改它一定重编重链。 |
| `CMakeLists.txt` | 是（构建描述） | 与 `build/build.ninja` 比 mtime | cmake 消费它。实测：加一行注释再 build，cmake 重跑但 ninja 无事可做、**exe mtime 差 0 秒**；拿它跟 exe 比会**永久**卡死测试入口（E7 在 `*.md` 上踩过的同一个坑）。描述比 build.ninja 新 = 「改了描述还没 configure」-> 判陈旧（这个方向不漏）。 |
| `*.cmake` | 是（构建描述） | 同上 | src/ 下目前没有这种文件，规则先备好。 |
| `*.md` | **否** | 完全不参与判定 | 任何构建规则都不读它；改了它 exe 的 mtime 不会前进 -> 只会造成永久假阳性。排除集合**只有** `('.md',)`。 |
| `profiles/*.json` 等**运行时**输入 | 否 | 不看 | 它们**不在 src/ 下**（`profiles/stable.json` 在仓库根；src/ 下一个 `.json` 都没有）。改 profile 不需要重建 exe，跟 exe 的新旧无关 —— 看了才是错的。 |
| `tools/*.bat` | 否 | 不看 | 不是 exe 的输入，也不在 src/ 下；它变了就是「构建流程变了」，跑一遍 `tools\test.bat` 即可，不存在「exe 因它而变旧」。 |

实测 census（`src/**` 全部文件，E9 时点）：**41 `*.cpp` / 31 `*.h` / 11 `CMakeLists.txt` / 1 `*.md`**。

## 实测（真仓库，E9）

```
只碰 src/cli/main.cpp 的 mtime、不构建   -> 守卫 rc=2 拦下（点出 main.cpp）；build 后 exe mtime 前进 -> rc=0 放行
改 src/io/CMakeLists.txt 加一行注释 + build -> rc=0，但 exe mtime 不前进（差 0 秒）-> 守卫 rc=0（靠 build.ninja 印记放行）
还原 CMakeLists.txt + build                -> 守卫 rc=0
只碰 src/io/README.md 的 mtime            -> 守卫 rc=0（文档不参与判定）
```

## 实现位置

* 判据与逐类结论的说明：`tests/run_all.py` 顶部 `NON_BUILD_SUFFIXES`/`BUILD_DESCRIPTION_NAMES` 那段注释
  + `is_documentation()` / `is_build_description()` / `is_build_input()` / `check_stale_binary()`。
* 能红的用例：`tests/test_run_all_stale_guard.py`（12 例）。
  最要紧的一条是 `test_build_description_consumed_by_a_configure_is_not_stale`（坑的修复点），
  外加 `test_suffix_census_forces_a_decision`（census 绊线：出现没分类的后缀、或把排除集合放宽 -> 红）。

## Comments

* 反证：把 `check_stale_binary` 里「与 build.ninja 比」那一支去掉 ->
  `test_build_description_consumed_by_a_configure_is_not_stale` 当场红；还原后 12/12 绿。
* `tools\test.bat` 在 build 失败时的行为单独复核（rc=2、一行不跑、stderr 写清原因），见票 22。

