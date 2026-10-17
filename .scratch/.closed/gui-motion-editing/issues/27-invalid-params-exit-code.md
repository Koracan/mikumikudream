# 27: 参数表校验的失败码：Python 那条路要跟 CLI 同码

**What to build:** 把票 06 对「flag 适用域」做的事，同样做给**参数表校验**（`validate_params`）与**未知算子** ——
两条前端（CLI / Python）对同一次拒绝给**同一个退出码**、**同一行文本**。

**Status:** done —— 实施 + 反证（分支 impl/t27-invalid-params-code，工作树 .dsh/wt/t27，基线 241024f）

**Blocked by:** None（票 06 已经把机制建好了：`FlagScopeError` + 未捕获时映射进程码）

**发现于**：票 11。它的披露用例 `DisclosedInvalidParamsAsymmetryTest` 把现状钉住了（它就是这条票的「会失败的路径」）：

| 输入 | CLI | Python（`mmdm -b --python`，未捕获） |
|---|---|---|
| `fk_to_ik` 不给 `--model` | rc=**2** | 进程 rc=**1**（`KeyError`） |
| 调用不存在的算子 | rc=**2** | 进程 rc=**1** |
| flag 越界（票 06 已统一） | rc=2 | `FlagScopeError.exit_code=2`，未捕获 ⇒ 进程 rc=2，文本**逐字节相同** |

**为什么这是缺陷**：仓库的规矩是「**rc 的语义是判定结果**，不是「跑完了」」。同一个拒绝在两条前端给两种码，
等于把「参数写错了」和「脚本自己崩了」混成一类 —— 这正是票 06 在 flag 那条路上修掉的东西，参数这条路还没修。

## 要做的事

- [ ] 让 `InvalidParams`（参数表校验失败）与「未知算子」各自有一个**带 `exit_code` 的异常类型**，
      与 CLI 那条路的码一致；**未捕获时进程的退出码 = 那个码**（照票 06 在 `embedded_python.cpp` 里的做法：
      判据用**最后一个未捕获异常的种类**，不是「raise 时记标记」）。
- [ ] 文本一致：Python 侧 `str(exc)` 与 CLI 的 `[FAIL]` 行**逐字节相同**（票 06 已经证明这做得到）。
- [ ] 改掉 `tests/test_11_cli_closure.py::DisclosedInvalidParamsAsymmetryTest` —— 它现在**故意断言现状 2 != 1**，
      是这次对齐的**触发器**：对齐之后它会红，然后把它改成「两条路同码 + 同文本」。
- [ ] **反证**：把「未捕获 ⇒ 进程同码」的映射删掉（或把异常类型的 `exit_code` 改错）⇒ 对应用例必须红，
      并点名它在判什么、期望什么、实际拿到什么（先红 → 还原 → 绿，三次原始输出）。
- [ ] 不许弄红：`test_23_report_flag_scope.py`、`test_29_silent_flags.py`、`test_flag_scope_sinks_into_operators.py`、
      `test_01_cli.py`（含 batch/Python 那些既有断言）、`test_13_gui_shell.py`（GUI 的 `--python` 走同一条路）。

## 边界

- **拥有**：`src/cli/embedded_python.cpp`、`src/cli/main.cpp`、`src/operators/registry.{h,cpp}`、
  `tests/test_11_cli_closure.py`（只改那一条披露用例）、`tests/**`（新建）、`.scratch/gui-motion-editing/issues/27-*.md`。
- **不许碰**：`src/gui/**`、`src/eval/**`、`src/io/**`、`src/bake/**`、`src/report/**`、`src/physics/**`、
  `src/core/flag_scope.*`（那条路已经是对的，别动它）、`cmake/**`、顶层 `CMakeLists.txt`、`tools/**`、
  `scripts/**`、`assets/**`、`profiles/**`、`docs/adr/**`、`AGENTS.md`、`docs/agents/**`、
  `THIRD_PARTY_NOTICES`、`licenses/**`、`tests/run_all.py`、`tests/ground_truth.py`、`tests/oracle_common.py`、
  `tests/test_run_all_stale_guard.py`、`.scratch/gui-motion-editing/issues/` 里别人的票面。
## Comments

### 1) 改前的洞（基线二进制上实测，不是推断）

    # 基线：master 241024f / build/mmdm.exe
    $ build/mmdm.exe fk_to_ik --chain hip,knee --end ankle --bindings build/test-tmp/t27/never-cli.ikgraph
    CLI_INVALID_RC=2      # stderr: [FAIL] operator 'fk_to_ik' requires --model
    $ build/mmdm.exe no_such_operator_at_all
    CLI_UNKNOWN_RC=2      # stderr: [FAIL] unknown operator: no_such_operator_at_all
    $ build/mmdm.exe -b --python build/test-tmp/t27/py_invalid_uncaught.py     # 未捕获的 KeyError
    PY_INVALID_RC=1       # KeyError: "operator 'fk_to_ik' requires --model"
    $ build/mmdm.exe -b --python build/test-tmp/t27/py_unknown_uncaught.py
    PY_UNKNOWN_RC=1       # KeyError: 'unknown operator: no_such_operator_at_all'
    $ build/mmdm.exe -b --python build/test-tmp/t27/py_invalid_caught.py       # 捕获住看表达
    [probe] type=KeyError
    [probe] exit_code=<none>                                  # 类型上没有 exit_code
    [probe] str="operator 'fk_to_ik' requires --model"        # KeyError 的 repr：带引号、没有 [FAIL] 前缀
    [probe] result_ok=<none>                                  # 连 .result 都没有

同一个拒绝，CLI 是 rc=2（拒绝），Python 那条路是未捕获异常的通用码 1（"脚本自己崩了"）——
正是票 06 在 flag 那条路上修掉的那类混淆，参数表校验与未知算子还没修。

### 2) 设计（三条拒绝一个机制；文本与码各只有一份）

| # | 位置 | 改动 |
|---|---|---|
| 1 | src/operators/registry.cpp | 未知算子也由**唯一入口**填 out.log = {[FAIL] ...} 与 problem（改前两条前端各拼一份，一致靠巧合） |
| 2 | src/operators/registry.h | 把"**拒绝 = rc 2 只有一份定义**（三种状态）"写进 RunStatus 的注释：换前端不许换码 |
| 3 | src/cli/main.cpp | UnknownOperator 分支只翻译入口那行文本 + rc=2（不再自己拼文本）；注释里注明 Python 侧取同一个数 |
| 4 | src/cli/embedded_python.cpp | 三个拒绝类（都是 CLI rc 的**等价表达**）：FlagScopeError(RuntimeError) 票 06、InvalidParamsError(KeyError) 票 27、UnknownOperatorError(KeyError) 票 27（基类 KeyError 是兼容，名字才是契约）；每种都是 exit_code = 2（**类属性**）+ __str__ 返回裸文本 + .result 同一个 ok=false 形状 |
| 5 | src/cli/embedded_python.cpp | raise_refusal(type, name, result) 一条表达；refusal_exit_code(exc) / uncaught_refusal_exit_code() 的判据是**最后那个未捕获异常的种类**（PyObject_IsInstance(exc, g_refusal_types) 之后再读它的 exit_code），不是 raise 时记的标记 |

为什么基类是 **KeyError**（票 06 那条是 RuntimeError）：改前抛的就是 KeyError，既有脚本的
except KeyError 与 tests/test_01_cli.py:202 的 "KeyError" 子串断言都得照旧成立；类型名里保留
KeyError 正是为了后者（名字也是兼容面）。它们**不**同时继承 RuntimeError —— 那会让"参数写错了"
被 except RuntimeError 顺手接住，是改前没有的行为。

为什么用一段 Python 源码（kRefusalTypes）定义这三个类，而不是 PyErr_NewException + C 函数：
__str__ 是**槽**，绑定规则由描述符负责；从 C 塞一个 PyCFunction 进 dict，槽会按"无 self"调它
（实测：把 len 当 __str__ ⇒ TypeError: len() takes exactly one argument (0 given)），而
KeyError 的默认 __str__ 是 repr(args[0])（带引号）—— 与"和 CLI 逐字节相同"直接冲突。

### 3) 验收 1（同码）+ 验收 2（同文本逐字节）—— 原始输出

    $ bash build/test-tmp/t27/acceptance.sh            # -> build/logs/t27-acceptance-1-2.log
    ### case: invalid
    $ build/mmdm.exe fk_to_ik --chain hip,knee --end ankle --bindings .../accept/a.ikgraph
    CLI rc = 2
        CLI | [FAIL] operator 'fk_to_ik' requires --model
    $ build/mmdm.exe -b --python .../py_invalid_uncaught.py
    Python(未捕获) 进程 rc = 2
        PY  | mmdm.InvalidParamsError: [FAIL] operator 'fk_to_ik' requires --model
    ==> [1] 同码：rc 2 == 2  OK
    $ build/mmdm.exe -b --python .../py_invalid_str.py
        probe | type=InvalidParamsError
        probe | exit_code=2
        probe | str=[FAIL] operator 'fk_to_ik' requires --model
    $ cmp .../invalid_cli.line .../invalid_py.line
    ==> [2] cmp: BYTE-IDENTICAL（CLI 的 [FAIL] 行 == Python 的 str(exc)，一个字节都不差）

同一形状的三条（脚本跑三遍）：param（version --bogus 1）与 unknown（no_such_operator_at_all）都给出
CLI rc = 2 / Python(未捕获) 进程 rc = 2 / cmp: BYTE-IDENTICAL。
（build/logs/t27-acceptance-1-2.log 里有三次的完整输出与 od -c 字节。）

### 4) 反证（先红 → 还原 → 绿；两次都是源码级，还原后 touch 再重建）

**反证 A：把"未捕获 ⇒ 那个码"的映射删掉**（rc = refusal > 0 ? refusal : 1; → rc = 1;）

    FAILED (failures=3)                                 # tests/test_27_invalid_params_exit_code.py
    FAIL: test_every_uncaught_refusal_exits_with_the_cli_code (...)
    AssertionError: 1 != 2 : fk_to_ik 不给 --model：未捕获的拒绝必须与 CLI 同码（rc=2），实际 1：...
    FAILED (failures=2)                                 # tests/test_11_cli_closure.py 同一次也红
    AssertionError: 1 != 2 : 未捕获的拒绝必须让进程与 CLI 同码（不是 Python 通用的 1），实际 1：...

还原（cp 回原文件 + touch + 重建，sha256sum 与改前一致）后：test_27 Ran 12 / OK、test_11 Ran 17 / OK。

**反证 B：把异常类型的 exit_code 改错**（InvalidParamsError.exit_code = 2 → 1）

    FAILED (failures=9)                                 # tests/test_27_invalid_params_exit_code.py
    AssertionError: '1' != '2'      # CLI rc=2 而 Python exit_code=1（① 类型表达、② 双前端、③ 进程码一起红）
    FAILED (failures=1)                                 # tests/test_11_cli_closure.py
    AssertionError: '1' != '2' : Python 的 exit_code 必须与 CLI 的 rc 是同一个数

还原后同样 Ran 12 / OK + Ran 17 / OK。

### 5) 披露用例改写（DisclosedInvalidParamsAsymmetryTest）

票 11 那条用例当时故意钉住 2 != 1。本次改完 src（尚未动测试）之后它先红，**这就是"这个守卫真的
会红"的证据**：

    $ <python> tests/run_all.py --mmdm build/mmdm.exe --pattern test_11_cli_closure.py
    FAIL: test_invalid_params_is_2_on_the_cli_and_1_from_the_python_process
      ...
      self.assertEqual(py.returncode, 1,
                       "披露的前提变了：Python 侧现在以 %d 结束（这条用例就是为它存在的）" % py.returncode)
    AssertionError: 2 != 1 : 披露的前提变了：Python 侧现在以 2 结束（这条用例就是为它存在的）
    Ran 17 tests / FAILED (failures=1)

随后把它改成 test_invalid_params_is_the_same_code_and_text_on_both_fronts（同一个类名下）：
断言 CLI rc == Python 进程 rc == 2、str(exc) 与 CLI 的 [FAIL] 行**逐字节相同**、以及拒绝不留产物。
改后 Ran 17 / OK；其余 16 条一行未动（模块 docstring 里指向这条披露的那一行同步改了措辞）。

### 6) 全量

    $ cmd //c "tools\test.bat"        # MMDM_QT_ROOT=<.dsh/qt/6.11.2/msvc2022_64>（装了 Qt，GUI 用例真跑）
    Ran 798 tests in 285.416s   # 改名 + 收紧 test_01_cli 的 pin 之后重跑
    OK
    [SKIP-CENSUS] 跳过 0 条
    [SKIP-CENSUS]   0 条：本机所有用例都真的跑了
    [OK] 798 个用例全部通过

786（基线）+ 12（本票新增 tests/test_27_invalid_params_exit_code.py）= 798；skip 未增（0 条）。
这里是**改名 + 收紧 test_01_cli 的 pin 之后**重跑的那一次（裁决 1 落地后的最终二进制）。
票面点名"不许弄红"的那几份也单独跑过：test_01_cli.py Ran 19 / OK、test_23_report_flag_scope.py Ran 10 / OK、
test_29_silent_flags.py Ran 22 / OK、test_flag_scope_sinks_into_operators.py Ran 21 / OK、
test_11_cli_closure.py Ran 17 / OK、test_13_gui_shell.py Ran 9 / OK（装了 Qt 才不 skip）。

### 7) 没做成 / 没证到（登记）

1. **NoExecute（rc=3）没纳入**：Python 侧仍是 RuntimeError、未捕获 ⇒ 进程 rc=1。票面只要求
   参数表校验与未知算子；而且当前注册表里**没有一个算子**没有 execute()，这条路从任何真实算子都
   观测不到（写测试只能造假算子，不在本票范围）。留作后续票的候选。
2. **GUI 侧只有结构保证**（与票 06 的登记同款）：mmdm_gui --python 调的是同一份
   src/cli/embedded_python.cpp（构建图上 mmdm_gui.exe 的输入包含 src/cli/**），本机装了 Qt 时
   test_13_gui_shell.py 真跑；但"GUI 的拒绝码"没有本票自己的用例，只跟着票 13 的用例绿。
3. **mmdm --help <不存在的算子> 仍自己拼文本**（src/cli/main.cpp 的 help 分支）：那是另一条路
   （问帮助，不是执行算子），Python 侧没有对应表达，本次**没动**；它 rc=2、文本与算子执行那条一致。
4. **[FAIL] python script failed: ... (exit N)** 这行仍是 run_python_script 自己打的（rc != 0 就打印），
   它不在"同一行文本"的比较范围内（比较的是 CLI 那行 [FAIL] 与 str(exc)）。

### 8) 需要裁决的问题

1. ~~两个新异常类型的名字~~ —— **tech lead 已裁决**（见 §9）：改名成 mmdm.InvalidParamsError /
   mmdm.UnknownOperatorError，基类保留 KeyError（兼容），并把 tests/test_01_cli.py:202 那条 pin
   从"stderr 里有 KeyError 子串"**收紧**成"traceback 里点出我们的拒绝类型 + 与 CLI 同码"。
2. ~~FlagScopeError 的 exit_code 由"实例属性"改成"**类属性**"~~ —— **tech lead 已裁决通过**（见 §9）：
   三种拒绝统一成类属性、exc.exit_code 与 mmdm.FlagScopeError.exit_code 都是 2、行为不变，
   注释里"**拒绝 = rc 2，这个数只有一份定义**"保留。
### 9) tech lead 裁决落地：改名 + 收紧 test_01_cli 的 pin

裁决：老的 pin「stderr 里要有 KeyError 子串」本身就是错的 —— 它让 **Python 的基类名**决定了我们公共
API 的名字，而票 27 的意义正是"拒绝是**我们命名的**、带 exit_code 的东西"；用户脚本的 traceback 里
出现的是 mmdm.*Error，那是公共 API（ADR-0007）。授权：改名、保留 KeyError 基类（兼容）、把那条 pin 收紧。

**改名**：mmdm.InvalidParamsKeyError → **mmdm.InvalidParamsError**、mmdm.UnknownOperatorKeyError →
**mmdm.UnknownOperatorError**（src/cli/embedded_python.cpp 的 kRefusalTypes + 测试里的引用；基类仍是
KeyError，类注释写明"基类 KeyError 是兼容，名字才是契约"）。

**pin 收紧（test_01_cli.py 只改那一条用例的那一处断言）**：老的 pin 在新二进制上先红 —— 这就是
"它现在钉的是错的东西"的证据：

    $ <python> tests/run_all.py --mmdm build/mmdm.exe --pattern test_01_cli.py    # 老 pin 原样，expect RED
    FAIL: test_unknown_operator_raises (test_01_cli.BatchPythonTest.test_unknown_operator_raises)
      File "tests/test_01_cli.py", line 202, in test_unknown_operator_raises
        self.assertIn("KeyError", p.stderr)
    AssertionError: 'KeyError' not found in 'Traceback (most recent call last): ...
    mmdm.UnknownOperatorError: [FAIL] unknown operator: no_such_operator
    [FAIL] python script failed: ... (exit 2)
    '
    Ran 19 tests / FAILED (failures=1)

换成更严的一条（traceback 里那一行必须是**我们的**类型 **且** 与 CLI 同码）之后：

    $ <python> tests/run_all.py --mmdm build/mmdm.exe --pattern test_01_cli.py    # expect GREEN
    test_unknown_operator_raises (test_01_cli.BatchPythonTest.test_unknown_operator_raises) ... ok
    Ran 19 tests / OK

改名后的三条原始输出（build/logs/t27-acceptance-1-2.log，与 §3 同一个驱动脚本）：

    ### case: invalid
    CLI rc = 2 / Python(未捕获) 进程 rc = 2 / ==> [1] 同码：rc 2 == 2  OK
        probe | type=InvalidParamsError   exit_code=2   str=[FAIL] operator 'fk_to_ik' requires --model
    ==> [2] cmp: BYTE-IDENTICAL
    ### case: param      同样 rc 2 == 2 + type=InvalidParamsError + BYTE-IDENTICAL
    ### case: unknown    同样 rc 2 == 2 + type=UnknownOperatorError + BYTE-IDENTICAL

回归（改名后单独跑）：test_23_report_flag_scope.py Ran 10 / OK、test_29_silent_flags.py Ran 22 / OK、
test_flag_scope_sinks_into_operators.py Ran 21 / OK、test_13_gui_shell.py Ran 9 / OK。
§6 的全量是改名后重跑的那一次。


