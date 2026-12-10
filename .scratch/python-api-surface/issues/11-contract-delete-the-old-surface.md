# 11: 收尾：删旧形状并换号

Parent: ../spec.md

**What to build:** 删掉 invoke_operator、四个旧异常类、异常上的 exit_code 与 .result、旧的 scope 与 command。MMDM_API_VERSION 到 2，两份二进制给出同一张表。全量档一次跑。

**Blocked by:** 03, 04, 05, 06, 07, 08, 09, 10

**Status:** resolved

- [x] mmdm 上没有 invoke_operator，调它报 AttributeError
- [x] 自有异常类只剩 OperatorError，异常上没有 exit_code 与 result
- [x] --api-json 的 schema 是 mmdm.api/2，两份二进制的表逐名相同
- [x] fast 与 full 两档全绿
- [x] 一次人工核对：dir(mmdm.ops) 的公开名与导出的可见名、docstring 首句与 summary

## Comments

分支 `pas-11`，基于 `76f953b1`。提交：

- `36660b61` docs: claim ticket 11
- `cca76208` host: the old Python surface is gone
- `7af8b559` cli: the help page names the new surface
- `d6704653` operators: a refusal names its parameter bare
- `ac7b0cfc` docs: the api version is 2
- `a378c096` tests: the surface contract
- 本行所在的提交：docs: resolve ticket 11

读数（本工作树，全部自己跑过；三档跑在同一份 `build/mmdm.exe`，exe-sha256 `a3ca8e70…`，`dirty=no`，`a378c096`）：

| 档 | 读数 | 用时 | 结果 |
|---|---|---|---|
| `mise run build` | — | — | OK |
| fast -j 12 | `20261210T214239Z-fast-j12` | 50.3s | 723/723 绿 |
| self-test -j 12 | `20261210T214509Z-self-test-j12` | 137.1s | 392/392 绿 |
| full -j 12（先自己 portable-build） | `20261210T214842Z-full-j12` | 117.7s | 792/792 绿 |
| `mise run lint` | — | — | 绿（源码卫生 + qml 调用） |

两份 `--api-json`（`build/mmdm.exe` 与 PATH 上有 Qt 的 `build/mmdm_gui.exe`）：schema 都是 `mmdm.api/2`；各 95 条算子，visible 63 / 内部 32；可见名集合两份的差集为空，内部名集合两份的差集也为空；内部 32 条全部 `_` 开头，可见 63 条无一带 `_`。

readings compare（两趟都以「value: different」收尾，因为用例集合本来就要变；PERF / STAGE 行按契约不参与）：

fast：基线 717/717 @`fdd6497b`（`20261210T174215Z-fast-j12`）→ 本次 723/723 @`a378c096`（`20261210T214239Z-fast-j12`）

- 716 例逐条相同；only in a 1 例、only in b 7 例（下表）
- changed：cases 717→723、passed 717→723；`test_91` 4→3；`test_184`、`test_185` 两个模块从无到有
- outside the contract：perf blocks 110→112、floor 35.6→40.5、work 427.7→486.4

full：基线 786/786 @`5708df84`（`20261210T170945Z-full-j6`）→ 本次 792/792 @`a378c096`（`20261210T214842Z-full-j12`）

- 785 例逐条相同；only in a 1 例、only in b 7 例（同一张表）
- changed：cases 786→792、passed 786→792、jobs 6→12；`test_91` 4→3；`test_184`、`test_185` 从无到有
- outside the contract：stage(package) elapsed 70.9s→75.5s、perf blocks 124→126、floor 91.4→85.1、work 548.6→1020.9

| 差集 | 用例 | 哪一票的事 |
|---|---|---|
| only in a | `test_91…test_the_unknown_name_refusal_is_the_one_the_table_declares` | 04 删的：它的主语是那张四行表 |
| only in b | `test_184_undo_group_is_one_step_and_refuses_a_second`（3 例） | 06 新增 |
| only in b | `test_185_the_python_surface_has_one_shape`（4 例） | 本票新增 |

Out of Scope 逐条现状：

| spec 的 Out of Scope | 仓库里的现状（证据） |
|---|---|
| S9：内置脚本与 sys.path 两节搬出用户文档（否决） | 两节仍在：`tools/package_docs/api_doc_prose.md` 37 行 `## Scripts and plugins` 之下，38 行 `### sys.path`、41 行 `### Built-in scripts`、44 行 `### Plugins`；散文 57 行，仍在 60 行上限内。 |
| S10：预览取值改名 replay / live（否决） | `--api-json` 的 `set_preview` 参数 `preview` 的 values 仍是 `["export", "real-time"]`；句子仍写「real-time is the one you look at, it keeps going and is not reproducible」（`src/operators/view_writes.cpp`）。`grep -rn replay src` 一处没有；`live` 只在英文注释里当动词（`they live in …`），不是取值。 |
| 窗口算子退休与两张表合一：另一轮已完成，本票只承接结果 | 两份二进制 `--api-json` 的算子名集合差集为空（95 名 / 63 可见 / 32 内部，上面那行读数）；窗口那批名字 `refresh_widgets`、`window_key`、`window_pointer`、`console`、`toast`、`press_key`、`pointer` 在 `operators` 里逐名为 False。 |
| 插件 API 自身不改名（只把 `mmdm.command` 换成 `mmdm.callback`） | `src/python_scripts/mmdm_plugins.py` 的 `API = 1`、`PluginHost`、`PluginApi` 与菜单那一套，从合并基点 `fdd6497b` 到现在没有一行 `def` / `class` / `API =` 变化（`git diff fdd6497b HEAD -- src/python_scripts/mmdm_plugins.py plugins/ mcp/`）；插件侧这一轮只换了 `from mmdm import ui` → `window` 与 `mmdm.invoke_operator` → `mmdm.ops`。 |
| 控制端口协议与 `--api-json` 顶层结构不动 | `git diff 76f953b1 -- src/host/control_port.cpp src/host/control_port.h` 为空；把主检出的 `build/mmdm.exe`（`mmdm.api/1`）与本支并排读：顶层键都是 `schema, version, exit_codes, python_module, operators, control_port`，`exit_codes` 与 `control_port` 两块逐字段相同，`python_module` 的键与 entries/refusals 名相同，算子行的键 `name, summary, visible, writes, data, params` 相同，95 条对 95 条。变的只有 `schema` 的值（`mmdm.api/1` → `mmdm.api/2`），外加本票清掉的 `--参数名` 与几处句子。 |
| 不按语义拆子模块（`mmdm.edit` / `mmdm.view`） | `dir(mmdm)` 里的模块只有 `ops`；`hasattr(mmdm, "edit")` 与 `hasattr(mmdm, "view")` 都是 False；`src/python_scripts/mmdm/` 只有 `i18n.py` 与 `window.py`；`python_module.entries` 仍是 `ops` / `undo_group` / `callback` 三行。 |

手工核对（`build/verify_ops.py`，未提交；`./build/mmdm.exe python build/verify_ops.py`）：

- 导出 95 条（63 可见 / 32 内部）对 `dir(mmdm.ops)` 95 个名字：「导出的可见名里 dir 缺的」= []，「dir 里导出不认识的」= []
- `__all__` 与导出的 63 个可见名逐个相等：True
- 95 条 docstring 的第一段与导出的 summary 逐条相等：不一致 0 条
- `mmdm.ops.call` False、`mmdm.ops.invoke_operator` False、`mmdm.invoke_operator` False
- `__all__` 里 `_` 开头的名字：[]；`dir(mmdm.ops)` 里 `_` 开头的名字：32

另一次脚本探针（`build/probe_surface.py`，未提交）读到的形状：`mmdm.OperatorError` 是 `RuntimeError` 的子类；异常上 `hasattr("exit_code")` 与 `hasattr("result")` 都是 False；`mmdm.ops._no_op()` 答 `{"no_op": true}`（没有 `ok` / `error`）；`set_frame(noframe=1)` 是 `TypeError: set_frame() got an unexpected keyword argument "noframe"`；`step_frame(frames=0)` 抛 `OperatorError`（句子「operator step_frame failed: step_frame: refusing: frames 0 walks nowhere …」）之后这一层还能继续调用；`help(mmdm)` 的散文只剩 ops / undo_group / callback / mmdm.window 四段，没有 scope / command / invoke_operator / 退出码。

偏差与取舍：

1. 拒绝句子比票面多扫了七个文件。票面点名 view_writes（17 行）、digest_family（4）、frame_family（1）、json_echo（1）、key_reads（1）；实际这五份里改行数是 17 / 5 / 1 / 1 / 3（digest 多一行 `(--scope declares:`，key_reads 是同一个 `frame_refused` 重载的三处调用点）。另有一批同类：external_parents（2 行）、ik_writes（1）、ik_snapshot（1）、rig_family（2）、state_family（1）、viewport_steps（4 行 9 处）、writing_family（1），也是拒绝句子 / summary / 参数 help 里的 `--参数名`，一并改成裸名。理由：同一张承诺面留两种写法就是两处来源；没有判据钉这些句子（`grep` tests/tools/docs 为空）。当破折号用的 ` -- ` 一个没动，bake 与 CLI 的真命令行开关（`--profile`、`--api-json` 之类）也没动。
2. `tools/package_docs/skill_prose.md` 第 36 行的「Closing an outermost scope」改成「undo step」：SKILL.md 是渲染出来的包内文档，那句话用的是被删掉的 Python 名字。
3. 没有为「undo_group 在已经开着一步时报错、callback 在一步里加入」再写判据：`tests/modules/test_184_undo_group_is_one_step_and_refuses_a_second.py` 的三条用例（票 06）就是这两件事，新模块只补结构保证不了的那四件。
4. 「`invoke_operator` 在仓库里 0 处」这条读数有一个例外，写在明处：新模块 `tests/modules/test_185_the_python_surface_has_one_shape.py` 里有 7 行写到这个名字，因为它要证明 `hasattr(mmdm, "invoke_operator")` 为假、调用它抛 `AttributeError`；`src tests tools docs plugins mcp benchmarks` 的其余部分是 0 处（`mmdm.scope` / `mmdm.command` / 四个旧异常类同样 0 处）。
5. 未捕获异常的退出码：`python_host.cpp` 的 `refusal_exit_code` / `uncaught_refusal_exit_code` 与 `python_script.cpp` 里认那四类的那一段一起删了；`read_the_pending_failure` 不再答退出码（签名 `int` → `void`），脚本里未捕获的异常一律按 `kJudgedNo`（1）收尾、traceback 照写。`failure_of_a_command` 里「裸句子的拒绝」那条分支随之消失，callback 的失败一律 `failed: <headline>` 加 traceback。前端自己那一族拒绝（找不到脚本、没有 CPython）仍走 `report.refused` 与 `kRefused`。
6. 注释：没有新写。改了两处既有注释（`CommandFailure` 的两句、`read_the_pending_failure` 里「the exit code a refusal among them carries」那句），因为被删的拒绝通路让原文成了假话；新模块只有一句 docstring。
7. 一次抖动：self-test 第一次跑时 `test_38` 的 `test_a_cjk_literal_is_refused_by_file_and_line` 红过一次，原因是 12 并发下 `clang-format.exe: permission denied`；单跑 11/11 绿，随后两次整档 392/392 绿。
