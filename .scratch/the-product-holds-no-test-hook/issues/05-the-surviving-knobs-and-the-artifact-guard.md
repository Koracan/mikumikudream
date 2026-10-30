# 05: 活下来的那三个旋钮改名，并立一条产物级的守门判据

**Status:** claimed

删到最后，产品里还打印 `TEST INJECTION` 的只剩三条，而它们**不是**错误逻辑分支，是合法的那三类（配置 / 世界输入模拟 / 把导出停在进度边界）。问题是它们借用了那句话的措辞——于是"交付 exe 里不许出现 `TEST INJECTION`"这条守门判据今天立不起来。这一票把措辞改对，并把守门判据立起来。

## 要做的

1. 三条活下来的，改措辞（不许再自称 test injection），并在需要时改名，让名字本身说清它是干什么的：
   - `$MMDM_TIMELINE_TIME_BASE`（产品旋钮，与 `--time-base` 同一组值）：要么不再打警告，要么改成"配置"的口径。
   - `$MMDM_TIMELINE_INJECT_WORLD_INPUT` / `_FRAME`（世界输入模拟）：改名去掉 `INJECT`，警告说清"世界输入来自环境，这是对外部世界的模拟，不是正常路径"。
   - `$MMDM_EXPORT_HOLD`（把导出停在进度边界，好走到取消/进度那一步）：警告说清同上。
   改名的连带改判据里的名字（`tests/` 里逐处；改名之后 `grep` 老名字必须是零命中）。

2. 立一条**产物级**守门判据（号 **379**）：交付的 `build/mmdm.exe` 的字节里不许出现 `TEST INJECTION` 这个字符串。读的是 exe 的字节（产物），不是 `src/` 的文本；红里点名"在哪一段偏移找到它"。
   - 反证从外面伪造：把一段带那句话的字节写进一份**副本** exe（或把候选字节表在判据内存里塞进一条），判据必红并点名。
   - 这条判据自己也要能答"产品换一种同样正确的写法它仍绿"：它判的是产物里没有那句自称，而不是某个具体名字。

## 验收

`mise run build` 绿；`grep -rn 'TEST INJECTION' src` 零命中；`grep -rn 'INJECT' src` 只剩你判为合理的那几处并说明；`test_379*` 绿；`mise run lint` 绿。

## 判不了什么

产物里没有那句话，不等于产品里没有为判据存在的分支——那一条由各票的"删/留"表守，本条只是最后一道粗糙的边界。

## Report

状态: 完成（一处依赖 03 的合并次序，见第三节）。

### 一、活下来的三条：改措辞、改名

| 旋钮 | 原措辞 | 现在 | 为什么留、为什么改（或改名） |
| --- | --- | --- | --- |
| `$MMDM_TIMELINE_TIME_BASE`（`src/session/timeline.cpp`） | "is injected … This is a TEST INJECTION (counter-proof …)" | "is set … This is the configured time base of this session, not the default one (frame number / fps is an exact rational)" | 产品配置旋钮：它与 `--time-base` 是同一组值。**不改名** —— 它已经是产品面（CLI 参数、`src/gui/timeline_cli.cpp`、`src/session/timeline_dump_operator.cpp` 与 80+ 个判据引用它），改名只会造一次无谓的连带 |
| `$MMDM_TIMELINE_INJECT_WORLD_INPUT` / `_FRAME` → `$MMDM_TIMELINE_WORLD_INPUT_FROM_ENV` / `_FRAME`（`timeline.cpp`、`timeline_world.cpp`） | 名字里带 INJECT，警告自称测试注入 | 名字说清来源：世界输入来自环境；警告与两条 fail 文本改成 "the world input of this session comes from the environment … a simulation of an outside world, not a normal path" | 世界输入的模拟（换掉本会话的一个世界输入，让导出策略看见不同的水印）—— 对外部世界的模拟，留 |
| `$MMDM_EXPORT_HOLD`（`src/session/app_session_load.cpp`） | "is injected … a TEST INJECTION" | "is set … a simulation of an outside world holding the flight where it is, not a normal path" | 把导出停在第一条帧进度边界上（走到取消/进度那一步）。名字本来就说清了是"停住导出"，只改措辞。它不改答案、不改产物字节、不改退出码 |
| `$MMDM_EXPORT_PROGRESS`（`src/operators/export_report.h`） | "is injected … It is a TEST INJECTION, not a normal path: it opens a window …" | "is set … (a simulation of an outside world watching an export, not a normal path: it changes no answer, no product byte and no exit code)" | 主控点名交给我：这一条是"把导出停在进度边界"的外部模拟，正确答案是改措辞而不是删。原措辞里 "it opens a window" 那半句也删了 —— 它写的是另一条（EXPORT_HOLD）的事实 |

一条都没删：这三类（产品配置旋钮 / 世界输入模拟 / 只为取读数存在的缝）不是错误逻辑分支。删了它们，float 时间基、世界输入重建、导出取消与进度那几条判据就没有现场。

连带改的判据（只改名字，读数一个没动）：`tests/test_111_one_world_machinery_two_policies.py`、`test_290_a_rewind_replays_the_tail.py`、`test_291_the_four_contact_scenarios_rewind.py`、`test_292_the_world_is_rebuilt_only_when_it_must_be.py`、`test_303_the_snapshot_holds_the_real_world.py`、`test_344_an_edit_that_misses_physics.py`、`test_345_an_edit_on_a_frame_the_world_is_not_on.py`、`test_346_the_bones_above_the_hosts.py`、`test_357_the_frame_cache_forgets_one_model.py`、`test_358_the_frame_the_cache_keeps_is_the_frame.py`。老名字全仓零命中（`grep -rn 'TIMELINE_INJECT_WORLD_INPUT' .` 空）。

`test_15_timeline.py` 的两条断言原来读的是 "TEST INJECTION" 这句话（"没设变量就出现这句自称"）。产品不再说这句话之后它们会变成永远绿的空判词，所以改成读产品自报的旋钮名：没设 `$MMDM_TIMELINE_TIME_BASE` 时日志里不出现任何关于它的行（要判的仍然是"默认那条路不被打扰"）。

### 二、判据 379（产物级）

`tests/test_379_the_artifact_claims_no_test_injection.py`，三臂：

- A：交付产物（`--mmdm` 指的那份，默认 `build/mmdm.exe`）的字节里不许出现 14 字节的 "TEST INJECTION"。红里点名偏移量与那一段字节。**只读产物字节，不读 `src/` 的文本**。
- B（反证，从外面伪造）：把同一份产物复制到 `build/test-tmp/t379-the-artifact-claim/`，在正中（`len/2` = 5412864）塞进那 14 字节；同一把尺子必红、点名那个偏移，并判两份字节除这一处之外逐位相同。产品里为它没有留任何开关。
- C（"产品换一种同样正确的写法仍绿"的答案）：同一个偏移塞一段同样合法的措辞（`this export reads its own progress (a simulation of an outside world, not a normal path)`），命中数不变 —— 它判的是一句自称，不是某个旋钮名、某一行、某种措辞。

判不了什么：只判票面点名的 `build/mmdm.exe`（窗口程序那个 exe 不在这条射程里，那一片归 03 的收尾 grep）；也不判"产品里没有为判据存在的分支"。

### 三、我这棵树上的读数

- `mise run build` 绿（`build/mmdm.exe`，10825728 B，exe-sha256 c9c09706…）。
- `test_379*`：B、C 两臂绿；**A 臂红**，逐字：`the delivered artifact …\build\mmdm.exe is 10825728 byte(s) long and carries 'TEST INJECTION' 1 time(s): offset 8332124: b"[WARN] $MMDM_OPERATOR_READING_ARM=%s is injected: this is a TEST INJECTION (the counter-proof of 'a reading writes not one accounting line"`。
- 这一臂红的不是 379 自己：全产物只剩这 1 处，来自 `src/registration/registration.cpp:181`（`$MMDM_OPERATOR_READING_ARM`）—— 03 号票判它"删"，按主控定的次序（先合 03、再合 05）合完即绿。我另用一份**只把那 14 字节换掉、别的字节一个不动**的副本跑过同一条判据：3/3 绿（`--mmdm build/test-tmp/…/mmdm-without-the-one-leftover.exe`，exe-sha256 5cc4ae6f…）。那份副本只是本地读数，跑完已删，不在提交里。
- 受影响的判据 `-j 3`：`test_111*|test_290*|test_291*|test_292*|test_303*|test_344*|test_345*|test_346*|test_357*|test_358*|test_15_timeline*|test_139*` → 65/65 绿（75.7s）。
- 测试机器那一侧的守卫（新模块的形状：scratch 只有一个落点、没有本机路径、不读 `src/`、登记表）：`test_scratch_files_have_one_root*|test_no_machine_local_paths_in_tests*|test_158*|test_fixture_channel_discipline*` → 22/22 绿。
- `mise run lint` 绿。

### 四、grep 收尾

- `grep -rn 'TEST INJECTION' src`：**我这一片零命中**。剩 10 行，全在别人的片：`src/gui/properties_panel.cpp`(1)、`src/gui/session_executor.cpp`(3)、`src/gui/shell.cpp`(3)、`src/gui/the_catch_up_seam.cpp`(1)（都是 03 的 `src/gui/**`）、`src/registration/registration.cpp`(1)（03）、`src/gpu_render/skin_arms.cpp`(1)（02）。
- `grep -rn 'INJECT' src`（大写）：就是上一条那 10 行，一条不多。
- 小写 `inject` 在我这一片剩下的、判为合理的：`src/session/timeline.h` 的 `inject_world_input_mode_` / `inject_world_input_frame_` / `injected_world_input_` / `apply_world_input_injection`，以及 `src/core/physics_stepper.h` 与 `src/physics/**` 的 `inject_world_inputs(swap)` 那一族接口（换掉一个世界输入的入口，我的代码只是调用它）。它们不是产品面、不进产物字节；而 `timeline.h` 与 `src/physics/**` 不在这张票的可动范围内（02、01 正在改它们），这一票不动。
