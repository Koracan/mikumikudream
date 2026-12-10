# 01: 用例适配器收成一份

Parent: ../spec.md

**What to build:** 用例树里抄了 102 份的算子调用适配器收成一份共享的，做法照 window_face_support 的先例；顺手把 6 处直连旧表面的地方（一条算子跑一次的 runner、控制端口内联脚本、菜单行猴子补丁、pmm 导入间谍、无窗口启动器的入口答复、两模型工程夹具）收到同一份上。产品一行不动，168 个用例模块的断言一行不动。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 用例树里从算子答复取 ok / data / error 的适配器只有一份
- [x] 上面 6 处不再自己碰 invoke_operator
- [x] 适配器交出的键覆盖各文件今天用到的那些（ok、data、error，失败时带句子），没有旁路
- [x] 168 个模块的断言未改，fast 档全绿

## Comments

分支 pas-01，基于 fdd6497b。代码收在 f74d842c（"tests: the call adapter is one file"）；票的状态与下面这段读数在那之后补进同一分支的一次登记提交里。
新文件 `tests/operator_call_support.py`（47 行），改 69 个既有 `tests/` 文件；f74d842c 共 71 个路径 / +418 −912 行。

读数（本工作树）：

- `mise run build`：绿。
- `mise run test --tier fast -j 6`：717/717，0 failed（读数 20261210T182158Z-fast-j6）。
- `mise run test --tier self-test -j 6`：392/392，0 failed（读数 20261210T182535Z-self-test-j6）。
- `grep -rn "def call(" --include=*.py tests`：只剩 `tests/operator_call_support.py:24` 一处。
- `grep -rn "invoke_operator" --include=*.py tests`：228 行，其中 3 行在 `operator_call_support.py`（`call` 一处、`observe` 两处），其余 225 行是票 04 才清掉的直读点，逐文件见下。

偏离与取舍：

- 失败答复在 ok/data/error/text/exit_code 之外多给一个 `raised`（异常类名）：test_91、test_93、test_98 的断言读它，168 个模块的断言不许改，就得由适配器交出。
- 四个脚本的局部适配器不是三键字典，删掉它会改掉读数形状：test_52 用 `asked`（把 error 改名 refusal），test_100 用 `keys_of`（只交出 data 的键），test_157 用 `data_of`（交出 data），test_166/test_167/test_172 用 `data_of`（交出 data，失败时各自 SystemExit / RuntimeError）。这些投影只转发共享的 `call`，答复形状仍然只有一处。
- `tests/door_support.py` 的 `call()` 删除：它是把调用写成脚本参数表的文本拼接，无人引用，且与同文件的 `door_calls` 是同一段，名字又与共享 `call` 撞车。
- `tests/modules/test_16_packaged_acceptance_extended.py` 里的 `def call(self, argv, ...)` 改名 `shim_run`：它是跑打包外壳的子进程 runner，不是算子适配器。
- `tests/windowless_host_launcher.py` 的 `entry_answer` 去掉 `entry` 参数（默认值正是被退休的入口名，今天没有调用者），返回值键不变，`error` 仍是异常类名（取自适配器的 `raised`）。
- `tests/operator_script_support.py` 的临时脚本文件名从 `invoke_operator-<pid>.py` 改成 `operator-call-<pid>.py`。
- 失败句子统一截断 400 字（各文件原来 300 到 1600 不一），`text` 与 `error` 的取法统一成「异常上挂的 error 优先，否则用异常自己的句子」。
- 删掉适配器后成了死代码的 `import mmdm` 一并删掉（41 个模块文件）；脚本里其余直接读答复的地方没动，留给票 04。

剩下的 225 处直读点（票 04 清）：

test_51:27, test_137:22, test_112:22, test_113:21, test_97:18, test_93:13, test_142:12, test_158:10,
test_165:9, test_168:8, test_46:7, test_92:6, test_141:5, test_140:4, test_132:4, test_128:4,
test_100:3, test_110:3, test_16:3, test_107:2, test_116:2, test_127:2, test_161:2, test_52:2,
test_98:2, test_99:2, test_91:1, test_114:1, test_115:1, test_124:1, test_148:1, test_157:1,
test_173:1, test_178:1, test_181:1, test_182:1。

一次已知的抖动：满载那次 fast 跑里 test_137 的 12 个用例红了（导出取消的落点没在 800 次读数内到达），单独重跑与随后两次整跑都绿；与本次改动无关。
