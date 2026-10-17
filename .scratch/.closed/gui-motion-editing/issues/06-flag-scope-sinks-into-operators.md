# 06: flag-scope 守卫下沉到算子层

**What to build:** 让「这个算子不接受这个开关」在算子层判定，而不是只在命令行前端——GUI 与 Python 走同一条路。

**Blocked by:** None (can start immediately)

**Status:** done —— 实施 + tech lead 四条裁决（见 §Comments），分支 `impl/t06-flag-scope`，工作树 `.dsh/wt/t06`，基线 `ee3c84d`

- [x] 算子在注册时**声明**自己接受哪些 flag
- [x] 校验发生在 execute 入口：从 CLI 调用、从 Python 调用、从 GUI 调用得到同样的拒绝与退出码
- [x] 反证：把某个算子的声明删掉，测试必须红
- [x] 现存的 flag 适用范围表不再需要 CLI 前端那份守卫（或明确只剩展示用途）

## Comments

### 1) 改前的洞（实测，不是推断）

守卫当时只挂在两处：`src/cli/main.cpp` 按**算子名字** if/else 逐个点名调表，以及 `bake` / `report` 算子自己。
`dump_bones`（mmdm_eval）与 `physics_probe`（mmdm_physics）没有自守卫（mmdm_eval 不能反向依赖 mmdm_report），
于是**从 Python 的 execute_operator 调用**这两条越界组合是**静默成功**的（同一份探针脚本在基线/改后各跑一次）：

    # 基线二进制 ee3c84d
    PY[dump_bones --substeps 4 (no --profile)] ok=True          # <- 静默
    PY[physics_probe --instances 2 (no --synthetic)] ok=True    # <- 静默
    cmp dump_bones(substeps=4) dump_bones(no-substeps)  -> FILES IDENTICAL
    cmp physics_probe(instances=2) physics_probe(no)    -> FILES IDENTICAL
    同一组合走 CLI -> rc=2（前端那份守卫拦得住）

"逐位相同 + ok=true"就是这次要修的东西：绿的是"什么都没判过"。

### 2) 设计（唯一一份表 + 唯一一个入口）

| # | 位置 | 改动 |
|---|---|---|
| 1 | `src/core/flag_scope.{h,cpp}`（**新建**，从 src/report 搬来） | flag 适用域表的**唯一一份实现**。放进 `mmdm_core`（所有人的依赖、无环），于是 report / bake / eval / physics / operators 取的是同一份判定，不需要"谁反向依赖谁"的绕行 |
| 2 | `src/report/flag_scope.{h,cpp}`（**删除**） | 只剩 core 那一份；`grep -rn "report/flag_scope" src/ tests/` 只剩历史注释（见 §6） |
| 3 | `src/operators/registry.h` | `Operator` 加字段 `std::function<std::string(const Params&)> flag_scope_error;`（纯函数；空串 = 没问题）。**声明写在每个算子自己的工厂里** —— "我接受哪些 flag"是算子的事实 |
| 4 | `src/operators/registry.h/.cpp` | 唯一入口 `RunStatus run_operator(name, params, OperatorResult& out, std::string* problem = nullptr)`，顺序 `validate_params` -> `op.flag_scope_error`（非空 ⇒ ok=false + 一行 [FAIL]，**不跑 execute**）-> `op.execute` |
| 5 | `src/cli/main.cpp` | 删掉按算子名字 if/else 调表的那段；只把判定翻译成 **rc=2（拒绝）/ rc=3（无 execute）/ rc=0,1（判定）**，拒绝那行原样进 stderr |
| 6 | `src/cli/embedded_python.cpp` | 同样走 `run_operator`；拒绝抛 `mmdm.FlagScopeError`（**RuntimeError 的子类**，带 `.result` 与 `.exit_code = 2`） |
| 7 | `bake/report/dump_bones/physics_probe` | 各自在工厂里声明 `op.flag_scope_error = <表里的函数>`；`bake`/`report` 里"算子内部再调一次表"的旧写法**删掉**（守卫只有入口一处，否则反证 A 根本不会红） |
| 8 | `physics_selftest` | **故意不声明**：`--profile` 是唯一一条"点名 WARN"，理由见 §4 |
| 9 | `tests/test_flag_scope_sinks_into_operators.py`（新建，**21** 个用例） | Python 侧拒绝/文本等价、**进程退出码**等价、CLI 与 Python 逐字同文、拒绝无副作用、正对照、结构钉、selftest 例外 |

### 3) tech lead 裁决 1：Python 的"同样的退出码"必须**在进程上也成立**MMDM_T06_EOF
cat >> .scratch/gui-motion-editing/issues/06-flag-scope-sinks-into-operators.md <<'MMDM_T06_EOF'

三层等价（`embedded_python.cpp` 里写明了）：

* **异常对象**：`FlagScopeError.exit_code == 2`，`str(exc)` 与 CLI 的 stderr **逐字相同**，`result` 同一形状；
* **进程**：**未捕获**时 `mmdm -b --python script.py` 以 **rc=2** 结束（与 CLI 同码）—— 实测
  `UNCAUGHT process rc=2`，stderr 末尾是 `mmdm.FlagScopeError: [FAIL] dump_bones: ...`；
* **捕获住之后**：进程码由脚本自己决定（`CAUGHT exit_code=2` → `CAUGHT process rc=0`，刻意的逃生口）。

判据是**最后那个未捕获异常的种类**（`sys.last_exc`，由 `PyErr_Print()` 写入），不是"raise 时记个标记"：
catch 住拒绝之后再崩在别处必须还是 1 —— 否则就是反向的同一类混淆（用例钉着这一条）。
反证：把 `rc = refusal ? 2 : 1;` 改成 `rc = 1;` ⇒ `test_uncaught_refusal_makes_the_batch_process_exit_two`
当场红（`AssertionError: 1 != 2`）；还原后绿。

### 4) 裁决 3：为什么 `physics_selftest --profile` 是**唯一例外**

它**不**声明 `op.flag_scope_error`，因此入口不会拒绝它，`--profile` 保持"点名 WARN + rc=0"。理由（票 29 的实测证据）：

* 仓库内**既有调用方就是这么传的**，且断言 rc=0：`tests/test_01_cli.py:116`（`--profile does-not-exist-yet`）、
  `:126`（`--profile builtin`）、`:175`（Python `execute_operator("physics_selftest", profile="builtin")`）；
* 它的"没有效果"**不是静默**：`physics_selftest_profile_warning()` 逐条点名 `--profile` 与原因（旧的两段子串一字未改）；
* 把它收进"声明"框架（把 WARN 当成一种声明种类）是一次 **API 变更**，不在票 06 范围内（tech lead 裁决 3）。

所以本票的边界是："**无法履行的 flag ⇒ 拒绝**"这条纪律的唯一例外仍然是它，且例外本身有指名文本而不是静默。

### 5) 三态实测（红 -> 修好 -> 绿）

**① 反证 C（本票的价值证明）：新用例在基线二进制上红，改后绿**

    # 基线二进制（build/mmdm-baseline-ee3c84d.exe）
    FAILED (failures=11)      # 当时 17 个用例：4 条 Python 拒绝 + 4 条双前端一致 + 3 条结构钉
      test_dump_bones_substeps_without_profile_is_refused_from_python  -> '<none>' != 'FlagScopeError'
      test_physics_probe_instances_without_synthetic_is_refused_from_python
      test_report_h1_mode_with_verify_is_refused_from_python
      test_bake_both_destinations_refused_from_python_leaves_nothing_behind
      test_{dump_bones,physics_probe,report,bake}_refusal_is_the_same_on_both_front_ends
      test_the_scope_table_lives_in_mmdm_core_and_nowhere_else / test_every_guarded_... / test_the_cli_...
    5 条正对照 + selftest 例外 **照旧绿**（红不是"全崩了"）

**② 反证 A（删掉 `dump_bones` 的声明）**：`FAILED (failures=5)`（Python 拒绝、双前端一致、声明结构钉，
外加两条**进程码**用例 —— 没有声明就没有拒绝，脚本自然 rc=0）；还原重建后 `Ran 21 / OK`。

**③ 反证 B（把 bake 的 `--output/--output-dir` 判据从表里去掉）**：`FAILED (failures=2)`，
`AssertionError: 0 != 2 : [INFO] bake: model '単体落下' ...`（本该 rc=2 + 点名）；还原重建后 `OK`。

**④ 反证 D（裁决 1 的失败路径，删掉"未捕获 -> rc=2"的映射）**：`FAILED (failures=1)`，
`AssertionError: 1 != 2 : 未捕获的拒绝必须与 CLI 同码 rc=2`；还原重建后 `OK`。

**⑤ 全量**：`cmd //c "tools\test.bat"` ⇒ `Ran 651 tests` / `OK (skipped=5)`（630 + 21，skip 未增）。

原始输出：`build/logs/{t06-before,t06-after,t06-cli-python-agree,t06-counterproof-{A,B,C,D}-*,test-t06-final}.log`。MMDM_T06_EOF
cat >> .scratch/gui-motion-editing/issues/06-flag-scope-sinks-into-operators.md <<'MMDM_T06_EOF'

### 6) 裁决 2：顺手修掉的那一行历史注释

`src/eval/camera_dump_operator.cpp:25` 原来指向已删除的 `src/report/flag_scope.cpp:104`，改成
`core/flag_scope.h 纪律段的同一条：静默忽略等于没判过`（**只改这一行**，该文件其它内容未动）。
`issues/04-*.md:97` 是别人的票面，按裁决**不动**。

### 7) 裁决 4：写进纪律段

`src/core/flag_scope.h` 的票 06 段现在明写：**"绕过 run_operator 就是绕过守卫，别这么做"** ——
直接调 `Operator::execute` 或自己拼一段 "validate_params + 声明 + execute" 都会让纪律失效；
本仓只有 `main.cpp` 与 `embedded_python.cpp` 两处调算子，两处都走 `run_operator`。

### 8) 没做成 / 没证到（登记）

1. **GUI**（`src/gui/**`）本票没碰："GUI 走同一条路"目前只有**结构保证**（GUI 调 ADR-0007 的算子表，
   而唯一入口是 `mmdm::run_operator`）。tech lead 已接受：票 13 落地时真跑，届时补测。
2. `physics_probe --instances K` 当 K >= 场景实例数时仍静默（票 29 §5 已记账的既有项，本票只修"不给
   `--synthetic`"那条）。tech lead 已接受。
3. `issues/04-*.md:97` 的旧路径引用未动（别人的票面）。
