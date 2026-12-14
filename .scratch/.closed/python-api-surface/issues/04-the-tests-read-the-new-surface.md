# 04: 用例走上新表面

Parent: ../spec.md

**What to build:** 01 收出来的那一份适配器改成按名取 mmdm.ops 的函数，并把两种失败映射回同一套 {ok, data, error} 三态，好让 168 个模块的断言一行不动。仍然直读答复的地方清掉。这一步之后，用例树里不再有 invoke_operator。

**Blocked by:** 01, 02

**Status:** resolved

- [x] 用例树里不再出现 invoke_operator
- [x] 适配器对算子说了不与参数错都交出与今天等价的 ok=false 与句子
- [x] 拒绝句子里不再有命令行前缀
- [ ] 168 个模块的断言未改，fast 档全绿

## Comments

分支 pas-04，基于 5296af64。代码收在 43dab296（"tests: the tree reads mmdm.ops"），45 个路径 / +373 −395；票的状态与下面这段读数在那之后补进同一分支的一次登记提交里。

读数（本工作树）：

- `mise run build`：绿。
- `mise run test --tier fast -j 4`：719 例，693 过、26 红（20261210T194334Z-fast-j4）。这 26 例全在七个模块上：test_106、test_107、test_108、test_109、test_116、test_125、test_168。它们读的是"这一行/这个插件问了哪几个算子"这份记录，而记录现在打的是 mmdm.ops 上的函数；产品自己的 Python（src/python_scripts/** 与 plugins/** 共 34 处）在这一支上还写着旧入口，于是记录为空。t05 落地后这些记录才有人可记，本支不预先绿它。
- `mise run test --tier self-test -j 4`：392 例，391 过、1 红（20261210T194745Z-self-test-j4）。红的是 test_20_saba_harness_recipe：仓库配方与主检出 `.local/vendor/saba-harness` 里的部署副本逐字节不同（recipe 99ffb6269421 / deployed 93d6395e1003）。部署副本在主检出的 .local 下，不在本支的 diff 里，也不是本支能写的。单独跑 test_125/133/137（--pattern）时 133、137 绿，125 仍是上面那五例。
- `mise run lint`：绿。
- `grep -rn "invoke_operator" --include=*.py tests`：本票负责的用例树 0 处；全树 34 处，全在 t05 的 test_137（22 行）与 test_142（12 行）里。
- 拒绝句子：`grep -rn 'refusing: --' src/` 在本票的七份文件里 0 处（python_params.cpp 13 处、crossings_family.cpp 11 处、ik_solve.cpp 5 处、picture.cpp 2 处、edit_writes.cpp 2 处、registry.cpp 2 处，共 35 处都改成裸名）。

删掉的用例（1 条，720 → 719）：test_91 的 `test_the_unknown_name_refusal_is_the_one_the_table_declares`。它拿 --api-json 的 `python_module.refusals` 里那一行（类名 + 退出码）去对一次调用的异常，而那张四行表正是本票删掉的东西，主语没了。同模块另两条留下："被删的名字不在表里"，以及"被删的名字与从不存在的名字分不开"（后者改成两边都按 AttributeError 判）。

两处判断：

1. runner 的退出码（tests/operator_script_support.py）：脚本自己按异常类型定 0/1/2——mmdm.OperatorError 是 1（算子跑了、判否），TypeError / AttributeError / KeyError 是 2（名字或参数没进算子就没了），成了是 0。旧号码表里 ContextRefusedError 那一格答 2，新表面上它并入 OperatorError、答 1：这是唯一挪动的一格，而没有判据从 runner 读那个号码（test_141 是从异常属性上读的，那个属性本身就是本票删掉的东西，那条读数随之消失）。
2. 适配器的 exit_code 键留着，值与上面同一套（失败 1 或 2，成功不带这个键）：只拿它显示的判据一行不动；拿它判的（test_91、test_93、test_98、test_94）改成判 `raised` 与 `ok`——给这个号码意义的正是那张四类表。

偏差与取舍：

- 观察者（tests/operator_call_support.py 的 observe）：不是给旧入口打补丁，而是把 mmdm.ops 上每个函数换成记录器，并交回一个"照旧跑原来那些函数"的入口（判据自己的读不进记录）；test_165 的 recording / stop_recording 用 stop_observing() 还原。前提是产品脚本按属性取值调用（mmdm.ops.x(...)），t05 的迁移要保持这个形状，否则记录看不见。
- 顺着 lead 的话把 src/operators/registry.cpp 的 native_kind_problem / numbers_problem 一并清了（同一族）。src/operators 里还有 24 处 `--参数名` 的拒绝句子不在本票的文件清单里：view_writes.cpp 17、digest_family.cpp 4、frame_family.cpp 1、json_echo.cpp 1、key_reads.cpp 1（这一处是把 "--frame" 当参数名传给 frame_refused）。它们是 Python 与 CLI 共用的话，要不要一起清得由 lead 定。
- edit_writes.cpp 的五条算子 summary 里还有 `(--name, --frame)`（会进 docstring 与 --api-json）：按 lead 的决定留给票 11。
- tests/windowless_host_launcher.py 的 entry_answer 删了：没有调用者，且它交的正是被退休的那套读数（refused = rc 2、error = 异常类名）。
- 新注释：tests/operator_call_support.py 里四条 `#:`（两个读数号码、语言拒的那三类、被观察者留住的原函数）。必须写的理由：这两个号码以前由产品从异常上答，现在由适配器定，一个数字不说明它是什么就没人判得对。
- 用例断言改了九处，都钉着被换掉的那句话或那个属性：test_81（`unexpected keyword argument 'end'`）、test_91 / test_93 / test_98 / test_94（被删的名字按 AttributeError 判）、test_141（拒绝类名 OperatorError，不再有 rc 一格）、test_173（`missing required`）、test_140 / test_141 / test_51（"这一次真的要抛"的地方改成直接调 mmdm.ops 的那个函数，适配器会把它收成 ok=false，抛不出来）、test_157（refused() 读适配器交的句子）、test_148（探针读适配器交的 ok / error，不再读异常的 .result）。
- test_16（打包验收扩展）只在 full 档跑；lead 不许跑 full，所以那一处改动（把 prelude 当行交给 run_window_script）在本支没有被跑到，集成时请留意。
- 两次满载跑里 test_137 的 12 例与 test_133 的一例红过（导出取消的落点没在 800 次读数内到达；无窗口那一趟说找不到 CPython 运行时），单独跑与第三次整跑都绿；与票 01 记的那次抖动同一个症状。
