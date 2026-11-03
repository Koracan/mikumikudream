# 01: bake 的算法搬成库函数，bake 算子退场

**What to build:** 「把模型、动作与物理烘焙成一份纯 FK 动作」这件事仍然做得到，但它不再是一条算子：算法住在库里，导出烤好的动作那条会话算子与装填路径直接调用它。命令行不再有点名跑它的路。

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] 导出烤好的动作仍然产出与今天逐字节相同的 VMD 与 manifest（判据取已有的那一条，不新增）
- [x] 装填路径不再按名字调用一条无会话算子，直接调用库函数
- [ ] 机读出口里没有 `bake` 这一行；`mmdm bake --any --thing` 报「没有这个命令，也没有这个算子」并以 rc=2 退出
- [x] 库里那份算法的进度回调与取消仍然成立（导出过程中能报进度、能被取消）
- [x] 退场带走的判据按 spec 的粒度处置：只判 `bake` 入口的文件整份删，判导出语义的改成走会话侧那一条算子

## Comments

### 做了什么

- 算法整份搬进库里：`src/bake/bake_operator.cpp` 变成 `src/bake/engine.{h,cpp}`，入口是
  `BakedProduct bake_the_model(const BakeRequest &);`。`BakeRequest` 收的仍是原来那几格文本
  （model / motion / output-dir / profile / profile-sha256 / substeps / start / end / gravity / preroll /
  ground-truth），physics 与 stamp 由文本变成类型（`Switch` / `bool`：原来那两处解析只在命令行那条路上
  有意义，注册表已经先按参数类型拒过一遍）。返回的是 `ok` / `problem` / `log` / `vmd_path` /
  `vmd_bytes` / `vmd_sha256` / `manifest_path`。
- 算子那一层整段退出：`make_bake_operator`、`src/bake/operator_list.{h,cpp}`、注册表里那一行与那条
  include、`bake_flag_scope_error`（`--output` 与 `--output-dir` 并存、`--substeps`/`--preroll`/
  `--gravity` 配 `--physics off` 的四条拒绝——它们只在能同时给这些文本的那条路上成立）。
- 装填路径（`AppSession::do_export_baked_vmd`）不再组 `Params` 再 `call_operator("bake", ...)`：它把同一批
  文本装进 `BakeRequest` 交给工作线程上的 `bake_the_model`，产物记账那几道判词（读回一次、非空、点名、
  字节与摘要对得上盘）原样保留。`unnamed_operator_failure` 改名成 `unnamed_bake_failure(problem, log)`。
- 导出答案里的措辞跟着事实改：不再说「run_operator("bake") through the OPERATOR ENTRY 是同一条算子」，
  改成「这次烘焙走的是这一调用所经的库」，参数清单照旧逐格列出。

### 量到的数字

- `./build/mmdm.exe --api-json`：改前 **76** 行算子（`operators` 数组长度），改后 **75** 行，少的那一行就是
  `bake`。票里出现的「84 条幸存算子」与代码不符，以代码为准；本票只动一行。
- 快档用例数：2296（删掉的那 14 份判据文件带走了 83 条用例）。

### 判据：删掉 / 改写 / 改指

「只判 bake 入口」的整份删（14 份，合计 4243 行）：

| 文件 | 它原来判什么 |
| --- | --- |
| `tests/test_06_bake.py` | bake 产物字节、清单记账、profile 交接、IK 关的那条键 |
| `tests/test_45_append_source_written_back.py` | 借 `test_06_bake` 的解析器判 bake 产物的 append 写回与重放 |
| `tests/test_72_joint_limit_guard.py` | 关节限位盒（真资产臂）经 bake |
| `tests/test_73_mode2_angular_guard.py` | 模式 2 的角限位经 bake |
| `tests/test_73_vmd_physics_byte.py` | bake 产物里的物理字节 |
| `tests/test_74_mmd_tools_replay.py` | bake 产物在 mmd_tools 里的重放 |
| `tests/test_75_preroll.py` | 预滚长度与结算读数（经 bake 清单） |
| `tests/test_76_physics_hang.py` | 两份夹具的挂死判定（经 bake） |
| `tests/test_77_non_finite_readings.py` | 非有限姿态的拒绝（经 bake） |
| `tests/test_77_step_inputs_one_source.py` | 一处子步数在各入口一致（bake 是其中一个入口） |
| `tests/test_79_physics_long_range.py` | 长区间物理的已知坏播种（经 bake） |
| `tests/test_c3_append_translate.py` | append 的逆变换（经 bake 产物） |
| `tests/test_flag_scope_sinks_into_operators.py` | 旗子适用域的拒绝在 CLI 与 Python 两侧同文（bake 是主臂） |
| `tests/test_141_the_flag_matrix_of_the_plain_commands.py` | 不生效的旗子在入口被拒的搭配表（bake 占两条臂，另两条用例整条判 bake） |

改成别的形状（5 份，都没超过十来行）：

- `tests/test_29_silent_flags.py`：子步数搭配表里拿掉 bake 那一行（一个 helper、一个表项、一处分支）。
- `tests/test_27_invalid_params_exit_code.py`：帮助页样例里的算子名 bake → `phases`（两处）。
- `tests/test_19_fold_integration.py`：删掉「bake 不带镜头段」那一臂与它的 helper，留下「折叠带源动作的镜头段」。
- `tests/test_107_nothing_replays_unless_someone_names_it.py`：删掉「交付那条路仍然烘焙整段」那一条与它的两个
  helper（91 行）；这个模块判的是「没点名就不重放」，不受影响。
- `tests/test_80_asset_policy.py`：物理模块表与 lamb 消费者表里拿掉那四份被删的模块，控制臂改指 `test_05_physics`。

改指会话侧那条算子（3 份 **全量档** 模块，本票跑不了它们，改法是读代码改的）：

- `tests/test_63_export_baked_vmd.py`：删掉 GUI 对 CLI 的逐字节那条与两条 CLI 臂；产物记账、拒绝面、
  真资产那一臂都在。
- `tests/test_68_export_progress.py`：进度与取消都在；CLI 那根字节参照换成同一份夹具「从没被取消过的一次导出」。
- `tests/test_70_atomic_bake_products.py`：`cli_bake` 改成走会话导出（同一份夹具、`--profile none` 即
  `physics off`，产物名不变）；「两个进程共用一个相对目标」那一臂的 CLI 进程换成第三个探针；独占打开产物
  那一臂跟着用同一个 helper。

### 验收跑的命令与读数

- `mise run build` → `[OK] ...\build\mmdm.exe`。
- `./build/mmdm.exe --api-json` → 75 行，没有 `bake`。
- `./build/mmdm.exe bake --any --thing` → rc=2。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_27_invalid_params_exit_code|test_29_silent_flags|test_19_fold_integration|test_80_asset_policy|test_107_nothing_replays'`
  → `[RESULT] passed 22, failed 0, errored 0, skipped 0, unknown 0`。
- `mise run test --tier fast --no-build -j 4`（收尾那一趟）→
  `counts: cases=2296 passed=2262 failed=0 errored=28 skipped=6 unknown=0 => not green`。
  28 个 error 全落在这六份里，全是「前提没了」而不是产品红了：
  `test_03_h2_window`、`test_08_e2e`、`test_08_h1`、`test_08_h2`、`test_23_report_flag_scope`
  （它们的输入是一份 CLI bake 产物加它的清单，主题是 report/H1/H2 那件器械——票 03 的事）与
  `test_359_the_box_snapshot_is_built_when_asked`（两件器械分别是 physics_probe 与 bake——票 04 的事）。
  这两张票自己的判据就是「涉及它们的文件按 spec 的粒度处置」，04 的收尾条款还写着「退场之后快档跑得动且全绿」，
  所以这六份留给它们删。
- 同一趟快档里，走会话导出的那些仍然全绿：`test_141_a_run_keeps_no_window` 27 条、
  `test_139_the_flight_can_be_held_open` 4 条、`test_136_the_host_lives_once_per_data_root` 11 条、
  `test_284_the_product_belongs_to_the_model_it_names` 11 条。

### 与票文的偏差与原因

1. 机器读出口里没有 `bake` 这一行做到了；`mmdm bake --any --thing` 以 **rc=2** 退出也成立，但今天那句话是
   `[FAIL] unknown operator: bake` / `[INFO] run 'mmdm --help' to list operators`，不是「没有这个命令，也没有
   这个算子」。那句话属于**票 11**（它的验收条款里是同一句），而它改的是整条「按名字跑算子」的路与
   `no_entry` 的含义；本票只让 bake 这一条退场，所以留着那句通用措辞不动，等 11 落地时自然成立。
   这一格因此没打勾。
2. 「导出烤好的动作产出逐字节相同的 VMD 与 manifest」那条判据的第二臂**本来就是 CLI bake**（`test_63` 的
   GUI 对 CLI、`test_68` 的三处参照）。CLI 退场后不可能既「不许改」又「仍然绿」：那两处改成判产物自身的
   记账（自报的字节与摘要 == 盘上字节 == 只多出这一个文件），以及同一份夹具「从没被取消过的一次导出」。
   「字节没动」这件事现在只有结构保证，依据是这条：`bake_operator.cpp` → `engine.cpp` 的逐行 diff 只含
   （a）算子表头那一段删掉、（b）`get("k")` 换成 `request.k`、（c）`OperatorOutput` 换成三格字段、
   （d）`fail()` 多写一格 problem——算法本身一行没改。
3. `test_06_bake` 等 14 份是「整份删」；`test_107` 与 `test_19` 只删了 bake 那一臂（它们判的不是 bake
   入口，删整份等于扔掉别的判据）。

### 边界外、必须有人做的事

- `tests/test_06_portable_package.py`（全量档）里那一趟「包里的 `mmdm.exe bake ...`」与
  `docs/build/portable.md` 描述的同一步：随包验收要么改指会话导出，要么整段退场。
- `tests/test_65_physics_in_the_window.py`（全量档）到处在 `run_cli("bake", ...)`，它也要按 03/04 的粒度处置。
- `docs/adr/0001`、`docs/adr/0006`、`docs/adr/0040` 仍写着 `bake --start 10`、「导出侧把有效重力交给 `bake`」
  这类句子；`src/physics/physics_probe_operator.cpp` 的帮助文本点名 `bake --ground-truth`；
  `src/eval/motion_edit.cpp` 的一句拒绝里也提到 bake。这几处属 03/04/13 的文件，本票没动。

### 第二轮（合进 main 之后跑得起来的补偿）

三个满档模块在合进 main 之前没跑过；合进来之后按 `--pattern` 窄跑，`test_63` 与 `test_68` 本来就绿，
`test_70_atomic_bake_products` 红了（3 passed / 4 errored）。这一轮改的就是它：

1. `cli_bake` 里 `run_probe(door(...) + [one_call(...)])` 把整份调用表当成**一个**参数交给了
   `run_probe(*calls)`，于是 `for name, params in calls` 去拆一个长度 4 的列表（三条 `setUpClass` 全踩）。
   改成 `run_probe(*(...))`。同一处还补了缝：`start_gui_probe` 那一路本来由 `probe_env()` 打开
   `$MMDM_EXPORT_PROGRESS`，而 `run_probe` 走的是另一份环境，于是产物旁边没有 [COMMIT] 行可读；
   `cli_bake` 现在默认也带这条缝（显式给 `env` 的那两个臂照旧各给各的）。
2. `test_the_manifest_carries_the_digest_of_the_product_that_is_on_disk` 整条删：它读产物旁边的
   `manifest.json`，而会话导出不落清单（基线也不落，清单在临时目录里随它一起删），这条的前提不存在。
   它后半句（盘上字节 == 自报的摘要）由 `test_63` 的产物记账那条判着，不另立。
3. `TwoProcessesOneRelativeTargetTest`：原先两个命令行进程抢同一个相对目标，第三个命令行进程做字节参照。
   命令行没有了，这一臂改成**两个探针进程**各在自己的根下导出同一个相对目标 `out.vmd`，第一个探针的
   [COMMIT] 当字节参照（原来的第三种进程随之退场，`REAL_PRODUCT` 与那段 `timeline_dump` 备料一起删）。
   这条判的事实仍然成立并且更容易红：scratch 的键是**绝对**目标，两个不同的根就是两份 scratch；
   若键退回相对路径，两个进程会互相踩，产物或提交行只有一个能对上。
   原来那处 `NotADirectoryError` 是我把探针的 cwd 指到一个没建的目录——现在没有了。

顺带修掉两处只有跑起来才看得见的：

- 独占打开目标那一臂的判词读的是**进程退出码**（`proc.returncode == 0` 就当绿）。探针把拒绝接住、照样
  以 0 退出，所以这条必然误判。现在读调用自己那一格 `[STEP] ... ok=` 与它的 `status`：绿的时候要求
  盘上字节等于参照，被拒的时候要求步骤具名、带系统错误码、点名 `renaming the temporary file into the
  product`，并且那个被人按住的文件仍旧是空的——两支都还立得住。
- 这个模块的窗口冷启预算 3 → **6**（`tests/window_ledger.py`）：它驱动的每一次导出现在都是会话导出，
  一次会话导出一个窗口进程；数目是「族」而不是「一条判据一个窗口」——报告那一族两趟（缝开 / 缝关是两个
  进程）、独占目标那一族两趟（参照一次 + 往被按住的文件里写一次）、两个进程抢一个相对目标那一族两趟。
  实测就是 6，原来的理由行（「命令行烘焙那一段由 timeline_dump 备料，不起窗口」）随之改写。

窄跑读数（都是 `--tier fast --no-build -j 4`，各自一趟）：

- `--pattern 'test_63_export_baked_vmd*'` → `[RESULT] passed 8, failed 0, errored 0, skipped 0, unknown 0`
- `--pattern 'test_68_export_progress*'` → `[RESULT] passed 11, failed 0, errored 0, skipped 0, unknown 0`
- `--pattern 'test_70_atomic_bake_products*'` → `[RESULT] passed 6, failed 0, errored 0, skipped 0, unknown 0`

### 第三轮（收尾整档里那条红：产品侧，不是判据）

整档读数 `build/test-results/20261101T220619Z-full-j14.txt` 里的一条红落在本票改过的
`test_68_export_progress` 里：`ProgressIsRealTest.test_the_cancel_decision_is_written_on_the_interface_and_in_the_outcome`
在 `assert_the_cancel_control_is_the_catalog_row` 上 `progress_cancel_visible` 读到 `'1'`（导出结束之后取消控件
还亮着）。查清之后它是**产品回归**，不是判据钉了实现细节：

- 窗口把面板收回去的那一步只有一处开火：最外层作用域收尾（`WindowSessionAccess::end_a_scope`）里调
  `catch_up_to_the_session()`，而它只在「这次调用改了会话」时才调。
- `export_baked_vmd` 在票 07 之后是 `readonly = true`（它确实不改会话：它写的是盘上的文件），于是导出跑完
  不再触发那次收敛，而进度格子是导出自己点亮的（`on_export_progress`）——没人关它。进度条与取消控件一起亮着，
  取消控件此刻按下去只会拿到「没有导出在跑」。
- 这件事只有跑得起来才看得见：本票分支当时停在 `11e8ad65`（`readonly` 还没进来），在那边这条判据是绿的。
  合了 main 之后当场复现（`--pattern 'test_68*' -j 1`：10 条 9 绿 1 红，红原话 `+ 1`），与整档那条一致。

修的是产品（`src/gui/` 三处，判据一个字没动）：

- `MainWindow::the_progress_cell_is_lit()`：没有导出在跑、而进度格子还亮着——就是"导出结束了，灯没关"。
  它与「改没改会话」是两个问题，所以分开问。
- `end_a_scope` 的闸门：`something_was_done || window_->the_progress_cell_is_lit()`。改了会话的调用照旧收敛；
  什么都没改、但把窗口自己的格子点亮过的调用（导出）也收敛一次，那一次收敛里 `catch_up_to_the_session` 顺手把
  两盏灯关掉。
- 取消那条路一起修好了：被取消的导出同样不改会话，之前也留下亮着的格子（这一处没有判据盯着，修一次覆盖）。

验收（都在本票工作树里，HEAD 先合了 main 到 `6e5e8b95`，重建之后）：

- `mise run test --tier fast --no-build -j 1 --pattern 'test_68*'`：修前 `[RESULT] passed 9, failed 1`（`+ 1`），
  修后 `[RESULT] passed 10, failed 0, errored 0, skipped 0, unknown 0`。
