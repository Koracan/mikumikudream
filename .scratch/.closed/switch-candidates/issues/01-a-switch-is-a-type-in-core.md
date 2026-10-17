# 01: 开关那一类值成为一个类型（声明侧读它）

**What to build:** "开关"这一种参数收哪些文本，这份事实今天写在**六处**（闸、拒词里那句人话、四条实现各自抄的 helper、一条自写的真假判定、十一条 `--help`、Python 出口的写回），而且互不相同 —— 收的比说的宽，实现之间也互不相同。这一票把那一类值变成一个**类型**，住在所有人依赖的那一层：两个值 + 唯一一张 `(文本, 值)` 拼法表；解析、写回（`on`/`off`）与那句人话都由那张表产出。闸（声明说是开关时）与 Python 出口的写回改读它，十一条 `--help` 改成只说"哪一支是默认、两支各是什么意思"。

**这一步行为不变**：闸照旧收那八个拼法（一个不多一个不少），只是那句人话报全了；四条实现这一票不碰 —— 新形状与旧形状并存，所以每一步都是绿的，下一票再把调用点搬过来。

**Blocked by:** None (can start immediately)

**Status:** landed（落地：main `3b412182`，集成后 main = `f77ac1c0`，一笔 —— 分支 `switch/01-a-switch-is-a-type-in-core`；实施读数见文末 ## Comments）。tech lead 复核（独立于它的自测）——**出口**：与 base 那份冻住的出口逐格比，只有 **10 条 `help` 格**变了（11 条开关参数里 `collapse --pmx_ik_fold` 那一行本来就是这个形状），`schema`/`operators`/`params`/`values` 一格没动（`mmdm.api/4`、44 算子、197 行参数、13 行 `type=switch` 且 `values` 全空）；**行为**：我自己的 12×12 矩阵（12 条开关参数 × 12 段文本）与 base 逐行 diff = **恰好 30 行**，全部是闸那一句人话（10 条参数 × `maybe`/`True`/空串），`rc` 一个没变（`None` 仍在原地 rc=1）。集成：[RUN] tier=full jobs=8 elapsed=506.2s cases=3022 pass=3022 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125508Z-full-j8.txt`，`[STAGE] name=package ran=1 rc=0`）、[RUN] tier=self-test jobs=8 elapsed=95.5s cases=260 pass=260 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125745Z-self-test-j8.txt`）。

## 验收清单

- [x] 那个类型住在 core 层（所有人依赖的那一层），**不**依赖算子表（依赖方向是算子表 → 类型）；值是枚举而不是裸布尔
- [x] 拼法只写一次（一张表）；解析、写回、那句人话三样都由那张表产出
- [x] 闸在"声明说是开关"时读这个类型；拒词那句人话不再少报（`true`/`false`/`yes`/`no` 都在里面）
- [x] 闸收的集合与今天逐字相同：八个拼法收下，其余按同一条拒词拒掉，码仍是"拒绝"那一档
- [x] 判据：声明为开关的参数收下那八个拼法、拒掉别的；红臂是把那张表改窄一个拼法 ⇒ 红并点名那一段文本
- [x] Python 出口把布尔写成文本那一处改读这个类型（写法只有一处）
- [x] 十一条开关参数的 `--help` 只说"哪一支是默认、两支各是什么意思"，两支一律写 `on`/`off`
- [x] 帮助那一栏与机读出口那一格仍逐算子逐参数同值（既有那条判据全绿）
- [x] 那条"参数的类型位"ADR 加一条补记（开关那一类值本身成了类型）；词汇表加词条
- [x] 产物字节零变化（模型 / 动作 / 动画导出 / 清单全绿）

## Comments

- 2026-10-14 实施（分支 `switch/01-a-switch-is-a-type-in-core`，base `aa3d09cd`）：**改完，验收清单逐条实测**。

  ### 1) 改了哪几处

  | # | 文件 | 改动 |
  |---|---|---|
  | 1 | `src/core/switch.h` / `src/core/switch.cpp`（新增） | `enum class Switch { On, Off }` + **唯一一张** (文本, 值) 拼法表（八行）；解析、写回（`on`/`off`，取表里那个值的第一行）与那句人话三样都由那张表产出。它只 include `<cstddef>` / `<string>`：一个算子层的头文件都不读（依赖方向是算子表 → 类型） |
  | 2 | `src/operators/registry.cpp` | `is_switch()` 删掉、开关那一支改问 `parse_switch()`；`type_expectation(Switch)` 改由 `switch_expectation()` 产出（那句人话因此报全了）；`param_type_name(Switch)` 改由 `switch_type_name()` 产出（仍是 `"switch"`） |
  | 3 | `src/cli/embedded_python.cpp` | 布尔写成文本那一处改读 `switch_canonical_text()`（写法只有一处） |
  | 4 | 七个算子文件、共 11 条开关参数 | 帮助只说"哪一支是默认、两支各是什么意思"，两支一律写 `on`/`off`（`collapse --pmx_ik_fold` 本来就是那个形状，一字未动） |
  | 5 | `tests/test_132_typed_operator_parameters.py` | 两个新家族：声明为开关的每一条参数 × 16 段文本（八个拼法 + 八个该拒的），以及 bool 写回那一处；各自带纯函数层的反证臂 |
  | 6 | `docs/adr/0041-the-operator-layer-is-the-only-execution-unit.md` / `CONTEXT.md` | 补记两条（类型本身 / 不涨号的理由）；词条「开关 (Switch)」 |

  ### 2) 验收读数（原始行）

  - `mise run build` ⇒ rc=0，末行 `[OK] D:\Koracan\source\cpp\mmdm-wt\switch\build\mmdm.exe`。
  - `mise run test -j 4`（快档）⇒ `[RUN] tier=fast jobs=4 elapsed=439.8s cases=2585 pass=2585 fail=0 error=0 skip=0 unknown=0`；结果文件 `build/test-results/20261014T104454Z-fast-j4.txt`。
    **这一跑带了 `MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64`**：本工作树没有 `.dsh/qt`（被 gitignore），全机只有主检出那一份。不带它时 `test_28_gui_screenshot.GuiScreenshotTaskTest.test_bat_writes_the_default_product_without_any_qt_on_path` 红、`rc=3`，理由行是那条任务自己印的 `[FAIL] Qt 6.11.2 / win64_msvc2022_64 not found. Candidates tried, in this order: 1) $MMDM_QT_ROOT -- not set here; <anchor>/.dsh/qt/6.11.2/msvc2022_64 ... (missing)` —— 它在起任何产品进程**之前**就退出，与本次改动无关（改动也不碰路径发现）。它在起任何产品进程**之前**就退出，所以与本次改动无关（改动也不碰路径发现）—— 下一票在本工作树上跑整跑时记得同样带上这个变量。
  - `mise run test --no-build -j 4 --pattern test_132_typed_operator_parameters` ⇒ `[RUN] tier=pattern jobs=1 elapsed=9.6s cases=20 pass=20 fail=0 error=0 skip=0 unknown=0`；结果文件 `build/test-results/20261014T104534Z-pattern-j4.txt`。本模块窗口冷启 **2 / 预算 2**（一条窗口都没加）。
  - 行为不变 ①（闸的判词报全了）：`collapse --model <无此文件> --motion <无此文件> --output <tmp> --pmx_ik_fold maybe`
    改前：`rc=2` + `[FAIL] operator 'collapse': refusing: --pmx_ik_fold must be a switch (on/off, also 1/0) (got 'maybe'); nothing was done`
    改后：`rc=2` + `[FAIL] operator 'collapse': refusing: --pmx_ik_fold must be a switch (on/1/true/yes, or off/0/false/no) (got 'maybe'); nothing was done`
  - 行为不变 ②（闸放行、实现不认 ⇒ 仍红）：`collapse --pmx_ik_fold 1` 改前/改后都 `rc=1` + `[FAIL] --pmx_ik_fold must be 'on' or 'off', got '1'`；`internal_ik --pmx_ik true` 改前/改后都 `rc=1` + `[FAIL] --pmx_ik must be 'on' or 'off', got 'true'`。
  - 行为不变 ③（产物字节）：`bake --model assets/fixtures/single-joint-pendulum.pmx --motion assets/fixtures/single-joint-pendulum.vmd --output-dir <tmp> --start 0 --end 5 --physics on --stamp 0 --profile profiles/stable.json` ⇒ 改前/改后都 `rc=0`，`sha256(.vmd)=01f3a8c9020fa71defc2c2721dbf91230209edbbf55e78f40dd750b3a49865a8`、`sha256(manifest.json)=87f52ab876e182a25b6f9ec8bcc4f69f2426401af571c96941cd787898042a72` **两次相同**。
    `report --write-manifest <out> --stamp 1 --inputs model=<fixture.pmx> --outputs mesh_abc=<abc> --profile profiles/stable.json --end 4`（先 `abc_selftest` 造那颗 abc）⇒ 改前/改后都 `rc=0`；把 `generated_at_utc` 与**我读数器自己的目录名**摘掉之后两份产物逐字节相同（`bytes: 893 893`，`mesh_abc` 那一格的 sha256 两次相同）。摘目录名的理由：两次读数落在不同目录，产物里那张表记的是输出路径。
  - 机读出口（改前/改后同一组）：`--api-json` ⇒ `schema=mmdm.api/4`、`operators=44`、`params=197`、`type=switch` 11 条且 `values` 全空。
  - 帮助（改后）：那 11 行的取值那一栏一律 `on`/`off` 且点名默认那一支，例如 `bake --physics`：`on (default) = run the physics stepper, so the baked motion carries what the physics did; off = drop the stepper, so the baked motion carries the FK/IK pose only`。
  - 自检档（这一票动了 `tests/` 里的一个模块，顺手把测试机器那一半也跑一遍）：`mise run test --tier self-test -j 4` ⇒ `[RUN] tier=self-test jobs=4 elapsed=197.9s cases=260 pass=260 fail=0 error=0 skip=0 unknown=0`；结果文件 `build/test-results/20261014T105113Z-self-test-j4.txt`。
  - **环境红（与本票无关）**：在工作树里跑 `mise run test` 恰好一条红 —— `test_28_gui_screenshot.GuiScreenshotTaskTest.test_bat_writes_the_default_product_without_any_qt_on_path`（判词 `[FAIL] fetch it with: mise run fetch_qt, then point MMDM_QT_ROOT at that prefix`）。原因是那一条用例故意把子进程 PATH 擦成只剩 system32，而工作树里找 Qt 的第一自动候选要走 git ⇒ 擦掉 PATH 后候选表为空；工作树自己的 `.dsh/qt` 下没有 Qt（主检出那一份才有）。回退到 base 也照样红。做法：整跑时显式给 `MMDM_QT_ROOT`（上面两条读数就是这么跑的），不改测试、不改路径逻辑。
  - 判据自读（`[T132]` 行）：`11 switch parameter(s) x 16 text(s) were read at the gate (the type that says 'switch')`；`one bool handed to a switch parameter was written out as {'false': 'off', 'true': 'on'}`。

  ### 3) 反证（把那张表改窄一个拼法；真跑真撤）

  - 改：`src/core/switch.cpp` 删掉 `{"yes", Switch::On}` 一行 ⇒ `mise run build` rc=0 ⇒
    - 裸命令行：`build/mmdm.exe collapse --model <无此文件> --motion <无此文件> --output <tmp> --pmx_ik_fold yes` ⇒ `rc=2` + `[FAIL] operator 'collapse': refusing: --pmx_ik_fold must be a switch (on/1/true, or off/0/false/no) (got 'yes'); nothing was done`（那句人话跟着少报 `yes`）。
    - 判据：`python -m unittest test_132_typed_operator_parameters.TheGateTakesEverySpellingOfASwitchTest` ⇒ `FAILED`、**99 条问题**，头两条逐字：
      `abc_selftest --flip-winding: 'yes' is one of the spellings this type takes, and the gate answered refused/2 (operator 'abc_selftest': refusing: --flip-winding must be a switch (on/1/true, or off/0/false/no) (got 'yes'); nothing was done)`
      `abc_selftest --flip-winding: refusing 'ON' does not report every spelling of this type: it never reports ['yes'] (...)`
  - 撤：把那一行放回原处 ⇒ `mise run build` rc=0 ⇒ 同一条判据 `Ran 3 tests in 0.184s ... OK`；`git status --porcelain` 里那一处不再出现（`src/core/switch.cpp` 又是那八行）。

  ### 4) 与票面不同的地方 / 没做的事

  - **票面说"与『参数类型』那一族放在一起"**：这棵树的 `CONTEXT.md` 里**没有**「参数类型」那一族（全仓 grep `参数类型` 0 命中），所以词条「开关 (Switch)」放在算子/入口那一片（「入口」与「内置脚本」之间），没有另立一族。
  - **多做了半个家族**（同一模块内）：本票真的改了 `src/cli/embedded_python.cpp` 那一处写回（虽然行为不变），所以加了"一个 bool 交给开关参数、算子读回去必须是 `on`/`off`"这一条正控 + 纯函数层的反证臂；不加的话这一行改动没有任何判据看着。
  - 不做（越界 / 下一票）：四条实现里的 `parse_switch` / 两份 `parse_bool` / `parse_bool_text` / `is_true` 一个字没动；保留字 `None` 的放行语义没动；`mmdm.api/4` 号与出口格子没动；`--pmx_ik_fold` / `--pmx_ik` 仍比闸窄（仍 rc=1）。
  - 看到但没碰（另一处布尔→文本）：`src/gui/control_port.cpp` 把 JSON 的 `true`/`false` 直接写成文本 `"true"`/`"false"` —— 那是端口收的**拼法**、不是规范文本，也不在票面点名的那几处里。

