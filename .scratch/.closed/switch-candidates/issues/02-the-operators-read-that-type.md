# 02: 算子侧改读那个类型；两条窄的与类型同宽；保留字归"没点名"

**What to build:** 上一票把类型放进来了，而四条实现里那几份同文的拼法 helper、以及那条自写的真假判定，今天还各自解析一遍 —— 于是"闸放行的"与"实现读得懂的"可以不是一个结论。这一票把它们全部删掉、改读那个类型：门与实现从此是同一个函数。随之三处变化：① 两条只认 `on`/`off` 的参数与类型同宽（闸放行的每一个拼法都收下，不再在执行期失败）；② 保留字 `None` 归"这一格没点名"，走各自的默认值（不再是一次执行期失败）；③ 那条自写的真假判定消失（它今天只把四个拼法读成真、其余静默当假，连拒词都没有）。

算子自己的语义一个字不改（默认值是哪一支、两支各做什么、产物字节）；每一次行为变化在票面里逐条记（输入、改前、改后、依据），因为参数与退出码都是兼容性承诺。

**Blocked by:** 01

**Status:** landed（落地：main `df25c4cd`，集成后 main = `f77ac1c0`，一笔 —— 分支 `switch/02-the-operators-read-that-type`；实施读数见文末 ## Comments）。tech lead 复核（独立于它的自测）——**退回一处并补做**：`src/core/flag_scope.cpp` 的 `is_explicitly_off()` 是那张表的**第七处**抄本（规格只数到六处），它决定 `bake --physics <值>` 与 `--substeps`/`--preroll` 同给时那几个参数会不会被静默丢掉 —— 留一份抄本就会漂（表里多一个拼法而抄本没跟上 ⇒ 那几个参数被静默丢掉）。补做后它读类型，并加了一条**期望值从出口读**的判据（闸那句人话里两支都写着），反证（少一个拼法）红并点名 `false`/`no`。**行为**：我的矩阵与票 01 之后那份逐行 diff = **恰好 19 行**（两条窄的六个拼法 + `None` 被收下，判词往后挪一格、`rc` 仍是 1；六条声明为开关的参数上 `None` 走默认），`--bones` 与闸那一侧逐字不变。集成：[RUN] tier=full jobs=8 elapsed=506.2s cases=3022 pass=3022 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125508Z-full-j8.txt`，`[STAGE] name=package ran=1 rc=0`）、[RUN] tier=self-test jobs=8 elapsed=95.5s cases=260 pass=260 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125745Z-self-test-j8.txt`）。

## 验收清单

- [x] 四条实现里的拼法 helper 与那条自写的真假判定全部删掉，只剩对那个类型的调用
- [x] 那两条只认 `on`/`off` 的参数收下闸放行的每一个拼法（实测：以前落在执行期失败的那几个输入现在收下），逐条记进票面
- [x] 保留字 `None` 在这些参数上走各自的默认值（实测逐条记进票面）
- [x] 算子自己的语义不变：默认值、两支各做什么、产物字节一个都不动（bytewall 全绿）
- [x] 判据：一个声明为开关的参数，同一段文本在四条前端上得到同一个结论（收下 / 拒绝 + 码 + 拒词点名的参数与类型）
- [x] 要动的既有判据重锚：那条钉着"某条实现只与 `off` 比较"的**源码**读法删掉（它钉的正是这一票要删的东西），它的行为半边改成"非法取值被拒 + 非零码"
- [x] 三条只报判词前缀的闸判据不必动（改后仍匹配）
- [x] 反证：把某条实现改回它自己那一份解析（或让它只认一种拼法）⇒ 红并点名那条参数
- [x] 产物字节零变化

## Comments

- 2026-10-14 实施（分支 `switch/02-the-operators-read-that-type`，base `3b71251d`）：**改完，验收清单逐条实测**。

  ### 1) 改了哪几处

  | # | 文件 | 改动 |
  |---|---|---|
  | 1 | `src/core/switch.h` / `src/core/switch.cpp` | **加**两样：`reserved_none_text()`（全仓"这一格没点名"的那一个字 `None`）与 `parse_switch_or_default(text, fallback, out)`（缺席 / 空串 / `None` ⇒ 给调用点那一支默认值；读不出来的文本返回 false）。那张表、`parse_switch`、写回与那句人话**一字未动** |
  | 2 | `src/operators/registry.cpp` | `is_reserved_none()` 改读 `reserved_none_text()`（那个字因此只有一处）；**闸收的集合一个字没改** |
  | 3 | `src/bake/bake_operator.cpp` | 删掉自己那份 `parse_switch`；`--physics` / `--stamp` 改读类型（默认值 On / Off 由调用点给） |
  | 4 | `src/eval/eval_probe_operator.cpp` | 删掉自己的 `parse_bool`；`--corrupt_rest` 改读类型 |
  | 5 | `src/physics/physics_probe_operator.cpp` | 删掉自己的 `parse_bool`；`--corrupt_rest` / `--corrupt_nan` 改读类型（带"没点名 ⇒ 默认"）；**`--bones` 那一个调用点改调类型里"裸"的那一问**（它在声明里今天还是整数 —— 见第 2 条（c）） |
  | 6 | `src/report/report_operator.cpp` | 删掉 `parse_bool_text`（那一份把**空串读成真**）；`--stamp`（三处）/ `--require-h2` / `--absolute-speed` 改读类型 |
  | 7 | `src/export/abc_selftest_operator.cpp` | 删掉 `is_true`（只把四个拼法读成真、别的静默当假）；`--flip-winding` 改读类型 |
  | 8 | `src/eval/collapse_operator.cpp` | `--pmx_ik_fold` 与类型同宽（不再只收 `on`/`off`、不再自己 trim）；日志那一格改报类型的**规范文本** |
  | 9 | `src/eval/internal_ik_operator.cpp` | `--pmx_ik` 与类型同宽；答案 JSON 与日志那一格改报类型的**规范文本**；`if (pmx_ik == "off")` 那次文本比较改成判那个值 |
  | 10 | `tests/test_132_typed_operator_parameters.py` | 加一族：一条声明为开关的参数 × 三段文本（`1` / `None` / `maybe`）× 四条前端（收下 = 码 0 且没有一句拒绝；拒绝 = 码 2 且那一句点名参数与那一类值）+ 两条纯函数层反证臂。窗口那一族喂进**原来那两笔冷启**（没有第三个窗口进程） |
  | 11 | `tests/test_30_internal_ik.py` | 删掉钉着源码文本 `if (pmx_ik == "off")` 的那条读法；它的行为半边补成"非法取值由闸拒成 rc=2 并点名参数"，另加一条"别的拼法收下、报出来的还是 `on`/`off`" |
  | 12 | `src/core/flag_scope.cpp` | `is_explicitly_off()`（拿开关当 off 名单的那一处抄本）改读那个类型：`parse_switch(text, &value) && value == Switch::Off`。**复核后补做** —— 见第 7 节 |
  | 13 | `tests/test_flag_scope_sinks_into_operators.py` | 加一族 `TheOffHalfOfASwitchComesFromTheTypeTest`（+4 条）：off 那一半的拼法从**出口**读、逐个配 `--substeps 2` 真跑一次 |

  （`src/core/switch.*` 只加不减：那张表、八行拼法、`parse_switch`、`switch_canonical_text`、`switch_expectation` 逐字未动 ⇒ 闸收的集合与写回逐字未动。）

  ### 2) 行为变化逐条（输入 / 改前 / 改后 / 依据）

  器械：`python D:/Koracan/source/cpp/mikumikudream/.dsh/tmp/frozen/matrix.py build/mmdm.exe`（12 条开关参数 × 12 个输入 = 156 行），与冻的改前基线 `matrix-after-01.txt` 逐行 diff：**19 行不同、137 行逐字相同**。三组：

  **(a) 两条比闸窄的参数收下闸放行的每一个拼法（13 行）** —— 依据：实现改读那个类型，"闸放行的"与"实现读得懂的"从此是同一个函数。这 13 行的 `rc` 都还是 1（它们都还没读到模型 / 还没走到那一步），变的是**那一行判词**：实现自己那句"必须是 'on' 或 'off'"不见了，失败往后挪了一格 —— 也就是这两段文本真的被收下了：

  ```diff
  === collapse --pmx_ik_fold
  '1'    rc=1  [FAIL] --pmx_ik_fold must be 'on' or 'off', got '1'      →  rc=1  [FAIL] cannot read model 'missing.pmx': file not found: missing.pmx
  '0'    rc=1  [FAIL] --pmx_ik_fold must be 'on' or 'off', got '0'      →  同上
  'true' rc=1  [FAIL] --pmx_ik_fold must be 'on' or 'off', got 'true'   →  同上
  'false'rc=1  [FAIL] --pmx_ik_fold must be 'on' or 'off', got 'false'  →  同上
  'yes'  rc=1  [FAIL] --pmx_ik_fold must be 'on' or 'off', got 'yes'    →  同上
  'no'   rc=1  [FAIL] --pmx_ik_fold must be 'on' or 'off', got 'no'     →  同上
  === internal_ik --pmx_ik
  '1'    rc=1  [FAIL] --pmx_ik must be 'on' or 'off', got '1'           →  rc=1  [FAIL] give exactly one of --goal <x,y,z> and --goal-bone <bone> (neither was given)
  '0'    rc=1  [FAIL] --pmx_ik must be 'on' or 'off', got '0'           →  同上
  'true' rc=1  [FAIL] --pmx_ik must be 'on' or 'off', got 'true'        →  同上
  'false'rc=1  [FAIL] --pmx_ik must be 'on' or 'off', got 'false'       →  同上
  'yes'  rc=1  [FAIL] --pmx_ik must be 'on' or 'off', got 'yes'         →  同上
  'no'   rc=1  [FAIL] --pmx_ik must be 'on' or 'off', got 'no'          →  同上
  ```

  **(b) 保留字 `None` 归"这一格没点名"（6 行）** —— 依据：`parse_switch_or_default` 把"缺席 / 空串 / `None`"当同一条规矩，走调用点给的默认值；这条规矩只有 core 那一处实现（四个实现各写一份是不许的）：

  ```diff
  === collapse --pmx_ik_fold
  'None' rc=1  [FAIL] --pmx_ik_fold must be 'on' or 'off', got 'None'  →  rc=1  [FAIL] cannot read model 'missing.pmx': file not found: missing.pmx
  === internal_ik --pmx_ik
  'None' rc=1  [FAIL] --pmx_ik must be 'on' or 'off', got 'None'       →  rc=1  [FAIL] give exactly one of --goal <x,y,z> and --goal-bone <bone> (neither was given)
  === physics_probe --corrupt_rest
  'None' rc=1  [FAIL] --corrupt-rest must be 1/0, got: None            →  rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  === physics_probe --corrupt_nan
  'None' rc=1  [FAIL] --corrupt_nan must be 1/0, got: None             →  rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  === eval_probe --corrupt_rest
  'None' rc=1  [FAIL] --corrupt_rest must be 1/0                      →  rc=1  [FAIL] cannot read model 'missing.pmx': file not found: missing.pmx
  === bake --physics
  'None' rc=1  [FAIL] --physics expects on/off (or 1/0), got 'None'    →  rc=1  [FAIL] cannot read model 'missing.pmx': file not found: missing.pmx
  === bake --stamp
  'None' rc=1  [FAIL] --stamp expects 0 or 1, got 'None'               →  rc=1  [FAIL] cannot read model 'missing.pmx': file not found: missing.pmx
  ```

  **(c) 没有变化的那几处（要写清，因为票面钉着它们）**：
  - `physics_probe --bones`：`'None' rc=1 [FAIL] --bones must be 1/0, got: None` **改前改后逐字节相同**（矩阵第 36 行）。依据：这条参数今天在声明里是**整数**（票 03 才改回开关），所以这个调用点走的是那个类型里**裸**的那一问（`parse_switch`），**不走**"没点名 ⇒ 默认"那个口子 —— 票面第 2 条要求正是这个。
  - `report --stamp` / `--require-h2` / `--absolute-speed` 与 `abc_selftest --flip-winding` 的 `None`：矩阵里那几行本来就先撞在别处（读不到清单 / 缺 `--expected-file`），所以改前改后**逐字节相同**；实现那一侧的规矩换了，但那四格在四条前端上观测不到差别。
  - 空串：闸先把它拒成 `rc=2`（矩阵里 12 条的 `''`），所以"缺席 / 空串是同一条规矩"在四条前端上**不可观测**；它对实现侧（内部调用）才有意义，是这一条规矩的一部分。
  - 其余 11 行（`maybe` / `True` / 两条窄参数以外的八个拼法）逐字不变。

  ### 3) 产物字节（改前 / 改后逐位相同）

  器械：`build/byte-check.py <tag>`（bake 用 test_06 那对既有资产；collapse 用 test_10 的 `single_frame_pipeline` 那道菜：`fk_to_ik` 建图 + `ik_takeover --frame 12 --goal 0.8,0.45,0` 接管一帧 —— 没有接管帧时 `on`/`off` 两份产物本来就逐字节相同，那面墙判不了东西）。

  | 产物 | 改前 sha256 | 改后 sha256 |
  |---|---|---|
  | `bake --physics on --stamp 0` / manifest.json | `317dee3b8ede0c6684cde93e72f3ed40d4b5eb6ac8cc6d1ad743873dbb57da5e` | 同 |
  | `bake --physics on --stamp 0` / *.vmd | `6f407edd1485cfbbf18f6f353d2c130d29122480b2df795705a09473ee59066c` | 同 |
  | `bake --physics off --stamp 0` / manifest.json | `705e8cd51d7c724bbf9f2abfdf85fd65ff4e54b10ba5d8889c805f4de9fdd2a7` | 同 |
  | `bake --physics off --stamp 0` / *.vmd | `19889fa69dc24b372edf11d0e4e4cfb15449b8398b9a68470aa821a219dcaad0` | 同 |
  | `collapse --pmx_ik_fold on` | `3af5b276eccbe94b459832ea0b6b200a5260d2d56121d8aae40b1c09fffb8bbd` | 同 |
  | `collapse --pmx_ik_fold off` | `bd923b6c8c3fb8053bf19ad9167d7cb53b32ba7f828a5a32c75df2854527c666` | 同 |
  | `collapse --pmx_ik_fold 1` | `rc=1` + `[FAIL] --pmx_ik_fold must be 'on' or 'off', got '1'`，**没有产物** | `rc=0`，产物 `3af5b276…`（= `on` 那一份，逐位相同） |
  | `collapse --pmx_ik_fold None` | `rc=1` + `[FAIL] --pmx_ik_fold must be 'on' or 'off', got 'None'`，**没有产物** | `rc=0`，产物 `3af5b276…`（= `on` 那一份，逐位相同） |

  改前那一列出自"把这一票的改动 `git stash` 掉再构建"（那时 `build/mmdm.exe` 的 sha256 是 `fe06c1b901e3994cff4805a6171e255ab773b2e147ae629ddab68034cd27f63f`），改后出自本提交的构建（`570df5631891678e836e1371295fb52d230d8e181db6dd20abcc6089a68770b7`）；改后前后两次构建（stash 之前 / 之后各一次）产物逐位相同。

  ### 4) 判据读数（原始行）

  - `mise run build` ⇒ rc=0，末行 `[OK] D:\Koracan\source\cpp\mmdm-wt\switch\build\mmdm.exe`。
  - `mise run test -j 4`（快档）⇒ `[RUN] tier=fast jobs=4 elapsed=441.8s cases=2590 pass=2590 fail=0 error=0 skip=0 unknown=0`；结果文件 `build/test-results/20261014T113757Z-fast-j4.txt`。
    **这一跑带了 `MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64`（而且必须是真 export：这个 shell 里 `set VAR=...` 不给子进程）**：不带它时 `test_28_gui_screenshot.GuiScreenshotTaskTest.test_bat_writes_the_default_product_without_any_qt_on_path` 红（rc=3），理由行是那条任务自己印的 `[FAIL] Qt 6.11.2 / win64_msvc2022_64 not found … 1) $MMDM_QT_ROOT -- not set here …` —— 它在起任何产品进程**之前**就退出，判的是"打包的 .bat 自己找得到 Qt 吗"，与本次改动无关（**环境红，与本票无关**，另一条票在修）。隔离复跑（单条用例）确认：不带变量红、带上 green。
  - 四条 pattern（`--no-build -j 4`，各自一次）：
    - `--pattern test_132_typed_operator_parameters` ⇒ `[RUN] tier=pattern jobs=1 elapsed=10.1s cases=23 pass=23 fail=0 error=0 skip=0 unknown=0`（`build/test-results/20261014T113822Z-pattern-j4.txt`）
    - `--pattern test_30_internal_ik` ⇒ `[RUN] tier=pattern jobs=1 elapsed=3.0s cases=20 pass=20 fail=0 error=0 skip=0 unknown=0`（`…113830Z-pattern-j4.txt`）
    - `--pattern test_78_physics_fences` ⇒ `[RUN] tier=pattern jobs=1 elapsed=11.0s cases=38 pass=38 fail=0 error=0 skip=0 unknown=0`（`…113847Z-pattern-j4.txt`）—— `--bones` 那条钉着的判据仍绿
    - `--pattern test_06_bake` ⇒ `[RUN] tier=pattern jobs=1 elapsed=5.2s cases=14 pass=14 fail=0 error=0 skip=0 unknown=0`（`…113858Z-pattern-j4.txt`）
  - 既有那三条只报判词前缀的闸判据一个字没动，改后仍绿：`--pattern test_10_whole_motion_fold` ⇒ `[RUN] tier=pattern jobs=1 elapsed=10.1s cases=26 pass=26 fail=0 error=0 skip=0 unknown=0`（`…113913Z-pattern-j4.txt`）；`--pattern test_08_h2` ⇒ `[RUN] tier=pattern jobs=1 elapsed=4.5s cases=23 pass=23 fail=0 error=0 skip=0 unknown=0`（`…113924Z-pattern-j4.txt`）。
  - 判据自读（`[T132]` 那一行，逐字）：
    ```
    [T132] one switch value (collapse --pmx_ik_fold) x ['1', 'None', 'maybe'] at four front ends: {'cli': {'1': (0, ''), 'None': (0, ''), 'maybe': (2, "operator 'collapse': refusing: --pmx_ik_fold must be a switc")}, 'port': {'1': (0, ''), 'None': (0, ''), 'maybe': (2, "operator 'collapse': refusing: --pmx_ik_fold must be a switc")}, 'python-export': {'1': (0, ''), 'None': (0, ''), 'maybe': (2, "operator 'collapse': refusing: --pmx_ik_fold must be a switc")}, 'window-script': {'1': (0, ''), 'None': (0, ''), 'maybe': (2, "operator 'collapse': refusing: --pmx_ik_fold must be a switc")}}
    ```
    （两条"该收下"的三段读数在四条前端上都是 `(0, '')`：跑完、没有一句拒绝；"该拒"那一段是四条前端同一个码 2、同一句、点名 `--pmx_ik_fold` 与 `switch`。）

  - **复核后补做的第七处（第 7 节）那一轮**（同一笔提交）：`mise run build` rc=0（`build/mmdm.exe` 的 sha256 = `707da8f84f475905af5bb61df2e3f0272fb4e8ff6c057cbaa978a6abf0b0340c`）；快档 ⇒ `[RUN] tier=fast jobs=4 elapsed=439.0s cases=2594 pass=2594 fail=0 error=0 skip=0 unknown=0`（`build/test-results/20261014T115648Z-fast-j4.txt`）；pattern 四条：`--pattern test_flag_scope_sinks_into_operators` ⇒ `[RUN] tier=pattern jobs=1 elapsed=3.9s cases=25 pass=25 fail=0 error=0 skip=0 unknown=0`（`…114809Z-pattern-j4.txt`）、`--pattern test_129_one_name_two_paths` ⇒ `cases=26 pass=26`（`…114819Z`）、`--pattern test_06_bake` ⇒ `cases=14 pass=14`（`…114828Z`）、`--pattern test_132_typed_operator_parameters` ⇒ `cases=23 pass=23`（`…114841Z`）。
  ### 5) 反证（把某条实现改回它自己那一份解析；真跑真撤）

  - 改：`git checkout 3b71251d -- src/eval/collapse_operator.cpp`（这条实现回到"只认它自己那两种拼法"：`if (pmx_ik_fold != "on" && pmx_ik_fold != "off")`）⇒ `mise run build` rc=0 ⇒ `mise run test --no-build -j 4 --pattern test_132_typed_operator_parameters` ⇒
    ```
    [RESULT] passed 21, failed 2, errored 0, skipped 0, unknown 0
    [FAIL] test_132_typed_operator_parameters.TheFourFrontEndsAgreeOnOneIllShapedValueTest.test_a_switch_value_gets_one_conclusion_at_the_four_front_ends: --pmx_ik_fold 'None' is one of the spellings this type takes, so every front end has to take it and the run has to reach its end (code 0, no refusal at all); they answered 1 with "--pmx_ik_fold must be 'on' or 'off', got 'None'"
    [FAIL] test_132_typed_operator_parameters.TheFourFrontEndsAgreeOnOneIllShapedValueTest.test_letting_the_implementation_judge_the_spelling_turns_it_red: the positive control is not green => this counter-evidence proves nothing
    ```
    同一份 traceback 里两根臂都点了那条参数与那两段文本（逐字）：
    ```
    --pmx_ik_fold '1' is one of the spellings this type takes, so every front end has to take it and the run has to reach its end (code 0, no refusal at all); they answered 1 with "--pmx_ik_fold must be 'on' or 'off', got '1'"
    the four front ends give different sentences for '1': {'cli': "--pmx_ik_fold must be 'on' or 'off', got '1'", 'port': '', 'python-export': "operator 'collapse' failed (1 log lines)", 'window-script': "operator 'collapse' failed (1 log lines)"}
    ```
    （结果文件 `build/test-results/20261014T111713Z-pattern-j4.txt`。第二根臂红说明这一族的**正控**真的在判那些读数；红状态下四条前端的**码**是一致的 1 —— 那一跑走的是"跑了但判定否"那一档，不是拒绝。）
  - 撤：`cp build/collapse_operator.cpp.keep src/eval/collapse_operator.cpp` ⇒
    ```
    e1fba7350c91e79e8e775ddfb804f8ce74601eb0f94f9393c3bfcdb74a0fcc38 *src/eval/collapse_operator.cpp
    e1fba7350c91e79e8e775ddfb804f8ce74601eb0f94f9393c3bfcdb74a0fcc38 *build/collapse_operator.cpp.keep
    ```
    ⇒ `mise run build` rc=0，`build/mmdm.exe` 的 sha256 又回到 `570df563…` ⇒ 同一条判据 `[RESULT] passed 23, failed 0, errored 0, skipped 0, unknown 0`（结果文件 `build/test-results/20261014T111832Z-pattern-j4.txt`）；`git status --porcelain` 里那一处不再多出来（`M` 的仍是本票那 12 个文件）。

  ### 6) 与票面不同的地方 / 没做的事

  - **没有加窗口进程**：那一族四条前端的读数喂进原来那两笔（那台离屏端口的 `run_operator` + 那一段 `mmdm_gui python --script` 脚本：脚本先跑开关那三格、最后那一次照旧不接住），所以 `WINDOW_COLD_START_BUDGETS` 里 `test_132` 那笔 `2` 不动，也没改 `tests/run_all_collect.py`（它不在本票边界内）。那一笔的"理由"那句因此一字未改 —— 它说的两笔仍然是那两笔。
  - **这七个算子里带开关参数的都是 execute-only**（没有 `op.invoke`）⇒ 四条前端里"窗口与探针"那一面走的是它自己 `python --script` 入口里的 **execute**（没有第二个入口可走）；票面要求的四条前端照这个读。
  - **规格说拼法这份事实写在"六处"，实测是七处**：`src/core/flag_scope.cpp` 的 `is_explicitly_off()` 也抄了同一张表的 `off` 那一半（`0`/`off`/`false`/`no`），而且用的正是同一条参数（`bake --physics`）。它**不在票面那份清单里**（票面点名的是四条实现的 helper + `is_true`）。**复核指出这一处不能留，所以补做了**：它判的是一件**有后果**的事（`--physics` 与 `--substeps`/`--preroll`/`--gravity` 同时给时那几个参数会不会静默失效），风险是**漂移**而不是"更窄" —— 见第 7 节。
  - 三条只报判词前缀的闸判据（`test_06_bake.py:500`、`test_08_h2.py:309`、`test_10_whole_motion_fold.py:498`）一个字没动，改后仍匹配（它们的输入是 `maybe`，落在闸上）。
  - `tests/test_78_physics_fences.py` 一个字没动（那条 `("--bones", "2", 1, "--bones must be 1/0")` 改后仍绿：`2` 读不出那个类型，走的是 `--bones` 那个"裸"的调用点）。

  ### 7) 第七处：flag_scope 的抄本（复核后补做，同一笔提交）

  **为什么不能留**（复核给的依据）：`src/core/flag_scope.cpp` 的 `is_explicitly_off()` 抄的是同一张表的 `off` 那一半（`"0" || "off" || "false" || "no"`），而它判的是一件**有后果**的事 —— `bake --physics <值>` 与 `--substeps` / `--preroll` / `--gravity` 同时给时，那几个参数会不会**静默失效**（失效必须具名拒绝，理由写在它自己那段注释里）。风险不是"这份抄本更窄"，是**漂移**：表里多一个拼法（或改一个）而抄本没跟上 ⇒ `bake --physics <那个新拼法> --substeps 4` 会过闸、按 physics off 跑、把 `--substeps` 静默丢掉 —— 正是那条拒绝存在的理由。这一票整件事就是"拼法只有一份"，所以第七处一起走进类型。

  **改**：`is_explicitly_off(text)` 现在是 `parse_switch(text, &value) && value == Switch::Off`（`#include "core/switch.h"`，就在同一个 `src/core` 里）。收的集合逐字不变：`0`/`off`/`false`/`no` 仍是 off；`on`/`1`/`true`/`yes` 仍不是 off；读不出来的文本（含"这一格没点名"的那个字）仍不是 off ⇒ `bake --physics None --substeps 4` 照旧**不**被这条拒绝拦下（`None` 是"没点名 ⇒ 默认 on"）。注释里写清"表里多一个拼法必须经同一处到达这里"，且不写票号（`tests/test_71` 的纪律）。

  **判据**（`tests/test_flag_scope_sinks_into_operators.py` 加一族 `TheOffHalfOfASwitchComesFromTheTypeTest`，+4 条）：off 那一半的拼法**不许由这条判据自己手抄一份名单** —— 期望值从**出口**读：一次真的 `bake --physics maybe --substeps 1` 取闸那句人话（`--physics must be a switch (on/1/true/yes, or off/0/false/no)`），把两支拆出来，再逐个真的跑一次 `bake --physics <拼法> --substeps 2`：off 那一支每一条都必须由**这条规则**拒掉（rc=2、点名 `--substeps` 与 `--physics`、且不是闸那一句），on 那一支每一条都必须照旧跑完（rc=0）。另有一根纯函数层反证臂（把某一段 off 拼法读成"跑完了" ⇒ 红并点名它）。判据自读（逐字）：
  ```
  [T06-SCOPE] the exit reports this type as on=['on', '1', 'true', 'yes'] off=['off', '0', 'false', 'no']; one bake each with --substeps 2 gave {'0': 2, '1': 0, 'false': 2, 'no': 2, 'off': 2, 'on': 0, 'true': 0, 'yes': 0}
  ```

  **行为不变（直接探针；改前 vs 改后逐字相同）**：`build/probe-scope.py <tag>` 跑 `bake --model assets/fixtures/single-body-drop.pmx --output-dir <tmp> --profile profiles/stable.json --end 5 --physics <值>`，配 / 不配 `--substeps 2`。改前那一版 exe 由 `git stash push -- src/core/flag_scope.cpp` 再构建得到，`diff -u build/probe-scope/before.txt build/probe-scope/after.txt` ⇒ **DIFF_RC=0**。原始 20 行（改后那一份；改前那一份逐字相同）：
  ```
    --physics 1      substeps=-  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics 1      substeps=2  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics 0      substeps=-  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics off)
    --physics 0      substeps=2  rc=2  [FAIL] bake: refusing to run because these flags would have no effect here, and the green exit code would then be read as a verdict that was never jud
    --physics on     substeps=-  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics on     substeps=2  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics off    substeps=-  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics off)
    --physics off    substeps=2  rc=2  [FAIL] bake: refusing to run because these flags would have no effect here, and the green exit code would then be read as a verdict that was never jud
    --physics true   substeps=-  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics true   substeps=2  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics false  substeps=-  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics off)
    --physics false  substeps=2  rc=2  [FAIL] bake: refusing to run because these flags would have no effect here, and the green exit code would then be read as a verdict that was never jud
    --physics yes    substeps=-  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics yes    substeps=2  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics no     substeps=-  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics off)
    --physics no     substeps=2  rc=2  [FAIL] bake: refusing to run because these flags would have no effect here, and the green exit code would then be read as a verdict that was never jud
    --physics None   substeps=-  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics None   substeps=2  rc=0  [OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v2, 2 substep(s), physics on)
    --physics maybe  substeps=-  rc=2  [FAIL] operator 'bake': refusing: --physics must be a switch (on/1/true/yes, or off/0/false/no) (got 'maybe'); nothing was done
    --physics maybe  substeps=2  rc=2  [FAIL] operator 'bake': refusing: --physics must be a switch (on/1/true/yes, or off/0/false/no) (got 'maybe'); nothing was done
  ```
  （`--substeps 2` 是这套资产的合法值：profile stable v2 本身就是 2。要点：`0`/`off`/`false`/`no` 配 `--substeps 2` 都是 rc=2 那一条具名拒绝；`1`/`on`/`true`/`yes`/`None` 配 `--substeps 2` 都 rc=0（`None` 是"没点名 ⇒ 默认 on"，改前改后一样）；`maybe` 两条都是闸那一句 rc=2。）

  **反证（真跑真撤）**：把 `is_explicitly_off()` 退回成少两个拼法的抄本（`return text == "0" || text == "off";`）⇒ `mise run build` rc=0 ⇒ `mise run test --no-build -j 4 --pattern test_flag_scope_sinks_into_operators` ⇒ `[RESULT] passed 23, failed 2`（结果文件 `build/test-results/20261014T114703Z-pattern-j4.txt`），两条红逐字点名两个漏掉的拼法：
  ```
  --physics 'false' with --substeps 2 answered rc=0 instead of being refused with 2: that run takes no substep at all, so --substeps was dropped silently (…)
  --physics 'no' with --substeps 2 answered rc=0 instead of being refused with 2: that run takes no substep at all, so --substeps was dropped silently (…)
  ```
  另一条红是纯函数那一族的正控（`the positive control is not green => this counter-evidence proves nothing`）。撤：`cp build/flag_scope.cpp.keep src/core/flag_scope.cpp` ⇒ 两份 sha256 都是 `046d8137ed7dcc2b5cc66b248037c8fa4fdc38ae76dc53999c1806da3a7ea9d5` ⇒ `mise run build` rc=0 ⇒ `build/mmdm.exe` 回到 `707da8f8…` ⇒ 同一族 `[RESULT] passed 25, failed 0, errored 0, skipped 0, unknown 0`；`git status --porcelain` 里只有本票那两个改动文件（`M src/core/flag_scope.cpp`、`M tests/test_flag_scope_sinks_into_operators.py`），反证那一处不再多出来。

