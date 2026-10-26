# 14: 文本 / i18n §5.1：删措辞、留值

**What to build:** 按 `audit-03-remaining.md` §5.1 的 1-4、7、9-19 行改下列文件；§5.1 的 5、6、8 行是留，不动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc14`（branch `test-cleanup/14-text`）
**Files:** `tests/test_77_audit_text.py`、`tests/test_82_i18n_catalog.py`、`tests/test_02_vendor_verify.py`、`tests/test_05_profile.py`、`tests/test_08_h1.py`、`tests/test_02_fixtures.py`、`tests/test_02_dsh_root.py`、`tests/test_02_fixture_provenance_pins.py`、`tests/test_114_the_world_keeps_running.py`、`tests/test_136_the_host_lives_once_per_data_root.py`、`tests/test_92_window_follows_the_port.py`、`tests/test_84_api_json_exit.py`、`tests/test_fixture_channel_discipline.py`、`tests/test_61_recorded_bytes_eol.py`。其它文件禁止改。
**Depends on:** 无（移档归 17，排在 14 之后）

- 散文 needle 默认删；带具体值的改判那个值（test_82 `pose.problem`、test_05 `profile.name/source`）；判据自己的话（`"historical fact"` / `"nothing was compared"` / `"2 of the two starts"` / `"did not follow"` / `"does not render"` 等）删。
- test_77_audit_text 的"括号成对"删；test_02_vendor_verify 的 `[OK] reference source` / `candidates searched` 删，skip 的取回命令留。
- test_fixture_channel_discipline 与 test_61_recorded_bytes_eol 的措辞删；主题移档留给 17。

**Acceptance:**
- [x] `mise run build` 后按文件的 pattern 跑绿；至少两组：`test_77_audit_text*|test_82*|test_02_vendor*|test_05_profile*|test_08_h1*` 与 `test_02_fixtures*|test_02_dsh_root*|test_02_fixture_provenance*|test_114*|test_136*|test_92_window_follows*|test_84_api_json_exit*|test_fixture_channel*|test_61_recorded*|test_64*`（-j 2）。
- [x] 至少一条改写的反证（`pose.problem` 或 `profile.name/source` 仍能红）。
- [x] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。

## Readings

### 改了什么（只改票面 Files 那 14 个文件；§5.1 的 5 / 6 / 8 行是「留」，一动没动）

- `tests/test_77_audit_text.py`：整份删除。它唯一的判据就是「审计正文的括号成对」（§0.3 的散文形状），删掉之后模块里不剩任何判据，它的前提（clamp 场景产出审计正文）随它一起走。
- `tests/test_82_i18n_catalog.py`：
  - pose 行那句 needle（`no session yet`）改成对账：面板渲染出来的那一格必须等于产品自己在 `[PROPS] window op N ... pose_line=` 上报的那条 pose 行（新增 `pose_line_readings` / `pose_line_problems`）。绿的条件从「今天的措辞」换成「面板那一格与产品的诊断是同一句」。
  - `catalog_without` 的自检不再数「恰好少 2 行（zh / en 各一行）」，只判那一行真被删掉了。
- `tests/test_02_vendor_verify.py`：删 `[OK] reference source` 与两处 `candidates searched`；skip 的取回命令、每条候选路径、pin 与测得的 sha256、rc=0 都留下。
- `tests/test_05_profile.py`：删三处 `built-in default` 散文 needle。「这一次跑的不是内置默认」由 `profile.origin` / `named_file` / `name` 三格判（改前就在判）；未知名字被拒由 rc≠0 与点名 `does-not-exist-yet` 判。
- `tests/test_08_h1.py`：删 `zero thickness` 那句成因 needle；形状、body、`degenerate` 标记与原因列表的其余判据留下。
- `tests/test_02_fixtures.py`：删 `when --spec-dir is absent`；rc=1、不留产物与「读数点名那条路径」（`test_the_run_never_invents_a_spec_dir_of_its_own`）留下。
- `tests/test_02_dsh_root.py`：删首个候选里 `main checkout` 那半句标注；两条解析结果与 `found` 留下。
- `tests/test_02_fixture_provenance_pins.py`：删红里那句 `historical fact`；红要点名被翻的那一份、且不点名别的样机留下。
- `tests/test_114_the_world_keeps_running.py`：删 `nothing was compared`（空身份那条反证的判词）；`problems` 非空留下。
- `tests/test_136_the_host_lives_once_per_data_root.py`：删 `2 of the two starts`；「两条并发的 start 只留一条 start 行」与 `problems` 非空留下。
- `tests/test_92_window_follows_the_port.py`：删 `before the edit` / `did not follow` / `nobody named the appearance` 三句判词；三处 `problems` 非空留下。
- `tests/test_84_api_json_exit.py`：删三处 `does not render` 与一处 `stops in the middle of a pair`；报告的标记、算子名、字符数、缺的那一行留下。
- `tests/test_fixture_channel_discipline.py`：删 `measures the ik segment`；那份文件被点名与 `problems` 非空留下。
- `tests/test_61_recorded_bytes_eol.py`：删 git 的 `has no fixed line endings` / `text eol=lf`；红要点名具体路径留下。

每个留下的模块在其 docstring 末尾记一行这次删了什么与重新立的条件；删掉的那个模块没有 docstring 可留。

### 删掉的覆盖 / 重新立的条件

| 删掉的判据 | 哪一面覆盖没了 | 为什么不能泛化 | 重新立的条件 |
|---|---|---|---|
| 审计正文的括号成对（`test_77_audit_text` 整份） | 审计正文被定长缓冲截断、只剩半截 | 正文不带括号解释时仍绿，截断落在成对处就漏；判的是散文形状 | 产品给审计正文一格 `truncated`（模块 docstring 原本就写着这条） |
| pose 行那句 `no session yet` | 没丢：「面板渲染的是产品的诊断而不是界面文案」改由 `pose_line` 对账来判 | 换一句同样正确的诊断就红（下面反证演了一遍） | 已就地重新立：渲染格 == `[PROPS] pose_line` |
| `catalog_without` 的「恰好少 2 行」 | 「删掉受害行之后目录少了一行」改由「真被删掉了」判；「每种语言恰好一行」没人在判 | 目录多一种语言（合法）就红 | 目录的行数与语言数成为机器消费的产品面 |
| `[OK] reference source` / `candidates searched` | 校验器与定位器的措辞 | 换一种同样正确的输出就红；rc、pin、候选路径、取回命令已判 | 验证器给出一格退出码之外的事实 |
| 三处 `built-in default` | 「没有静默落到内置默认」改由 origin / named_file / name 判；拒绝那一侧只剩 rc 与点名 | 换一句同样正确的诊断就红 | 拒绝那一侧也给出一格 `source` |
| `zero thickness`（test_08_h1） | 退化形状的成因是否被点明 | 换一句同样正确的成因就红 | 产品把成因报成 `code` 一格 |
| `when --spec-dir is absent`（test_02_fixtures） | 拒绝里说明这条路径就是缺省那条 | 换一种同样正确的提示就红 | 读数把「这是缺省目录」报成一格 |
| `main checkout`（test_02_dsh_root） | 候选的标注与顺序 | 标注与目录名不是产品面（这一族要移自检档，见 17） | 候选表成为机器消费的产品面 |
| `historical fact`（test_02_fixture_provenance_pins） | 红里说明「为什么这些字节不能动」 | 换一种同样正确的判词就红 | 记账里带一格 code |
| `nothing was compared`（test_114） | 判定函数把「没比过」当成红 | 换一种同样正确的判词就红；判的是器械 | 判定函数的问题变成一格 code |
| `2 of the two starts`（test_136） | 判词点名「两条都报了宿主」 | 换一种同样正确的判词就红；条数已由 L396 判 | 判词变成一格读数 |
| 三条判词（test_92） | 判词点名是哪一面不对 | 换一种同样正确的判词就红；三处 `problems` 非空已在判 | 判词变成一格读数 |
| 四处报告措辞（test_84） | 器械自述报告的措辞 | 换一种同样正确的报告写法就红；标记、算子名、字符数、缺的那一行已判 | 这份报告成为产品读数 |
| `measures the ik segment`（test_fixture_channel_discipline） | 不变量说清哪一条声明与内容不符 | 换一种同样正确的判词就红；那份文件被点名与 `problems` 非空已判 | 不变量把不符的那处报成一格 |
| git 的两句话（test_61_recorded_bytes_eol） | 缺规则时点名缺的是哪条规则 | git 换一种说法就红；具体路径已判 | 缺规则这件事由本仓自己的读数报 |

### 反证：改写那一面仍能红（`pose.problem`）

同一个判定函数 `pose_line_problems` 上跑四组输入（真跑到探针一次，其余换捕获读数 / 资产上的字节）：

    $ mise exec -- python build/test-tmp/proof-14-pose.py
    [control] the real panel cell 'no session yet: File -> New Project / Import PMX . VMD' -> []
    [counter-proof zh copy] -> ["the properties panel renders '位姿读不出来' while the product's own pose line is 'no session yet: File -> New Project / Import PMX . VMD' (the panel is not showing the session's own diagnosis)"]
    [counter-proof en copy] -> ["the properties panel renders 'the pose cannot be read' while the product's own pose line is 'no session yet: File -> New Project / Import PMX . VMD' (the panel is not showing the session's own diagnosis)"]
    [legitimate rewording] panel 'no project is open yet: File -> New Project / Import PMX . VMD' -> []
    [legitimate rewording, old needle still present] False

- 红的那两行喂的是目录里 `prop.pose_unreadable` 的中英两列（资产上的字节）：面板退化成界面文案时红，并同时点名两侧。
- 最后两行是「换一种同样正确的诊断」：整条诊断改名后两侧一起动，新判据绿，而旧 needle（`no session yet` 在不在）已经不成立 —— 这正是这条改写要修的 §0.3 病。
- `profile.name / source` 那一面没有新立判据：`origin` / `named_file` / `name` 三格改前就在判，本票只删掉三处散文，删掉的覆盖与上表一致。

### 读数

构建（工作树里）：`mise run build` -> rc=0，`[OK] .../build/mmdm.exe`。下面每一趟都是这份 exe：`exe-sha256=876fa65d0d272bc2db41d86680ee4db376be7084e65a86f5773be0f58faae8ce`，`stale=no`，branch `test-cleanup/14-text`，树 `56013848`（`dirty=yes`）。

票面两组 pattern（`mise run test --no-build -j 2`）：

| 组 | 读数文件 | counts |
|---|---|---|
| `test_77_audit_text*|test_82*|test_02_vendor*|test_05_profile*|test_08_h1*` | `build/test-results/20261026T150752Z-pattern-j2.txt` | `cases=34 passed=34 failed=0 errored=0 skipped=0 unknown=0 => green`（elapsed 14.8s） |
| `test_02_fixtures*|test_02_dsh_root*|test_02_fixture_provenance*|test_114*|test_136*|test_92_window_follows*|test_84_api_json_exit*|test_fixture_channel*|test_61_recorded*|test_64*` | `build/test-results/20261026T150859Z-pattern-j2.txt` | `cases=92 passed=92 failed=0 errored=0 skipped=0 unknown=0 => green`（elapsed 51.9s） |

受影响模块隔离三趟：test_82 `20261026T150956Z` / `20261026T151016Z` / `20261026T151039Z`（各 `cases=5 passed=5`），test_114 `20261026T152519Z` / `20261026T152557Z` / `20261026T152635Z`（各 `cases=4 passed=4`），全绿。

快档（`mise run test --no-build -j 2`）：`build/test-results/20261026T152346Z-fast-j2.txt`，`tier=fast jobs=2 elapsed=770.4s`，`cases=1717 passed=1716 failed=1`。唯一那条红是 `test_114_the_world_keeps_running.TheWindowThatKeepsRunningTest.test_the_export_preview_keeps_the_world_still`（`the batch of bytes the viewport holds changed (frame:5/star -> frame:5/star)`）：同一棵树里它在 pattern 组绿、隔离三趟也绿，而本票在该模块删掉的那一句在另一个类（`TheFramePushCarriesItsPhysicsTest`）的另一条用例里，碰不到它。见「未决」。

### 未决

- 快档那一趟里 `test_114` 的 `test_the_export_preview_keeps_the_world_still` 红过一次（上面那条）。同一条在隔离三趟、pattern 组、以及这棵树的其它读数里都绿；它判的是「导出预览下视口批次字节不许变」，两帧标签相同（`frame:5/star`）而批次哈希不同。本票没有碰它，也没有碰产品；可疑方向是窗口模块在高负载下的读数竞争，留给后续（`test_114` 的移档不在本票，§10 只点 test_61_recorded / test_fixture_channel / test_02_* 一族）。
  第二次快档整跑把这一条收掉了：`build/test-results/20261026T154331Z-fast-j2.txt`，`tier=fast jobs=2 elapsed=913.8s`，`cases=1717 passed=1717 failed=0 errored=0 skipped=0 unknown=0 => green`。同一份 exe、同一棵树、只隔一次重跑 => 那条红是负载下的偶发，不是这棵树上的稳定红。
- 审计 §5.2 里 test_64 的同一句 `no session yet`（`test_64_window_input_parity` L543）不在本票 Files 里，未动。
- `tests/test_08_h1.py` L253 的 `"zero thickness" in reason`（`degenerate_reasons` 那一处）与 L266 同形，但审计 §5.1 只点了 L266；本票按票面只删 L266，剩下那处留给 19（抽读）。
- `tests/test_84_api_json_exit.py` 里 `test_a_reading_that_came_back_with_zero_characters_is_named_as_this_runs_reading` 这个方法名出现了两次（L236 / L251），前一份被后一份遮住。这是本票之前就有的重复，删措辞只让它变成两份一样的空壳；要不要合并留给 20（死代码）。

