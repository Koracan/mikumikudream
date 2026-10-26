# 13: 账本与帮助的剩余同义反复、散文、整行形状

**What to build:** 按 `audit-03-remaining.md` §4.2 的 2、5、6、7 行改 `test_61` / `test_64` / `test_66`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc13`（branch `test-cleanup/13-ledger-help`）
**Files:** `tests/test_61_the_structure_view_and_properties.py`、`tests/test_64_window_input_parity.py`、`tests/test_66_viewport_navigation.py`、`tests/window_ledger.py`（验收前追加授权）。其它文件禁止改。
**Depends on:** 无

- 删 test_61/66 的 `help_versus_declaration_problems` 与调用（帮助渲染与器械读同一份 `entry.params`）。
- test_66：删 `A_PARAMETER_ROW` 的行首锚，改成取整页所有 `--name`；删 `words` needle；`[OK] gui viewport ...` 整行改成解析 `backend`。
- test_64：删 `words` needle；保留"一次调用恰好一行"契约数（test_61/64）与 `record_only_problems`（test_126 已留）。
- 不删 test_61/64 的"一次调用恰好一行"；不补新的手抄名单。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_61*|test_64*|test_66*' -j 2` 绿。
- [x] 两条反证：帮助参数换一种渲染仍绿；`backend=Vulkan` 仍红。
- [x] `grep -rn "help_versus_declaration_problems\|A_PARAMETER_ROW\|words=" tests/test_61* tests/test_64* tests/test_66*` 为空。
- [x] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。

## Readings

改动只落在票面 `Files` 的三个模块（`git diff --stat -- tests`：+30 / −90），没有新测试文件、没有新开关、没有删用例（`^    def test_` 计数 9 / 14 / 28，与 `HEAD` 同），`src/` 与其它 `tests/*` 一字未动。

### 改了什么（按 `audit-03-remaining.md` §4.2 的行号）

- 第 2 行（§9.2 同一份源）：删 `test_61` / `test_66` 的 `help_versus_declaration_problems` 与它那一族（`rendered_parameters`、`A_PARAMETER_ROW`、`PROBE_ENTRY`）。改前这两个 helper 在本仓已无调用者 —— 调用在 `6d55b80d`（viewport assembly 那一刀）就删掉了，这里收的是留下的定义与随之无读者的两个 import（`gui_entries_support`、`entry_page_text`）。票面"把 `A_PARAMETER_ROW` 的行首锚改成取整页所有 `--name`"因此无从落：唯一的读者就是被删的 helper，改组即删组；改后票面那条 grep（`help_versus_declaration_problems` / `A_PARAMETER_ROW` / `words=`）为空。
- 连带死代码：`test_66` 的 `run_gui` 只被 `rendered_parameters` 调用，随它删掉（`test_144` 只从本模块取 `INJECTIONS` / `PIXEL_OF` / `text_of`，仓内无别的读者）。
- 第 6 行（§9.3 `words=`）：删 `test_61` `assert_op_invariant`、`test_64` `assert_window_input_invariant`、`test_66` `assert_view_navigation_invariant` 三处的 `words` 形参与循环，以及五个调用点（test_61 一处、test_64 两处、test_66 两处）。留下的是 `rc` / `ok` / `status` / 具名格。
- 第 7 行：`test_66` 的 `[OK] gui viewport: requested=d3d11 backend=D3D11` 整行改成只读 `backend` 那一格（`GUI_VIEWPORT_BACKEND` + `gui_viewport_backend`）；期望值 `D3D11` 是 Qt 给这个后端的名字（上游），不是这一行的排版。
- 第 3 行的契约数按票留：`test_61` / `test_64` 的"一次调用恰好一行账"（`account_delta + record_delta == 1`）一字未动；`record_only_problems` 在 `test_126`，本票没碰。
- 三个模块的 docstring 各加一行 tombstone（删了什么、重新立的条件），没有别的注释。

### 反证

1. 帮助参数换一种渲染仍绿（这一面改后没有任何读者）：
   - 取产品自己那页的真读数（`mmdm_gui.exe --help python`，rc=0，参数表 14 个名字），把 `--motion` 那一行并到 `--model` 行尾（产品就是循环 `entry.params` 渲染这张表，两格挤一行是同样正确的渲染）。
   - 被删的读法在这份副本上少认一个名字：`re-rendered page, old anchored reader lost: ['--motion']`，旧判据会红成 `the entry 'python' declares --motion and its help starts no line with it`；"取整页所有 `--name`"的读法在副本上一个不少（`lost: []`）。
   - 改后 `grep -c -- '--help'` 在 `test_61` / `test_66` 都是 0：判决里不再有任何一处读那页文本，那一页怎么排都不改结论。
2. `backend=Vulkan` 仍红（改捕获读数，票面允许）：
   - 正控：这台机器真窗口那一跑的原始字节喂给改后的判据 => GREEN。
   - 反证：同一份字节只把 `backend=D3D11` 改成 `backend=Vulkan` => RED：`'Vulkan' != 'D3D11'`，红里点名 `backend=Vulkan` 并把整行原文贴出。
   - 合法排版：同一份字节把 `requested=` 与 `backend=` 换序、再加一格 `adapter_first=1` => GREEN（判的是那一格，不是那一行）。
   - 产品级那一臂本机走不通：`MMDM_RHI_BACKEND=vulkan` 起真窗口，产品自己拒绝（`[FAIL] viewport: --rhi vulkan backend cannot be created in this build / on this machine`，rc=1）—— 这台机器的 Qt 没有 Vulkan 设备，所以第二条反证按"改捕获读数/副本"做。
3. 契约数（恰好一行账）没有反证：它改前就在，本票不动它。

### 绿读数

`mise run build`（`[OK] …\build\mmdm.exe`；`exe-sha256=4e96ba2374e2227b073e978f0e83e7a5d7d77aade4ef414db7e8f1cad867647c`，`stale=no`，branch `test-cleanup/13-ledger-help`，树上一次提交 `56013848`）之后，`mise run test --no-build --pattern 'test_61*|test_64*|test_66*' -j 2` 连跑三趟：

| 读数 | 结论 |
|---|---|
| `build/test-results/20261026T151004Z-pattern-j2.txt` | `counts: cases=54 passed=54 failed=0 errored=0 skipped=0 unknown=0 => green` |
| `build/test-results/20261026T151051Z-pattern-j2.txt` | 同上，green |
| `build/test-results/20261026T151211Z-pattern-j2.txt` | 同上，green |

最后一趟的 `[RUN]` 与各模块（窗口冷启读数与预算与票 07 那次相同）：

```
[RUN] tier=pattern jobs=2 elapsed=36.8s cases=54 pass=54 fail=0 error=0 skip=0 unknown=0
[MODULE] module=test_61_recorded_bytes_eol cases=3 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_61_the_structure_view_and_properties cases=9 blocks=1 window_cold_starts=8 window_cold_start_budget=22
[MODULE] module=test_64_window_input_parity cases=14 blocks=1 window_cold_starts=10 window_cold_start_budget=18
[MODULE] module=test_66_viewport_navigation cases=28 blocks=1 window_cold_starts=16 window_cold_start_budget=23
```

用例数 54 与改前一致：删的都是断言、形参与 helper，没有用例被删，也没有用例只剩这一条判据（每个丢掉 `words` 的用例都还判 rc / ok / status / 具名格）。

### 删掉的覆盖与重新立的条件

1. 帮助参数表与入口声明的两向对账（`help_versus_declaration_problems`）。产品 `src/gui/entries.cpp` 的帮助就是循环 `entry.params` 渲染，两侧同一份源，不会红；加上它在本仓已无调用者，这一面改前就已不判。重新立的条件：帮助变成机器消费的出口（那时两侧不再同一份源），或产品把这一页参数表报成具名读数。
2. 三处 `words` needle（`carries no scene` / `no session to act on` / `real widget pixels` / `0x0` / `bone:9` / `does NOT exist` / `move_camera` / `no session`）。这一面覆盖没了的是"拒绝里点到哪句话、哪句成因"。重新立的条件：产品把成因做成答案里的一格（code / reason），那时按那一格判。
3. `[OK] gui viewport:` 整行形状里除 `backend` 之外的排版（`requested=` 的位置、格序、格数）。重新立的条件：那一行里别的格变成这一臂要判的事实（例如 `adapter=` 的型号）。

### 验收前的四条尾巴（追加授权，同一分支）

1. **test_64 的最后一处散文 needle。** 位置：`test_64_window_input_parity.py` 的 `ContractTest`（改前 `test_the_entry_help_names_the_shot_and_says_it_is_not_a_judgement`，改后 `test_the_entry_help_names_the_shot_it_takes`）。删的是 `for word in ("--shot", "not a judgement")` 里那半句 `"not a judgement"` —— 它判的是产品怎么写那句话（"这个参数只是给眼睛看，不作判决"），换一句同样正确的说明就红。留下的是这一条真正判的三样：`rc == 0`（这页答得出来）、`entry_page_text(proc, "python")`（那页自己的形状契约：标题是 `python:`、`usage:` 与 `params:` 两段都在、每行参数读得成一行、usage 里点到的长名字段落里都有且反向也不多），以及产品点名的参数 `--shot` 出现在这一页上（`--help` 的格式契约，§0.3 第 1 条允许）。用例名去掉 `_and_says_it_is_not_a_judgement`，否则名字会说它判一件已经不再判的事。
   - 反证（改捕获读数：真页 `mmdm_gui --help python` 的副本，把 `run_gui` 换成喂这份副本）：`A` 真页 => GREEN；`A'` 把那句说明改写成另一句（删掉的 needle 不再是判据）=> GREEN；`A''` 抽掉 `--shot` 那一行参数（usage 里仍点着它）=> RED（`ShortReading`：usage 点了名、参数表没有这一行）；`A'''` 把参数改名（`--shot` -> `--picture`）=> RED（`'--shot' not found`）；`A''''` 抽掉 `params:` 这一段 => RED（`ShortReading`）；`A'''''` rc 改成 2 => RED（`2 != 0`）。
2. **改前就无读者的死代码。** 先用 AST 扫过三个模块的每个顶层函数 / 赋值：判"本模块内零次 `Load`"，再全仓 `tests/ tools/ mise-tasks/` 找 `from test_XX import NAME` 与 `test_XX.NAME`（`test_144` 从 `test_66` 取的 `INJECTIONS` / `PIXEL_OF` / `text_of` 都在，留）。删掉的：
   - `test_61`：`actions`（连同只喂它的 `ACTION_LINE`）、`FIXTURE_BONES`、`FIXTURE_END`。
   - `test_64`：`probe_info`（连同 `PROBE_INFO`）、`smoke_viewport_size`（连同 `SMOKE_VIEWPORT`）、`HEX64`、`ACTION_LINE`、`FIXTURE_BONES`，以及没读的 import `entry_listing_text`。
   - `test_66`：`pixels_lines`（连同 `PIXELS`）、`action_names`（连同 `ACTION_LINE`）、`HEX64`、`FIXTURE_MODEL`、`FIXTURE_MOTION`，以及没读的 import `portable_common as common`。
   - 有没有其实还有读者的名字：没有。唯一一个"像是还有跨文件读者"的是 `actions`（粗搜在 `run_all_collect.py` / `window_ledger.py` 里命中），逐个看过是那两份文件里的英文单词 "action(s)" 与模块名恰好同处一段，不是 import、也不是属性访问；真正的 import 名单只有 `test_144`，取的是上面那三个名字。
   - 删完再扫一遍：三个模块的顶层名字零死项（只剩 unittest 按名字收的 `TestCase` 子类，那不是死代码），没读的 import 也归零；`py_compile` 通过，两趟 pattern 绿（下）。
3. **`tests/window_ledger.py` 的两条过期预算理由。** 票面点的是 `test_66` 那一条（"the arm that asked for the complete syntax in a refusal text became renders of that entry's own help (the help's parameter set == the declaration)"）；同一张表里 `test_61` 那一条也写着"became one render of that entry's own help"，本票之后两个模块都不再渲染任何帮助页（`grep -c -- '--help'` 都是 0），一起改成只描述现在还在的启动与判据：
   - `test_66`：一族一个窗口（同一份脚本共用一次启动），真窗口那一臂再加一次启动（画一遍并写一张 PNG）；点击用的像素来自命令行程序的 gizmo 读数（不花窗口）；23 仍是上界，帮助页不再启动。
   - `test_61`：一族一个窗口，外加一次 `--smoke-test` 启动（派生像素要用它报的视口尺寸）；gizmo 读数与 `--api-json` 都是命令行程序的（不花窗口）；22 仍是上界，帮助渲染已不在。
   - 预算数字一个没动（`test_61` 22、`test_66` 23），实测 `window_cold_starts` 也一个没动（8 / 16）：本项只改理由那句话。读数：`test_run_all_cold_start_budget*` 与 `test_readings_report_writers*` 共 20 条用例绿（`test_the_table_itself_has_no_problems` 就是 `run_all.cold_start_budget_problems() == []`，它过了说明新理由非空且这张表仍自洽）。

#### 这一轮的两趟绿读数

`mise run build`（无重编：`[OK] …\build\mmdm.exe`）之后，`mise run test --no-build --pattern 'test_61*|test_64*|test_66*' -j 2` 连跑两趟：

| 读数 | 结论 |
|---|---|
| `build/test-results/20261026T152222Z-pattern-j2.txt` | `counts: cases=54 passed=54 failed=0 errored=0 skipped=0 unknown=0 => green` |
| `build/test-results/20261026T152313Z-pattern-j2.txt` | 同上，green |
| `build/test-results/20261026T152736Z-pattern-j2.txt`（提交 `81952627` 之后那一趟，`dirty=no`） | 同上，green |
| `build/test-results/20261026T152348Z-pattern-j2.txt`（`--pattern 'test_run_all_cold_start_budget*|test_readings_report_writers*'`） | `counts: cases=20 passed=20 failed=0 errored=0 skipped=0 unknown=0 => green` |

用例数仍是 54（改名不算新增或删除；`^    def test_` 仍是 9 / 14 / 28），`[MODULE]` 的 `window_cold_starts` 仍是 8 / 10 / 16。

### 未决

- `tests/window_ledger.py` 里 `test_61` 的 22 与 `test_66` 的 23 都还是历史上界（实测 8 / 16）；这次只改理由那句话，没有收紧数字。要收紧成实测值得先有一次整档读数，不在这张票里。
- 死代码扫描只扫了本票的三个模块；票 20 的 `Files` 之外若还有同类，留到收尾。
- `test_61` / `test_64` / `test_66` 的 docstring 里仍留着票 05/07/08/10 的历史行（spec 说模块 docstring 只留一行 tombstone，但那些是此前各票留下的，本票只加自己那一行，没有回溯删除）。

