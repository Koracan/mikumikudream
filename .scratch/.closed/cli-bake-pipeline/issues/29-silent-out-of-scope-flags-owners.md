# 29: 票 23 审计表里的"越界项" —— 其它算子静默忽略它无法履行的 flag

**Status:** done

**来源：** 票 23（`23-report-silently-ignores-out-of-scope-flags.md`）把 `report` 修好，并在 §2 审计表里把
其余算子逐条记下、**越界项一律没有顺手改**，标「报 owner」。本票就是那些 owner 项：同一条纪律、同一张表。

**纪律（沿用票 23）：** 凡是操作子无法履行的 flag，不许静默忽略。要么履行，要么 **rc=2 + 点名那个 flag +
说清它需要什么才能生效**。**rc 的语义是判定结果，不是"跑完了"。**

**口径：** 首选 rc=2；只有证明「仓库内已有调用方/测试就是这么传」时才允许退成**点名**的 WARN（不是泛泛的
WARN）。全票只有一条退成 WARN（`physics_selftest --profile`），证据在下面。

---

## 1) 逐条：决定 + 理由 + 改前实测

| # | 操作子 | flag | 触发条件 | 改前实测（本票复测） | 决定 | 理由 |
|---|---|---|---|---|---|---|
| 1 | `bake` | `--output` | 同时给了 `--output-dir` | **rc=0**；只用 `--output-dir`，`--output` 指的目录**连建都不建**（`ls` 说不存在） | **rc=2**，点名 `--output and --output-dir` | 首选口径。别名与本体指向**两个不同的目的地**，没有可辩护的优先级；旧行为"静默挑一个"正是本类缺陷。没有调用方这么传（见 §3 ①） |
| 2 | `bake` | `--substeps` | 同时给了 `--physics off` | **rc=0**；日志 `physics OFF ... 4 substep(s), 0 step(s)`，只改 manifest 里的计数器 | **rc=2**，点名 `--substeps` 与 `--physics on` | 首选口径。没有 stepper 就一步都不走，结果与不给 `--substeps` 相同；仓库里 `--physics off` 只有一处（`tests/test_06_bake.py:446`），那一行没有 `--substeps`（见 §3 ②） |
| 3 | `dump_bones` | `--substeps` | 不给 `--profile` | **rc=0**；`cmp` 两份 JSONL **逐位相同**（stdout 只在 `eval.physics_not_advanced` 那条 WARN 的文字里有 `N substep(s), step_seconds` 的差） | **rc=2**，点名 `--substeps` 与 `--profile <name\|path>` | 首选口径。没有 profile 就是 NullPhysicsStepper，子步一步不走，产物逐位相同；所有 `dump_bones --substeps` 调用点都带 `--profile`（见 §3 ③） |
| 4 | `physics_selftest` | `--profile` | 任何值 | **rc=0**；`--profile stable` **连一条 WARN 都没有**（`grep -c WARN` = 0），恒用 `builtin-mmd`；只有未知名字有一条 WARN | **点名 WARN**（**不升 rc=2**） | 口径允许的唯一一条：**仓库内既有调用方就是这么传的**且断言 rc=0 —— `tests/test_01_cli.py:116`（`--profile does-not-exist-yet`）、`:126`（`--profile builtin`）、`:175`（Python `execute_operator("physics_selftest", profile="builtin")`）三处。升 rc=2 会当场打破三条既有用例；改坏既有脚本比静默忽略更糟 |
| 5 | `physics_probe` | `--model` `--model2` `--model2_offset` | 同时给了 `--synthetic` | **rc=0**；结果 `source = synthetic:three-modes`，PMX 被静默丢弃 | **rc=2**，逐个点名 | 首选口径。`--synthetic` 走内置场景表，PMX 分支根本不进；没有任何调用方这么传（见 §3 ④） |
| 5 | `physics_probe` | `--instances` | 不给 `--synthetic` | **rc=0**；`--instances 5` 与不给它 **JSON 逐位相同** | **rc=2**，点名 `--instances` 与 `--synthetic` | 首选口径。model 模式下每个 PMX 恰好一个实例，K 无意义；所有 `--instances` 调用点都在 `--synthetic` 路径上（见 §3 ④） |
| 6 | `export_abc` | `--substeps` | 不给 `--profile` | **rc=0** + **显式点名 WARN**：`--substeps 2 is recorded but has NO effect: there is no --profile, so the physical world is not advanced` | **保持现状**（不升 rc=2） | ① 不是静默——WARN 点名了 `--substeps` 与 `--profile`；② 值**真的**进了 manifest（`physics.profile_name="none"`、`physics.substeps=2`，实测），所以不是"完全无效果"；③ 调用点（`tests/test_07_export_abc.py:189`、`tools/blender_abc_check.bat:79/83/102`）都是 `--profile` + `--substeps` 成对出现，没有"误用需要拦"的证据。本票只**钉住**它不许退化成静默（`test_29` 的 `ExportAbcSubstepsKeptTest`） |

## 2) 改了哪几处

| # | 文件 | 改动 |
|---|---|---|
| 1 | `src/report/flag_scope.h` / `.cpp`（票 23 建，唯一一份表） | 按**同一形状**扩：`bake_flag_scope_error` / `dump_bones_flag_scope_error` / `physics_probe_flag_scope_error`（空串 = 没问题，否则一行点名）；`scope_refusal()` 是三处共用的同一段文本骨架（report 的输出逐字未变）；`physics_selftest_profile_warning()` 是唯一一条 WARN 文本，inline 在头里 |
| 2 | `src/cli/main.cpp` | 四个算子在 `execute` **之前**统一拦 -> rc=2 + 一行点名（原来是 report 专用） |
| 3 | `src/bake/bake_operator.cpp` | 算子内再调**同一份表**（`mmdm_bake -> mmdm_report`，链接允许），覆盖 Python 的 `execute_operator` 与任何直接调用者；顺带把 `--output-dir`/`--output`/`--substeps` 的 help 写明约束 |
| 4 | `src/eval/dump_bones_operator.cpp` | 只改 help 与文件头注释（写明 `--substeps` 需要 `--profile`、以及守卫为什么只在 CLI） |
| 5 | `src/operators/physics_selftest_operator.cpp` | 发点名 WARN + help 写明"`--profile` 没有任何效果" |
| 6 | `tests/test_29_silent_flags.py`（新增，21 个用例） | 六条各一组：越界 -> rc=2/点名 WARN、**正对照**（正确用法下 flag 仍然真的生效）、help 契约；export_abc 那条钉住"显式 WARN + 值进 manifest" |

**守卫放在哪、为什么**（链接方向逼出来的，不是偷懒）：

- 表只有一份（`src/report/flag_scope.cpp`）。CLI 统一调它 -> rc=2。
- `bake` 链接了 `mmdm_report`，所以算子里也能调同一份表（Python 入口也覆盖到）。
- `dump_bones`（`mmdm_eval`）与 `physics_probe` 的守卫**只在 CLI**：`mmdm_report -> mmdm_eval`，
  让 eval/physics 反向依赖 report 会是一条没写进 CMakeLists 的隐式依赖；而测试缝只有 CLI（plan §7）。
  这一点写在 `flag_scope.h` 与 `dump_bones_operator.cpp` 的文件头。
- `physics_selftest`（`mmdm_operators`）同理，它的 WARN **文本**放在 `flag_scope.h` 的 inline 函数里
  —— 实现仍然只有一份，不需要新的链接依赖。

## 3) 调用点 grep（改之前做的；改完全量 483 绿 = 没有任何调用方落在新守卫上）

```
① bake 的目的地
   $ git grep -n '"bake"' tests tools scripts | grep -- --output
   test_06_bake.py:85/552/553/554/555/581、test_08_h1.py:47/471、test_08_h2.py:48、
   test_23_report_flag_scope.py:47、test_c3_append_translate.py:298、tools/verify_manifest_e2e.py:97
   -> 全部只用 --output-dir；没有一处同时给 --output 与 --output-dir。
② bake --physics off
   $ git grep -n -- --physics tests tools scripts
   tests/test_06_bake.py:446（--physics off，没有 --substeps）、:553（--physics maybe，非法值那条由算子报）
③ dump_bones --substeps
   test_04_eval.py:571-572（--substeps 4 + --profile stable）、test_05_eval_seam.py:72-73/157/168、
   test_11_rest_vs_pose.py:60（eval_probe，自带 profile 校验）、test_23:77-78（dump_bones 不带 --substeps）
   -> 每一处 --substeps 都带 --profile；票 23 审计表那句"原本只是参数位预留"已被票 05 接上真物理。
④ physics_probe
   $ git grep -n -- --instances tests tools scripts
   test_05_physics.py:327/431、test_05_profile.py:290 -> 全部是 --synthetic 路径
   $ git grep -n -- --model2 tests tools scripts
   test_05_physics.py:458/485/509-510 -> 全部是 --model 路径，没有 --synthetic
⑤ physics_selftest --profile（唯一退成 WARN 的证据）
   tests/test_01_cli.py:116（does-not-exist-yet）、:126（builtin）、:175（python profile="builtin"）
   -> 三处都断言 rc=0；所以只能点名 WARN，不能 rc=2。
⑥ export_abc --substeps
   tests/test_07_export_abc.py:189/349/413、tools/blender_abc_check.bat:79/83/102 -> 全部带 --profile
```

## 4) 三种状态的实测

被测二进制：本 worktree 的 `build/mmdm.exe`（实现提交 `1ac3db0`，本票面是它的后继提交）；fixture 在 `assets/fixtures/`。

### ① 改前（在基线二进制上实测；这就是"能红用例"红的原因）

```
$ ./build/mmdm.exe bake --model assets/fixtures/single-body-drop.pmx --output <o1> --output-dir <o2> --profile profiles/stable.json --end 5
rc=0
[OK] bake (model '単体落下', 3 bones, frames 0..5, profile 'stable' v1, 2 substep(s), physics on)
$ ls -d <o1>   -> No such file or directory        # --output 的目录连建都不建
$ ls <o2>      -> manifest.json single-body-drop_baked.vmd

$ ./build/mmdm.exe bake ... --substeps 4 --physics off --end 5
rc=0
[INFO] bake: evaluated frames 0..5 (6 frames) x 3 bones | physics OFF: ... (profile 'stable', 4 substep(s), 0 step(s), ...)

$ ./build/mmdm.exe dump_bones --model chain-hang.pmx --motion chain-hang.vmd --start 0 --end 20 --output d-no.jsonl
$ ./build/mmdm.exe dump_bones ... --output d-sub4.jsonl --substeps 4
rc=0 / rc=0；cmp d-no.jsonl d-sub4.jsonl -> 逐位相同（"FILES IDENTICAL"）；
stdout 只差：eval.physics_not_advanced 的文字里 "1 substep(s), step_seconds=0.0333333333" vs "4 substep(s), step_seconds=0.00833333333"

$ ./build/mmdm.exe physics_selftest --profile stable
rc=0；grep -c WARN = 0；第一行恒为 [INFO] profile=builtin-mmd ...

$ ./build/mmdm.exe physics_probe --synthetic three-modes --model assets/fixtures/chain-hang.pmx --frames 5 --output x.json
rc=0；instances[0].source = synthetic:three-modes          # PMX 被丢
$ ./build/mmdm.exe physics_probe --model chain-hang.pmx --frames 5 --output a.json
$ ./build/mmdm.exe physics_probe --model chain-hang.pmx --frames 5 --instances 5 --output b.json
rc=0 / rc=0；cmp a.json b.json -> 逐位相同

$ ./build/mmdm.exe export_abc ... --substeps 2 --output chain.abc
rc=0；[WARN] --substeps 2 is recorded but has NO effect: there is no --profile, so the physical world is not advanced
```

### ② 改后（rc=2 / 点名 WARN）

```
$ ./build/mmdm.exe bake ... --output <o1> --output-dir <o2> ...
[FAIL] bake: refusing to run because these flags would have no effect here, and the green exit code would then be
read as a verdict that was never judged: --output and --output-dir were both given: bake takes exactly one output
destination, and there is no defensible winner between two different ones (the old behaviour picked --output-dir
and never created --output's directory). Give exactly one of --output / --output-dir. ...
rc=2；<o1>/<o2> 都没被建出来

$ ./build/mmdm.exe bake ... --substeps 4 --physics off ...
[FAIL] bake: ... --substeps (it needs --physics on: with --physics off no stepper is supplied, so not a single
substep is taken and the flag only changes the recorded counters). Drop --substeps, or turn --physics on. ...
rc=2

$ ./build/mmdm.exe dump_bones ... --substeps 4
[FAIL] dump_bones: ... --substeps (it needs --profile <name|path>: without a profile dump_bones supplies no
PhysicsStepper, so no substep is ever taken and the dumped samples are byte-identical to a run without --substeps). ...
rc=2

$ ./build/mmdm.exe physics_selftest --profile stable
[WARN] --profile 'stable' has NO effect on physics_selftest: this operator always runs the compiled-in builtin-mmd
recipe (it never loads a profile file), so the result is the same as without the flag
rc=0   # 故意的：既有调用方（test_01_cli.py:116/126/175）断言 rc=0
$ ./build/mmdm.exe physics_selftest --profile does-not-exist-yet
[WARN] --profile 'does-not-exist-yet' has NO effect ... ; unknown profile 'does-not-exist-yet': falling back to the
builtin default (named profiles arrive with ticket 05)      # 旧子串一字未改，test_01 照旧绿

$ ./build/mmdm.exe physics_probe --synthetic three-modes --model chain-hang.pmx ...
[FAIL] physics_probe: ... --model (--synthetic <scene> builds a built-in scene, so no PMX file is opened at all
and this flag is dropped). ...   rc=2
$ ./build/mmdm.exe physics_probe --model chain-hang.pmx --instances 5 ...
[FAIL] physics_probe: ... --instances (synthetic scenes only: with --model/--model2 every PMX is exactly one
instance, so K cannot change anything). ...   rc=2

$ ./build/mmdm.exe export_abc ... --substeps 2 --output chain.abc     # 6：零变化（保持现状）
[WARN] --substeps 2 is recorded but has NO effect: there is no --profile, ...      rc=0
```

### ③ 正对照（flag 在**正确**用法下仍然真的生效 —— 证明不是把功能关掉了）

```
$ bake --output <dir> ...          -> rc=0，manifest.json + single-body-drop_baked.vmd 都在（单独用也照旧工作）
$ bake --output-dir <dir> ...      -> rc=0，同上
$ bake --physics off（不给 --substeps）-> rc=0，日志 "physics off"
$ bake --physics on --substeps 2 vs 4（single-joint-pendulum, --end 10, --ground-truth）
      -> 两份 gt.jsonl 不同（cmp: differ at byte 196, line 3）；manifest.physics.substeps = [2, 4]
$ dump_bones --profile stable --substeps 2 vs 4（chain-hang, 0..20）
      -> 两份 JSONL 不同（cmp: differ at byte 224, line 3）
$ physics_selftest（不给 --profile）-> rc=0、无 WARN、7 条 [OK]、N=2 / steps=180
$ physics_probe --synthetic collision-demo --frames 3          -> rc=0，instances=2
$ physics_probe --synthetic collision-demo --frames 3 --instances 1 -> rc=0，instances=1（K 真的生效）
$ physics_probe --model chain-hang --frames 3                  -> rc=0
$ physics_probe --model chain-hang --model2 chain-hang --model2_offset 1,0,0 --frames 3 -> rc=0，instances=2
$ export_abc --profile profiles/stable.json --substeps 2       -> rc=0，manifest.profile_name='stable'、substeps=2，
                                                                  且**没有**那条 "has NO effect" 的 WARN
```

### ④ 反证（把守卫拿掉 -> `test_29` 当场红）

做法：`src/cli/main.cpp` 的 `if (!problem.empty())` 短路成 `false &&`、`src/bake/bake_operator.cpp` 里的
算子内调用注释掉、`src/operators/physics_selftest_operator.cpp` 的 WARN 关掉；`tools\build.bat` 重新构建后跑。

```
$ python tests/run_all.py --mmdm build/mmdm.exe --pattern "test_29*.py"
Ran 21 tests in 2.068s
FAILED (failures=10)
FAIL: test_both_destinations_are_refused_and_both_flags_are_named
AssertionError: 0 != 2 : [INFO] bake: model '単体落下' ...          # ① 回到 rc=0
FAIL: test_substeps_with_physics_off_is_refused                   AssertionError: 0 != 2   # ②
FAIL: test_substeps_without_profile_is_refused                     AssertionError: 0 != 2   # ③
FAIL: test_instances_without_synthetic_is_refused                  AssertionError: 0 != 2   # ⑤b
FAIL: test_synthetic_with_model_is_refused                         AssertionError: 0 != 2   # ⑤a
FAIL: test_synthetic_with_the_second_model_and_offset_is_refused（--model2 / --model2_offset 两个子用例）
FAIL: test_builtin_alias_still_exits_zero                          AssertionError: "--profile 'builtin'" not found
FAIL: test_known_profile_value_now_warns_and_names_the_flag        AssertionError: '[WARN]' not found
FAIL: test_unknown_profile_keeps_the_old_wording_and_still_exits_zero
```

**注意哪几条没有红**（反证的对照组，说明反证不是"把开关全关了就全红"）：

- `ExportAbcSubstepsKeptTest` 两条**照旧绿** —— 它本来就没加守卫（决定 6 = 保持现状），
  反证里也不该红；
- 所有**正对照**用例照旧绿 —— 说明"越界拒绝"与"正确用法仍然生效"是两件独立的事，
  拿掉守卫不会让正对照变红（否则正对照根本证明不了它该证明的东西）。

还原（`git checkout --` 三个文件）+ 重新构建后：`test_29` 21/21 绿，全量 483 绿。

### ⑤ 全量数字

| 状态 | 用例数 | 结果 |
|---|---|---|
| 基线（`fix-t29-silent-flags` 起点的集成 HEAD `3ed7181`） | 462 | **OK**（票 26 已修掉 `test_02_fixtures` 那条已知红） |
| 本票实现后（`1ac3db0` + 票面） | 483 = 462 + `test_29` 21 | **OK** |

命令：`C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe tests/run_all.py --mmdm build/mmdm.exe`
（本树构建、本树跑；没有用 `--allow-stale-binary`）。

## 5) 未证 / 未改（别让它们烂掉）

1. **`physics_probe --instances K` 当 K ≥ 场景实例数** 时仍然静默（`keep_instances < scene.models.size()` 才动手）。
   票 23 的审计表只列了"没有 `--synthetic`"这一条，本票**只修列出的那条**，没有顺手扩。
   （K ≥ 实例数 也可以说"保留前 K 个"已被平凡满足，但它现在**连一行日志都没有**，与本次纪律形状相同。）
2. **`physics_probe` 的 help 没有同步**（`src/physics/**` 不在本票边界内）：
   它的参数表里 `--synthetic`/`--model`/`--instances` 的行还写着旧说法。契约本身由 CLI 的 rc=2 守着。
3. **`export_abc --substeps` 升 rc=2 被本票决定不做**（理由见 §1 第 6 条）；如果将来要升，先改
   `test_07_export_abc.py` / `blender_abc_check.bat` 的调用习惯，别反过来把 WARN 悄悄删掉。
