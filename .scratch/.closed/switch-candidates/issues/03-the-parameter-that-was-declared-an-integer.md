# 03: 声明写错类型的那条参数改回开关

**What to build:** 有一条参数是个开关，却声明成整数。今天它的非法取值过了闸、然后在实现里被拒成**执行期失败**（码是"判定否"那一档，判词是"必须是 1/0"），而同一个输入在该家族其余参数上落在闸上（码是"拒绝"那一档）。这一票把它的声明改回开关：非法取值从此落在闸上、判词是闸那一句并点名那一段文本；"被谁拒、报哪个码"与该家族其余参数一致。这是这一票里**唯一**挪动退出码家族边界的一处，票面与提交信息如实记。

**Blocked by:** 01

**Status:** landed（落地：main `32658938`，集成后 main = `f77ac1c0`，一笔 —— 分支 `switch/03-the-parameter-that-was-declared-an-integer`；实施读数见文末 ## Comments）。tech lead 复核（独立于它的自测）——矩阵与票 02 之后那份逐行 diff = **恰好 10 行，全在 `physics_probe --bones` 那一节**：`on/off/true/false/yes/no` 六格从「闸按不是整数拒」变成被收下（`rc` 2→1，往后走一格）、`None` 走默认、`maybe`/`True`/空串**码仍是 2** 只换判词；其余 146 行逐字不变；`--api-json` 两行 `bones` 都是 `switch` 且 `values` 空，出口仍是 `mmdm.api/4`。**既有事实（它发现、我也量到）**：`physics_probe` 的声明表里 `bones` 写了两遍（出口 197 行参数 / 196 个（算子,参数）；包内文档 189 行 / 188 个名字）；本票两处都改成开关、**没有去重**（去重会动机读出口与包内文档的字节，是另一件事）。集成：[RUN] tier=full jobs=8 elapsed=506.2s cases=3022 pass=3022 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125508Z-full-j8.txt`，`[STAGE] name=package ran=1 rc=0`）、[RUN] tier=self-test jobs=8 elapsed=95.5s cases=260 pass=260 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125745Z-self-test-j8.txt`）。

## 验收清单

- [x] 那条参数的声明改成开关；`--help` 与机读出口那一格跟着报新类型（帮助那一栏与出口那一格仍逐算子逐参数同值）
- [x] 它的非法取值落在闸上：码是"拒绝"那一档，判词是闸那一句并点名那一段文本
- [x] 它的合法取值（开关那八个拼法）照旧工作，产物字节零变化
- [x] 钉着"过闸后被实现拒成 1"的那条既有判据重锚到新形状（码 + 闸判词），并保留它的行为半边
- [x] 票面如实记这一处从执行期挪到解析期（码 1 → 2）；退出码那两个家族本身不动（那笔旧账不在这张票里统一）
- [x] 它那两句 help 里只写"哪一支是默认、两支各是什么意思"，不再自己写一遍拼法

## Comments

- 2026-10-14 实施（分支 `switch/03-the-parameter-that-was-declared-an-integer`，base `678fca01`）：**改完，验收清单逐条实测**。

  ### 1) 改了哪几处

  | # | 文件 | 改动 |
  |---|---|---|
  | 1 | `src/physics/physics_probe_operator.cpp` | `physics_probe --bones` 的**两处**声明（约 :689 与 :701，两行逐字相同）`ParamType::Integer` → `ParamType::Switch`，help 改成只写"哪一支是默认 + 两支各是什么意思"（两支一律写 `on`/`off`） |
  | 2 | 同上 | 实现里那个调用点（约 :764）改走家族其余参数**同一个口子** `parse_switch_or_default`（缺席 / 空串 / 保留字 `None` ⇒ 默认那一支 = `on`）；那两句 rc=1 的自写拒词**消失**（读不出来的文本够不着这里：形状那一关排在分路之前、问的是**同一个函数**，它已经报了闸那一句、rc=2） |
  | 3 | `tests/test_78_physics_fences.py` | 那条既有判据重锚：`("--bones", "2", 1, "--bones must be 1/0")` → `("--bones", "2", 2, "--bones must be a switch (on/1/true/yes, or off/0/false/no)")`（从**意思**那族挪到**形状**那族），行为半边（一个不可能的取值必须被具名拒绝 + 非零码）保留；docstring 两族的例子跟着说准（`--sample_every x` 与 `--bones 2` 住形状那族，`--sample_every 0` / `-2` / `--frames -1` 住意思那族）。同一族里 `--sample_every` / `--frames` 那四条**一个字没动** |

  （`src/core/switch.h` / `src/core/switch.cpp` / `src/operators/registry.cpp` / 其余算子**一个字没动**：这一票只是让一条参数的**声明**回到它真实的类型 —— 闸收的集合与那句人话本来就是那个类型给的。）

  ### 2) 这一处从执行期挪到解析期（码 1 → 2）—— 本票唯一挪动家族边界的一处

  - 改前：`--bones 2` **过了闸**（声明是 integer，`2` 是个整数），在实现里被那句自写拒词拒掉 ⇒ rc=1（"跑了但判定否"那一档）。
  - 改后：`--bones 2` 落在**闸**上 ⇒ rc=2（"拒绝"那一档），判词是闸那一句并点名 `--bones` 与它那一类值。
  - 依据：ADR-0007 的补记 —— 同一个越权的东西在所有入口给出**同一个结论**；参数的类型位是承诺的一部分。退出码那两个家族本身**不动**（那笔旧账不在这张票里统一），别的参数一个都不动。
  - 逐条读数见第 4 节（矩阵 10 行）。

  ### 3) 那两句 help（两处声明同改）

  - 改前：`include per-frame bone poses in the dump (1/0, default 1)` —— 自己写了一遍拼法，（两支各是什么）也没说清。
  - 改后：`on (default) = the per-frame dump carries the bone poses too; off = it carries the rigid bodies only` —— 只说"哪一支是默认 + 两支各是什么意思"，两支一律写 `on`/`off`，取值那一栏不再抄拼法。

  ### 4) 行为矩阵（12 条开关参数 × 12 个输入 = 156 行）

  器械：`python D:/Koracan/source/cpp/mikumikudream/.dsh/tmp/frozen/matrix.py build/mmdm.exe`。改前基线 = **本树改前那一跑**（`.dsh/tmp/matrix-before-03.txt`，exe sha256 `707da8f84f475905af5bb61df2e3f0272fb4e8ff6c057cbaa978a6abf0b0340c`），改后 = `.dsh/tmp/matrix-after-03.txt`（exe sha256 `ff2decd2437fa4ed94da056d11fe6bd255cb340b4d3eafab30cc47d6148dfa12`）。`diff -u` ⇒ **10 行不同、146 行逐字相同，全部落在 `physics_probe --bones` 那一节**：

  ```diff
  --- .dsh/tmp/matrix-before-03.txt
  +++ .dsh/tmp/matrix-after-03.txt
  @@ -27,16 +27,16 @@
   === physics_probe --bones
     '1'    rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
     '0'    rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  -  'on'   rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be an integer (got 'on'); nothing was done
  -  'off'  rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be an integer (got 'off'); nothing was done
  -  'true' rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be an integer (got 'true'); nothing was done
  -  'false' rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be an integer (got 'false'); nothing was done
  -  'yes'  rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be an integer (got 'yes'); nothing was done
  -  'no'   rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be an integer (got 'no'); nothing was done
  -  'None' rc=1  [FAIL] --bones must be 1/0, got: None
  -  'maybe' rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be an integer (got 'maybe'); nothing was done
  -  'True' rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be an integer (got 'True'); nothing was done
  -  ''     rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be an integer (got ''); nothing was done
  +  'on'   rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  +  'off'  rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  +  'true' rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  +  'false' rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  +  'yes'  rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  +  'no'   rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  +  'None' rc=1  [FAIL] physics_probe needs --model <pmx> or --synthetic <scene>
  +  'maybe' rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be a switch (on/1/true/yes, or off/0/false/no) (got 'maybe'); no
  +  'True' rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be a switch (on/1/true/yes, or off/0/false/no) (got 'True'); not
  +  ''     rc=2  [FAIL] operator 'physics_probe': refusing: --bones must be a switch (on/1/true/yes, or off/0/false/no) (got ''); nothing
  ```

  这 10 行逐条解释（**每一处不同都点到了**）：

  1. **`on` / `off` / `true` / `false` / `yes` / `no` 六行，rc 2 → 1**：这六个字是那个类型收的拼法，改前声明写错（integer）⇒ 闸按"不是整数"拒（拒绝 = 什么都没做）；改后它们**被闸收下**，这一跑往后走到"没有场景"那一步（矩阵那一跑没给 `--model` / `--synthetic`）—— rc=1 是"跑了但判定否"那一档，不是拒绝。依据：拼法属于类型，声明那一格只是它的名字。
  2. **`None` 一行，rc=1 且判词换**：改前落在实现那句自写拒词（`--bones must be 1/0, got: None`），改后归"这一格没点名"⇒ 走默认那一支 `on`，于是这一跑与上面六行走同一条路（rc=1，同一个"没有场景"）。依据：那条规矩只有 core 那一处实现（`parse_switch_or_default`），调用点不再自己判。
  3. **`maybe` / `True` / `''` 三行，码仍是 2、只换判词**：这三段文本本来就在闸上（改前按"不是整数"拒，改后按"不是这一类值"拒），码没动，换的是那句人话 —— 它由类型拼出来、报全八种拼法。依据：闸按类型判，人话由类型渲染。
  4. `--bones 1` / `--bones 0` 两行**逐字不变**（改前改后都是过了闸之后走到"没有场景"）。
  5. 其余 11 条开关参数 × 12 个输入（132 行）**逐字不变**：这一票一个别的参数都没动。

  ### 5) 产物字节（改前 / 改后逐位相同）

  器械 `.dsh/tmp/bones-bytes.py`：三条路 × 9 个取值（八个拼法 + `None`），每条读 rc 与 `--output` 的 sha256。改前那一版 exe 由 `cp` 保住本票改动、`git checkout 678fca01 -- src/physics/physics_probe_operator.cpp` + `mise run build` 得到（`707da8f8…`），改后由还原 + `mise run build` 得到（`ff2decd2…`）。三条路：`--synthetic three-modes --frames 5` / `--model assets/fixtures/single-joint-pendulum.pmx`（静置那条真模型路）/ `--model assets/fixtures/pendulum-free.pmx --motion pendulum-free.vmd`（真模型 + 动作那条路），都带 `--preroll 0,0`。

  | 取值 | 改前 | 改后 |
  |---|---|---|
  | `--bones 1` | synthetic `a2e19ed450a6c1e72f07fa5765706a68ca6c3660a8cdb03b6c40d5372b9badc4` / pmx-rest `cd6378ce131aa11baa0e8ac1c084ebfa2f5dfd0e6181c5ac115d3dbc43eec26e` / pmx-motion `75ef779f0619b785a9d68b5210e8c4f7bc4cdb3b27b323422b899448a7131370` | **逐位相同** |
  | `--bones 0` | synthetic `27fc5dd3f8a7c47956ed08e7e3ec91c8f938bcf0e9d214e935456bb481f67a14` / pmx-rest `af81b3d3627c23e9b19392708b6736f27b8c48778fa81047da4209ac1706a687` / pmx-motion `6f65ca630a44c1b1b54e16ce5b5815a2a6c17c87466066ac7711bc2b88a01f01` | **逐位相同** |
  | `on` / `true` / `yes` / `None` | rc=2（`on`/`true`/`yes`）/ rc=1（`None`），**没有产物** | rc=0，三条路各自与 `--bones 1` 那一份 sha256 **逐位相同** |
  | `off` / `false` / `no` | rc=2，**没有产物** | rc=0，三条路各自与 `--bones 0` 那一份 sha256 **逐位相同** |

  （原始行是那两跑的控制台读数（产物落在 `.dsh/tmp/bones-bytes/before/` 与 `…/after/`）：`--bones on rc=2 sha256=NO-PRODUCT : --bones must be an integer (got 'on'); nothing was done` → `--bones on rc=0 sha256=a2e19ed4…`。）

  ### 6) 一处既有事实：`--bones` 的声明写了两遍（**没有去重，为什么**）

  - 现象：探针的声明表里 `{"bones", …}` 有**两行、逐字相同**（约 :689 与 :701）。
  - 读数（我实测，器械 `.dsh/tmp/render03.py`：`tools/api_doc.py` 渲染本树 `--api-json`）：那份渲染出来的文档里参数表 **189 行 / 188 个名字**（这里的"名字"= 一个（算子, 参数）；189 − 188 = 1 就是那条重复）—— 唯一重复的名字就是 `physics_probe --bones`；它的 `physics_probe` 那一节是 **23 行 / 22 个名字**。出口 `--api-json` 本身是 **197 行 / 196 个（算子, 参数）**。既有判据 `test_132` 的自读行是 `the exit declares 196 parameter(s) over 44 operator(s)`（它按 (算子, 参数) 收进字典，所以那两行在它那里合成一条）。
  - 这一票把**两处都改成开关**，**没有去重**：去重会改机读出口的行数与随包文档的字节（那是出口形状与包内文档的事，不在本票边界里），而这一票只该挪"被谁拒、报哪个码"。改后 `physics_probe --help` 里那条参数的**两行逐字相同**（下面第 7 节）。

  ### 7) 判据读数（原始行）

  - `mise run build` ⇒ rc=0，末行 `[OK] D:\Koracan\source\cpp\mmdm-wt\switch\build\mmdm.exe`；`build/mmdm.exe` 的 sha256 = `ff2decd2437fa4ed94da056d11fe6bd255cb340b4d3eafab30cc47d6148dfa12`。
  - 快档 `mise run test -j 4`（带 `MMDM_QT_ROOT`，见本节末那一行）⇒ `[RUN] tier=fast jobs=4 elapsed=447.1s cases=2594 pass=2594 fail=0 error=0 skip=0 unknown=0`，结果文件 `build/test-results/20261014T122612Z-fast-j4.txt`。
  - 三条 pattern（`--no-build -j 4`）：
    - `--pattern test_78_physics_fences` ⇒ `[RUN] tier=pattern jobs=1 elapsed=9.9s cases=38 pass=38 fail=0 error=0 skip=0 unknown=0`（`build/test-results/20261014T121708Z-pattern-j4.txt`）
    - `--pattern test_132_typed_operator_parameters` ⇒ `[RUN] tier=pattern jobs=1 elapsed=9.1s cases=23 pass=23 fail=0 error=0 skip=0 unknown=0`（`…20261014T121722Z-pattern-j4.txt`）
    - `--pattern test_77_physics_invariants` ⇒ `[RUN] tier=pattern jobs=1 elapsed=16.3s cases=68 pass=68 fail=0 error=0 skip=0 unknown=0`（`…20261014T121743Z-pattern-j4.txt`）
  - `--help`（`build/mmdm.exe --help physics_probe` 里那条参数的两行，逐字）：
    ```
      --bones <value>                optional  switch    on (default) = the per-frame dump carries the bone poses too; off = it carries the rigid bodies only
      --bones <value>                optional  switch    on (default) = the per-frame dump carries the bone poses too; off = it carries the rigid bodies only
    ```
  - `--api-json` 里 `physics_probe` 的 `bones` 那两行（逐字；`type` 两行都是 `switch`、`values` 仍空）：
    ```
    {"help": "on (default) = the per-frame dump carries the bone poses too; off = it carries the rigid bodies only", "name": "bones", "required": false, "takes_value": true, "type": "switch", "values": []}
    {"help": "on (default) = the per-frame dump carries the bone poses too; off = it carries the rigid bodies only", "name": "bones", "required": false, "takes_value": true, "type": "switch", "values": []}
    ```
  - 帮助那一栏与出口那一格仍**逐算子逐参数**同值：`test_132` 的自读行 `[T132] the help of 44 operator(s) was read; 196 parameter row(s) carry a type`（那一族四条前端 + 帮助/出口同值全绿）。
  - 四条前端同一结论（`--bones`；器械 `.dsh/tmp/bones-fronts.py`，命令行与脚本出口两条路逐字比较）：
    ```
    '2'    cli=(2, "operator 'physics_probe': refusing: --bones must be a switch (on/1/true/yes, or off/0/false/no) (got '2'); nothing was done") script=(2, 同一句) same=True
    'maybe' cli=(2, "operator 'physics_probe': refusing: --bones must be a switch (on/1/true/yes, or off/0/false/no) (got 'maybe'); nothing was done") script=(2, 同一句) same=True
    'on'   cli=(0, '') script=(0, '') same=True
    ```
    既有那条四前端判据（`test_132` 的自读行，四条前端读的是同一个闸）：
    ```
    [T132] 12 switch parameter(s) x 16 text(s) were read at the gate (the type that says 'switch')
    ```
    出口里 `type=switch` 的（算子, 参数）从 11 条变成 **12 条**（多出来的正是 `physics_probe --bones`）⇒ 这一条参数现在真的在"闸收哪些文本"那一族里被判；改前它是 `integer`、在那一族之外（改前矩阵里 `on` 被闸按"不是整数"拒就是证据）。
  - 环境那一行（照记）：**这一棵树没有另一条链上的 `test_28` 夹具修正**，所以整跑前 `export MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64` 绕开那条与代码无关的假红（不带它时 `test_28_gui_screenshot` 在起任何产品进程之前就红）；快档因此 2594 条全绿。

  ### 8) 反证（真跑真撤）

  把那条参数的**声明**改回 `ParamType::Integer`（只改那两行的类型位，其余一字不动）⇒ `mise run build` rc=0 ⇒ `mise run test --no-build -j 4 --pattern test_78_physics_fences`：
  ```
  [RESULT] passed 37, failed 1, errored 0, skipped 0, unknown 0
  [RUN] tier=pattern jobs=1 elapsed=9.8s cases=38 pass=37 fail=1 error=0 skip=0 unknown=0
  [FAIL] test_78_physics_fences.GuardTest.test_the_two_switches_refuse_impossible_values_by_name: AssertionError: 2 != 0 : --bones 2 was accepted after all:
  ```
  （结果文件 `build/test-results/20261014T121536Z-pattern-j4.txt`，第 182 行那一句就是上引的最后一行；它点名了 `--bones`、那段文本 `2` 与"竟然被收下了"。这一根红也说明这两处是**一起**承重的：声明写回整数之后 `2` 过了闸，而实现那一侧那句自写拒词已经不在了 ⇒ 它落到默认那一支上照跑 —— 正是不能发生的那种静默。）

  撤：`cp .dsh/tmp/keep-physics_probe_operator.cpp src/physics/physics_probe_operator.cpp` ⇒ `mise run build` rc=0 ⇒ `build/mmdm.exe` 的 sha256 回到 `ff2decd2437fa4ed94da056d11fe6bd255cb340b4d3eafab30cc47d6148dfa12`；`git status --porcelain`：
  ```
   M src/physics/physics_probe_operator.cpp
   M tests/test_78_physics_fences.py
  ```
  （反证那一处不再多出来；两个文件就是本票的实现 + 判据。）

  ### 9) 与票面不同的地方

  - 票面说"那两句 rc=1 的自写拒词消失"，我按**行为**读它并**删掉**了那一段（`return fail("--bones must be 1/0, got: …")` 连同那一次"裸"的 `parse_switch`）—— 家族里另外几条开关（`--corrupt_rest` / `--corrupt_nan` 等）在上一票里**留着**同一形状的死拒词，因为上一票的票面说"算子自己的拒词不动"；这一票的票面说它消失，所以我按这一票的票面做，并且在那一段注释里写明"读不出来的文本够不着这里"。读不出来的调用点返回值因此不再被检查（`(void)parse_switch_or_default(…)`），与 `abc_selftest --flip-winding` 上一票留下的形状同一种读法。
  - 重锚那条判据时用的判词是**闸那一句的完整期望那一半**（`--bones must be a switch (on/1/true/yes, or off/0/false/no)`，不含 `(got …)` 尾巴）—— 与同一族里 `--sample_every x` 那一格用 `--sample_every must be an integer` 同一种读法（都是"参数名 + 闸的类型期望"），只是开关那一类的期望由八个拼法拼出来、比 integer 那句长。
  - 除了判据那一族与实现那两处，别的文件一个字没动（`docs/` / `CONTEXT.md` / ADR 都不在本票边界里；ADR-0007 的补记只作为**依据**引在这里）。

