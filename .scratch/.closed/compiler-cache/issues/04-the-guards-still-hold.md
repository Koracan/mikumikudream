# 04 既有守卫在缓存之下仍然成立

Status: resolved
Type: task

## 问题

缓存会改变「谁编了这份 .obj」，四件事必须逐条证明没被破坏：

1. `ninja -t deps` 在命中构建之后仍然有内容 —— ccache 命中时回放 `/showIncludes`，
   回放不全就会让 `check_stale_binary` 拿到一张空图（那是它 fail-closed 唯一没防住的形态）。
2. `mise run test --tier fast` 仍绿（不改任何判据）。
3. `--tier self-test` 里与构建/陈旧守卫有关的仍绿。
4. 链接确定性：`test_85` / `test_86` 的结论不变；两棵树的产物字节相同或不同，都要量出来。

## Answer

**1. 依赖图没被抹掉。** `ninja -t deps` 在吃满缓存的树上（`.dsh/wt/cc-c`，454/455 命中）与不吃缓存的树上
（`.dsh/wt/cc-b`）都是 455 条；抽样的两份 `.obj` 依赖数逐条相同（`outliner.cpp.obj` 249 条、
`app_session.cpp.obj` 162 条），且**每一条都能解析到盘上真实存在的头文件**（0 条 not resolvable，
脚本：`.dsh/spike/cc/deps.py`，一次性）。命中时回放出来的是相对 build 目录的依赖行
（`..\third_party\…`），ninja 自己按 build 目录解析，与绝对路径那版等价。

**2. 快档仍绿。** `build/test-results/20261024T035739Z-fast-j14.txt`（最终提交 19a8c784）：
`counts: cases=1439 passed=1439 failed=0 errored=0 skipped=0 unknown=0 => green`，头部 `stale=no`
（陈旧守卫跑了，且判的是「不比构建输入旧」—— 也就是说它在缓存构建之后仍然问得到图）。

**3. 自检档。** 第一次跑（`20261024T033211Z-self-test-j14`）红了 24 条，全是同一个原因：
假树只拷了一份 tools/ 清单，`build.py` 新 import 的 `compiler_cache.py` 不在里面
（`ModuleNotFoundError: No module named 'compiler_cache'`）。修法不是放宽判据：把那份清单补上这个模块，
并给这个开关补 8 条判据（入口三条 rc 10 / 启动器真的进了 configure 参数 / off 把旧值清空；
判决表五条：auto 缺工具响亮跳过、点名缺工具拒绝、便携构建不吃、未知取值拒绝、off 传空启动器）。
第二次跑：`build/test-results/20261024T034419Z-self-test-j14.txt`：
`counts: cases=315 passed=315 failed=0 errored=0 skipped=0 unknown=0 => green`（315 = 307 + 新增的 8 条），头部 `stale=no`。

**4. 链接确定性。** `test_85` / `test_86` 在快档里是绿的（上面那一跑就包含它们），链接开关没被碰过
（`/Brepro` 仍在 `LINK_FLAGS` 里）。字节层面的结论见 ADR-0049：两棵树的 exe 本来就不逐字节相同
（`cl` 给每份 `.obj` 盖自己的 `TimeDateStamp`），这与缓存无关；缓存命中的 `.obj` 与它出自的那棵树逐字节相同。
`mmdm.exe` / `mmdm_gui.exe` 里一条绝对路径都没有（`grep -a Koracan` = 0）。

**补记（打包）。** `mise run pack` 绿（rc=0，.dsh/spike/cc/pack.log）：便携构建那一份打的是
`[INFO] compiler cache: off (a portable build never takes objects from a shared cache: …)` —— 便携构建
不吃缓存这条真的生效了；ADR-0015 那条 `[OK] portable build confirmed: the baked MMDM_PYTHON_HOME of
mmdm.exe is empty (no absolute path is baked in)` 仍绿，清单/sha256/白名单两向也都绿。
