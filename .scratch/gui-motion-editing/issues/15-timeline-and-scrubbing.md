# 15: 时间轴与擦洗

**What to build:** 能擦洗、能播放，且擦到哪一帧都得到同一个结果。

**Blocked by:** 13

**Status:** done（分支 `impl/t15-timeline`，基线 master `be13acc`，实现 commit `e8a0ef8` + 跟进 commit `c1f7545`；落地记录、七条验收的原始输出与 tech lead 裁决的落地记录见下面的 Comments）

- [x] 时间轴显示、逐帧擦洗、播放/暂停，帧率与时间基无关
- [x] **擦洗不变性**：同一帧从顺序播放 / 直接跳转 / 先跳到后面再回来三条路径到达，结果逐位相同
- [x] 帧缓存只是加速：关掉缓存后结果不变
- [x] 物理语义仍按 ADR-0009：任意帧的结果 == 从起始帧连续跑到该帧的结果
- [x] 擦洗不写入编辑数据，不进撤销栈

## Comments

**分支:** `impl/t15-timeline`　**基线:** master `be13acc`
**实现 commit:** `e8a0ef8eca19d342975504aeb1ec91bfdff0c066`（src/gui/**、tests/test_15_timeline.py、docs/build/qt-gui.md §14）
**跟进 commit:** `c1f7545eccdd24b11a0ab90c7189e6a488cb2533`（tech lead 裁决 ①②③④ 的落地：docs §14.10/§14.11 + "注入必须响亮"的断言；src/gui/** 一行未动）
**说明:** 所有命令都在工作树 `D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t15` 下跑；Qt 用
`D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64`（`$MMDM_QT_ROOT`）；解释器用钉死的
CPython 3.14.6。证据脚本住在 `build/tmp/`（gitignore，不进 git）。

### 0. 一句话结构：时间轴也是**两半**（与票 14 的视口同一个形状）

| 半边 | 文件 | 缝 |
|---|---|---|
| **数据路径**（帧号 -> 连续求值 -> 骨/顶点指纹 / 帧缓存 / 编辑数据只读摘要 / 帧号->时刻） | `src/gui/timeline.{h,cpp}`、`src/gui/timeline_cli.{h,cpp}` | 无头 `--timeline-dump <file.json>` |
| **控件**（帧号/时刻标签、逐帧擦洗滑块、播放/暂停、数据行） | `src/gui/timeline_panel.{h,cpp}`（objectName 仍是票 13 的 `mmdm_timeline`） | 无头探针 `--timeline-probe`；真窗口 `--timeline-window [--timeline-shot <png>]` |

「两条路打的是同一份数据」这句话在时间轴上的落法：**控件调的是同一个会话的同一行代码**
（`TimelinePanel::apply_frame` -> `TimelineSession::go_to`，播放的每一滴答 -> `advance()` ->
`go_to(上一帧 + 1)`）；而数据那一份本身与**既有 CLI 出口**逐位对账（见 §10）。

### 1. 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/timeline.h/.cpp`（新） | 数据路径：装载 -> 起始帧 -> 连续求值（物理真的推进）-> 蒙皮 -> 六个子摘要 + 指纹 -> 帧缓存 -> 帧号->时刻的有理数 -> 编辑数据只读摘要。**零蒙皮/四元数数学**：全部复用 `SkeletonEvaluator::evaluate/skin`、`BulletPhysicsStepper`、`resolve_physics_profile`。 |
| `src/gui/timeline_cli.h/.cpp`（新） | `--timeline-dump` / `--timeline-scrub` / `--timeline-play` / `--timeline-probe` / `--timeline-window` / `--timeline-shot` / `--no-frame-cache` 与它们的数据参数（`--model/--motion/--start/--end/--frame/--profile/--substeps`）。三个注入只走环境变量。 |
| `src/gui/timeline_panel.h/.cpp`（新） | 真的时间轴控件（票 13 的 `TimelinePlaceholder` 与 `mmdm_timeline_hint` 删掉）。QSlider + 播放/暂停按钮 + 帧号/时刻标签 + 数据行；定时器 33ms 只影响 Qt 的节拍。 |
| `src/gui/shell.{h,cpp}`（改） | 占位控件换成 `TimelinePanel`（**控件树与 objectName 一个字都没变**）；`MainWindow::timeline()` 给探针/窗口模式直接拿指针（理由同票 14 的 `viewport()`）。 |
| `src/gui/main.cpp`（改） | 只加**入口**（时间轴模式的解析与分派）与 `--help` 那一段。平台默认值（`QT_QPA_PLATFORM` 为空 ⇒ offscreen）一个字没改。 |
| `tests/test_15_timeline.py`（新） | 32 条用例（7 个类：数据路径与 ADR-0009 / 擦洗不变性与缓存 / 时间基 / 编辑数据 / 缓存污染反证 / 参数纪律 / 控件探针 + 票 13 契约）。 |
| `docs/build/qt-gui.md`（**只追加** §14） | 语义、命令、指纹表、缓存的三句话、时间基、编辑数据的记账与边界。 |

**没有**新增可执行目标、**没有**新增 `src/<dir>`（`file(GLOB CONFIGURE_DEPENDS)` 自动收本目录 `.cpp`），
所以票 22 的 census 表与 `tools/*.bat` 都不用动。

### 2. 语义核心（ADR-0009）：**擦洗到第 N 帧 ≠ 孤立地求值第 N 帧**

* 擦洗到 N ⇒ `TimelineSession::seek_world` 从**起始帧连续跑**到 N（往前逐帧推进；第一次从起始帧开始）；
* 往**回**擦（N → M）⇒ 从起始帧**重建**再连续跑到 M —— 走 `BulletPhysicsStepper::begin_frame` 的
  world-rewound（`frame <= last_frame` ⇒ `reset_world()` + `build()`），也就是 `eval_probe` 自检的那条
  能力。**用它，不绕开它**：往回擦的请求上 `rewound=true`，并且「同一帧第二次算出来必须与第一次逐位
  相同」由进程内的 `frame_mismatch` 守卫追认；
* 起始帧**显式钉住**（`evaluator.set_start_frame(request_.start_frame)`），起始帧内不推进物理。

### 3. 验收① 无头数据路径（原始输出）

```text
> build\mmdm_gui.exe --timeline-dump build\tmp\tl\single.json --model assets\fixtures\single-joint-pendulum.pmx --motion assets\fixtures\single-joint-pendulum.vmd --timeline-scrub 5
[INFO] timeline: request 0 scrub frame=5 cache=miss key=5 world=-1->5 rewound=no physics_advanced=yes wrote_edit=no
         bone_sha256=0566bee0c26db5954f9ab9d730687448e420099d742877cc43240901fa9ef57e
         world_sha256=a7124ea59c8b32a84ac2121967e799eabd9b0fbe4ef007c92c3b1aa39ae68dbf
         local_sha256=6286e04451ddec52a923fd5c758522236edd356035a438c6ab18981518e9da1b
         vertex_sha256=e74ed0385cf8a1de78c747a02d6a32599ed72b59dd1809472f9450c04f9a4795
         normal_sha256=7d36b11cc2b0a79a3ef8ddcb8d513ec84e6f706c457bca78a529a58c7d7c3cd3
         pose_sha256=7b359c11d10749064d33b37c15ceebc1567d14416e6392d49f6273f69484051e
         fingerprint=9b2b680ea69a77bffd815eb3ecf62edba18b7bbe653e338570470eab9a6320ee
         time=5/30 seconds=0.16666666666666666 edit_sha256=e6cd32869ef98c4fc8af132e20a25325c6c699ad47302ab20646669d07776dd0
[OK] timeline: 擦洗一个字节的编辑数据都没写（模型/动作/静置骨架/顶点/实例变换的只读摘要逐位不变，编辑记录 0 条）
[OK] gui timeline dump: path=…\build\tmp\tl\single.json model='単関節振り子' motion=…\single-joint-pendulum.vmd frames 0..40 fps=30 requests=1 evaluations=6 cache_hits=0 cache_misses=1 rewinds=0 frame_cache=on edit_unchanged=true edit_records=0 bytes=5199
[INFO] gui timeline dump: 最后一个请求 frame=5 fingerprint=9b2b680e… bone=0566bee0… vertex=e74ed038… cache=miss（这三条指纹就是「它实际会拿去显示的那份数据」）
[INFO] gui timeline dump: 帧号 -> 时刻 = 帧号/30（有理数，绝不做浮点累加）；越界/坏参数一律点名，不静默夹取。
rc=0
```

JSON schema = `mmdm_gui.timeline.dump/1`：每个请求一条，含
`index/kind/frame/cache/cache_key_frame/world_frame_before/world_frame_after/rewound/physics_advanced/wrote_edit/frame_mismatch/cache_mismatch/edit_sha256/time{fps,numerator,denominator,seconds}/frames{…六个子摘要…}`，
外加整串请求的 `edit_before_sha256/edit_after_sha256/edit_unchanged/edit_records_*/evaluations/cache_hits/cache_misses/rewinds/cache_size`
与一张「帧号 -> 指纹」的表（三条路径比的就是它）。

### 4. 验收② 擦洗不变性：三条路径到第 8 帧（+ 第四条：关缓存）

```text
A play 0-8                       rc=0 fp(8)=0ab6840477c3ff3082d807ea9c31eef317c473b69f94edabfb6a791d3fd2b9d6 evals=9   hits=0 rewinds=0
B scrub 8                        rc=0 fp(8)=0ab6840477c3ff3082d807ea9c31eef317c473b69f94edabfb6a791d3fd2b9d6 evals=9   hits=0 rewinds=0
C scrub 12,8                     rc=0 fp(8)=0ab6840477c3ff3082d807ea9c31eef317c473b69f94edabfb6a791d3fd2b9d6 evals=22  hits=0 rewinds=1
D scrub 0..8 --no-frame-cache    rc=0 fp(8)=0ab6840477c3ff3082d807ea9c31eef317c473b69f94edabfb6a791d3fd2b9d6 evals=9   hits=0 rewinds=0
三条路径的六个子摘要逐位相同: True
C 的第 8 帧: rewound=True world=12->8 cache=miss
逐帧 play == 直接跳转: True          （0..8 每一帧都单独跑一次「直接跳转」来比，不只比目标帧）
逐帧 缓存 on == 缓存 off: True
```

* **逐帧比**（不只比目标帧）是有意的：坏掉的缓存会让**中间某一帧**变成前一帧的数据，
  只比目标帧会漏掉（这正是 §5 的反证抓到的形态）；
* `C` 的 `evals=22` = 先跑 0..12（13 次）+ 往回擦时从起始帧重建再跑到 8（9 次）；
  `rewinds=1` 说明往回擦真的走了回溯重建那条路。

### 5. 验收③ 帧缓存只是加速器（正控 + 两条反证）

**正控（同一个序列 5,3,5）：开缓存 vs 关缓存**

```text
cache on  rc=0 evaluations=10  hits=1 misses=2 fp(5)=9b2b680ea69a77bffd815eb3ecf62edba18b7bbe653e338570470eab9a6320ee
cache off rc=0 evaluations=12  hits=0 misses=0 fp(5)=9b2b680ea69a77bffd815eb3ecf62edba18b7bbe653e338570470eab9a6320ee
缓存命中那一条: {"index": 2, "kind": "scrub", "frame": 5, "cache": "hit", "world_frame_before": 3, "world_frame_after": 3, "rewound": false, …}
```

关缓存后**同一个序列**整串请求的六个子摘要与指纹**逐位相同**（用例
`test_frame_cache_off_is_bit_identical_and_still_accelerates` 逐帧比），而缓存**真的**省了求值
（10 < 12）。命中那条的世界停在原地（`3 -> 3`）= 它一次求值都没做 —— 这才是"加速"的字据。

**反证③a（注入，自动化）**：`$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one`（缓存**查询**键 = 帧号 - 1）

```text
> set MMDM_TIMELINE_CACHE_CORRUPT=off-by-one && build\mmdm_gui.exe --timeline-dump … --timeline-play 0-8
rc=1
[FAIL] timeline: 帧缓存交回的是**别的帧**的数据（请求第 1 帧，命中的键 0 记的是第 0 帧）。缓存只是加速器：它必须逐位给出「连续跑到被请求那一帧」的结果。
[FAIL] gui timeline dump: 上面点名的那条不变量没过（rc=1；JSON 仍然落在 …\corrupt.json，它就是红在哪里的字据）
第 1 帧指纹 == 第 0 帧指纹（= 拿到的是前一帧的数据）: True
第 1 帧 != 直接跳转的第 1 帧: True
mismatch 条数=4
（不注入时同一条命令 rc=0、六个子摘要逐帧与直接跳转相同 —— 正控见 §4 的 "逐帧 play == 直接跳转"）
```

**反证③b（源码级：先红 → 还原 → 绿）**：把 `cache_lookup_key()` 改成永远
`frame - 1`（= 缓存永远交回前一帧），**重建**后跑 `tests/test_15_timeline.py`：

```text
[P1 缓存查询键错开一位（= 缓存永远交回前一帧）]
   RED rc=1  失败的用例 14 条
     FAIL: test_every_frame_of_play_equals_a_direct_jump (…ScrubInvarianceTest…)
     FAIL: test_frame_cache_off_is_bit_identical_and_still_accelerates (…ScrubInvarianceTest…)
     FAIL: test_cache_hit_returns_exactly_the_fresh_run_bytes (…ScrubInvarianceTest…)
     [FAIL] timeline: 帧缓存交回的是**别的帧**的数据（请求第 1 帧，命中的键 0 记的是第 0 帧）。…
     [FAIL] timeline: 帧缓存交回的是**别的帧**的数据（请求第 3 帧，命中的键 2 记的是第 2 帧）。…
     Ran 32 tests in 7.920s
     FAILED (failures=14)
   还原（并 touch 源文件）+ 重建后：
   GREEN rc=0 Ran 32 tests in 8.482s
```

（工具坑照票 13/14 的记账：Windows 的复制会保留 mtime ⇒ 还原之后**必须 touch 源文件再重建**，
否则跑的还是那份"坏"的二进制 —— 驱动脚本里 `os.utime(SRC, None)` 就是为它写的。）

### 6. 验收④ 帧率/时间基无关（整数帧 + 30fps 的有理数）

```text
exact     rc=0 seconds=['0', '0.033333333333333333', '0.066666666666666666', '0.10000000000000001', '0.13333333333333333', '0.16666666666666666', '0.20000000000000001']
float-fps rc=0 seconds=['0', '0.033333333333333333', '0.066666666666666666', '0.10000000000000001', '0.13333333333333333', '0.16666666666666666', '0.19999999999999998']
Python 独立算：exact=0.2  acc=0.19999999999999998  (acc != exact: True)
large: rc=0 numerator=100000 denominator=30 seconds=3333.3333333333335 (== 100000/30: True)
```

* 默认路径每个请求都满足 `numerator == frame`、`denominator == 30`、`float(seconds) == frame/30`
  （期望值是 Python 用**整数除法**独立算的，不是从实现里抄的）；帧 100000 也逐位精确 ⇒ 它**不**累加误差；
* 反证（注入 `$MMDM_TIMELINE_TIME_BASE=float-fps`，把映射改成「每帧 += 1/fps」）：第 6 帧起就与精确值
  不等（**0.19999999999999998** vs **0.20000000000000001**）⇒ 「每个请求的 seconds 必须逐位精确」那条当场红；
* **源码级**反证（把默认路径也改成浮点累加，重建）：

```text
[P2 帧号->时刻改成浮点 fps 累加（永远走累加那条路）]
   RED rc=1  失败的用例 2 条
     FAIL: test_large_frame_number_does_not_drift (…TimeBaseTest…)
     FAIL: test_seconds_is_the_exact_rational_frame_over_fps (…TimeBaseTest…)
     AssertionError: 3333.3333333309592 != 3333.3333333333335
     AssertionError: 0.19999999999999998 != 0.2 : 第 6 帧的时刻不是精确的 frame/30：0.19999999999999998
     Ran 32 tests in 8.804s
     FAILED (failures=2)
   还原 + 重建后：GREEN rc=0 Ran 32 tests in 8.778s
```

* 播放定时器的 33ms 只是 Qt 的节拍（`playback_timer_interval_ms()` = 1000/30），它不参与求值也不参与时刻。

### 7. 验收⑤ 擦洗不写编辑数据、不进撤销栈（正控 + 反证）

```text
> build\mmdm_gui.exe --timeline-dump … --timeline-scrub 0,1,2,3,2,1,0
clean rc=0 unchanged=True before=e6cd32869ef98c4f after=e6cd32869ef98c4f records=0
（逐请求的 edit_sha256 全部等于 before；--timeline-probe 每一步都报 edit_records=0）
```

反证（注入 `$MMDM_TIMELINE_WRITE_EDIT=2`：擦洗到第 2 帧时往动作里写一个键）：

```text
inject rc=1 unchanged=False records=1 wrote=[False, False, True]
[FAIL] timeline: 擦洗到第 2 帧时往动作里写了一个键（轨道 '支点'，现在 3 个键）：这是票面第 5 条**禁止**的事（擦洗不写编辑数据、不进撤销栈）。
[FAIL] timeline: 擦洗**写进了编辑数据**（edit 摘要 e6cd3286… -> ded787b1…，编辑记录 +1）：票面第 5 条禁止这件事（擦洗不许写编辑数据、不许进撤销栈）
```

**源码级**反证（每一次擦洗都写一个键）：

```text
[P3 擦洗往动作里写一个键（每一次擦洗都写）]
   RED rc=1  失败的用例 21 条
     FAIL: test_scrub_writes_no_edit_data (…EditDataTest…)
     FAIL: test_write_edit_injection_is_caught (…EditDataTest…)
     [FAIL] timeline: 擦洗到第 0 帧时往动作里写了一个键（轨道 '支点'，现在 3 个键）：…
     [FAIL] timeline: 擦洗到第 1 帧时往动作里写了一个键（轨道 '支点'，现在 4 个键）：…
     Ran 32 tests in 7.896s
     FAILED (failures=21)
   还原 + 重建后：GREEN rc=0 Ran 32 tests in 8.907s
```

**编辑数据只读摘要的覆盖面**（登记的范围，不是"完全证明"）：模型源字节（`source_bytes` = 盘上那份文件的
内容）、静置骨架（`Bone` 全部字段，含 origin/付与/IK）、顶点与索引、材质、形态、刚体/关节/软体、
动作（全部关键帧的数字与原字节）、实例变换、场景对象表、时间轴范围。**不**覆盖姿态通道与物理世界状态
（运行期状态，物理每帧都在写它）以及纹理/显示枠/追加 UV（本仓没有写路径碰它们）。

### 8. 验收⑥ 全量（**带 Qt**）

```text
```text
> set MMDM_QT_ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64
> cmd //c "tools\test.bat"
…
Ran 878 tests in 264.254s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 878 个用例全部通过
[OK] tests
```

（878 = 基线 **846** + 本票 **32**；**skip 0 条**不变 —— 本票没有新增任何 skip。
「Ran ≥846 + 你新增 / OK / [SKIP-CENSUS] 0 条」三条同时满足。）

三个必须全绿的模块（也在上面那次全量里；这里单独再跑一遍取干净输出）：

```text
=== test_13_gui_shell.py      Ran 9 tests  … OK  [SKIP-CENSUS] 0 条   （冒烟 13/13）
=== test_14_viewport.py       Ran 25 tests … OK  [SKIP-CENSUS] 0 条
=== test_28_gui_screenshot.py Ran 19 tests … OK  [SKIP-CENSUS] 0 条
=== test_15_timeline.py       Ran 32 tests … OK  [SKIP-CENSUS] 0 条   （本票新增）
```
```

### 9. 验收⑦ git status / diff

```text
> git status --short
 M .scratch/gui-motion-editing/issues/15-timeline-and-scrubbing.md
 M docs/build/qt-gui.md
 M src/gui/main.cpp
 M src/gui/shell.cpp
 M src/gui/shell.h
?? src/gui/timeline.cpp
?? src/gui/timeline.h
?? src/gui/timeline_cli.cpp
?? src/gui/timeline_cli.h
?? src/gui/timeline_panel.cpp
?? src/gui/timeline_panel.h
?? tests/test_15_timeline.py

> git diff --numstat
331     6       .scratch/gui-motion-editing/issues/15-timeline-and-scrubbing.md
148     0       docs/build/qt-gui.md
24      0       src/gui/main.cpp
7       14      src/gui/shell.cpp
10      0       src/gui/shell.h

（**边界内的文件只有这些**：src/gui/** + 本票测试 + docs 追加 + 本票票面。改动的三个既有文件都是
src/gui/**（票 13/14 的接线），没有碰 src/eval、src/io、src/core、cmake/**、tools/**、别人的用例。
新增的 7 个文件在提交前是未跟踪的，所以 git diff --numstat 不列它们 —— 提交之后 git status --short 干净。）
```

### 10. 与**既有 CLI 出口**的对账（独立生产者，不是自证）

```text
> build\mmdm_gui.exe --timeline-dump … --timeline-scrub 0,1,2,3
> build\mmdm.exe dump_bones --model assets\fixtures\single-joint-pendulum.pmx --motion … --start 0 --end 3 --profile stable --substeps 2 --vertices …verts.jsonl --output …bones.jsonl
frame 0 world dea2c97f26ea5cfd  OK      ← Python 用 struct.pack("<16f") + hashlib 重算 dump_bones 的 m
        vertex 5861592807aabd45  OK      ← 同一份蒙皮（dump_bones --vertices）
frame 1 world 3b831b8d922c8563  OK
        vertex a0d9c655099192fa  OK
frame 2 world f519233d181d0fd4  OK
        vertex d4eda78d0359677f  OK
frame 3 world bbf551710391490c  OK
        vertex 142a49e94cf02e32  OK
world 全部相同: True  vertex 全部相同: True
```

### 11. ADR-0009 的两条可观测判据（原始输出）

```text
stable  rc=0 fp0=b45d6bf20175a63a fp1=1d04e280f492a802 advanced=[False, True]
none    rc=0 fp0=b45d6bf20175a63a fp1=698a20c697adbeed advanced=[False, False]
start0  rc=0 fp0=0df1f4773241c65a fp1=- advanced=[True]
start3  rc=0 fp0=298d20a03eee3aeb fp1=- advanced=[False]
```

* 起始帧：带物理与 `--profile none` 的**六个子摘要逐位相同**（`fp0` 一样）⇒ 起始帧内物理一步都没走；
  第 1 帧起两边就不同（`fp1` 不同）⇒ 物理真的在推进；
* 起始帧是**显式**的：`--start 3` 的第 3 帧（物理没走）与 `--start 0` 连续跑到第 3 帧（走了 3 帧物理）
  不同 ⇒ 它没有偷偷用隐式的 0。

### 12. 控件那半的无头证据（`--timeline-probe`，原始输出节选）

```text
[OK]   mmdm_timeline [时间轴控件（票 13 的占位在这里被换成真的）]: found=1
[OK]   mmdm_timeline_play [播放/暂停按钮]: found=1 text='播放'
[OK]   mmdm_timeline_slider [逐帧擦洗滑块]: found=1 value=5 range=[0..40]
[OK]   mmdm_timeline_frame [帧号标签]: found=1 text='帧 5 / [0..40]'
[OK]   mmdm_timeline_time [时刻标签（帧号 -> 秒的有理数映射）]: found=1 text='t = 0.16666666666666666 s（= 5 帧 / 30 fps）'
[OK]   mmdm_timeline_data [数据行（帧号 / cache / 指纹）]: found=1 text='帧 5：cache=miss bone=0566bee0… vertex=e74ed038… fingerprint=9b2b680e…'
[STEP] 开场（附上会话时就已经擦到脚本第一帧）
[OK] gui timeline panel: slider=1 value=5 frame=5 start=0 end=40 playing=0 interval_ms=33 time=5/30 seconds=0.16666666666666666 cache=miss has_session=1 edit_records=0 …
[STEP] set_frame(5)   -> cache=hit
[STEP] set_frame(3)   -> cache=miss
[STEP] set_frame(5)   -> cache=hit（指纹与第一次的逐位相同）
[STEP] play()         -> playing=1
[STEP] tick() #1      -> frame=6 playing=1
[STEP] tick() #2      -> frame=7 playing=1
[STEP] pause()        -> frame=7 playing=0
[STEP] tick()（暂停之后必须**不**推进） -> frame=7（没动）
rc=0
（到末尾那条：--timeline-scrub 40 ⇒ set_frame(40) -> play() -> tick() 当场 playing=0、frame 停在 40）
```

**真窗口那张（给眼睛用的，不是验收）**：`QT_QPA_PLATFORM=windows build\mmdm_gui.exe --timeline-window
--model … --motion … --frame 7 --timeline-shot build\screenshots\t15-timeline-windows.png`
⇒ `[OK] gui screenshot: … size=1280x800 bytes=38485 sha256=7575c6f674f55614732d9a00c504ded82c97a95aa7b8f6c1ab69917c12905646
colors=243 nonblank=true scaled=1 platform=windows`；画面里能看到「播放」按钮、滑块停在 7/40、
「帧 7 / [0..40]」、「t = 0.23333… s（= 7 帧 / 30 fps）」与数据行（cache=miss + 指纹前缀）。
产物在 `build/`（已 gitignore），**没有**进 git。

### 13. 参数纪律（越界/坏语法一律点名）

```text
scrub 41 (越界)              rc=1  [FAIL] timeline: 第 41 帧不在 [start, end] = [0, 40] 里（时间轴只有这一段；越界的擦洗不许静默夹取）
scrub -1 (坏语法)             rc=2  [FAIL] --timeline-scrub 里的 '-1' 不是非负十进制整数（语法：<帧[,帧...]>，例如 0,1,2,30）
play 39-41 (越过末帧)         rc=1  [FAIL] timeline: 播放越过了最后一帧（第 41 帧 > end=40）：播放到末尾必须**暂停**，不许继续（也不许回绕）
profile none + --substeps     rc=2  [FAIL] --substeps 需要一份真的物理 profile：--profile none 时没有步进器，一个子步都不会走（结果与不给 --substeps 逐位相同）…
dump 没有 --model             rc=1  [FAIL] --timeline-dump 需要 --model <pmx>：骨/顶点指纹来自求值器自己的蒙皮结果，没有模型就没有数据
模式互斥                      rc=1  [FAIL] 时间轴的三个模式一次只能用一个（--timeline-dump / --timeline-window / --timeline-probe）
未知参数                      rc=2  [FAIL] 未知参数：--timeline-fps
```

（视口的三个开关出现在命令行里时**视口解析器先接管**（票 14 的既有形状：它扫全部 argv），于是
`--timeline-dump` 被它按"未知参数"点名、rc=2 —— 仍然是"点名 + 非零"，
用例 `test_modes_are_mutually_exclusive` 把这个形状也钉住了。）

### 14. 票 13 的契约没被改坏

`--smoke-test` 仍然 `key widgets=13/13`、`menus=File,Edit,View,Help`，13 行报告逐条在
（`mmdm_timeline` 那一行的人话从「时间轴占位」改成了「时间轴（票 15：帧号/时刻/擦洗/播放）」——
`key_widgets()` 的**名字**与**清单长度**一个字没变，票 13 的用例只按 objectName 找控件，
所以它照旧绿；新控件（滑块/按钮/标签）**没有**进 `key_widgets()`）。`tests/test_13_gui_shell.py`
**没有**被我改动（它不在本票的边界里），实测 9/9 绿。

### 15. 没做成 / 没证到（照实说）

1. **Qt 定时器真的按 33ms 起跳**这件事没有自动化证据：探针直接调 `tick()`（不依赖真实时间）。
   后果：QTimer 的接线断了探针抓不到；只有"人看窗口"能发现。
2. **「人拖滑块 -> 信号 -> 擦洗」这条链**同样只有手工证据（探针调的是 `set_frame()`，
   与滑块连的是同一个函数，但"信号真的连上了"没被断言）。理由同票 14：不搞"grep 源码里有没有 connect"
   那种文本守卫（不跑行为、改名就骗过）。
3. **「不进撤销栈」现在没有独立的记录结构可以检查**：撤销栈是票 17 的活。本票的判据是"编辑数据摘要
   逐位不变 + 编辑记录计数 0 + 注入写一个键会被抓住"三条拼起来的；编辑记录计数的唯一生产者是测试注入
   （正常路径上一次都不进 `write_edit_record()`）—— 这一列现在**还没有**票 17 那个真生产者。
4. **时间轴控件不含装载路径**（票 20）：没有 `--model` 时它只显示帧号/时刻与播放游标，
   `--timeline-window` 也不画模型（渲染是票 14 的活）。
5. **只有一个模型实例**（票 14 的视口是两个）：时间轴是"一个场景在时间上怎么走"，
   多实例要等场景/工程文件（票 20）。
6. **编辑行的字符串**（如 `轨道 '支点'`）依赖注入挑中的那条轨道（第一条有键的轨）；
   正常路径不产生这条文本。
7. 三个注入**只走环境变量**，故意不做成命令行开关 —— 免得有人把它们当功能用。

### 16. 需要裁决的问题

1. **三个测试注入要不要保留？** 它们让"缓存交回前一帧 / 浮点 fps 漂移 / 擦洗写编辑数据"这三条不变量
   各自有一条**永久**会失败的路（每次跑测试都在验），代价是生产代码里有三个环境变量分支
   （默认全关、命中时打 [WARN] 点名、注释写明"这是测试注入"）。与票 14 的
   `$MMDM_VIEWPORT_CORRUPT_VERTEX` 同一条先例。**默认建议保留**；若你要"生产代码里一个注入都不许有"，
   删掉这三个分支后 §5/§6/§7 的源码级反证记录（先红→还原→绿）仍然是它们存在的字据。
2. **`--timeline-play` 的语法**（`<首>-<末>`）是我定的：票面只写"播放/暂停"。若你想要别的形状
   （例如 `--timeline-play <帧数>` 或跟随动作全长），说一声，改一处解析 + 两处用例。
3. **`--profile` 默认 `stable`**（= 时间轴默认真的推进物理）。理由：ADR-0009 的语义只有在物理真的跑
   起来时才可观测；若你希望 GUI 默认与 `dump_bones` 一样是「纯 FK/IK」，改一个默认值即可。
4. **票 13 那一行的人话改成了「时间轴（票 15：帧号/时刻/擦洗/播放）」**：它是冒烟输出的一部分。
   `key_widgets()` 的名字与长度没动、票 13 的 9 条全绿，但既然冒烟输出是"契约本身"，这一处要你点头。

### 17. tech lead 裁决（2026-09-29，四条全批、两条带要求）与落地

**跟进 commit:** `c1f7545eccdd24b11a0ab90c7189e6a488cb2533`（`docs/build/qt-gui.md` + `tests/test_15_timeline.py`；
**src/gui/** 一行未动** —— 裁决明确要求"不许改行为"）；本条（票面）是它的后续提交。

| 裁决 | 结果 | 落地在哪（可核对） |
|---|---|---|
| ① 三个环境变量注入 | **批准保留**，加三条要求：**响亮** / **归档一处** / **默认路径不受影响** | §17.1（三行 [WARN] 原始输出）+ `docs/build/qt-gui.md` **§14.10 总表**（含票 14 的 `MMDM_VIEWPORT_CORRUPT_VERTEX`）+ `test_without_injection_variables_the_output_is_the_clean_one`（改名并加断言：「显式给默认值」与「不给」逐位相同） |
| ② `--timeline-play <首>-<末>` | **批准**（工具/测试面的形状，不是用户契约） | `docs/build/qt-gui.md` §14.11 第 2 条 + 本票面 |
| ③ `--profile` 默认 `stable` | **批准 —— 但必须写成"有意的不同"** | `docs/build/qt-gui.md` §14.11 第 1 条（写明它与 `dump_bones` 默认 `none` 不同、原因是 ADR-0009 只有物理真的跑起来才可观测、**别把它"修"成一致**） |
| ④ `key_widgets()` 那句人话 | **批准**；要求票面明写"冒烟契约是 objectName + 那 13 条，不是方括号里的文案" | §17.3 + `docs/build/qt-gui.md` §14.11 第 3 条 |

tech lead 的独立复核（他自己跑的四条路径）与我的记录一致：六条摘要全同、
**直跳也是 9 次求值**（没有跳过去孤立求值第 8 帧）—— 这正是 ADR-0009 那条语义；
四次运行 `edit_unchanged=True`、编辑记录 0/0。

#### 17.1 三个注入"响亮"的原始输出（各自跑一次，只摘那行 [WARN]）

```text
$ set MMDM_TIMELINE_CACHE_CORRUPT=off-by-one && build\mmdm_gui.exe --timeline-dump … --timeline-scrub 0,1
[WARN] timeline: $MMDM_TIMELINE_CACHE_CORRUPT=off-by-one 已注入：帧缓存的**查询**键错开了一位（查询第 N 帧时用的是第 N-1 帧的键）⇒ 命中时交回的是**前一帧**的数据。这是**测试注入**（票 15 的反证③），不是正常路径。

$ set MMDM_TIMELINE_TIME_BASE=float-fps && build\mmdm_gui.exe --timeline-dump … --timeline-scrub 6
[WARN] timeline: $MMDM_TIMELINE_TIME_BASE=float-fps 已注入：帧号 -> 时刻改成了「每帧 += 1/fps」的**浮点累加**（会漂移）。这是**测试注入**（票 15 的反证④），不是正常路径。

$ set MMDM_TIMELINE_WRITE_EDIT=2 && build\mmdm_gui.exe --timeline-dump … --timeline-scrub 0,1,2
[WARN] timeline: $MMDM_TIMELINE_WRITE_EDIT=2 已注入：擦洗到这一帧时会往动作里**写一个键**（= 擦洗写了编辑数据，票面第 5 条禁止的事）。这是**测试注入**（票 15 的反证⑤），不是正常路径。

三个变量都不设：dump 里 cache_corrupt=none / time_base=integer-frame-over-integer-fps / write_edit=none，
一行「这是**测试注入**」的 WARN 都没有。
```

这三行现在**被断言**了（三条反证用例各断言自己那一行）—— 所以"响亮"不是注释里的承诺，
而是一条**每次跑测试都会走**的检查。

#### 17.2 这条检查的失败路径（源码级：先红 → 还原 → 绿）

把 `timeline.cpp` 里 `$MMDM_TIMELINE_TIME_BASE` 那个 `if` 块整块删掉（= 注入不再响亮）：

```text
[P4 把「注入必须响亮」那行 [WARN] 删掉]
   patched; build rc=0 真的建了=True
   RED rc=1  失败的用例 1 条
     FAIL: test_float_fps_injection_drifts_and_the_check_catches_it (test_15_timeline.TimeBaseTest.…)
     AssertionError: False is not true : 注入生效时没有一行点名「这是测试注入」的 [WARN]（裁决①：必须响亮）：["[INFO] timeline: motion '…single-joint-pendulum.vmd' parsed in 0.118800 ms | bone keyframes 2 | …
     Ran 32 tests in 9.340s FAILED (failures=1)
   还原（+touch 源文件）+ 重建后：
   GREEN rc=0 Ran 32 tests in 9.111s OK
```

#### 17.3 票 13 的冒烟契约**是**什么（明写下来，免得下一个人以为它被重新谈过）

冒烟契约 = `objectName` + 那 **13 条**：名字、清单长度（13）、可见性/尺寸判据、
`menus=File,Edit,View,Help`、以及"找得到 + 可见 + 尺寸非零"这套判据本身。
**不是**方括号里的文案（那是人话说明，改它不改变契约）。

票 15 只改了一处**文案**：`mmdm_timeline` 那条的 `[时间轴占位]` -> `[时间轴（票 15：帧号/时刻/擦洗/播放）]`
（它不再是占位控件）。`key_widgets()` 的名字与长度一个字没变，13 行报告的形状没变，
`tests/test_13_gui_shell.py` 只按 `objectName` 匹配 ⇒ **9/9 绿**（该文件不在本票边界里，本票没有改它）。
新控件（`mmdm_timeline_slider` / `_play` / `_frame` / `_time` / `_data`）**没有**进 `key_widgets()`：
它们是控件内部结构，不是主窗口骨架的契约。

#### 17.4 一条披露被 tech lead 记到票 17 上（本票不用做）

§15 的第 3 条（「不进撤销栈」现在没有独立记录结构可查，因为撤销栈是票 17 的活）由 tech lead 自己
记进 `.scratch/gui-motion-editing/issues/17-undo-stack.md`：**撤销栈存在之后必须补一条直接判据 ——
擦洗不推撤销记录**。本票不做任何事。



## ★ 票 36 的更新：这条边界语义被**显式取代**（2026-09-29，票 36 交付）★

**被取代的那一条**（本文件 §13 的第 3 行原文）：

```text
play 39-41 (越过末帧)         rc=1  [FAIL] timeline: 播放越过了最后一帧（第 41 帧 > end=40）：播放到末尾必须**暂停**，不许继续（也不许回绕）
```

以及同一段里的越界擦洗那一行 —— 两句里的 `end` / 「末帧」当时指的是**装载记录**
（`TimelineRun::end_frame`，来自命令行 `--end` 或装载时读到的动作长度）。

**由谁取代**：票 36 把「末帧」的定义换成 `Scene::timeline.end`（**活**范围），
装载记录只作**诊断**。落点四处（都在 `src/gui/**`，本票不碰别处）：

| 落点 | 票 15（旧） | 票 36（新） |
|---|---|---|
| `TimelineSession::advance()` 的上界 | `meta_.end_frame` | `scene_.timeline.end` |
| `TimelineSession::go_to()` 的范围守卫 | `meta_.end_frame` | `scene_.timeline.end` |
| `TimelinePanel::tick()` 的末帧 | attach 时抄下来的 `end_`（= 装载记录） | 现读 `session_->timeline_end()` |
| `TimelinePanel` 的可见范围 | `attach_session(..., end_frame, ...)` 那一格 | `sync_range_from_session()`（每次 `refresh()` 现读活范围）+ `load_end_frame_`（诊断） |

报告与 JSON 里的**新增字段**（只追加，不删不改名）：`--timeline-dump` 多一个 `live_end_frame`
（`end_frame` 仍是装载记录）；`--timeline-probe` 每一步的 report 末尾多一个 `load_end=`
（票 15 的解析器只认到 `interval_ms`，所以原断言一字未改）。

**为什么**（票 33 把活范围变成**真的会变**的量之后，旧定义会自己咬自己）：

* 按装载记录**停**：删掉末帧的键 ⇒ 活范围变小，而记录停在旧值 ⇒ 播放跑到**已经没有键的帧**上
  （用户可见的错，票 36 票面点名的那个）。反过来在更后面打键 ⇒ 活范围变大，播放却到不了新的末帧。
* 按装载记录**判越界**：活范围变大之后，会话会拒绝显示它**自己**（`refresh_after_edit()`）
  认为在范围内的帧 —— 同一条纪律的两半必须用**同一个**定义。
* 装载记录本身没有失去意义：它是「装载时读到多少」的**历史**，是"这个会话被编辑过"一眼可辨的诊断
  （`end_frame != live_end_frame`、探针里 `end != load_end`）。

**哪些字没变**（本文件的断言与实测表原样有效）：不静默夹取、不回绕、起始帧内不推进物理、
同一帧三条路逐位相同、坏语法 rc=2、点名文本的形状（只是数字来源换成活范围、并把装载记录一并打出来）、
探针每一步的 report 字段顺序。`tests/test_15_timeline.py` 的 32 个用例**一字未改**、实测全绿
（票 36 没有改过那个文件）；新的判据（含反证）在 `tests/test_36_session_honesty.py`
的 `LiveEndBoundaryTest`（4 条：播放/擦洗/控件/正控），反证 3 条（B1/B2/B3）先红 -> 还原 + 重建 -> 绿。

**原始输出**（票 36 的实测，活范围被真的弄小：518 -> 515；见 `docs/build/qt-gui.md` §19.3/§19.6）：

```text
$ MMDM_TIMELINE_SHRINK_LAST_FRAME=1 mmdm_gui --timeline-dump ... --model miku.pmx --motion 那份第三方动作见证 --timeline-play （数字按政策移除）
[FAIL] timeline: 播放越过了最后一帧（第 516 帧 > end=515）：播放到末尾必须**暂停**，不许继续（也不许回绕）。这里的 end 是**活**范围（Scene::timeline.end）；装载记录是 518，编辑之后两者会不同（票 36 的 (ii)：播放范围跟随活范围）
rc=1（没有注入时：rc=0 —— 这段播放本来就在装载记录 518 里）

$ MMDM_TIMELINE_SHRINK_LAST_FRAME=1 mmdm_gui --timeline-probe ... --timeline-scrub 514
[OK] gui timeline panel: ... frame=514 ... end=515 playing=1 ... load_end=518
[OK] gui timeline panel: ... frame=515 ... end=515 playing=1 ... load_end=518
[OK] gui timeline panel: ... frame=515 ... end=515 playing=0 ... load_end=518    <- 到活范围的末帧就暂停（下一滴答才停，与该票原来的纪律一致）
```

（票 36 的完整证据、反证与"没做成什么"在 `.scratch/gui-motion-editing/issues/36-session-honesty.md`
与 `docs/build/qt-gui.md` §19。）


## ★ 票 15 记账（tech lead，2026-09-29）：那一行摘要字面值**被取代两次**（票 17 → 票 40 的 gui 半）★

原记录（本文件上方）的 `edit_sha256=e6cd32869ef98c4fc8af132e20a25325c6c699ad47302ab20646669d07776dd0` **已陈旧**。
取代顺序与理由（一次说完，避免中间态）：

1. **票 17**：`scene_edit_digest()` 变成**会话级** `edit_digest()`（同时读 `Scene` 与图；① 纳入 `Scene::camera_keyframes`、② 给图留一格**点名的** `graph=absent`）；
2. **票 40 的 gui 半**：图那一格**被真的填上**（会话持有图，摘要**读**它，不由外部塞 sha）：
   * **没有图**：`b3bc7377070c74919db1ca6ffff8eb0b04842af09e4692a7a80b1b23b13190e6`（`graph=absent` 那一支**一个字没变**）；
   * **有图**（派生图 `dc2fedfd…`）：`ebf66548989d6d226374f501e2e6bb4b23f7357d42900553c46e4b164d6e2509`，其中图那一格 = `graph=dc2fedfd29669467d3b31271c5c4ae9c40056afa1f671520f710fe3ac7dcb68c`。

原始输出：票 40 那一支 `build/tmp40g/logs/digest-values.log`。
★ **没有任何用例钉字面值**（本票的用例全是摘要之间互比）⇒ 这次取代**不产生测试 churn**（票 40 的轮次已复核过这一点）。
