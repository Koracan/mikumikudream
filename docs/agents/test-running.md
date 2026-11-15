# 跑测试

命令

```sh
mise run test [--tier fast|full|self-test] [--no-build] 
mise run test --tier self-test
mise run readings -- verdict <一份读数>
mise run bench
```

- `test` 默认自动构建测试所需产物：快速档与自检档 `build`，全量档 `build` + `portable-build`。如果使用 `--no-build` 跳过自动构建，请提前手动构建所需产物。
- 快速档是全量档的子集。优先使用快速档和 `--pattern`，禁止在迭代过程中、对全绿无把握时运行全量档。反复运行全量档非常昂贵。
- 日常 = 构建 + 快档，发布与收尾 = 全量档，改动涉及仓库里非产品那一半（测试机器 + 读数机器）时再加一次自检档。射程里只有全量档的模块用 `--tier full --pattern` 把那一条练到，不为一处改动跑整档。
- 一个模块进哪一档由三条判据当场算（`tests/run_all_collect.py` 的 `self_test_registry_problems()`）：要 portable-build 产物的必须在全量档（单向蕴含：全量档也收「只是太慢」的模块）；测试对象不是产品的进自检档；快档 ⊂ 全量档，全量档与自检档不相交。开真窗口的模块必须在 `tests/window_ledger.py` 的 `WINDOW_COLD_START_BUDGETS` 里占一条（预算 + 理由），缺一条整跑拒跑并点名模块。
- 文件名里的编号只是顺序（连续、无洞），不带档位也不带主题含义：加一条测试就拿下一个空号，不因为增删重排或分段。
- 先测试，后提交。提交时代码会被 pre-commit 钩子格式化，但不要重跑测试。
- 本机有 14 个逻辑核心；runner 默认 `-j 8`。确认没有别人也在这台机器上跑东西时，用 `-j 14` 运行测试。
- `bench` 默认先 `build`，`--no-build` / `--mmdm` 与 `test` 同形。
- `readings` 常用动词 `verdict <读数>`（身份、计数、退出码）、`failures <读数>`（失败用例与理由）、`compare <读数A> <读数B>`（比较两次测试的变化）。完整用法读 `tools/test_readings.py` 的头注释。
