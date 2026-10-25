# C 收尾：读数、与基线的对照、射程核对

`main` = `b4807442`，基线是迁移开始时的 `34e51788`（工作树干净）。本次共 29 笔提交（含 5 个合入提交），95 个文件、+2920 / −653；删掉的文件一个：`tools/ccache_deps.py`（238 行）。

## 三档读数

| 档 | 用例 | 结果 | 耗时 |
|---|---|---|---|
| full（收尾整跑，`mise run test --tier full -j 14`） | 1720 | 1720 过 / 0 红 / 0 skip | 233.0 s |
| self-test（`--tier self-test -j 14`） | 319 | 319 过 / 0 红 | — |
| fast（`--no-build -j 14`） | 1540 | 1540 过 / 0 红 | 121–136 s |

构建：干净目录 `rm -rf build` 之后 `mise run build` 465 请求 464 命中（99.8%），30/30 条编译规则
`deps = msvc` + `/showIncludes`、`-clang:-M*` 0 条，`ninja -t deps` 里落在本树之外的仓库路径 0 条；
第二次构建 `ninja: no work to do.`。便携构建 `mise run portable-build` 绿，整包 `pack_portable.py` 全链路绿
（72 条、31.7 MB、`sha256=50af477c…`）。

## 与基线的对照（`mise run readings compare`）

基线读数：`34e51788` 在独立工作树里跑的全量档。对照的两份读数在
`build/test-results/20261024T205608Z-full-j14.txt` 与基线工作树里的 `20261024T203715Z-full-j14.txt`。

```
counts: a[passed=1719 failed=1 errored=0 skipped=0] -> b[passed=1720 failed=0 errored=0 skipped=0]
value: different (1719 case(s) identical and folded; 0 case(s) only in a; 0 only in b)
changed: case test_26_saba_harness_recipe...test_the_verifier_is_green_on_this_machine : fail -> pass
把契约之外的（PERF / STAGE elapsed）另报：
outside: perf[0] work : 2220.7 -> 2297.1      （+3.4%，读数，不是判据）
outside: perf[1] elapsed : 224.100s -> 223.700s
```

**用例集合逐个相同**（0 only in a / 0 only in b）：这轮改了三条判据、删了一格、加了一格，净变化是 0。
唯一一条状态变化是基线那一红 —— 它不是那条提交的问题：`.dsh/vendor/saba-harness` 是全机一份的部署副本，
票 05 改了 saba 的 README 并重新部署，于是旧提交看到"旧配方 vs 新部署"。把它当作基线本来就该绿的一格即可。

**墙钟**：这次迁移不承诺墙钟（spec 的「不承诺墙钟」）。上面那两个 `outside` 数字就是全部：整跑墙钟基本没动
（224.1 → 223.7 s），测试自己的 work 合计 +3.4%。

## 射程（Out of Scope）在仓库里的现状

| spec 说不在射程内 | 现在 |
|---|---|
| 换构建系统（Meson 或别的） | 仓里没有 `meson.build` / meson 相关文件（`git grep -il meson` 为空） |
| `lld` | 没有 `-fuse-ld` / `lld-link` 的引用；链接器仍是 MSVC 的 `link.exe` |
| 非 Windows 平台 | `cmake/mmdm_dep_channel.cmake` 在非 Windows configure 上会以点名的 `FATAL_ERROR` 停下；产品的 `#error` 仍然只在 Windows 上成立 |
| 重建 Qt | 未动；`.dsh/qt` 那份 `msvc2022_64` 照旧被吃下 |
| 打包工具链（`dumpbin` / `rc` / `mt` / CRT redist） | 仍然要 VS —— 这次只把"每次构建要一个 .bat 与它的快照"删掉；见下面的两处修复 |
| `#embed` 的依赖跟踪 | 与本次无关（C++17） |
| 任何墙钟或命中率门禁 | 没有新增：三档的红里没有一条读时间；ccache 的命中率仍只是构建打印的一行 |

## 与 spec 的偏差（逐条，含理由）

1. **全仓编译选项多了一条**：`-Xclang -ffp-contract=off`（只给 clang 系）。spec 说"全仓 flags 不动"，但
   clang 默认做 FMA 收缩、MSVC 的 `/fp:precise` 不做，`assets/fixtures` 里 31 份被记账字节因此差一个 ULP。
   契约是可复现的字节，所以让编译器不收缩；重生成样机会连带改掉冻结的 sha256（那是改行为）。记在 ADR-0057。
2. **三条判据改造**（都是"换编译器才看得见"的假绿，不是放宽）：`test_133` 认 `-imsvc`（改之前那 39/41 条
   gui TU 在它眼里一条 Qt 都没有）；`test_148` 的见证编译加 `-ferror-limit=0`（clang 默认 20 条上限，
   27 个动作只点了 19 个）；`test_02_fixtures` 由第 1 条回到原字节。
3. **nanoem 的 C 依赖通道**：1/30 条规则原本还在 depfile 通道（`CMAKE_PROJECT_INCLUDE` 只在顶层
   `project()` 末尾被包含，而 C 是在子目录里第一次 enable 的）。修法是顶层 `project(... LANGUAGES C CXX)`。
   这条结构性弱点写进了 ADR-0058 的「已知的边界」。
4. **打包侧两处只认 `cl` 的定位**（前四张票的验收里没有一条真的走打包，所以它们活到了收尾）：
   `tools/deploy_crt.py` 从 `CMAKE_CXX_COMPILER` 推 VS 根 → 改从 `CMAKE_LINKER`；`tools/portable_common.py`
   找 `dumpbin.exe` 同病，且 VS 兜底扫描不认识 `18/Community` 这一层布局 → 补上并复用 `cmake_driver` 的解析。
   不修的后果：CRT 与 `dumpbin` 都变成响亮 skip / 硬红，便携包会缺运行库。
5. **saba oracle harness 的构建**：它原来从 PATH 上的 `cl` 选编译器，换源后红（`C1083: "string"`）；
   `build()` 现在复用 `cmake_driver.compiler_args()`，`mise run saba_harness_build` 真跑 25/25 链接通过。
6. **六条 `#error` 的措辞**：它们声称"这个目标是用 vcvars64 构建的"，那个步骤已经不存在；改成说
   `winsock2` / Win32 具名管道。

## 已知的弱点与留给下一轮的东西

- 依赖通道的落点踩在 CMake 的两个未文档化变量上，而且钩子只在**顶层** `project()` 末尾跑：新加一门语言
  必须在顶层声明，不许留给子目录去第一次 enable（ADR-0058 写了）。
- 选项拼法有讲究：`-clang:` 前缀会让 ccache 判成 `unsupported_compiler_option`，缓存静默归零；
  要用 `-Xclang`。这一条现在写在 ADR-0057 与 `cmake/mmdm_common.cmake` 的注释里。
- 冻结的 9 份 `.vmd`（票 24 旧相机字节序的负例）在样机账里本来就与"重生成"不同源，这次没动它们。
- cl 已经不可构建（逃生门是 `git revert`）；`MMDM_VCVARS` 在代码与文档里都不存在了。
