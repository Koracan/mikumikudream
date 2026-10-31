# 14: 三处小债：第三份产物、空话注释、删掉名字的残影

**Status:** resolved

票 13 收尾时留下三处小债，都不改行为，但都该有人接。

## 要做的

1. `tests/test_379` 的 A/B/C 三臂现在只量 `build/mmdm.exe` 与 `build/mmdm_gui.exe` 两份；**第三份交付产物 `build/portable-build/mmdm.exe`** 也要量（它今天同样是 4 个名字 / 6 处、`TEST INJECTION` 0 处）。若那份产物不存在（没跑过 `mise run portable-build`），按既有规矩 skip 并打印缺哪个文件、找过哪些候选路径与取回命令，不许静默绿。
2. `src/core/physics_snapshot.h:189` 那三行注释（“只在 contact-lifecycle 那套状态开着时才量”）在票 11 删掉那个开关之后是空话：删掉或改成今天的事实。`src/core` 此前不在任何票的边界里，这一票认领它。
3. `tests/` 里还有 9 个 `.py`、27 处引用着票 11 删掉的 7 个名字（清不存在的环境变量是无操作，但那是历史清单）：清掉。**只清清理清单里的字符串，不许顺手改任何断言。**

## 边界

- 产品只许动 `src/core/physics_snapshot.h` 的注释；判据只许动 `tests/test_379*` 与那 9 个文件里的清场清单。
- 不改任何读数、不改任何断言、不加任何 `$MMDM_*` 开关。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿；`-j 4`。

## 验收

`mise run build` 绿（两份产物）；`test_379*` 绿（含第三份产物的那一臂）；整档 `mise run test --tier fast --no-build -j 4` 绿（`unknown` 也不许有）；`mise run lint` 绿。

## 判不了什么

写清：第三份产物若不存在时那一臂 skip 掉了什么；那份产物与 `build/` 那一对是不是同一份源码构建的（若不能证明就写清）。

## Report

状态：完成。分支 `hook-debts`，基点 `282fe07b`（与 `main` 同一提交）。产品只动了 `src/core/physics_snapshot.h` 的注释，判据只动了 `tests/test_379*` 与四个文件的清场清单，一个断言没改。

### 一、第三份产物也进了 A/B/C 三臂

- `tests/test_379_the_artifact_claims_no_test_injection.py` 里，原来的 `artifact_paths()` 拆成 `pair_paths()` 与 `portable_path()`，再由 `artifact_entries()` 给出三份（路径, 取回命令）：`build/mmdm.exe`、`build/mmdm_gui.exe`、`build/portable-build/mmdm.exe`。便携那份认 mise.toml 里已有的 `$MMDM_PACK_EXE_DIR`（默认 `build/portable-build`），没有新增 `$MMDM_*` 开关；`$MMDM_EXE` 已经指着便携那一份时不重复判。
- A/A2/B/B2/C/C2 都遍历同一个 `artifacts()`，所以三份各判一次；`[T379] the artifact under judgement:` 与三行 A/A2 都点名三份路径。
- 存在时：`build/portable-build/mmdm.exe` 10810368 B，sha256 `5494673f5abb0904e1491f195cb60f313da5ec7d0a1a4bde45cc33bef4474e29`；按 06 §3.3 那 12 个名字数，它和 `build/mmdm.exe` 一样是 4 个名字 / 6 处（`SNAPSHOT_INTERVAL` ×2、`SNAPSHOT_CAPACITY` ×2、`SESSION_HOST_CLAIM_HOLD` ×1、`SESSION_HOST_PUBLISH` ×1），判成"删"的 7 个名字 0 处，`TEST INJECTION` 0 处。B 臂在偏移 5405184 塞进去后必红，C/C2 在同一偏移仍绿。窄跑 `build/test-results/20261030T235648Z-pattern-j4.txt`：`counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 不存在时（`mise run portable-build` 之前那条路）：`artifact_bytes()` 的既有规矩在 `setUpClass` 里抛 `SkipTest`，整个模块的 6 条一起 skip（不是只把第三臂标灰），skip 理由原样带三样东西：缺的是 `build/portable-build/mmdm.exe`；候选按顺序标存在与否（1) `build/mmdm.exe` present、2) `build/mmdm_gui.exe` present、3) `build/portable-build/mmdm.exe` missing）；第三行给出取回命令 `mise run portable-build`，另两行是 `$MMDM_EXE` 与 `$MMDM_PACK_EXE_DIR` 的实际取值。窄跑 `build/test-results/20261030T235407Z-pattern-j4.txt`：`counts: cases=6 passed=0 failed=0 errored=0 skipped=6 unknown=0 => green`，6 条 `[SKIP-CENSUS]` 各带同一段理由 —— 不许静默绿这一条由 skip 计数与理由行守，不靠绿。
- 那一臂判的是"第三份产物的字节里没有这句自称、没有那七个名字"，与它是不是真的被 `mise run pack` 装进 zip 无关。

### 二、空话注释

- `src/core/physics_snapshot.h` 第 189-190 行那三行（"只在 contact-lifecycle 那套状态开着时才量"）已整段删掉，没有换成新注释。今天的事实由赋值处自己说：`BulletPhysicsStepper::snapshot_readings()` 只要 stepper 存在就写 `out.measured = true`；没有 stepper 的世界保持 `false` 与零值。
- 这个文件只少了注释字节，代码 token 一个没动。

### 三、残影：只清清场清单

`grep -rn 'MMDM_PHYSICS_SNAPSHOT_SKIP\|SNAPSHOT_LIFECYCLE\|NO_WRITEBACK_GATE\|CONTINUE_RESETS\|SNAPSHOT_NUDGE\|NO_INERTIA_UPDATE\|BAKE_NO_NONFINITE_GATE' tests/` 命中的 9 个 `.py` 分三类：

- 有清场清单字面量的 4 个，清了：`tests/preroll_host_bones_support.py` 的 `INJECTIONS` 从 8 个名字减到 2 个（留下 `SNAPSHOT_INTERVAL` / `SNAPSHOT_CAPACITY`）；`tests/test_291_the_four_contact_scenarios_rewind.py` 的 `INJECT_ENV` 去掉 2 个；`tests/test_292_the_world_is_rebuilt_only_when_it_must_be.py` 的 `INJECTIONS` 去掉 2 个；`tests/test_111_one_world_machinery_two_policies.py` 的 `INJECT_ENV_ALL` 去掉对 `CONTINUE_RESET_ENV` 的引用。
- 只有 docstring 历史的 4 个，没动：`tests/test_290_a_rewind_replays_the_tail.py`（2 处）、`tests/test_303_the_snapshot_holds_the_real_world.py`（2 处）、`tests/test_304_a_snapshot_set_that_covers_the_film.py`（1 处）、`tests/test_77_non_finite_readings.py`（2 处）—— 这些是"为什么这条臂删了"的记录，不是清场清单。
- `tests/test_379*` 没动它的名单：那七个名字是判据本身，删除它等于删断言。

清后同一条 grep 是 6 个文件 / 21 处，全部是有意留下的：`test_379` 13、`test_290` 2、`test_303` 2、`test_304` 1、`test_77` 2、`test_111` 1（`CONTINUE_RESET_ENV` 常量本身）。没有改任何断言。

发现的新问题：`tests/test_141_a_run_keeps_no_window.py` 仍从 `test_111` 导入 `CONTINUE_RESET_ENV`，并用它设置 `MMDM_PHYSICS_CONTINUE_RESETS=1` 再跑一遍 `continue_probe`。开关已删，这一趟今天是普通探针的重复，它只断言 rc 与 JSON 非空，不判 reset 的差别。它不在那 9 个文件里，也不属于清场清单，按边界没动，留给下一张票决定删不删。

### 四、验收

| 项 | 命令 | 读数 |
| --- | --- | --- |
| 构建 | `mise run build` | rc 0；`build/mmdm.exe` 10809856 B（sha256 `9d3af4947d7e0a8c69780187285e99c5cd1066efe5d946ce8472abb2a138bf84`）、`build/mmdm_gui.exe` 13295616 B（sha256 `bb8494400d0f7a367af012b6ea60c68d15a2d2d7b925e78b864b8d9ed4626844`） |
| 便携构建 | `mise run portable-build` | rc 0；`build/portable-build/mmdm.exe` 10810368 B |
| `test_379*`（三份都在） | `mise run test --tier fast --no-build --pattern 'test_379*' -j 4` | `counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green`；`build/test-results/20261030T235648Z-pattern-j4.txt` |
| 整档快档 | `mise run test --tier fast --no-build -j 4` | `counts: cases=2458 passed=2458 failed=0 errored=0 skipped=0 unknown=0 => green`；`build/test-results/20261031T000902Z-fast-j4.txt`；elapsed=709.0s |
| lint | `mise run lint` | rc 0，无输出 |

整档那趟的 header 是 `@282fe07b … dirty=yes … exe-sha256=9d3af494…`（`stale=no`）：改动就是这次要提交的这六个文件，提交在其后，测试跑的是同一份字节。

### 五、判不了什么

- 第三份与 `build/` 那一对是不是同一份源码构建的：产物字节里没有 provenance，判据也读不到构建日志。能说的只有：两次构建的 source dir 是同一个工作树、同一个 commit `282fe07b`（外加这次未提交的注释/判据改动），编译器相同；便携构建多出的 `MMDM_PORTABLE_BUILD=ON` 只碰到嵌入 Python 那一块，字节数因此差 512 B（10809856 → 10810368）。若有人把一份旧的便携 exe 放进 `build/portable-build/`，这条尺子照样只按它的字节判，判不出它是哪一次构建。
- 第三臂只判 `build/portable-build/mmdm.exe`，不判同目录的 `mmdm_gui.exe`（打包输入只要 mmdm.exe，票也只点了这一份）。
- `$MMDM_PACK_EXE_DIR` 指到别处时，第三臂跟着它走，不保证那就是字面上的 `build/portable-build`。
- 判不了"名字不在产物里、但那条分支还在"（名字与分支是两件事，这段话留在 test_379 的 docstring 里）。
- 第三份不存在时整个模块 skip，`build/` 那一对也不会以绿记账；这是既有 `artifact_bytes()` 规矩的下界，不是静默绿，但覆盖比"只 skip 第三臂"保守。

### 六、边界

- 改动只有六个跟踪文件加这一页：`src/core/physics_snapshot.h`、`tests/test_379_the_artifact_claims_no_test_injection.py`、`tests/preroll_host_bones_support.py`、`tests/test_111_one_world_machinery_two_policies.py`、`tests/test_291_the_four_contact_scenarios_rewind.py`、`tests/test_292_the_world_is_rebuilt_only_when_it_must_be.py`，以及本页的 Status 与这份 Report。
- 没有 `worktree` / `push` / `rebase` / `amend` / stash；一个提交收下改动与本页。
