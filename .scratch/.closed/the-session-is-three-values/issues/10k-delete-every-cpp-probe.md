# 10k: C++ 探针全部删除

**What to build:** 用户裁决：**把剩余的 C++ 探针全部删掉**，连同那台器械。覆盖率不是理由。

删：`tests/probes/` 整个目录、`tests/the_shadow_tree_runs.cpp`、它的构建目标、以及**所有引用它的地方**（`tests/*.py`、`mise.toml`/`mise-tasks/`、`docs/`、`CMakeLists.txt`）。

**Blocked by:** 无

**Status:** ready-for-agent

- [ ] `tests/probes/` 与 `tests/the_shadow_tree_runs.cpp` 不存在；构建图里没有 `shadow_tree_runs` 目标
- [ ] `git grep -n 'shadow_tree_runs\|the_shadow_tree_runs\|tests/probes\|instrument done' -- src tests mise.toml mise-tasks docs scripts CMakeLists.txt` **为空**
- [ ] 判据那一套里凡是**跑器械、读它的 `steps=`/`failures=`** 的用例：删掉（它们判的是器械，器械没了）；凡是**顺手把器械当产品**用的，改走 `mmdm python` / 控制端口
- [ ] fast · **self-test** · full 三档绿（用例数会变，**把新的三个数报出来**）；`mise run pack` 绿；`--api-json` 72 / 111 不变
- [ ] `mise run build` exit 0、`mise run lint` exit 0
- [ ] 报告：删了多少文件/多少行、三档前后的用例数、**有没有哪条判据因此从“有东西看着”变成“没有”**（逐条点名，这是这一票唯一需要判断力的事）

## Comments

用户的原话：“把剩余的 C++ probe 全部删除，i mean it。我不在乎覆盖率。”

技术负责原来的判断是留 13 族（10 族门够不到、3 族后继没写）。**用户否了那个判断**：产品的测试手段是 `mmdm python` 与控制端口，不是进程内的第二种语言。于是那 10 族“门够不到”的缺口**不再是保留探针的理由，而是产品算子面的欠账**——报告要点名它们，但代码要删。
