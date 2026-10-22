# 02: 一张清单 + 一个安装入口

**What to build:** 注册从一个副作用变成一张清单。每个模块导出一个"本模块的算子清单"函数（返回声明，不注册、不落静态副作用）；组合根新增一张模块表与一个安装函数，把九模块的清单装一次、顺序确定；两个前端与需要完整注册表的测试器械都走它。24 个文件里那 26 条静态初始化注册全部删除。

装完之后的注册表必须与今天**逐条相同**：机读出口、帮助、每个算子的可见性与参数表一格不差。

**Blocked by:** 01（名字先统一，否则清单里两套叫法并存）

**Status:** done

- [x] 九模块各有一个导出清单的函数；算子实现里不再出现任何 `add_operator` 调用与静态初始化注册
- [x] 组合根有唯一一张模块表与唯一一个安装函数；两张前端都可执行目标都经它拿到完整的注册表
- [x] 装不上时进程当场终止（当成编程错误，不新增退出码），并把问题清单作为返回值交出来
- [x] "一个名字两条路"的两半在安装期一次合成，不再靠装完之后回头验收
- [x] 注册结果与今天逐条相同：机读出口与帮助逐字节不变（快照对照），算子名一个不少
- [x] 依赖注册表的测试器械改用安装函数取得产品注册表（不再靠"某个库顺带被链进来"）
- [x] 快速档全绿

## Comments

### 模块表：九个模块各多少条算子

`operator_modules()` 按模块名字母序固定：bake, eval, export, fixtures, io, operators, physics, report, session。

| 模块 | 清单函数 | 条数 | 里面是什么 |
| --- | --- | --- | --- |
| bake | `bake_operators()` | 1 | bake |
| eval | `eval_operators()` | 12 | camera_dump / collapse / eval_probe / fk_to_ik / ik_graph_from_model / ik_takeover / ik_takeover_probe / internal_ik / motion_delete_key / motion_restore_record / motion_set_key + **dump_bones 的无头那一半** |
| export | `export_operators()` | 2 | abc_selftest / export_abc |
| fixtures | `fixtures_operators()` | 1 | generate_fixtures |
| io | `io_operators()` | 1 | inspect |
| operators | `operators_operators()` | 3 | version / physics_selftest / content_digest |
| physics | `physics_operators()` | 1 | physics_probe |
| report | `report_operators()` | 1 | report |
| session | `session_operators()` | 27 | 声明表 24 行里有算子面的那 23 行（`log` 那一行在 face_note 里写了为什么没有面）+ 会话库自己那 4 条（beat_schedule / gizmo_dump / timeline_dump / viewport_dump）|

合计 49 条**声明**；安装期按名字把 dump_bones 的两半（eval 那一份 + session 那一份）合成一条 ⇒ 注册表里 **48 条算子**，与改动前 `--api-json` 报的 48 条逐条相同。

`mmdm_core` / `mmdm_runtime` / `mmdm_control` 没有算子，不进表。

### 安装器合成与校验了什么

`std::vector<std::string> install_the_operators()` 照表把九份清单读进来，按名字分组，每组合成一条，校验通过才经 `Registry::instance().add()` 收进注册表（`add_operator()` 那个自由函数没有一个产品读者了，只留给 `tests/test_122` 自己注册那三条探针）：

- **合成**：`execute` 与 `invoke` 各取一半；`summary` / `params` / `poll` / `context_requirements` / `flag_scope_error` 由**带它的那一半**给（这一格留在缺省值就是"这一半没带它"）；`visibility` / `writes_edit_data` / `answer_carries_data` 是布尔三格，"带了"就是非缺省，所以两半都带必然同一个值。合成结果与改动前那条 dump_bones 逐格相同（`--api-json` 已逐字节对照）。
- **校验（每条都进问题清单，点名那条算子）**：同一个名字下两条声明都想交同一条路；两半对 `summary` / 参数表 / `poll` / 上下文那几位 / flag 适用域说法不一致；合完一条路都没有；注册表不收（重名）。
- **装不上的处置**：`install_the_operators_or_stop()` 把每条问题打成一行 `[FAIL] ...` 到 stderr，`fflush` 之后 `std::abort()`。退出码那四个值没有新增（它们是"一次调用的结局"的闭集）。问题清单同时是返回值，判据要具名红就登记：`std::vector<std::string> install_the_operators()`。
- **只装一次**：函数内 `static const std::vector<std::string> problems`（C++11 的线程安全静态初始化），第二次调用返回同一份结论，不重复注册。
- 组合根是唯一一组指向"全部模块"的边（`mmdm_registration` 链 `mmdm_operators` 与 `MMDM_MODULE_LIBS`）；它**不进** MMDM_MODULE_LIBS，实现库没有一条边指向它。

### 快照结论

`snapshot.sh build/mmdm.exe snap/02` 产出 445 个文件，`diff -r snap/base snap/02` **无输出**。
`snap/02/api-json.out` 的 sha256 = `76135fb9892ae5e6807e0031c41afc34ab23fc34fef3faf3e31b044e381c742b`（与基线一致）。
即：`--api-json`、`--help`、`--version`、未知算子、48 条算子的两套帮助与"多给一个参数"的拒绝，逐字节未变。

### 快速档读数

- 读数：`build/test-results/20261017T173213Z-fast-j14.txt`（同名 `.jsonl`）—— **cases=2795 / passed=2795 / failed=0 / errored=0 / skipped=0 / unknown=0，绿**；这一趟读的树是干净的（`dirty=no`，`ca7ddd89`，而本条提交只是把这份读数记进票面）。命令行 `mise run test -j 14`（全档快速档，不是子集），exe-sha256 = `8f7a2711a4474a0ab7f8dc5a0f9e48de19e931d0af3637a5b9e76b46f8e3358c`；上一条 `20261017T172935Z-fast-j14.txt` 是同一份 exe 字节上的同一条结论。
- 在这份树的相邻 exe 字节（`6a8c941b…`：唯一差别是安装器最后改成经 `Registry::instance().add()` 收进注册表）上另外跑了四趟整跑：三趟全绿（`20261017T170727Z`、`20261017T171455Z`、`20261017T172331Z`，最后一趟的树是干净的），一趟里有一条读数是**读数事故**（见下）。
- 两处短读现场（都记在这里可追，不是藏成绿）：
  - `20261017T170404Z`：`test_84_api_json_exit.TheDeclaredSetsAreTwoWayTest.test_every_registered_operator_is_still_reachable_by_name` 记成 **not judged** —— 读回 `--help keypose` 时 0 个字节（rc=0）。那是这条判据自己"读数短了一截"那一档的结论（不是产品判决），单独跑该模块即 pass。
  - `20261017T172005Z`：`test_16_selection.GizmoEntryHelpTest.test_a_second_hand_written_copy_of_the_syntax_is_red` 红，理由同样是 `mmdm_gui --help gizmo_dump` 读回 0 个字节（那一处 `op_grammar_row` 没有 `NotJudged` 出口，所以它落成红）。单独跑该模块 32 例全绿。
  - 判它是环境（负载下的读数事故）而不是产品：**同一份 exe 字节**在不同趟里判成不同结论；两处都发生在 `-j 14` 整跑的高负载下；这一族短读在本仓有先例与专用出口（`.scratch/.closed/a-verdict-must-not-depend-on-load/issues/14-the-reading-proves-its-own-shape.md`）。本次改动一处都没碰这两条路径里的任何一个字节（快照 445 个文件逐字节相同就是这条的证据）。

### 第 5 点那条证据：去掉整档链接之后注册表还完整吗

把 `/WHOLEARCHIVE` 那四圈（src/cli、src/gui、src/operators 里 t32 与 t122 各一圈）注释掉，`mise run build` 绿，然后：

- `snapshot.sh` 再抓一份（`snap/02-noarchive`）：**445 个文件、与 `snap/base` 逐字节相同**；
- `'test_84*'` 179 例（126 pass / 53 skip —— 那 53 例是"便携构建产物不在"，与本次改动无关）、`'test_122*'` 19 例、`'test_32*'` 26 例、`'test_124*'` 8 例，全绿。

结论：**注册表不再需要整档链接**。清单是编译器与链接器必须看见的引用链（模块表 → 各模块清单 → 每一条算子的工厂），少了谁链接就过不去；`/WHOLEARCHIVE` 现在只影响"那些目标文件里还有没有别的东西被链进来"。那几行已**原样恢复**（恢复后 `mise run build` 绿，快照再对一次仍逐字节相同），去留由 04 票定。

### 额外做的判断

1. `src/physics/physics_probe_operator.cpp` 里 `make_physics_probe_operator()` 原本住在匿名命名空间里（内部链接）—— 静态注册与它同处一个翻译单元，所以从前不需要外部链接。清单住在另一个翻译单元，所以把这一条工厂挪到 `mmdm` 那一层（辅助函数仍留在匿名命名空间）。这是本次唯一一处"为清单而动的链接性"改动。
2. `src/operators/session_decls.cpp` 只留表 + `find_session_decl` + `needs_the_host_capability`；搬出去的是 `requirements_of` / `named_params` / `invoke_the_session_row` / `make_the_row_operator` 与注册循环（新的 `src/session/session_operator_list.cpp`）。表的 `face_kind` 那一列**留着**：它今天唯一的读者是搬走的那段装配，但它仍是"这一行的面有几条路"这一事实的唯一一处（test_124 / test_141 按字面读它）；它今天在装配里不再是分支条件（两半按名字合成），去留留给后面的票。
3. `tests/test_flag_scope_sinks_into_operators.py` 里 dump_bones 那一处判据的**路径**跟着事实改了（`src/operators/session_decls.cpp` → `src/eval/dump_bones_operator.cpp`）：判的还是同一件事（这条算子自己声明了它的 flag 适用域），只是那句声明搬到了它那一半交出来的地方。
4. `src/fixtures/fixtures_operator.h` 里那条声明叫 `mmdm::make_generate_fixtures_operator()`，而定义住在 `mmdm::fixtures`（那份头今天没有第二个读者）。清单按**实现的命名空间**声明，没有顺手改那份头 —— 那是 04 票"算子 API 拆成叶子库"时该一起收拾的东西。
5. 两个器械的目标定义住在 `src/operators/CMakeLists.txt`，那一刻 `mmdm_registration` 还没被 configure（它在 `src/session` 之后），所以那两条 `target_link_libraries(... mmdm_registration)` 写在 `src/registration/CMakeLists.txt` 里（CMake 3.13 起允许跨目录设置已有目标）。
6. operators 模块的清单函数按"<module>_operators()"这条规则叫 `operators_operators()`；读起来别扭，但规则统一，没有为它开口子。
7. spec 列的另外几条安装期不变量（名字非空、参数适用域、路与实现函数一致）今天在算子层还没有载体：参数的适用域位是 05 票的事，声明那四样必填是 06 票的事。02 只做"两半"这一组合成与校验，没有提前发明半个不变量检查器。
8. `--api-json` 里 dump_bones 的 `answer_carries_data` 仍是 true：它由会话那一半给（无头那一半那一格是缺省的 false，而布尔合成取"带了"的那一个）。
