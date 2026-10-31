# 16: 把"编译整只没起来"读成"这个名字没被提"的那条判据

**Status:** resolved

大纲批收尾跑三趟时，快档第一次红了一条：

```
[FAIL] test_148 ...TheCompilerTestifiesTest.test_01...
       reason: step_frame: this witness does not name it at all
```

而那一跑的转录里 **36 个会话动作一个都没被编译器点名**——也就是说 witeness 那次编译整只没起来（同一棵树上全量档与重跑都绿）。
这条判据把"编译器什么都没产"读成了"编译器没提这个名字"，于是它的红会把人指到错的地方：看上去像"门开着"，实际是"编译没跑"。

## 要做的

1. 给这条判据（`tests/test_148*` 里那条编译器作证的用例）加一条**前提**：那一跑自己的读数必须证明编译器真的跑过（它自报的计数/条目数大于 0，或它自报的那一格在场）。前提不成立时，红要**点名"编译器整只没起来"**，并附上它自报的那几格，不许读成"这个名字没被提"。
2. 前提那一半要有自己的防伪：从判据这一侧把"编译器跑过"那一格改坏（例如把它自报的计数写成 0），必须红并点名。
3. 不改这条判据原本判的事（36 个动作逐个被点名）。

## 边界

- 只动 `tests/test_148*`（必要时它的支撑模块）。产品一行不动；产品里不许出现任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量。
- 不许用重试或 sleep 去躲那条一次性失败。
- 判据不读 `src/` 文本、不取钟；`mise run lint` 绿；`-j 4`。

## 验收

`test_148*` 绿；整档 `mise run test --tier fast --no-build -j 4` 绿（`skipped` 与 `unknown` 也都必须为 0——先 `mise run build` 与 `mise run portable-build`）；`mise run lint` 绿。

## 判不了什么

写清：那条一次性失败（编译整只没起来）今天由谁发现、发现时它会说什么；以及这条判据加前提之后仍然判不到的东西。

## Report

状态：完成。分支 `hook-compile`，基点 `6eb16497`（与 `main` 同一个提交），一个提交只有这一页与 `tests/test_148_the_session_actions_are_the_library_private.py`。产品一个字节没动，没有新增任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量。

### 一、前提怎么判

- 落点：`family_problems(result, family, unit)` 在逐名判之前先问这一次编译自己的读数。`compiler_report` 把它报出来的那几格摆出来：一共打出几行（`lines`）、其中几条是点着这份见证的错误（`errors`：那一行里同时有 `unit_outside_reaches_every_action.cpp` 与 `error`）、它有没有在读数里写下这份翻译单元（`named`）、退出码。
- 前提 = `errors > 0`：编译器真的把这份见证读进去、并对着它报了错，才轮到「这一族逐个被点名」。
- 前提不成立时返回一条问题（不是 36 条），开头是 `the compiler never got up:`，后面附上它自报的那几格：行数、退出码、「它一个字也没写下这份翻译单元」或「它写下的行里没有一条是这份见证的错误」，以及它确实打出来的那段原文（500 字以内；什么都没有时写 `<nothing at all>`）。
- 原来判的事一格没动：`returncode == 0`（门开着）、空族、逐名的「C2039 → 名字离开类」「没有 private 这个词 → 别的理由拒的」。判据仍不读 `src/` 文本、不取钟；`unit` 由 `test_01` 把 `family_witness_unit` 写的那份文件传进去。

### 二、防伪那一臂的读数

从判据这一侧把「编译器跑过」那一格改坏，喂给同一个 `family_problems`（族仍是器械自报的那 36 个名字）：

| 伪造的读数 | 改坏的是哪一格 | 红里说了什么 |
| --- | --- | --- |
| `CompletedReading(2, "", "")` | 行数 0、那一格根本没有 | 1 条：`the compiler never got up: this run's own reading carries 0 line(s) (rc=2) and it never writes the witness unit unit_outside_reaches_every_action.cpp down at all, so not one name was ever put in front of the compiler: this red is 'the compile did not happen', not 'a name was not mentioned' (what the compiler did report: <nothing at all>)` |
| `CompletedReading(2, "", "clang-cl: error: invalid argument '/w1' not allowed with 'compile'")` | 有行、有一句 error，但那句话点的是命令行，不是这份见证 | 1 条：同上形状，`carries 1 line(s) (rc=2) and it never writes the witness unit … down at all`，并把 `invalid argument` 那句原样带上 |

同一份空读数在改前的判据里是什么样（把 `HEAD` 的那份模块拷到 `build/test-tmp/` 里再跑一次，跑完删掉）：

```
family size: 36
BEFORE: problems = 36
BEFORE first: new_project: this witness does not name it at all, so the compile says nothing about it
BEFORE last : step_frame: this witness does not name it at all, so the compile says nothing about it
AFTER : problems = 1
AFTER  : the compiler never got up: this run's own reading carries 0 line(s) (rc=2) and it never writes the witness unit unit_outside_reaches_every_action.cpp down at all, so not one name was ever put in front of the compiler: this red is 'the compile did not happen', not 'a name was not mentioned' (what the compiler did report: <nothing at all>)
```

这正是票面那一趟的形状：`reason` 只有第一句 `step_frame: this witness does not name it at all`，另 35 条同形。

第二臂（`test_02`）守的是「前提没有把原来判的事吞掉」，族仍是这 36 个：36 个名字都点着 → 0 条；把最后一个名字（`step_frame`）从读数里去掉、其余 35 条照旧 → 1 条 `step_frame: this witness does not name it at all, so the compile says nothing about it`。

真工具链上那一跑（`test_01` 那次真编译，同一棵树、对象名换成探针的）：`rc=1 lines=225 errors=37 named=True`，前提成立，36 个名字逐个判下来 0 条问题。

### 三、验收读数

| 项 | 命令 | 读数 |
| --- | --- | --- |
| 开发版构建 | `mise run build` | rc 0，`build/mmdm.exe` 在位 |
| 便携构建 | `mise run portable-build` | rc 0，`build/portable-build/mmdm.exe` 在位 |
| 窄跑 `test_148*` | `mise exec -- python tests/test_148_the_session_actions_are_the_library_private.py` | 5 例全 ok（`TheCompilerTestifiesTest` 3 例 + `TheReadingCanGoRedTest` 2 例），`Ran 5 tests … OK` |
| 快档 | `mise run test --tier fast --no-build -j 4` | `counts: cases=2468 passed=2468 failed=0 errored=0 skipped=0 unknown=0 => green`；`build/test-results/20261031T032458Z-fast-j4.txt`；header `@6eb16497 … dirty=yes branch=hook-compile exe-sha256=951f4f329545fa5e2eaf864ca121c0d5260503cee363c4ef181d162d1dba9537 stale=no` |
| lint | `mise run lint` | rc 0，无输出 |

- 2468 = 上一批快档的 2466 + 本票的 2 例。`test_148` 那一块 `cases=5 rc=0 elapsed=18.5s`，5 条 `[CASE]` 逐个 `status=pass`。`skipped=0 unknown=0`。
- 快档那一趟跑的就是提交前这棵树上的字节（`test_148` 已改、`.scratch` 尚未改）：提交里的判据与被测的字节一致。

### 四、判不了什么

- 那条一次性失败今天只有这条判据自己看得见（没有别的判据看得到这份见证的编译）。同一形状改前是 36 条「这个名字一个字也没提」，改后是 1 条「the compiler never got up」并带上那几格；但判据只说这一次编译没跑到见证上，不说为什么（进程没起来、被谁压掉、那一刻机器怎么了）。
- 编译跑到了见证上、却因为与隐私无关的理由失败（缺一个 include、一处拼写错），前提照样成立，红还是逐名的 `does not name it at all`：前提只分得开「一个字都没说」与「说了但没提这些名字」，分不开「说的是别的错」。
- 同一模块另两次见证编译（`test_02` 宿主面、`test_03` 单调用）没有这条前提：那两处编译器整只没起来时，红仍是「这次读数没有点名 set_frame / private」，不是「编译没起来」。
- 编译器若把这份见证的名字写在别的形状里（诊断截断路径、只报一条链接器错误），前提会读成「没跑起来」——那是前提这一侧的误报，不是产品红；真工具链那一次是 `lines=225 / errors=37`，离这条边还远。
- `read_family()` 那条前提（器械自报的族非空、36 个名字读得出来）没动；声明表若真的空了，红的还是原来那句「the family read out of the declaration table is empty」。

