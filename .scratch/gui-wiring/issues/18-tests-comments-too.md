# 18: `tests/` 也按 ADR-0019 清理（注释**与 docstring**）：删历史与指向，只留"看不出来"处的一句话

**What to build:** 把 `tests/**/*.py` 里记历史、指向文档/票面、以及复述代码的**注释与 docstring** 删掉；只在**读代码看不出来**的地方留**少量**一句话（例如"这个期望值来自哪份资产/规范"）。**行为与产物一个字节都不许变，用例集合一个都不许变。**

**Blocked by:** —（只动 `tests/`，与正在跑的票 12、以及票 16/17 的 `src/` 不重叠）

**Status:** done（见 Comments：票面的 4952 行 / 110 文件是旧数，实测 **5026 行 / 115 文件**；三条证明齐 —— 逐文件 AST 相同、1559 条用例 id 逐条相同、全量同一个 `Ran 1559 / OK / [SKIP-CENSUS] 跳过 0 条`；只留了 17 行“期望字节布局的出处”）

## 规模（tech lead 实测）

`tests/` 共 **110 个文件**，以 `#` 或 `"""` 开头的行 **4952 行**（注释 + docstring）；其中大量叙述"票 NN / 本票 / 上一轮 / 见 docs/…"。
已核过：**没有任何东西读 tests 的源码文本**（`tests/run_all.py` 只做发现与统计；全仓无 `__doc__` / `inspect.getsource` 的用法）⇒ 删 docstring 不会破坏本仓工具链。

## 交付物

| 文件 | 作用 |
|---|---|
| `tests/**/*.py` | 只删注释与 docstring（**不改代码、不改判据、不改用例名、不改期望值**） |
| 票面 | 逐文件前后行数对照；**留下的每一条给一句话理由**；三类删除（历史 / 指向 / 复述）的账；三条证明（AST / 用例集合 / 全量） |

## 验收清单（牙长在"jest 只少了文字"上）

- [ ] **★ AST 证明（本票最硬的一条）**：对**每一个**被改的文件，把改动前（`git show <基线>:<path>`）与改动后的源码都 `ast.parse`，**去掉 module/class/function 的 docstring 节点**后 `ast.dump` **逐字符相同** ⇒ 证明改的只有注释与 docstring（注释根本不进 AST，所以只剩 docstring 那一类）。把自己写的这段检查连同原始输出贴进票面（一次性脚本放 `.dsh/`，**不进仓库**）。
- [ ] **用例集合逐条相同**：改动前后各生成一次**全部用例 id 的清单**（例如 `python tests/run_all.py --list` 或 `python -m unittest discover` 的清单；用你手上有的那条入口），`diff` ⇒ **空**；用例数**一个不差**、文件名集合一个不差。
- [ ] **全量**：`Ran <与改动前同一个数> / OK / [SKIP-CENSUS] 跳过 0 条`。
- [ ] **残留为零（如实报数）**：`grep -rn "票 [0-9]\|docs/\|\.scratch\|ADR-00" tests/` ⇒ 0 行；逐文件的注释+docstring 行数**前后对照**写进票面。
- [ ] ★ **纪律 §1 的例外**：`docs/agents/test-disciplines.md` §1 要求**期望值的出处**（"期望值来自资产 / 规范 / 上游；不许被测实现自己造"）。如果某个期望值的**唯一**出处原来只写在 docstring 里 ⇒ **保留一句话**（只写生产者：哪份资产 / 哪个规范 / 哪条命令，**不写票号、不写历史**），或把它搬到**常量名 / 测试名**上。这类保留逐条列出。
- [ ] 不许改**产品字符串**（`src/` 一行都不许动）；不许改 `docs/**`；不许新增/删除用例；不许新增 skip；不许改期望值、阈值、时间上限。

## 纪律

1. 删，不改指（ADR-0019 决定第 3 条）。
2. 判断标准只有一条：**读这段用例的人看不看得出来**。看得出来 ⇒ 删；看不出来 ⇒ 留一句"为什么/出处"。
3. 不改一个字节的行为：这是**纯文字**改动，任何断言/数值/名字的变化都算越界。
4. 遇到**已知的偶发**（真资产烘焙那条，见票 15）不要判成"环境性"就放过：留住现场、单独重跑确认、如实写进票面。
## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-gui18`，分支 `impl/gui18-tests-comments`，基线 **17ad3f7**（= master；它比 3d27fe6 只多一条**本票的票面**提交）。主检出的 HEAD 一个字没动，别的工作树没碰。
* 实现提交：**74d4200**（115 个文件，全在 `tests/**/*.py`；`505 insertions(+), 10498 deletions(-)`）。
* 票面提交：本提交（只动本文件）。

### 票面的两个数按实测更正

| 量 | 票面 | 实测 |
|---|---|---|
| `tests/**/*.py` 文件数 | 110 | **115** |
| 以 `#` 或 `"""` 开头的行 | 4952 | **5026** |

票面量的时候 master 上还没有后来合进来的那几个测试文件。不解释成票面错了，只更正。

量法（脚本放 `.dsh/t18/`，**不进仓库**）：`tokenize` 的 COMMENT token 所在行 = 注释行；module/class/function 的 docstring 节点覆盖的行 = docstring 行；另按票面的口径数"以 `#` 或 `"""` 开头的行"。

| 量 | 前 | 后 |
|---|---|---|
| 行数 | 51374 | 41381 |
| 注释行 | 3244 | 277 |
| docstring 行 | 6847 | 0 |
| 注释 + docstring（并集） | 10091 | 277 |
| 票面口径（`#` / `"""` 开头的行） | 5026 | 144 |

后 277 个注释行 = 149 × `# noqa: E402` + 5 × `# noqa: E731` + 2 × `# pragma: no cover` + 104 条 shebang + 下面 17 条留话。`# noqa` / `# pragma` 是**给工具读的指令**不是叙述，留指令、把指令后面的叙述删掉（例：`# noqa: E402  （定位只有一份：票 13 的实现）` -> `# noqa: E402`）；102 条 `# -*- coding: utf-8 -*-` 删掉（Python 3 源码固定 UTF-8，那行不带信息）。

### 证明 ①：只删了注释与 docstring（AST）

脚本 `.dsh/t18/proof_ast.py`（**不进仓库**）：把基线提交里的文件与改动后的文件各自 `ast.parse`，**在同一位置**去掉 module/class/function 的 docstring 节点，再逐字符比 `ast.dump`。唯一允许的机械后果是"body 原本只有 docstring 的 def/class 删空之后必须补一行 `pass`" —— 脚本只在「基线那个 body 就是一条孤零零的 docstring」时把新增的那一行 `pass` 也去掉。

```
$ python .dsh/t18/proof_ast.py --git 17ad3f7 <worktree>
[AST] 文件数 115；docstring 节点去掉后 ast.dump 逐字符相同 115；不同 0；为「body 原本只有 docstring」补的 pass 共 4 处
```

补 `pass` 的 4 处是 `tests/ground_truth.py` / `tests/test_ground_truth_location.py` 里类体只有一条 docstring 的那几个异常类。除此之外没有一行动代码被改。

### 证明 ②：用例集合一条不差

```
$ python .dsh/t18/ids.py <worktree> > .dsh/t18/ids_baseline.txt    # 改动前
[INFO] 1559 ids
$ python .dsh/t18/ids.py <worktree> > .dsh/t18/ids_after.txt       # 改动后
[INFO] 1559 ids
$ diff .dsh/t18/ids_baseline.txt .dsh/t18/ids_after.txt
$ echo $?
0
```

`diff` **一行输出都没有**（两份 1559 行、逐条相同；文件名集合也相同，因为 module 名就在 id 里）。

注：清单**没有**用 `tests/run_all.py --list` —— 它只摊一层，内层 `TestSuite` 会被整块打成一个字符串（跑出来 396 行、且那些行的内容会随 docstring 变）。改成同一个 `unittest discover`（同 pattern、同 `top_level_dir`）+ 自己完全摊平后排序，得到 1559 条真实 id。

### 证明 ③：全量

```
$ MSYS_NO_PATHCONV=1 cmd /c "tools\pack.bat --build-only"     # MMDM_QT_ROOT=<主检出>/.dsh/qt/6.11.2/msvc2022_64
[OK] portable build only
$ MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"                  # 同一个 MMDM_QT_ROOT
```

改动前：

```
Ran 1559 tests in 1138.853s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1559 个用例全部通过
[OK] tests
```

改动后：

```
Ran 1559 tests in 1142.697s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1559 个用例全部通过
[OK] tests
```

同一个数（1559）、同一个结论（OK）、skip 0 条。日志在 `.dsh/t18/fullrun_baseline.log` 与 `.dsh/t18/fullrun_after.log`。

### 残留（如实报数，不是判据）

```
$ grep -rn "票 [0-9]\|docs/\|\.scratch\|ADR-00" tests/ --include=*.py --include=*.cpp | wc -l
122
```

改动前是 **1288 行**。122 行逐类：

| 类别 | 行数 | 为什么留着 |
|---|---|---|
| `.py` 里的**运行时字符串** | 109 | 断言消息 / skip 理由（例：`self.assertIn(camera_key, data["camera"], "相机语义参数缺 %s（票 04 的导出契约）")`）。它们是**行为**：改一个字就改了输出字节。ADR-0019 决定第 4 条明说字符串不适用本条 |
| `tests/*.cpp` 的注释 | 10 | 不在本票交付面（票面写的是 `tests/**/*.py`）。`tests/*.cpp` 是被编译进测试目标的源码，票面那条 AST 证明罩不住 C++。**如实登记**，见下"边界" |
| `tests/*.cpp` 的 printf 字符串 | 3 | 同上 |
| 构建产物 `tests/**/__pycache__/*.pyc` | 54 | 全量跑完之后重新生成的字节码里还带着那些运行时字符串；git 不管它。把 `__pycache__` 删掉再数，同一 grep 就是 **122 行** |

同一 grep 落在 `.py` 上：**109 行**；落在 `.cpp` 上：**13 行**。那 109 行的分类结果是**注释 0 行、docstring 0 行**（`{"py": {"comment": 0, "docstring": 0, "runtime_string": 109}}`）—— `tests/**/*.py` 里的注释与 docstring 两类残留确实是 0，剩下的 109 行一行也不是注释。

### 留下的 17 条（逐条一句话理由）

全部是**纪律 §1 的例外**：某个**硬编码的期望字节 / 布局**的出处（哪份规范）原来只写在被删掉的 docstring 里 —— 读代码看得见 `20, 20, 107, 107` 这串魔数，看不见它是 VMD 的规范块布局。判定口径：只认"硬编码的期望值/布局 + 出处只在被删文字里"；出处能在代码里看见的（`assets/` 路径、`manifest["pollution"]["frozen_sha256"]`、`gt.require(...)`、`[MMDM, "inspect", ...]`、55 个裸 sha256 常量的旁边都有路径或命令）一律不留。

| # | 位置（改动后） | 留下的那一行 | 为什么看不出来 |
|---|---|---|---|
| 1 | `tests/fixture_bytes.py:299` | `# 64 字节插值块的规范布局（VMD 格式；同 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block）` | 黄金字节是一个硬编码的 64 字节魔数数组，出处（规范块布局）原本只在 docstring 里 |
| 2 | `tests/test_02_fixtures.py:409` | 同上 | 默认曲线 `bytes([20, 20, 107, 107] * 6)` 是 MMD 的默认插值值，出处同上 |
| 3 | `tests/test_03_motion.py:18` | 同上 | `DEFAULT_CURVE = [20, 20, 107, 107]` 是 MMD 写新键时的默认曲线，出处同上 |
| 4 | `tests/test_04_eval.py:351` | 同上 | 同上 |
| 5 | `tests/test_06_bake.py:14` | 同上 | `DEFAULT_BLOCK` 是硬编码 64 字节黄金块，出处同上 |
| 6 | `tests/test_08b_fk_to_ik_snapshot.py:93` | `# VMD 的字节布局（同 src/io/vmd_file.cpp 的写侧与 src/io/vmd_reader.cpp 的重走原始字节那几段）` | 本文件自己写的 VMD 解析器（111 字节/条等）的布局出处只在 docstring 里 |
| 7 | `tests/test_10_whole_motion_fold.py:711` | 规范块那一行 | 黄金曲线的出处同上 |
| 8 | `tests/test_17_undo.py:234` | 规范块那一行 | `canonical_interpolation_block()` 的布局出处只在 docstring 里 |
| 9 | `tests/test_20_project_file.py:121` | 规范块那一行 | 同上（16 个主值 + 48 个 0 的滑窗） |
| 10 | `tests/test_23_vmd_key_order.py:63` | `# 64 字节插值块的规范布局（VMD 格式；黄金字节同 src/io/selftest/io_selftest.cpp）` | `DEFAULT_BONE_BLOCK` 是硬编码黄金字节，另一份黄金在 io_selftest.cpp |
| 11 | `tests/test_25_interleaved_tracks.py:34` | 同上 | 同上 |
| 12 | `tests/test_32_motion_edit.py:19` | `# VMD 的字节布局（同 src/io/vmd_file.cpp：签名 30 + 模型名 20 + 骨段计数 4 + 111/条）` | `SIGNATURE`/`HEADER`/`BONE_STRIDE` 这组常量的出处只在被删的注释里 |
| 13 | `tests/test_32_motion_edit.py:23` | 规范块那一行 | `DEFAULT_CURVES` 的出处同上 |
| 14 | `tests/test_37_refuse_ik_solved_keys.py:38` | `# VMD 的字节布局（同 src/io/vmd_file.cpp：签名 30 + 模型名 20 + 骨段计数 4 + 111/条；IK 段 9 + 21*N）` | 同上（含 IK 段的两条 stride） |
| 15 | `tests/test_50_lamb_witness.py:51` | `# VMD 的定长布局（同 src/io/vmd_file.cpp 的常量）` | 自用字节读取器的那批定长常量出处同上 |
| 16 | `tests/test_io_vmd_curve_semantics.py:23` | `# MMD 的 64 字节插值块布局：4 通道滑窗（同 src/io/vmd_file.cpp 的 4x16 rows）` | 同上 |
| 17 | `tests/test_24_camera_interp_byte_order.py:73` | `# 相机插值的打包规则（同 mmd_tools 的 exporter.__exportCameraAnimation：(x1,y1),(x2,y2) -> x1,x2,y1,y2）` | 期望值来自**上游**（mmd_tools 的打包规则），这条出处原本只在 docstring 里 |

留下的这一批都是"指向**代码 / 规范**"（`src/io/vmd_file.cpp`、`src/io/selftest/io_selftest.cpp`、`mmd_tools` 的 exporter）：ADR-0019 决定第 3 条禁的是指向 `docs/**`、`.scratch/**`、ADR 编号与 `§NN`，代码是允许的落点（票 14 也把指向改到代码/测试上）。这 17 行里没有票号、没有历史、没有 docs 指向。

### 三类删除的账

按整行文本分类（优先级：指向 > 历史 > 其余），被删的 10492 行：

| 类别 | 行数 | 长什么样 |
|---|---|---|
| 指向（`docs/**`、`.scratch`、`ADR-00NN`、`§NN`） | 265 | `见 docs/build/qt-gui.md §13`、`原始输出见票面 Comments`、`ADR-0009 的渲染路径要求…` 这类指路句 |
| 历史叙述（`票 NN`、本票、上一轮、当年、当时、票面…） | 1242 | `票 24 里冻结的 sha256`、`票 02 返工 ③ 之后：…`、`本票的判据…` |
| 其余（复述代码 / 版式 / 随 docstring 一起删掉的行） | 8985 | 把断言再说一遍的解释、布局的复述、`run_all.py` 里 199 行讲陈旧判定怎么算的注释块、docstring 的正文 |

（同一行同时命中两类时按"指向"记一次。删除 10492 行的同时有 505 行"插入" —— 那是"行尾注释被截断"这类一行换一行，不是新增代码。）

### 逐文件前后行数对照（115 个文件，51374 -> 41381）

```
文件 | 行数 前 -> 后 | 删掉的行
tests/blender/abc_check.py | 349 -> 304 | 45
tests/fake_mmdbridge_for_tests/fake_mmd_scene.py | 62 -> 36 | 26
tests/fake_mmdbridge_for_tests/mmdbridge.py | 120 -> 96 | 24
tests/fake_mmdbridge_for_tests/run_fake_export.py | 42 -> 32 | 10
tests/fake_ninja_for_tests/fake_ninja.py | 92 -> 60 | 32
tests/fixture_bytes.py | 440 -> 403 | 37
tests/ground_truth.py | 517 -> 308 | 209
tests/oracle_common.py | 420 -> 293 | 127
tests/portable_support.py | 196 -> 162 | 34
tests/run_all.py | 662 -> 463 | 199
tests/test_01_cli.py | 257 -> 234 | 23
tests/test_01_python_home.py | 332 -> 265 | 67
tests/test_02_dsh_root.py | 418 -> 328 | 90
tests/test_02_fixtures.py | 684 -> 572 | 112
tests/test_02_python_embed.py | 124 -> 108 | 16
tests/test_02_python_pin.py | 286 -> 229 | 57
tests/test_02_vendor_verify.py | 292 -> 244 | 48
tests/test_03_h2_window.py | 239 -> 198 | 41
tests/test_03_inspect.py | 262 -> 218 | 44
tests/test_03_motion.py | 333 -> 256 | 77
tests/test_03_qt_whitelist.py | 125 -> 108 | 17
tests/test_03_start_frame_semantics.py | 277 -> 205 | 72
tests/test_04_crt_app_local.py | 109 -> 95 | 14
tests/test_04_eval.py | 1635 -> 1270 | 365
tests/test_04c_camera.py | 700 -> 523 | 177
tests/test_05_eval_seam.py | 177 -> 140 | 37
tests/test_05_instance_transform.py | 414 -> 337 | 77
tests/test_05_physics.py | 821 -> 667 | 154
tests/test_05_portable_data.py | 161 -> 138 | 23
tests/test_05_profile.py | 371 -> 318 | 53
tests/test_06_bake.py | 602 -> 479 | 123
tests/test_06_portable_package.py | 647 -> 546 | 101
tests/test_07_abc.py | 259 -> 210 | 49
tests/test_07_export_abc.py | 457 -> 360 | 97
tests/test_08_e2e.py | 266 -> 231 | 35
tests/test_08_h1.py | 572 -> 465 | 107
tests/test_08_h2.py | 421 -> 372 | 49
tests/test_08_manifest.py | 642 -> 590 | 52
tests/test_08b_fk_to_ik_snapshot.py | 1180 -> 942 | 238
tests/test_09_oracle.py | 586 -> 462 | 124
tests/test_09_oracle_vertices.py | 295 -> 256 | 39
tests/test_10_whole_motion_fold.py | 999 -> 807 | 192
tests/test_11_cli_closure.py | 601 -> 465 | 136
tests/test_11_rest_vs_pose.py | 435 -> 353 | 82
tests/test_12_key_order.py | 34 -> 22 | 12
tests/test_13_gui_shell.py | 359 -> 296 | 63
tests/test_13_oracle_samples.py | 213 -> 164 | 49
tests/test_14_sdef_real_spherical_deform.py | 409 -> 318 | 91
tests/test_14_viewport.py | 547 -> 471 | 76
tests/test_15_timeline.py | 694 -> 582 | 112
tests/test_16_selection.py | 902 -> 740 | 162
tests/test_17_undo.py | 1008 -> 787 | 221
tests/test_18_interp_curve_attribution.py | 190 -> 142 | 48
tests/test_18_keyframing_loop.py | 764 -> 632 | 132
tests/test_19_fold_integration.py | 291 -> 263 | 28
tests/test_19_ik_grab_key_space.py | 382 -> 277 | 105
tests/test_19_vertex_oracle_samples.py | 186 -> 154 | 32
tests/test_20_project_file.py | 1005 -> 786 | 219
tests/test_21_eval_probe_selfchecks.py | 180 -> 132 | 48
tests/test_23_report_flag_scope.py | 220 -> 178 | 42
tests/test_23_vmd_key_order.py | 467 -> 350 | 117
tests/test_24_camera_interp_byte_order.py | 320 -> 233 | 87
tests/test_25_interleaved_tracks.py | 388 -> 287 | 101
tests/test_26_saba_harness_recipe.py | 154 -> 131 | 23
tests/test_27_collect_semantics.py | 657 -> 518 | 139
tests/test_27_invalid_params_exit_code.py | 365 -> 295 | 70
tests/test_28_clean_ik_truth_ingest.py | 472 -> 395 | 77
tests/test_28_gui_screenshot.py | 587 -> 485 | 102
tests/test_29_silent_flags.py | 343 -> 285 | 58
tests/test_29_tda_miku_full_character.py | 286 -> 224 | 62
tests/test_30_deform_after_physics_frame_order.py | 145 -> 93 | 52
tests/test_30_internal_ik.py | 643 -> 491 | 152
tests/test_31_fold_boundary.py | 269 -> 189 | 80
tests/test_32_invoke_identity.py | 78 -> 58 | 20
tests/test_32_motion_edit.py | 641 -> 536 | 105
tests/test_33_write_back.py | 601 -> 500 | 101
tests/test_34_session_camera.py | 658 -> 529 | 129
tests/test_35_inserted_curve_rule.py | 239 -> 195 | 44
tests/test_36_session_honesty.py | 384 -> 310 | 74
tests/test_37_refuse_ik_solved_keys.py | 642 -> 532 | 110
tests/test_38_append_translation_key_space.py | 163 -> 142 | 21
tests/test_39_append_fixture_shape.py | 588 -> 513 | 75
tests/test_40_ik_derive_fold.py | 387 -> 319 | 68
tests/test_40_ik_grab_gui.py | 534 -> 466 | 68
tests/test_40_ik_graph_from_model.py | 292 -> 254 | 38
tests/test_40_ik_takeover_invoke.py | 131 -> 100 | 31
tests/test_41_fold_agrees_with_the_session.py | 778 -> 647 | 131
tests/test_42_ik_chain_matches_real_mmd.py | 459 -> 318 | 141
tests/test_43_near_reach_motion.py | 603 -> 510 | 93
tests/test_48_ingest_witnesses.py | 534 -> 454 | 80
tests/test_50_lamb_witness.py | 588 -> 463 | 125
tests/test_55_fixture_shape.py | 685 -> 576 | 109
tests/test_58_real_mmd_attribution.py | 394 -> 322 | 72
tests/test_59_window_wiring.py | 616 -> 483 | 133
tests/test_60_file_actions.py | 630 -> 509 | 121
tests/test_60_sha256_single_implementation.py | 129 -> 105 | 24
tests/test_61_outliner_and_properties.py | 790 -> 662 | 128
tests/test_61_recorded_bytes_eol.py | 150 -> 127 | 23
tests/test_62_viewport_timeline_binding.py | 761 -> 605 | 156
tests/test_63_export_baked_vmd.py | 724 -> 578 | 146
tests/test_64_window_input_parity.py | 686 -> 566 | 120
tests/test_65_physics_in_the_window.py | 859 -> 667 | 192
tests/test_66_viewport_navigation.py | 919 -> 789 | 130
tests/test_67_help_is_visible.py | 500 -> 416 | 84
tests/test_c3_append_translate.py | 377 -> 317 | 60
tests/test_c3c5_collect_assets.py | 520 -> 492 | 28
tests/test_cli_operator_help.py | 142 -> 112 | 30
tests/test_fixture_channel_discipline.py | 657 -> 484 | 173
tests/test_flag_scope_sinks_into_operators.py | 386 -> 331 | 55
tests/test_ground_truth_location.py | 621 -> 367 | 254
tests/test_io_docs_pins.py | 116 -> 92 | 24
tests/test_io_vmd_curve_semantics.py | 179 -> 136 | 43
tests/test_run_all_stale_guard.py | 517 -> 432 | 85
tests/test_tools_build_bat.py | 201 -> 165 | 36
tests/test_tools_test_bat.py | 156 -> 134 | 22
合计：51374 -> 41381（净 -9993）
```

### 怎么做的（口径与工具）

1. **只删注释与 docstring，外加删空之后留下的空行**：脚本按行处理（逐行保留原来的 CRLF），① 用 `tokenize` 找 COMMENT token —— 整行是注释就删行、行尾注释就截断；② 用 `ast` 找 module/class/function 的 docstring 节点 —— 整行/整块的删掉（body 只剩它时补一行 `pass`）；③ 把删空之后留下的连续空行折到 2 行、块首空行与文件尾空行删掉。**没有改一行代码、一个断言、一个数值、一个用例名**（证明 ①）。
2. **判断标准只有一条**：读这段用例的人看不看得出来。看得出来 ⇒ 删。所以 `run_all.py` 里那 199 行讲陈旧判定怎么算的注释、`test_05_physics.py` 里"阈值都是实测"的注释、每一份 docstring 的"覆盖：… / 跑法：…"开头，全部删了。
3. **例外只有 §1 那条**：期望值的出处。判定过程是逐文件审计（脚本 `.dsh/t18/const_all.py`、`.dsh/t18/digest_evidence.py`、`.dsh/t18/keep_audit.py`）：60 个裸 sha256 常量**全部**在 ±18 行内还有资产路径或命令 ⇒ 一个都不留；40 个容差/阈值常量里 36 个旁边就有出处，剩下 4 个是 PMX 规范的枚举、float32 噪声容差与一个翻转后塌到 0 的绕向阈值；真正"只在被删文字里"的只有上面 17 条硬编码字节布局。
4. 顺手核过**没有任何东西读 tests 的源码文本**：`grep -rn "__doc__\|getsource\|inspect\." tests/` 只命中一个变量名 `self.inspect`，`tests/` 下没有别的东西消费 docstring。

### 偶发（票 15 那条）

没有撞上。两次全量日志里 `grep -c "算子没有给出点名信息"` 都是 **0**；两次都是 `Ran 1559 / OK / skip 0`。

### 边界（本票没做、如实登记）

1. **`tests/*.cpp` 的两份 C++ 单测注释（10 行）没动**：它们在 `test_12_motion_sampler_key_order.cpp` 与 `test_32_invoke_identity.cpp` 里，票面的交付面写的是 `tests/**/*.py`；而且它们是**被编译的测试目标**，本票最硬的那条证明（AST）罩不住 C++，动它们要另开一条能证明"只改了注释"的票（编译产物的 sha256 + 逐行过滤后的 diff）。三行 printf 字符串同理（那是行为）。
2. **109 行运行时字符串没动**：见"残留"。要清得先允许改输出字节。
3. 不许新增/删除用例、不许新增 skip、不许改 docs/、不许改 src/：都做到了（全量 skip 0、用例 1559、`git status` 只有 115 个 `tests/**/*.py`）。

### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：f954136（no-ff；基线 17ad3f7）。全量在**主检出**上自己跑了一遍（日志 build/logs/gui18-accept.log）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1576 tests in 1297.348s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1576 个用例全部通过
TEST_RC=0
```

**计数账**：**1576 → 1576，一条不变**（它自己的基线是 1559，差 17 是它切分支之后合进来的票 12 那一个模块）⇒ 只删了文字，用例一个没少、skip 一条没加。

**我自己重做了它的头号证明（AST）**：自己写仪器，逐文件把 `git show 17ad3f7:<f>` 与 `git show impl/gui18-tests-comments:<f>` 都 `ast.parse`，**去掉 module/class/function 的 docstring 节点**后 `ast.dump` 逐字符比 ⇒

```text
files compared: 115 | identical after stripping docstrings: 115 | differing: 0
（改动后 test_06_bake.py 只剩 1 行注释：64 字节插值块的规范布局出处 —— 纪律 §1 要求的留话）
```

★ **我自己的仪器第一版是"空的"**：我拿"基线 vs **工作区**"比 —— 而那时票 18 还没合并，工作区就是基线 ⇒ 必然全绿。改成 **branch-vs-base** 才拿到真结论。这跟票 13 那条反证（被删的断言指向旧文档仍然绿）是同一个形状：**比错了对象，绿得毫无意义**。记在这里当反面教材。

**它主动登记的两处没扫到（我接受，并立了票 19）**：① `tests/test_68_export_progress.py` 出生在它切分支之后（票 12 的），从未被扫；② `tests/*.cpp`（10 行注释 + 3 行 printf 字符串）—— 字符串属产品输出（ADR-0019 决定 4 不管它），注释要清但 **AST 证明罩不住 C++**。⇒ 票 19 里 C++ 那半**换介质证明**：注释过滤后的 diff 为空 + **编译产物 sha256 逐字节相同**。

**它给的残留账我核过**：`grep -rn "票 [0-9]\|docs/\|\.scratch\|ADR-00" tests/` 从 1288 行降到 **122 行**，其中 109 行是 `.py` 的**运行时字符串**（断言消息 / skip 理由 —— 属行为，不算注释）、13 行在 `tests/*.cpp`（10 注释 + 3 printf）。`tests/**/*.py` 的注释与 docstring 残留 = **0**。

**我接受的披露**：`tests/*.cpp` 与 `test_68` 两处（票 19）；60 个裸 sha256 常量与 40 个容差常量它审过（出处都在 ±18 行内的代码里看得见）⇒ 一个都没留，这个判断我认可（出处看得见就不需要注释）。