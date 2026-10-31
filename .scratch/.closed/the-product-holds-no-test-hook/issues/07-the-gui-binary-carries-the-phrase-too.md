# 07: 界面那一份产物也不许带着那句话

**Status:** claimed

`mmdm.exe` 的字节里已经零命中（票 05 的 379 判它，绿）。但交付的还有一份 `build/mmdm_gui.exe`，它里面仍有 3 处 `TEST INJECTION`，来自 `src/gui/shell.cpp` 的两行：

- `$MMDM_EXPORT_CANCEL_AFTER`（外部输入的模拟：让导出在某一步之后被取消）
- `$MMDM_WINDOW_HIDDEN_MS`（世界状态的模拟：让窗口隐掉一段时间）

两条都是**合法的外部模拟**，该做的是改措辞、不是删。

## 要做的

1. 把这两行的措辞改掉（`src/gui/shell.cpp`），不再自称 test injection，改成"这是对外部世界/外部输入的模拟，不是正常路径"的口径；名字不动（`test_114` 与别人引用它们）。
2. `test_114` 现在把 `$MMDM_WINDOW_HIDDEN_MS` 那行警告当成"这个开关真的生效"的证明——改成读另一件还在的事（例如产品自报的隐藏时长那一格，或那一跑里可判的行为），不许把判据变弱成"设了就算生效"。
3. 把票 05 的 `tests/test_379_the_artifact_claims_no_test_injection.py` 的 A 臂从"只读 `build/mmdm.exe`"扩成**两份产物**：`build/mmdm.exe` 与 `build/mmdm_gui.exe` 都不许出现那 14 个字节；红里点名文件与偏移。B、C 两臂照旧（外部伪造 + 换一种正确写法仍绿），但要对两份产物各判一次。
4. 收尾 `grep -rn 'TEST INJECTION' src` 必须**零命中**。

## 验收

`mise run build` 绿（两份产物都重建）；`test_379*`、`test_114*`、`test_377*`、`test_378*`、窗口族里读 `shell.cpp` 那几格的模块绿；`mise run lint` 绿。

## 判不了什么

产物里没有那句话，不证明产品里没有为判据存在的分支——那一条由各票的"删/留"表守；本条只是最后一道粗糙的边界。

## 残留（写完 Report 时一并列出）

`tests/` 里还有 15 个文件的清场清单列着已经删掉的名字（`MMDM_WINDOW_SYNC_HALF` / `MMDM_OPERATOR_READING_ARM` 等）——清不存在的环境变量是无操作，但那是历史清单。若这次顺手能清就清，别为它改任何判据。

## Report

状态: 完成。可动清单之外动了一处（`src/gpu_render/skin_arms.cpp` 的一句自称，见第四节），理由在那里，主控已批准。

### 一、`src/gui/shell.cpp` 那两行：只改措辞，名字不动

| 旋钮 | 原文 | 现在 |
| --- | --- | --- |
| `$MMDM_EXPORT_CANCEL_AFTER` | "...=%d is injected: the cancel control next to the progress cell is pressed once, after that many progress events (a TEST INJECTION, not a normal path)." | "...=%d is set: the cancel control next to the progress cell is pressed once, after that many progress events (a simulation of an outside input, not a normal path)." |
| `$MMDM_WINDOW_HIDDEN_MS` | "...=%d is injected: this window is hidden as soon as it is built ... This is a TEST INJECTION (the counter-proof of the visibility rule), not a normal path." | "...=%d is set: this window is hidden as soon as it is built ... This simulates a state of the outside world (a window that goes away and comes back), not a normal path." |

两条都留：它们是外部模拟（让导出在某一步之后被取消 / 让窗口隐掉一段时间），删了就没有"取消落在进度边界上"与"看不见即停、回来看见接着走"这两个现场。名字一个没动（`test_68`、`test_114` 与别人都按名字引用它们）。只改这两行的字符串，`shell.cpp` 里别的一个字节没动。

### 二、`test_114`：那行警告不再是证明

删掉 `injection_lines` / `INJECTION_MARK` / `INJECTION_ENV`（那行字既不再是判据，也不再是口径；`INJECTION_MARK` 本来已经没人用），改成判这一跑里两件可判的行为，各带一条从外面改读数的红臂：

1. `test_the_world_holds_still_while_the_window_is_out_of_sight`（判词 `hidden_beats_problems`）：看得见之前，常驻推进那一格一次都没动。红臂 `test_a_world_that_ran_out_of_sight_turns_that_criterion_red` 把那一格改成 7 → 必红并点名 "ran 7 time(s)"。
2. `test_the_world_starts_again_only_after_the_window_is_back`（判词 `hidden_start_problems`）：世界开始走的那一刻落在产品自己的轮询格上（`event_polls` 从进程起来那一格起算，一格 = 一个轮询周期，判据不另取钟），必须不短于这一跑名义隐藏跨度的一大截（`HIDDEN_START_SHARE = 0.4`），且窗口确实回来了。红臂 `test_a_world_that_ran_from_the_first_poll_turns_that_criterion_red` 三件都判：开始那一刻 = 第 3 格 → 红并点名 "poll tick 3" 与门槛；`-1`（这一跑里从没动 = 窗口没回来）→ 红并点名 "never moved"；"开门那几下就把整段跨度吃掉了" → 红并说"跨度得长过开门"（这条是"没得判"也要红）。

不是"设了就算生效"：门槛把这一跑的名义跨度与产品自报的轮询格放在一起用。实测三臂（我自己那份不入库的探针，同一个门 script、同一台机器、`poll_ms = 50`）：

| 这一跑 | 开门落在第几格 | 括号之后的世界 | 世界第一次动的格 |
| --- | --- | --- | --- |
| 不设这个旋钮 | 4 | 4 拍（`appearance` 那一刻世界就在走） | **9** |
| `$MMDM_WINDOW_HIDDEN_MS=5000` | 5 | 0 | **80** |
| `$MMDM_WINDOW_HIDDEN_MS=15000` | 5 | 0 | **241**（模块里那一次读数 240） |

15 s 名义跨度 = 300 格，门槛 120：不设旋钮那一跑必红（9），5 s 也红（80），15 s 绿（241）。

`HIDDEN_MS` 从 9000 提到 15000 的理由：判据现在要求"世界开始走"落在跨度的一大截之后，跨度必须长过"开门"那几下重活（实测开门只占 5–7 格，但端口在重活上会少走格——15 s 名义 300 格实测落在 240/241 格，就是那 20% 的折扣），`HIDDEN_START_SHARE` 是给它留的余量。模块单跑 29.8 s，runner 里 34.3 s。

判不了什么：藏起来的时长本身（产品不自报那一格）；判的是"它不短于这一跑名义跨度的一大截"。

### 三、`test_379`：两份产物

- A 臂（`test_neither_delivered_artifact_carries_the_test_claim`）：`build/mmdm.exe` 与 `build/mmdm_gui.exe` 两份都读字节，红里点名**文件 + 偏移**（`the delivered artifact <path> is <n> byte(s) long and carries 'TEST INJECTION' <k> time(s): offset ...`）。两份产物是同一个构建目录里的一对：`$MMDM_EXE` 指到哪里，另一份就是它的兄弟（窄跑与 `--mmdm` 指主检出那份时也一样），`build/mmdm_gui.exe` 缺席按 `missing_reason` 响亮 skip（列出这一对与 `$MMDM_EXE` 的取值）。
- B（外部伪造）/ C（换一种正确写法仍绿）两臂对两份产物各判一次（`subTest`，读数各自打印）。
- 为什么读产物而不读源码文本：这一票正是被 `grep` 骗过的现场——一句自报拆成 `"(this is a TEST"` + `" INJECTION, not a normal path)"` 两段字面量之后 `grep -rn 'TEST INJECTION' src` 零命中，产物里三处一个不少。按主控这次的定规，"零命中"以后一律按产物字节量，本条 A 臂就是那条验收的唯一权威读数。

### 四、越出可动清单的那一处：`src/gpu_render/skin_arms.cpp`

只改字符串：`$MMDM_SKIN_ARMS_CORRUPT` 的名字、语义、分支、两个 `[FAIL]` 文本一个都没动。

- 现场更正：`mmdm_gui.exe` 里那 3 处不是全来自 `shell.cpp` 的两行。基线（未改任何源码，HEAD 423eab42 构建）：`mmdm.exe` 10824704 B / 0 处；`mmdm_gui.exe` 13312000 B / 3 处 @ 10161346、10161709、10214241。前两处是 shell.cpp 那两行；第三处来自 `src/gpu_render/skin_arms.cpp:198-201`（`mmdm_gui` 专用：`src/gui/CMakeLists.txt:13` 把它编进来，`mmdm.exe` 不链接它）。不改这里，票的验收（两份产物零命中）达不到。
- 原文 → 现在：`"[WARN] $%s=%s is injected: one vertex of the cpu arm is moved by hand (this is a TEST INJECTION, not a normal path)"` → `"[WARN] $%s=%s is set: one vertex of the cpu arm is moved by hand, so that this comparison of the two arms has to go red (the harness checking itself, not a normal path)"`。
- 为什么是"留"不是"删"：它是器械自己的自检，把对照臂上一个顶点挪一格，用来证明"两臂比对真的会叫"；一条永远不会叫的比对等于没有比对。按新规矩，从外面伪造不出来的反证要连正控一起删——这一条能从外面伪造（`$MMDM_SKIN_ARMS_CORRUPT=<vertex>:<dx>,<dy>,<dz>` 就是那个伪造口），所以它留；留下的理由是"它是器械的自检，删了就没有任何东西证明这套比对会叫"，不是"删了会红"。

### 五、读数（原样）

1. 产物字节（同一把尺子：`re.finditer(b"TEST INJECTION", open(path, "rb").read())`）

| 什么时候 | `build/mmdm.exe` | `build/mmdm_gui.exe` |
| --- | --- | --- |
| 改前（HEAD 423eab42 的构建） | 10824704 B，0 处 | 13312000 B，**3 处 @ 10161346 / 10161709 / 10214241** |
| 改后（`mise run build` 重建两份） | 10824704 B，0 处，sha256 `90479ec4…` | 13312000 B，**0 处**，sha256 `a3c3788f…` |

2. `test_379*` 先红（改前那份 `mmdm_gui.exe`）：`Ran 3 tests ... FAILED (failures=1)`，逐字 `the delivered artifact ...\\build\\mmdm_gui.exe is 13312000 byte(s) long and carries 'TEST INJECTION' 3 time(s): offset 10161346: ...; offset 10161709: ...; offset 10214241: b'injected: one vertex of the cpu arm is moved by hand (this is a TEST INJECTION, not a normal path)...'`。同一跑里 B 臂两份副本各红一次（`offset 5412352` / `offset 6656000`），C 臂两份各 `adds no hit`。
3. `test_379*` 改后转绿：`Ran 3 tests ... OK`；`[T379] A: 10824704 bytes of ...mmdm.exe, not one of them says 'TEST INJECTION'` 与 `[T379] A: 13312000 bytes of ...mmdm_gui.exe, not one of them says 'TEST INJECTION'`；B 两份各 1 处、C 两份各 0 处新增。
4. `test_114*` 先红（我自己的红臂断言写错了词），转绿：第一次整跑 `Ran 8 tests in 32.509s ... FAILED (failures=1)`，逐字 `AssertionError: 'raise the span' not found in "the same window from its opening: the opening alone took 120 poll tick(s) of the 300 this run's hidden span is worth (15000 ms / 50 ms) ... the span has to be longer than the opening"`；改断言后 `TheWindowThatKeepsRunningTest` 6/6 绿（`Ran 6 tests in 29.792s ... OK`），关键读数逐字：`[T114] hidden: 17 of the window's own poll ticks ... resident beats 0 while out of sight (0 at the opening, 0 after the bracket), so the world first moved at poll tick 240 (4 beat(s) there; 120 is the least that can still be that whole span)`、`[T114] while out of sight the resident advancement moved 0 time(s) over 17 of the window's own poll ticks`。
5. runner（`--tier fast --no-build -j 4`，pattern `test_379*|test_114*|test_377*|test_378*|test_68_*|test_70_*|test_300*|test_13_*`）：`elapsed=34.3s`，`passed 46, failed 0, errored 0, skipped 0, unknown 0`（含 `test_300`——它只断言 `$MMDM_SKIN_ARMS_CORRUPT` 这个名字出现在日志里，措辞换了它照样绿）。
6. 窗口族与界面族整片（`--tier fast --no-build -j 4`，pattern `test_1[0-9]*|test_2[0-9][0-9]*|test_3[0-9][0-9]*|test_68_*|test_70_*`）：1813 个用例，1764 绿、32 红、5 error、5 未判定（`test_122` 一块 360.1 s 没起新块，被停滞检测收走）、7 skip。这 32+5 条不是这一票的：整份读数里 `MMDM_SKIN_ARMS_CORRUPT` / `MMDM_WINDOW_HIDDEN_MS` / `MMDM_EXPORT_CANCEL_AFTER` 各 0 次出现；其中 6 条是"这一跑没打 TEST INJECTION 那行"，读的是别人已经删掉的旋钮（`$MMDM_AFTER_PHYSICS_WHOLE_TREE`、`$MMDM_EDIT_DIGEST_FORGOTTEN`、`$MMDM_IK_HALF_ALWAYS_COPIES`、`$MMDM_PRODUCT_EVIDENCE_FORGOTTEN`、`$MMDM_INTERNAL_IK_HIERARCHY_FROZEN`、`$MMDM_ROW_MODEL_*`，这几个名字在 `src` 里 `grep -rn` 零命中：它们由 413cc769 / b68d5db0 / 337f33e3 那一批删掉，对应判据还欠着）。
7. 测试机器那一侧的守卫（`--tier self-test --no-build -j 4`，pattern `test_scratch_files_have_one_root*|test_no_machine_local_paths_in_tests*|test_158*|test_fixture_channel_discipline*|test_159*`）：27 个用例，26 绿、1 红。红的是 `test_159`，逐字点名 `src/session/timeline.cpp:510`（HEAD 423eab42 里就红，不是这一票的文件；我这两个 `src` 文件 `clang-format --dry-run -Werror` rc=0）。
8. `mise run lint`：rc=0。

### 六、收尾与残留

- 两份产物的那 14 字节：**都不在**（上表；A 臂是权威读数）。
- `grep -rn 'TEST INJECTION' src`：零命中（rc=1）。但按上面那条定规，这条 grep 只作旁证——它会被断行骗过，产物字节不会。
- 残留（不在这张票的可动范围内，留给别人）：`tests/window_ledger.py:329` 的预算说明里仍写着 "the named injection $MMDM_WINDOW_HIDDEN_MS"（那是判据机器的说明文字，不是判据）；票面提到的 15 个文件里"已删名字的清场清单"也一个没清（同样不在可动范围）。
- 判不了什么：产物里没有那句话，不证明产品里没有为判据存在的分支（那一条由各票的删/留表守）；`test_114` 判不了"藏起来多久"，只判它不短于名义跨度的一大截。
