<!-- 本目录的六份代码是**配方**（进 git）：saba_dump.cpp / saba_physics_stub.cpp / CMakeLists.txt /
     compare_bone_dumps.py / selftest.py / fidelity.py。构建时 mise run fetch_saba_harness 把它们复制到
     <repo>/.local/vendor/saba-harness/ 再编译（CMakeLists 按自己的位置推 <repo>，所以必须在那一层）。
     校验器 tools/vendor/verify_saba_harness.py 会核对「部署的副本 == 这份配方」，改一边不改另一边就红。
     本文件是散文：不部署、不比对字节，也不被任何 sha 记账。 -->

# saba-harness：独立的 MMD 求值 oracle

把 **saba**（另一份独立的 MMD 求值实现，MIT）拿来跑同一份 PMX+VMD，dump 逐帧骨骼世界矩阵，
与我们的 `mmdm dump_bones --format json` 逐样本比容差。消费者是 `tests/test_04_eval.py`
（`SABA_DIR = .local/vendor/saba-harness`，`SABA_OK = 存在 saba_dump.exe 且有 compare_bone_dumps.py`）。

## 1. 目录布局与 revision

    .local/vendor/saba-harness/
      saba_dump.cpp              oracle 可执行文件（MMDPhysics 走空实现）
      saba_physics_stub.cpp      物理空实现（见 §4）
      CMakeLists.txt             两个目标：saba_dump + MMDPhysics 的 Bullet 交叉编译校验
      （构建脚本不随部署分发：`mise run saba_harness_build` 在仓里）
      compare_bone_dumps.py      比较器（--tol/--json/--key/--exclude-bone/--shift/--fail-on-missing）
      selftest.py                plan §12 的三条自测（自比 / --shift 1 / 换动作；输入 = 库内样机）
      fidelity.py                把库内样机上的对账逐条重测（对照表生成器）
      saba_dump.exe              编好的可执行（tests 直接找这个路径）
      build/                     构建产物与证据日志（.jsonl dump、report、*.log）
      （这份 README 不复制过去：它是散文，不是配方）
    .local/vendor/saba/            saba 源码副本（**只读上游子集**；revision 见其 REVISION.txt）

**saba revision**：取上游 <https://github.com/benikabocha/saba.git> 的
`29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332`（tip `29b8efa`，"fix mingw build faile"，
2023-09-21）。上游工作区 `D:\Koracan\source\repos\saba` **未被改动**（只读 clone）；
harness 需要的那部分（`src/` + `external/glm/include` + `external/spdlog/include` + `LICENCE`）
复制到 `.local/vendor/saba/`，副本里**一个字节都没改**。

## 2. 构建配方（cmake/ninja 来自 mise）

    mise run saba_harness_build

`tools/vendor/verify_saba_harness.py` 的 `build()` 做三件事（与仓里的构建入口共用 `tools/toolchain/cmake_driver.py`）：

1. 解析工具链：`cmake` / `ninja` / `clang-cl` 从 `PATH` 上取（mise 的 `[tools]`），MSVC 与 SDK 的五个值
   由 `vswhere` 与一条注册表查询当场解析，缺一个就在 configure 之前点名失败。

2. configure + build：
   `cmake -S <harness> -B <harness>\build -G Ninja -DCMAKE_MAKE_PROGRAM=<ninja> -DCMAKE_BUILD_TYPE=Release`，
   外加 `-DCMAKE_C_COMPILER` / `-DCMAKE_CXX_COMPILER` 与 `CMAKE_LINKER` / `CMAKE_AR` /
   `CMAKE_RC_COMPILER` / `CMAKE_MT` —— 与构建入口同一份解析，不另写一份。
3. 把 `build\saba_dump.exe` 复制到本目录（测试找的就是这个路径）。

可覆盖的环境变量：`MMDM_CMAKE` / `MMDM_NINJA` / `MMDM_MSVC_ROOT` / `MMDM_WINSDK_ROOT`。
退出码：1 = 没有 clang-cl/cmake/ninja，2 = configure 失败，3 = build 失败，4 = 没有产物，5 = 复制失败。
**任何一步失败都不会打印 [OK]。**

编译选项：`/std:c++14`（saba 的 `CMakeLists.txt` 就是 C++14）、`/MP /W3`、`UNICODE/_UNICODE`。
include：上游 `src/`、`external/glm/include`、`external/spdlog/include`、以及**仓库 vendored 的
`third_party/bullet-2.76/src`**。

## 3. `saba_dump` 的契约（= 消费者代码，不是我发明的）

    saba_dump --pmx <path> --vmd <path> --start <int> --end <int> --out <path> [--no-ik]

* 帧范围 `start..end` **含两端**；
* 输出 JSONL，一行一个样本：`{"frame":N,"bone":"<PMX 日文原名>","idx":<骨序号>,"m":[16 个浮点]}`；
  `m` 是 **MMD 左手系**的行主序世界矩阵，**平移在 3/7/11**（与 `dump_bones --format json` 同 schema）；
* 骨名匹配按 PMX **原名**（saba `VMDAnimation.cpp:200` 用 `node->GetName()` 建 map，节点名来自 PMX 原名；
  plan §10.3 的坑：喂英语名会匹配 0 条、动作静默全丢）。跑完打印
  `vmd_matched_bones=<不重复骨名命中>/<总数>`（plan §12 基线；票 56b 起在**库内**样机上实测：
  content-rich.vmd **12/12**、shrinkable-tail.vmd **12/13**）；
* `--no-ik`：**每帧求值之后**把所有 IK 解算器 `Enable(false)`。必须放在 `Evaluate` 之后 ——
  VMD 的 IK 开关轨道（`VMDAnimation.cpp:464-503` 的 `VMDIKController::Evaluate`）每帧都会覆盖
  `Enable`，只在启动时关一次会被动画重新打开；
* `--vmd` 可省（省了 dump 静置姿态）。失败一律非零退出并把原因写 stderr：
  2 = 用法错（未知选项 / `--end < --start`），3 = PMX/VMD 读失败，4 = 输出写失败。

### 坐标系变换（plan §12）

saba 内部是**右手系**（逐层 `InvZ`），我们是 MMD 左手系）：

    G_saba = D · G_mmd · D        D = diag(1, 1, -1, 1)

所以输出前做 `mm = D · G_saba · D`（数学元素 (r,c) 取负当且仅当 (r==2) XOR (c==2)）。
另外 glm 的 `mat4` 是**列主序**（`m[col][row]`），输出的 16 元组是**行主序**：
`out[r*4+c] = sign * m_saba[c][r]`。浮点格式照抄 `src/io/json_writer.cpp::number`（`%.9g`）。

## 4. 为什么物理是空实现（`saba_physics_stub.cpp`）

oracle 比的是 **FK/IK 求值**：`mmdm dump_bones` 不给 `--profile` 时用 `NullPhysicsStepper`，
物理驱动的骨停在动画姿态。saba 侧要对齐这个语义就**不能**真的推进 Bullet：真物理一跑，
一份真实人形模型上的头发/裙子骨就离开动画姿态，两边的差不再是"求值实现之差"了（plan §17）。
所以运行用的 exe 用 `saba_physics_stub.cpp` 顶替 `MMDPhysics.cpp`（`Create()` 返回 true、
Update/Reset/Reflect/Add/Remove 全是 no-op、`GetDynamicsWorld()` 返回 nullptr）。

**但这不等于绕开 Bullet**：CMake 的第二个目标 `saba_mmdphysics_bullet_compile_check`
把**上游原封的** `MMDPhysics.cpp` 对着仓库 vendored 的 Bullet 2.76（`third_party/bullet-2.76/src`）
单独编一遍 —— plan §12 把这条当作对 vendoring 的**独立交叉验证**。`saba_harness_build` 每次都编它
（干净重建日志：`build/evidence/build_clean.log`，25/25 步，0 error）。

## 5. `compare_bone_dumps.py` 的契约

    compare_bone_dumps.py <ours.jsonl> <theirs.jsonl> --tol <float> --json <report.json>
                          [--key idx|bone] [--fail-on-missing] [--exclude-bone <glob>]... [--shift <N>]

* 一个**样本**超差 ⇔ 该 16 个元素里 `max|ours - theirs| > tol`（严格大于）；
* `--key idx`（默认）按 `(frame, idx)` 配对；`--key bone` 按 `(frame, bone)`；
* `--exclude-bone` 是 **fnmatch 通配**（例如 `'左ひざ*'`），命中的样本在**配对前**从两边剔除
  （既不算超差也不算缺失）；
* `--shift N`：给**第二份**的帧号加 N 再配对（自测用它做"错位 1 帧必须 FAIL"）；
* `--fail-on-missing`：任一边有对方没有的样本 ⇒ 非零退出（否则"只比交集"会让漏读静默变绿）；
* **退出码**：`0` = `over_tolerance == 0`；`1` = 有超差（**它必须会失败**）；`3` = 有缺失且给了
  `--fail-on-missing`；`2` = 用法/IO/解析错误。报告 JSON **失败时也要写**（测试直接读它）。

报告字段（测试直接读的加粗）：**`paired_samples`**、**`over_tolerance`**、**`max_abs_err`**、
**`max_abs_err_at`**、**`max_rel_err`**、**`max_rel_err_at`**，另有 `tol`、`key`、`shift`、`excludes`、
`missing_samples`、`missing_examples`、`excluded_samples`、`duplicate_samples`、`ours_samples`、
`theirs_samples`、`rel_err_definition`。

### 容差纪律

* 与 saba 比对：`--tol 1e-3`（票面要求）。理由：saba 的 VMD 贝塞尔反解是 `e=1e-5` 的二分
  （`VMDAnimation.cpp:77-99`），**即使落在关键帧上平移也有 ~4e-4 残差**；不要照抄 1e-5/1e-6。
* `dual_read_motion` 构造出的"两种读法同解"输入上：`--tol 1e-4`（`SABA_ALIGNED_TOL`）。
  这时两边读到的曲线、左右端点归属都一致，剩下的只有贝塞尔反解残差（实测最差 **1.49e-5**）。
* IK 链本身**不能**当 saba 对齐的对象（saba 的 IK 解算细节与 MMD 不同）：要么整段 `--no-ik`，
  要么 `--exclude-bone` 把 `左足/左ひざ/左足首/左つま先` 排掉。
* **`max_rel_err` 的口径**（改口径必须同时改这里与脚本 docstring）：

      rel(sample) = ||m_ours - m_theirs||_F / max(||m_ours||_F, ||m_theirs||_F, 1e-9)

  即样本级 **Frobenius 相对误差**：分子是 16 个元素的总偏差，分母是两边矩阵里更大的那个的 Frobenius
  范数（旋转块保证分母 ≥ sqrt(3)，不会因为"某个元素恰好是 0"而放大）。**不用**逐元素
  `|a-b|/max(|a|,|b|)`：旋转矩阵里大量元素是 0/接近 0，逐元素的相对误差在这些位上随浮点噪声爆到 O(1)，
  不能当"相对精度"的判据。

## 6. 适用域（plan §17）与负控

saba 有**它自己的**两个偏差，所以它不是通用 oracle：① VMD 插值块按转置读法（只读前 16 字节、
stride 1 取列 ⇒ 平移 Z 与旋转 x1 永远读成填充字节 0，nanoem 同错）；② 插值归属取的是 **key0（左端点）**，
而真实 MMD 属于 key1。⇒ saba 只在「插值曲线**不参与结果**」或「**两种读法读到同一组曲线**」时有效。

本仓库的用法（`tests/test_04_eval.py::OracleCrossCheckTest`）：每条 saba 比对都用 `dual_read_motion`
把 64 字节插值块换成"两种读法同解"的块，**并把原封动作当负控**（断言它在 saba 上必须差得远）。
这就是"正控 + 反证"成对出现的形状：适用域内 0 超差，原封动作上必须 > 1e-3。

## 7. 自测（plan §12 的三条）与基线

    cmd /c "cd /d <repo> && python .local\vendor\saba-harness\selftest.py"       # 比较器的牙齿
    cmd /c "cd /d <repo> && python .local\vendor\saba-harness\fidelity.py"      # 旧基线逐条重测

票 56b：`selftest.py` 的输入换成**库内**样机 —— `assets/fixtures/content-rich.pmx`（同一份模型）
配两份不同的动作：`content-rich.vmd` 与 `shrinkable-tail.vmd`（帧域 0..620）。
它原来打开的是**仓库外**那份第三方见证（已按政策移除：历史触发点；见证已按政策移除，
数字不可再生、不再作为判据）。**三条判据一个字没改**，三条都断言"该绿的绿、该红的红"
（不是只看退出码，还读 report 里的 `over_tolerance`）：

| 自测 | 期望 | 库内样机实测（0..620，tol 1e-3） |
|---|---|---|
| 同一份自比（saba vs saba） | `over == 0` 且 rc=0 | **0/9936** ✅ |
| `--shift 1`（错位一帧） | 大量超差、rc≠0 | **5393/9920**（32 个样本因错位没有配对） |
| 换动作（content-rich vs shrinkable-tail） | 大量超差、rc≠0 | **9936/9936** ✅ |

`fidelity.py`（复用消费侧 helper，跑的就是测试用的那份输入）打印的对照表 —— **每一行的输入都是库内样机**，
"旧记录"那一列只作对照，脚本本身不再记任何基线：

| 用例 | 旧记录（只作对照） | 本机实测 |
|---|---|---|
| append-chain 适用域（dual_read，0..20，tol 1e-4） | 0 超差、最差 ~1.49e-5 | **over=0/105，max_abs=1.49091e-05** ✅ |
| append-chain 原封动作（负控，tol 1e-3） | ~0.2401 | **0.240066**（frame 6，`abcd日本語ですテスト`） ✅ |
| chain-hang 适用域（0..60，tol 1e-4） | 0 超差 | **over=0/427，max_abs=9.06e-06** ✅ |
| chain-hang 原封动作（负控） | ~0.1515 | **0.151528**（frame 28，`リンク4`） ✅ |
| single-leg-ik FK 适用域（0..14，`--no-ik`，tol 1e-4） | 0 超差 | **over=0/90，max_abs=4.71818e-06** ✅ |
| single-leg-ik FK 原封动作（负控） | ~0.0776（56b 重测后） | **0.077596**（frame 9，`左足ＩＫ`） ⚠ 见 §8.2 |
| single-leg-ik IK 链适用域（15..29，排 4 根 IK 链骨，tol 1e-4） | 0 超差 | **over=0/30，max_abs=1.49e-07** ✅ |
| single-leg-ik IK 链原封动作（负控） | ~0.0662 | **0.0662028**（frame 15，`左足ＩＫ`） ✅ |

56b 删掉的那一行（输入是仓库外那份第三方见证）**不再重测** ：历史触发点；见证已按政策移除，
数字不可再生、不再作为判据 —— 那一条人工对照没有了，理由与位置记在票 56b 的票面上。

另外两条"顺带复现"的 plan §12 基线（现在都在**库内**样机上）：`vmd_matched_bones` = **12/12**
（content-rich.vmd）与 **12/13**（shrinkable-tail.vmd）；`saba_dump` 一次运行（16 骨 × 621 帧 = 9936 样本）
约 1.0s。

## 8. 已知差异 / 未证项（**不许**为了让数字好看而改判据）

1. **`--shift 1` 的数**：判据没动（错位 1 帧 ⇒ 大量超差且 FAIL，仍然成立），但**输入换了**：
   旧记录（输入是那份已按政策移除的仓库外见证）与本机在**库内**样机上量到的数不是同一个输入上的数，
   不可比，也不该比 —— 56b 把那张"旧基线"表换成了库内样机上的**我们自己的**实测（见 §7）。
   错位的配对口径在 §5 写死并可见（缺 pair 不算超差、`missing_samples` 单独报）。
2. **single-leg-ik 的 FK 负控**：旧注释写 0.0582（frame 13），本机在**库内**样机上实测是 **0.077596（frame 9）**。
   量级相同（都是 6~8e-2），且差异**只出现在 IK 骨 `左足ＩＫ` 自己身上**（同区间其余 5 根骨逐位相同，
   差值 **0**）—— 也就是"saba 按转置读法读错 VMD 曲线"这一条本身，不是我们这边的求值差异
   （同区间适用域内 0 超差，max 4.7e-6）。测试的负控判据是 `max_abs_err > 1e-3`，不受影响。
   旧数字 0.0582 只作为历史说明留在这里（没有旧工具可查）：56b 把脚本里记的那条基线按**实测**改成了
   ~0.0776 —— **不为了让数字对上而调任何东西**（判据是 `max_abs_err > 1e-3`，不受影响）。
3. 未证：`--key bone` 这一支没有被任何仓库内测试用到（测试只用 `--key idx`），只在自测里覆盖了 `idx`；
   通配 `--exclude-bone` 的负控（"排错骨名 ⇒ 该超差还是超差"）没有单独写用例，只有测试里
   `左足/左ひざ/左足首/左つま先` 这条真实用例。
4. 未证：saba 侧**真物理**路径没跑过（本 harness 刻意不接 Bullet）；`MMDPhysics.cpp` 只做**编译**校验
   （0 error），没有链接进任何可执行文件。

## 9. 复跑（不重建仓库、不碰被 git 跟踪的文件）

    # 1) 编 harness（cmake/ninja 不在 PATH 上，所以走那条构建配方）

    mise run saba_harness_build
    # 2) 比较器自测（该绿的绿、该红的红）
    <python> .local\vendor\saba-harness\selftest.py
    # 3) 旧基线对照表
    <python> .local\vendor\saba-harness\fidelity.py
    # 4) 消费侧（真判据）
    <python> tests\run_all.py --pattern test_04_eval.py

`.local/` 在 `.gitignore` 里，所以部署副本与构建产物都不进 git；仓库里被跟踪的只有本目录那六份配方
（部署副本要重新跟上就用 `tools/vendor/verify_saba_harness.py --deploy`）。
