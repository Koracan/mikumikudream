# 跑测试

命令

```sh
mise run test [--tier fast|full|self-test] [--no-build] [-j N] [--pattern GLOB] [--list] [--verbose] [--mmdm EXE] [--mmdm_gui EXE]
mise run test -- -h
mise run readings -- verdict <一份读数>...
mise run readings -- failures <一份读数>
mise run readings -- compare <一份读数> <另一份读数>
mise run bench <名字> [--参数 值...]
mise run bench --list
mise run bench-analyze show <一份读数>
```

## test 三档和目录

- `fast`（默认）是平时迭代档位，只跑 `tests/modules/` 下的 `test_*.py`。
- `full` 是 `fast` 的超集：`tests/modules/` 加 `tests/full/`。
- `self-test` 跑 `tests/self/`，判仓库内非产品侧（测试机器、读数机器等）。
- 每个目录直接放用例模块；文件名里的编号只是顺序，无语义。
- `--pattern` 是单个文件名 glob，忽略档位，在 `tests/modules/`、`tests/full/`、`tests/self/` 三个目录里匹配；后缀可省，自动补 `.py`；不支持 `|` 联合。`--list` 列出收集到的用例名后退出。
- 一次整跑只写一份 JSONL 读数：`build/test-results/<UTC>-<档位或pattern>-j<N>.jsonl`，输出末尾以 `[FILE]` 行给出路径。

## 退出码

- `0` 绿（green）。
- `1` 非绿：产品红（有 fail / error），或没有判定（no-verdict，有未判定的用例）。
- `2` 无法运行：参数错误、pin 失败、构建失败、缺可执行文件、整跑锁被占用、拒跑、打包前置失败。`readings` 的 `2` 是用法错误。

`mise run test` 与 `tests/run_all.py` 使用同一张码表。

## 怎么跑，跑哪些

- `test` 默认自动构建测试所需产物：快速档与自检档 `build`，全量档 `build` + `portable-build`。`--no-build` 跳过自动构建，请提前手动构建所需产物。`--mmdm` 给出自己的可执行文件，同时意味着不构建；`--mmdm_gui` 给出开真实窗口的模块使用的窗口程序（`$MMDM_GUI_EXE`），缺省时若 `build/mmdm_gui.exe` 存在就用它。
- 平时不跑全量档。改动涉及全量档的模块时用 `--pattern` 单跑那一条或几条。想跑完整的全量档，必须向用户申请预算，否则只能单跑。
- 改动涉及仓库里非产品那一半时跑自检档。
- 同一仓位同时只允许一趟整跑（`.tmp/test-tmp/run-all.lock`）；第二个整跑会被拒（退出码 2）。所有用例的 scratch 只有一个根 `.tmp/test-tmp/<模块>/`。
- 如果需要提交，则先测试，后提交。提交时涉及的 `src/` 源文件会被 pre-commit 钩子格式化。信任 clang-format 不改语义，不重跑测试。
- `-j` / `--jobs` 默认取 12 和 CPU 核数的较小值；`-j 1` 是串行退路。

## 读数与 bench

`readings` 只有三个动词，读 JSONL 读数：`verdict <读数>`（身份、计数、退出码）、`failures <读数>`（失败用例与理由）、`compare <读数A> <读数B>`（按用例名与 status 比较两次读数，0 = 等价，1 = 有差异）。

`bench` 一次量一个待测项，名字必填；它的参数由它自己声明，`--list` 列出名字、surface 与参数。默认先 `build`，`--no-build` 跳过构建，`--mmdm` / `--mmdm-gui` 用自己给的二进制（同时意味着不构建）。`--cpu` 是 CLI 项钉的核（默认 0，-1 = 不钉），`--cpu-gui` 是 GUI 项的核（默认 -1）。一次跑只写读数文件；统计归 `bench-analyze`：`show` 一份、`compare` 基准与候选、`matrix` 多份并排。
