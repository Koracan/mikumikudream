# 跑测试

命令

```sh
mise run test [--tier fast|full|self-test] [--no-build] 
mise run test --tier self-test
mise run readings -- verdict <一份读数>
mise run bench <名字> [--参数 值...]
mise run bench --list
mise run bench-analyze show <一份读数>
```

`bench` 一次量一个待测项，名字必填；它的参数由它自己声明，`--list` 列出名字、surface 与参数。默认先 `build`，`--no-build` 跳过构建，`--mmdm` / `--mmdm-gui` 用自己给的二进制（同时意味着不构建）。`--cpu` 是 CLI 项钉的核（默认 0，-1 = 不钉），`--cpu-gui` 是 GUI 项的核（默认 -1）。一次跑只写读数文件；统计归 `bench-analyze`：`show` 一份、`compare` 基准与候选、`matrix` 多份并排。
`readings` 常用动词 `verdict <读数>`（身份、计数、退出码）、`failures <读数>`（失败用例与理由）、`compare <读数A> <读数B>`（比较两次测试的变化）。完整用法读 `tools/readings/test_readings.py` 的头注释。

## test 三档和 pattern

- `fast` 是平时迭代使用档位，只需要 `build` 产物。
- `full` 是 `fast` 的超集，包括 `fast` 的所有模块、需要 `portable-build` 的模块和慢模块。
- `self-test` 是对仓库内非产品侧的测试，包括 `tests/`，`tools/` 等。
- `--pattern` 是文件名 Glob，会无视档位收集匹配的模块。
- 文件名里的编号只是顺序，无语义。
- 用例模块在 `tests/modules/`；`tests/` 根上只有整跑与夹具。

`MMDM_CI`（非空，且不是 `0` / `false` / `no`）表示这一次是 CI 跑：`.local/tda/miku.pmx` 与
`.local/lamb/lamb-long.vmd` 不许入库，用到它们的用例按 skip 计。显式给了 `$MMDM_TDA_MIKU` /
`$MMDM_LAMB_FILE` 时照用；不设这个变量，缺资产仍是红。

## 怎么跑，跑哪些

- `test` 默认自动构建测试所需产物：快速档与自检档 `build`，全量档 `build` + `portable-build`。如果使用 `--no-build` 跳过自动构建，请提前手动构建所需产物。
- 平时不跑全量档。改动涉及全量档的模块时用 `--pattern` 单跑那一条或几条。
- 改动涉及仓库里非产品那一半时跑自检档。
- 如果需要提交，则先测试，后提交。提交时涉及的 `src/` 源文件会被 pre-commit 钩子格式化。信任 clang-format 不改语义，不重跑测试。
- 本机有 14 个逻辑核心；runner 默认 `-j 8`。确认没有别人也在这台机器上跑东西时，用 `-j 14` 运行测试。
