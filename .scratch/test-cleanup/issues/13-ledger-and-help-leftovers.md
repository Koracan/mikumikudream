# 13: 账本与帮助的剩余同义反复、散文、整行形状

**What to build:** 按 `audit-03-remaining.md` §4.2 的 2、5、6、7 行改 `test_61` / `test_64` / `test_66`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc13`（branch `test-cleanup/13-ledger-help`）
**Files:** `tests/test_61_the_structure_view_and_properties.py`、`tests/test_64_window_input_parity.py`、`tests/test_66_viewport_navigation.py`。其它文件禁止改。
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

### 未决

- `test_64` 仍有一处读 `--help`：`test_the_entry_help_names_the_shot_and_says_it_is_not_a_judgement`（文件末尾那一段）判 `--shot` 与散文 `"not a judgement"`。它不在本票清单里，没动；它是 §0.3 同族（散文 needle），留给下一波。
- `tests/window_ledger.py:213` 给 `test_66` 那 23 次窗口预算写的理由里还有 "the arm that asked for the complete syntax in a refusal text became renders of that entry's own help (the help's parameter set == the declaration)"。本票之后该模块不再渲染帮助，这句话过期了（预算 23 仍是上界，实测 `window_cold_starts=16`）。该文件不在本票 `Files` 里，没动。
- 改前就无读者的死代码，本票没顺手删（不在清单里）：`test_61` 的 `actions`、`FIXTURE_BONES`、`FIXTURE_END`；`test_64` 的 `probe_info`、`smoke_viewport_size`、`HEX64`、`ACTION_LINE`、`FIXTURE_BONES` 与没读的 import `entry_listing_text`；`test_66` 的 `pixels_lines`、`action_names`、`HEX64`、`FIXTURE_MODEL`、`FIXTURE_MOTION` 与没读的 import `portable_common as common`。这些在票 20 的 `Files` 之外，留给收尾。

