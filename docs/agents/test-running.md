# 跑测试

命令

```sh
mise run test [--tier fast|full|self-test] [--no-build] 
mise run test --tier self-test
mise run readings -- verdict <一份读数>
mise run bench
```

`bench` 默认先 `build`，`--no-build` / `--mmdm` 与 `test` 同形。
`readings` 常用动词 `verdict <读数>`（身份、计数、退出码）、`failures <读数>`（失败用例与理由）、`compare <读数A> <读数B>`（比较两次测试的变化）。完整用法读 `tools/test_readings.py` 的头注释。

## test 三档和 pattern

- `fast` 是平时迭代使用档位，只需要 `build` 产物。
- `full` 是 `fast` 的超集，包括 `fast` 的所有模块、需要 `portable-build` 的模块和慢模块。
- `self-test` 是对仓库内非产品侧的测试，包括 `tests/`，`tools/` 等。
- `--pattern` 是文件名 Glob，会无视档位收集匹配的模块。
- 文件名里的编号只是顺序，无语义。

## 怎么跑，跑哪些

- `test` 默认自动构建测试所需产物：快速档与自检档 `build`，全量档 `build` + `portable-build`。如果使用 `--no-build` 跳过自动构建，请提前手动构建所需产物。
- 平时不跑全量档。改动涉及全量档的模块时用 `--pattern` 单跑那一条或几条。
- 改动涉及仓库里非产品那一半时跑自检档。
- 如果需要提交，则先测试，后提交。提交时涉及的 `src/` 源文件会被 pre-commit 钩子格式化。信任 clang-format 不改语义，不重跑测试。
- 本机有 14 个逻辑核心；runner 默认 `-j 8`。确认没有别人也在这台机器上跑东西时，用 `-j 14` 运行测试。
