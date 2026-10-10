# 05: 视口装配、活范围与大纲退出常规命令

**What to build:** 端口那条路默认**不装配视口**（全顶点蒙皮 + 顶点与索引各两遍哈希）、不算活范围、不重建大纲；上传指纹与"活控件读数"只在**点名**时产生。于是"什么都没改"的命令从 120 ms 掉回个位数毫秒。

**Blocked by:** 04

**Status:** done（实现与读数见 ## Comments）

- [x] 普通命令的答案里**不带**上传指纹与活控件读数（集合判）
- [x] **点名时**拿得到，且与今天逐位相同（含"三处报出同一个端口号"那类既有判据）
- [x] 没被点名时那几格**缺席**，不是旧值
- [x] 一次性真跑读数：真资产上 `select_bone` 与同帧 `set_frame` 落到**个位数毫秒**（今天 120 / 112–134 ms）
- [x] 反证：把默认改回"每条命令都装配"，上面那条必须红
- [x] 既有那批读上传/窗口读数的判据按点名取重锚，并在票面逐条写出改了什么（这一票的机械跟随量最大，如实记）

## Comments

**这一票把"要上传的那批字节"从每一条命令的收尾里挪出去，挪成一个被**点名**才产生的读数。**

### 1. 形状：那条点名命令叫 `session appearance`，它的答案多出来四格

| 面 | 名字 | 说明 |
| --- | --- | --- |
| 会话命令 | `mmdm.session.appearance()` | 无参数；**点名**才装配 |
| 答案多出来的格 | `upload_fingerprint` | 这一批字节的 sha256（`ViewportScene::fingerprint`） |
| | `upload_frame` | 它是哪一帧的（会话此刻那一帧） |
| | `upload_vertices` / `upload_indices` | 这批字节的形状 |
| C++ 那一侧 | `AppSession::appearance()` / `appearance_command()` / `name_the_appearance()` | 读数 / 那条命令 / 点名要它 |
| 点名要那一批的**调用方** | `MainWindow::apply_outcome`（要画的窗口）与那条命令自己 | 两者都走 `name_the_appearance()` |

- **收尾不再装配**：`AppSession::finish()` 不再调 `fill_upload`。窗口那条路（`apply_outcome`）与端口那条路里**点了名**的那条请求（`appearance` / `window` / `screenshot`）各自点名。
- **端口那条收尾只在点名时推**：`control_port.cpp` 的 `run_script` 只在"这一次执行里有会话命令点了名"时调 `show_the_session_now()`（`WindowSessionBinding::take_the_naming()`，读走即清）；`run_operator` **一次都不推**（算子名不是会话命令的名字）。
- **活范围与大纲**：与"要上传的那批字节"是同一处收尾（`show_the_session_now()`→`refresh_panels()`）里的东西，所以常规请求里那一相（`outline_and_live_range`）从 1 次变 0 次。
- **声明只有一处**：`src/cli/embedded_python.cpp` 的声明表里一行 ⇒ 四个前端一次到位（`test_84` 两向对账）。

### 2. 读数：两条答案的格集对着判（一次真跑，miku + lamb，离屏窗口）

生产者：`python tests/test_106_the_appearance_leaves_the_ordinary_answer.py -v`。普通答案 24 格；**点名**那条答案 = 那 24 格 + **恰好**四格：`upload_fingerprint` / `upload_frame` / `upload_vertices` / `upload_indices`。
点名那条的值（原始）：`upload_fingerprint=b5f589f107bd9b9e629702a37e46fedf18868e45ab49c0d20da1b1f5e2904638`、`upload_frame=0`（= 会话此刻那一帧）、`upload_vertices=25164`、`upload_indices=100233`。
点名**之后**再问一条普通命令：那四格**缺席**（不是空串、不是上一次那四格）。
那条按需的只读 op（`widgets`）那块活控件读数照旧只在那条请求的答案里：普通答案 21 格，`widgets` 答案 = 那 21 格 + 恰好 `widgets` 一格。

**逐位相同**：同一台窗口、同一帧（frame 5）、同一 profile 下，点名那条答的指纹 `30f4e0d2f9533fd0ec89df4d87f6922bd55c25304a7d3d37d35eb327461d4d54` 与"窗口此刻手里那份场景"读出来的指纹逐位相同，而且它就是**改动前那条收尾**交出去的那一枚。生产者：`python build/test-tmp/pcc0506/fingerprint_check.py <exe> <label>`。

### 3. 相位：常规括号 0 次装配、点名括号 2 次

生产者：`python build/test-tmp/pcc0506/twobins.py <exe> <label>`（控制端口，离屏窗口；每个括号 = 读一次相位 → 跑**一条**命令 → 再读一次）。

| 请求 | 改动前 duration_ms / `viewport_assembly` | 改动后 duration_ms / `viewport_assembly` |
| --- | --- | --- |
| `set_frame(5)` | 73 / **3 次 38.6 ms** | 26 / **0 次** |
| `select_bone(2)` | 177 / **3 次 122.5 ms**（重放 2 次 68.7 ms） | 22 / **0 次**（重放 0 次） |
| 同帧 `set_frame(5)` | 88 / 3 次 46.4 ms | 21 / **0 次** |
| `select_bone(2)` 再来一次 | 152 / 3 次 106.9 ms | 19 / **0 次** |
| `edit_pose` | 438 / 5 次 81.5 ms | 427 / 2 次 86.8 ms（编辑自己那条路照旧） |
| 点名 `appearance()` | ——（那条命令不存在） | 41 / **2 次 13.6 ms** |

### 4. 那个数：真资产上普通命令落到个位数毫秒（**进程内**）

生产者（两条构建、同一条命令、同一个脚本）：

```
export PATH=<主检出>/.dsh/qt/6.11.2/msvc2022_64/bin:$PATH; export QT_QPA_PLATFORM=offscreen
./build/mmdm_gui.exe python --model C:/Users/korac/.playground/tda/miku.pmx \
  --motion C:/Users/korac/.playground/lamb/lamb-long.vmd --profile stable \
  --script build/test-tmp/pcc0506/probe_rich.py
```

机器前提（脚本自己打出来的那一行）：`Windows-11-10.0.29683-SP0 / 14 cpu(s)`；醒着的机器、离屏窗口。
"改动前"那一列是**同一个工作树里** `git stash` 之后重新 `mise run build` 出来的 70bbe6b 二进制（与改动后逐格可比）。

| 命令（进程内 `time.perf_counter()`） | 改动前 | 改动后 |
| --- | --- | --- |
| `select_bone(2)` | **7.315 ms** | **0.090 ms** |
| `select_bone(3)` | 7.383 ms | 0.024 ms |
| 同帧 `set_frame(0)` | **7.320 ms** | **0.024 ms** |
| `set_frame(300)` | 361.584 ms | 306.977 ms |
| 擦到 300 之后再 `select_bone(4)` | 108.791 ms | 0.091 ms |
| 同帧 `set_frame(300)` | 377.684 ms | 0.074 ms |
| `appearance()`（点名） | —— | 16.667 ms |

**如实记两件与票面数字有关的事**：
1. 票面那句"今天 120 / 112–134 ms"是 master（票 01 之前）在**主检出**那份构建上量的（`notes-scale.md` 条件 1）。**这条 base（01–04 已合入）在本工作树的构建上，进程内已经是 7.3 ms**：05/06 之前，一条普通命令在进程内付的就是装配那一步（全顶点蒙皮 + 两遍哈希）= **7.2 ms**，见 §5 反证 1 的那一跑。单看"个位数毫秒"这条闸，7.3 ms 与 10 ms 只差一个身位；这一票把它压到 0.02–0.09 ms（**130 倍**），而跨过闸看得见的那条是端口那条路（177 → 22 ms）。
2. 主检出那份 `build/mmdm_gui.exe`（同是 70bbe6b 的提交）在这台机器上**逐格慢 2–17 倍**（同脚本：`select_bone(2)` 81.6–124.3 ms、`open_model` 376.8 ms vs 本工作树 294.5 ms、`open_motion` 653.0 vs 329.7 ms）。所以 **"改动前"只认本工作树里 stash 之后重建的那一份**；主检出那份只用来对**逐位的值**（指纹），不用来对时间。

### 5. 反证（真的跑过，红过的原文）

1. **把"每条命令都装配"放回去**（`AppSession::finish()` 里加回 `name_the_appearance(&outcome)`）⇒ 新模块的相位判据红：
   ```
   [FAIL] ...test_the_viewport_assembly_phase_does_not_move_over_an_ordinary_bracket:
   an ordinary command: the viewport assembly ran 2 time(s) inside this bracket; this bracket is
   supposed to run it exactly 0 ({"calls": 2}). More means a command nobody named still assembles the batch it uploads
   ```
   同一跑进程内的数回到 7.393 / 7.313 ms（那条闸的上限是 10 ms ⇒ 它当时仍绿：这一臂只够把相位那条撞红）。
2. **把四格塞回每一条答案**（`session_executor.cpp` 里给每条命令都传 `&appearance`）⇒ 三条红，第一条逐格点名：
   ```
   [FAIL] ...test_an_ordinary_answer_carries_no_upload_fingerprint_and_no_widget_readings:
   an ordinary session command's answer carries upload_fingerprint, upload_frame, upload_indices,
   upload_vertices: the batch of bytes the viewport uploads (the assembly and its fingerprint) is
   supposed to be **absent** from an ordinary answer and assembled only when a request names it
   [FAIL] ...test_putting_the_appearance_back_into_every_answer_turns_that_criterion_red: the control arm is red to begin with: [...]
   [FAIL] ...test_the_appearance_is_absent_after_it_was_not_asked_for: ...
   ```
   两次都改完源码重建、跑完之后还原并重跑成绿（windows-pitfalls 第 1 条）。
3. **常驻反证臂**（不用重建就能红的那一臂，跟着模块一起留在快档里）：同一条判据函数喂给"每条命令都装配"的那一份键集（`ordinary ∪ 四格`）必须红并逐格点名；控制臂先自证两条真实读数本来是绿的。那个数的判据也有一条常驻臂（把**同一个括号里那条命令**在端口那条路上报的 `duration_ms` 喂进去必须红 —— 那一笔账带着每次调用的地板，不是个位数毫秒）。

### 6. 判据：`tests/test_106_the_appearance_leaves_the_ordinary_answer.py`（快档，9 条）

`mise run test --no-build --pattern "test_106*" -j 4` ⇒ **9/9 绿**；`[MODULE] module=test_106_the_appearance_leaves_the_ordinary_answer cases=9 blocks=1 window_cold_starts=2 window_cold_start_budget=2`（两次冷启：一台离屏窗口跑整串请求 + 那一次进程内计时）。
模块自己打出来的原始读数（先 print 后 assert）：

```
[T106] bracket an ordinary command: mmdm.session.select_bone(2)
[T106]   duration_ms=21 queue.waited_ms=0 ok=True refused=False
[T106]   edit_digest calls=0   evaluation_replay calls=0   motion_encode calls=0
[T106]   outline_and_live_range calls=0   state_and_log calls=10   viewport_assembly calls=0
[T106] bracket the appearance named: mmdm.session.appearance()
[T106]   duration_ms=81 queue.waited_ms=0 ok=True refused=False
[T106]   evaluation_replay calls=0   motion_encode calls=0   outline_and_live_range calls=1
[T106]   state_and_log calls=15   viewport_assembly calls=2
[T106] the premise: Windows-11-10.0.29683-SP0, 14 cpu(s), offscreen window
[T106] an ordinary answer's cells: [... 24 格 ...]
[T106] the named request's cells:  [... 那 24 格 + upload_fingerprint/upload_frame/upload_indices/upload_vertices ...]
[T106] an ordinary response's cells: [... 21 格 ...]
[T106] a widgets answer's cells:    [... 那 21 格 + widgets ...]
[T106] the in-process run: rc=0 premise=Windows-11-10.0.29683-SP0 14 cpu(s)
[T106]   per-call same_frame_set_frame     0.025 ms
[T106]   per-call select_bone              0.057 ms
[T106] the named request's fingerprint: b5f589f107bd9b9e629702a37e46fedf18868e45ab49c0d20da1b1f5e2904638
[T106] the viewport widget's own scene: {"frame": 0, "fingerprint": "b5f589f1...", "instances": 1, ...}
[T106] the named request answered: {"upload_fingerprint": "b5f589f1...", "upload_frame": 0, "upload_indices": 100233, "upload_vertices": 25164}
```

### 7. 重锚：逐条写出改了什么、为什么它判的还是同一件事

| 判据 | 改之前读什么 | 改之后读什么 | 为什么它判的还是同一件事 |
| --- | --- | --- | --- |
| `tests/test_92_control_port.py` 的 `handover_problems()` | "这条请求**跑了东西**吗"（`ran`） | "这一串请求里有**几条点了名**"（`named`，一个计数） | 它判的一直是"窗口显示的就是会话此刻的样子"：那条收尾现在只在有人**点名要外观**时跑，所以计的正是点名的那几条；另一半（跑了东西而没人点名 ⇒ 一次都不推）是这一票新增的那个真值。 |
| 同上 `test_only_a_request_that_ran_something_moved_the_widgets` | 逐条请求按 `ran` 判 | 逐条按 `named` 判（改名） | 同一条读数（widgets op 报的 handover 计数），判的仍是"哪几条请求推了控件"。 |
| 同上 `test_the_handover_count_is_the_number_of_requests_that_ran_something` | 全场计数 == 跑过东西的请求数 | 全场计数 == 点名的那几条（改名） | 整场对账仍然成立，分母从"跑过东西"换成"点了名"。 |
| 同上那一步的请求串（load / set_frame / edit / undo） | 一条请求（脚本或算子） | load/set_frame/undo 的脚本末尾加 `mmdm.session.appearance()`；edit 那一步 = invoke 那条 + 紧跟一条点名请求 | 那几步判的是"编辑之后窗口显示的是会话此刻那份"：现在读它的人要先**要**它（点名），这正是这一票的口径；算子那条路自己也有一条（"它不推"）。 |
| 同上两条反证臂 | `handover_problems(..., True/False)` | `(..., 2/0)` | 反证臂量的是同一个差：点名了却没推 / 没点名却推了。 |
| `tests/test_59_window_wiring.py` 的 `one_place_problems()`（端口那一半） | "那一处的入口恰好 2 个（run_operator + run_script）" | "入口恰好 1 个（run_script），而 run_operator 必须 **0** 次" | 判的仍是"「显示会话此刻的样子」只有一处、而且只有该进的那条请求进"：能进的那条换成**可以点名**的那条（`run_script`）；`run_operator` 不能点名，所以一次都不许进。三条反证臂（再抄一份判据 / 摘掉入口 / 搬进 run_request）一条不动、仍然红。 |
| 那个数的判据（新模块） | —— | 进程内量的两条命令（`select_bone`、同帧 `set_frame`）必须 < 10 ms | 票面要的那个数：先打原始数字与机器前提再断言。 |

**没有改的**（一个字节都没动，因为它们读的是"窗口自己的命令路"那一份，而那条路是**要画**的调用方、自己点名）：`test_59` / `61` / `62` / `64` / `66` 里读 `[STEP] ... upload=` 与 `[VIEWPORT] ... conclusion_upload= / camera=` 的那些判据、`tools/check_portable.py` 的 `judge_window_path`、`test_105_evidence_leaves_the_ordinary_answer.py`（证据那条点名与外观这条各管各的）。`src/gui/main.cpp` 也**没有改**：探针逐 op 读的 `outcome.upload_*` 现在是 `MainWindow::apply_outcome`（要画的那一方）点名写回同一份结论里的，所以那几格的值逐位不变。

### 8. 一处诚实记下的读数移动

同一台离屏窗口上，改动前 `widgets` 报的视口相机矩阵是 `3bac2570…`、改动后是 `b563f3bb…`（**字节指纹逐位相同**，只有相机矩阵那一格动了）。原因是那一格按装配时的宽高比算：改动前每一条请求的收尾都会把窗口的宽高交给会话，改动后只有点名的请求交 —— 第一次交之前那次装配用的是会话手上那份（还没交过）的宽高。新模块判的两处一致（点名那条答的指纹 == 窗口自己那份场景的指纹）与既有判据都不读那一格（`test_92` 只判它是一个 sha256）。这一格**没有**被拿来做这一票的判据；如实记在这里。

### 9. 全量档查出来的那一条：按下快门那一刻，窗口还**没被交过**（快档为什么看不见它）

**红的那一条**：`tests/test_15_packaged_acceptance_extended.py::TheAgentDrivesThatWindowThroughTheShimTest::test_the_bytes_that_window_hands_over_are_fingerprinted` —— 全量档 **2584 通过 / 1 红**（`build/test-results/20261010T042236Z-full-j8.txt`）。它单独就能复现（46 s）：

```
mise run test --no-build --pattern 'test_15_packaged_acceptance_extended.py' -j 2
AssertionError: '6dcaee48...' != '2e0572c4...'
: the sha256 the session command reported is not the sha256 of the bytes on disk
```

`shot <路径>` 写出来的那张图与紧接着由 `py` 跑的同一条会话命令写出来的那张**不是同一批字节**：第一张的 sha 每次都不一样，第二张稳定。

**快档为什么看不见它**：这一族在快档里的判据读的全是**读数**，不是**像素** —— `test_105/106/107` 读端口那条路的答案（点名那四格、`widgets` 报的"窗口手里那份场景"的指纹、相位累计），`test_59/61/62/64/66` 读窗口自己那条命令路的 `[STEP]` / `[VIEWPORT]` 行。两边读的都是 `ViewportScene::fingerprint`，而**两种写法下它都是对的**：错的是**像素什么时候落下去**。唯一一读像素的判据（`test_15`）住在全量档：它要**打包产物**（快档不打包），所以快档里它一次都没跑过。

**改的是什么**：`session screenshot`（`shot` 那个动词走的就是它）在抓之前自己把会话交给窗口（`MainWindow::show_the_session_now()`），这一次点名就地付掉、端口那条收尾不再交第二遍；并且抓之前抽一遍事件（`QCoreApplication::processEvents`）—— 交出去的那批字节排在事件队列里（视口那份场景的 GPU 上传与面板重排都是），不抽事件的话抓到的仍是上一批像素（实测：只把次序换过来那一版，第一次快门 63748 字节、视口一片空；第二次 84385 字节、画着模型）。详见票 06 §7。

**红/绿原文**（同一个工作树、两条构建；反证那一版 = 把推送挪回"整条请求之后"，也就是这一票改动之前的那一版）：

红（`build/test-results/20261010T045623Z-pattern-j2.txt`，`[RESULT] passed 5, failed 2`）：

```
[FAIL] test_110_first_press_shows_the_session.TheFirstPressShowsTheSessionTest.test_the_first_press_after_a_cursor_move_writes_the_sessions_own_state:
the first press after the cursor moved to frame 40: the first press wrote ffcbc51cff3c305b96cca7ee442c2369ffa74aea456c3e6b1d1889b78b7e959d and a second press in the same state wrote c38d92f64af20c2d176bca46dc260c835434f9869cda356f1d2a2b1029e2b26f (at-40-first.png vs at-40-second.png): the first picture is not the session's state as it stands now
the first press after the cursor moved to frame 40: the two files on disk differ as well (ffcbc51c… vs c38d92f6…)
the first press after the cursor moved to frame 0: the first press wrote c38d92f64af20c2d176bca46dc260c835434f9869cda356f1d2a2b1029e2b26f and a second press in the same state wrote 53f1828db067fa1a3ed8813199b695f67b1ae8cc0549c2e2880cb4540bbb49f0 (at-0-first.png vs at-0-second.png): the first picture is not the session's state as it stands now
the first press after the cursor moved to frame 0: the two files on disk differ as well (c38d92f6… vs 53f1828d…)
[FAIL] test_110_...test_a_first_press_that_photographs_an_unhanded_window_turns_that_criterion_red: the control arm is red to begin with: [...]
```

那四行里最直白的一条：挪回帧 0 之后**第一次**按快门写出来的字节（`c38d92f6…`）与帧 40 的**第二次**快门**逐字节相同** —— 窗口还停在帧 40 那张画上（照片落后整个交接一步）。

绿（同一份源码重建之后：新判据 `build/test-results/20261010T044628Z-pattern-j2.txt` 与 `20261010T044846Z-pattern-j2.txt`；全量档那一条 `build/test-results/20261010T045503Z-pattern-j2.txt`）：

```
[RESULT] passed 7, failed 0, errored 0, skipped 0, unknown 0
[T110] press at-40-first.png  reported sha256=48ba56b3604d6b0f39dad8932b72e0843ea9c9e132b5abd30ea4a00ef75dd36d bytes=84297 1280x800; on disk sha256=48ba56b3… (84297 bytes)
[T110] press at-40-second.png reported sha256=48ba56b3604d6b0f39dad8932b72e0843ea9c9e132b5abd30ea4a00ef75dd36d bytes=84297 1280x800; on disk sha256=48ba56b3… (84297 bytes)
[T110] cursor -> frame 40  session says frame=40 end_frame=40; handovers 1 -> 2 -> 3
[T110]   viewport before the first press: {"camera_matrix_sha256": "", "fingerprint": "", "frame": 0, "instances": 0}
[T110]   viewport after the first press:  {"camera_matrix_sha256": "885b5487…", "fingerprint": "a7960d8b…", "frame": 40, "instances": 1}
[T110] press at-0-first.png   reported sha256=afcc857a5d74f2ba62c494d2d797625cd62654156e2195ab27da9bd3ed26c00b bytes=80210
[T110] press at-0-second.png  reported sha256=afcc857a5d74f2ba62c494d2d797625cd62654156e2195ab27da9bd3ed26c00b bytes=80210
[RESULT] passed 37, failed 0, errored 0, skipped 0, unknown 0   ← 全量档那条判据（46.8 s）
```

**这一票新增的那条常驻判据**：`tests/test_110_first_press_shows_the_session.py`（快档，7 条，一台**真显示**窗口，预算 1）。它判两帧（40 / 落回 0）上"挪一次游标之后**第一次**按的快门 == 同一状态的第二次"，外加"两帧写出来的字节彼此不同"（否则"两次相同"可以靠一张永远不变的图满足）、"那条按需的只读 op 报的视口就是会话此刻那一帧、指纹是 sha256、至少一个实例"、"`handovers` 一次点名走一格"（不是交两遍）、以及三条常驻反证臂（第一次照的是没被交过的窗口 / 交了两遍 / 两帧同一张图 ⇒ 必须红）。机器前提由模块自己先打出来（`Windows-11-10.0.29683-SP0, 14 cpu(s), a windows window, the pendulum fixture`）。

**整跑**：快档 **2195 通过 / 0 红**（`build/test-results/20261010T050625Z-fast-j8.txt`，`-j 8` 175.7 s；新判据那一格 `[MODULE] ... cases=7 blocks=1 window_cold_starts=1 window_cold_start_budget=1`），全量档那条判据所在模块 **37/37 绿**（`build/test-results/20261010T045503Z-pattern-j2.txt`，46.8 s）。受这一票改动的既有判据三条都绿：`test_92` 的"窗口跟着端口走"（含 `handovers` 那个计数）、`test_28` 的会话截图那一组、`test_98` 的"经包装程序改一次动作、那张 PNG 跟着变"。
