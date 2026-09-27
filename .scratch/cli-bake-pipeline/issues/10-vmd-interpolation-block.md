# 10: VMD 插值块的四个通道块（读侧漏了后 3 块，非默认曲线因此与真实 MMD 不同）

**What to build:** 把 VMD 骨骼键的 64 字节插值块**按真实 MMD 布局**读进来，而不是只拿前 16 字节。

**Blocked by:** 03（读侧）
**Status:** blocked（实现完成、验收差一项：saba 交叉验证与真实布局冲突，等 tech lead 决定，见 Comments）

## 背景（票 04 的跨票发现，实测）

nanoem 解析 VMD 键时，读完插值块的**前 16 字节**就 `skip(48)`（`nanoem.c` 里的 VMD 键解析路径），
于是我们的 `vmd_reader` 永远看到 **Z.x1 = R.x1 = 0**。
真实 MMD 的布局是 **4 个 16 字节的通道块**（块起点 **0 / 16 / 32 / 48**，块内 stride 4），
`mmd_tools` 的 exporter/importer 与真实产物都按这个布局。
X 与 Y 恰好被"滑动副本"摆对，所以默认曲线看不出来；
**任何非默认旋转曲线的动作，插值结果就与真实 MMD 不同**。
实测：样机 frame 5 得到 **9.6°**，按真实布局应为 **7.5°**。

## 验收
- [x] `vmd_reader` **不再依赖 nanoem 的插值块**：直接取 64 字节原始块（或自行解析 4 个通道块），按真实布局取出 4 个通道的 (x1,y1,x2,y2)。
      （自行解析需要在 nanoem 之外拿到那 64 字节；`ModelInstance::source_bytes` 是我们的无损载体，可以考虑用它做二次解析——但**别改 `src/core/scene.h` 的公开类型语义**，只补字段或补一个"原始块"通道。）
- [x] 默认曲线（全 20/20 与默认 0/1 组）行为**逐位不变**（这是回归底线）。
- [x] 非默认曲线的样机：给出"修正前 vs 修正后 vs 应有值"的实测数字（帧号、角度、期望值）。
- [x] 现有 `vmd.physics_flag_not_exposed` 那条警告**保留**（物理标志位仍然拿不到，除非你顺手也拿到——那就把警告改成真实读取）。
- [x] 票 04 的 canary：`tests/test_04_eval.py` 里那条"记录 nanoem 只给前 16 字节"的断言，**由本票把它改成"两者一致"**（这是**授权的跨票改动**：只有这一条断言可以改，不要动别的票的测试）。
- [ ] `tools/test.bat` 全绿：**152/157 绿**，5 条失败全在 `tests/test_04_eval.py`（冲突项，未擅自改别人的测试，见 Comments）

## 边界
- 你拥有 `src/io/**`、`tests/test_03_*.py`、`tools/verify_nanoem_vendor.py`（只读用法），
  以及**仅限那一条 canary 断言**的 `tests/test_04_eval.py`。
- 不得改 `src/core/scene.h` 的既有字段语义、`src/eval/**`、`src/physics/**`、`src/export/**`、`src/report/**`、`src/fixtures/**`。
- 数值断言在**从版本库 checkout 出来的树**上复跑一次。
## Comments

**分支** `t10-vmd-interp`（worktree `.dsh/wt/t10`），基线 `impl/cli-bake-pipeline` 的 `c005923`。

**路线：1（在 nanoem 之外自己解析那 64 字节）**。理由：骨键是定长记录（15 名字 + 4 帧 + 12 平移 + 16 旋转 + 64 插值 = 111 字节），
`ModelInstance::source_bytes` 就是无损载体，按偏移重走一遍即可；不碰 vendored 源码，
`tools/verify_nanoem_vendor.py` 的「逐字节一致」继续成立（实测仍为 VERDICT 一致）。实现：
`src/io/vmd_reader.cpp` 新增 `collect_bone_interpolation_blocks()`（走骨键段取原始 64 字节）+
`curve_of_block(block, ch)`（真实布局 `16*ch + {0,4,8,12}`），按 **(骨名, 帧号)** 与 nanoem 的对象配对
（nanoem 的对象顺序是按轨道、不是文件顺序，不能按下标对）；配对不上的键退回旧读法并发
`vmd.interpolation_block_not_found` 警告，绝不假装。`vmd.physics_flag_not_exposed` 警告**保留**（物理标志位仍拿不到）。

**非默认曲线：修正前 / 修正后 / 应有值**（样机 `assets/fixtures/append-chain.vmd` 的骨 `腰`，键在 frame 0 与 20，
frame 20 的旋转曲线 `(45,21,100,100)`，旧读法把它读成 `(0,21,100,100)`）：

| | frame 5 的旋转（度） |
|---|---|
| 修正前（只读前 16 字节） | **9.5934** |
| 修正后（真实布局） | **7.4999** |
| 应有值（按真实布局独立算出的期望） | **7.4999** |

修正后求值器的输出与「真实布局」期望逐分量一致（`max_abs_diff <= 1e-5`）。

**默认曲线（全 20/20 与默认 0/1 组）的回归证据**
- 平移 X、平移 Y **逐位不变**：在 `tok.vmd` 的 2028 个键、`tok-baked-hutao.vmd` 的 123280 个键、以及仓库全部
  6 份 fixture VMD 的每个键上，断言「真实布局读出的 X/Y == 旧读法的 X/Y」——滑动副本本来就是为这两条通道摆好的
  （`block[1],[5],[9],[13]` 恰好是 Y 的四个控制值）。
- 平移 Z、旋转的 x1 从**错的填充字节 0** 变成**写侧真的写进去的值**：`tok-baked-hutao.vmd` 的 123280 个键修正前是
  `Z=(0,20,107,107)`/`R=(0,20,107,107)`，修正后都是 `(20,20,107,107)` = MMD 的线性默认。这不是「改掉默认曲线的行为」，
  而是**修掉我们自己写/读不一致**：写侧 `put_bone_interpolation` 写的就是 `(20,20,107,107)`，旧读法读出来是
  `(0,20,107,107)` —— 票 03 的 reader 读不回票 02 的 writer 写的东西。
- 键上求值不受影响（键落在整数帧时插值不参与）；键与键之间的 Z 平移/旋转插值从「错误的 0 起手曲线」变成 MMD 的线性曲线
  —— 这正是本票要修的东西。

**真实资产上的影响面**：`tok.vmd` 的 2028 个键里，真实布局下有 **1327 个键的旋转曲线是用户做的非默认曲线**
（例如 `(66,0,63,127)`）；旧读法把这些键的旋转读成应当为 0 的填充字节，全部 2028 个键的 Z/R 的 x1 都被读成 0。

**⚠️ 未决冲突（status 因此不是 done）**：修好后 `tools/test.bat` 是 **152/157 绿**，5 条失败**全部**在 `tests/test_04_eval.py`：

1. `test_matches_hand_derived_analytic_solution`（0.0265 @ frame 1 骨 `親`）：这条用 t04 自己的 `curves_read` 期望
   （旧读法公式），reader 一改必然对不上。
2. 4 条 saba 交叉验证（`test_append_chain_matches_saba`、`test_chain_hang_matches_saba`、
   `test_single_leg_ik_fk_only_matches_saba`、`test_single_leg_ik_excludes_the_ik_chain`）：最大偏差 0.0362715（tol 1e-3），
   全在 `左足ＩＫ`。**用改前的二进制（`.dsh/wt/integration/build/mmdm.exe`）跑同一组用例是全绿的** —— 这 4 条失败
   完全来自「我们改了、saba 没改」。

**为什么不是我实现错：saba 与 nanoem 犯的是同一个下标错**（源码位置）：
- saba：`src/Saba/Model/MMD/VMDFile.h:37` 的 `m_interpolation` 是 `std::array<uint8_t, 64>`（**扁平 64 字节**，原样读入），
  而 `VMDAnimation.cpp:447-450` 写成 `SetVMDBezier(m_tyBezier, &motion.m_interpolation[1])`（Y 传 `+1`、Z 传 `+2`、
  旋转传 `+3`），`SetVMDBezier` 再取 `cp[0]/cp[4]/cp[8]/cp[12]`。合起来 saba 的有效读法是
  `(block[ch], block[4+ch], block[8+ch], block[12+ch])` —— 与 nanoem 的转置读法**逐字节相同**，同样把 Z/R 的 x1 读成 0。
  正确写法应是 `&m_interpolation[16*ch]`。
- nanoem：读完前 16 字节就 `skip(48)`，并按 stride 1 的列读，症状相同。
- **社区标准 mmd_tools 两侧都是真实布局**：exporter `core/vmd/exporter.py:183-205`（写 4 行滑动副本，并注明
  `indices in [2, 3, 31, 46, 47, 61, 62, 63] are unclear`，正是 MMD 写 0 的那几个位置）；
  **importer `core/vmd/importer.py:498,547`：`idx = convert_interpolation((0, 16, 32))` 后 `interp[idx : idx + 16 : 4]`**，
  即块起点 0/16/32/48、块内 stride 4 = 本票的真实布局。
- 自洽性论据：写侧（票 02）就按这个布局写；只有真实布局能让 reader 读回 writer 写的东西。

**需要 tech lead 决定**：saba 交叉验证这条线要不要跟着改（t04 的 `curves_read` 期望公式 + 那 4 条 saba 比对的
基线/容差/豁免说明）。按票面边界我只改了被授权的**那一条 canary 断言**
（`test_canary_reader_loses_z_and_rotation_bezier_x1` → `test_reader_keeps_z_and_rotation_bezier_x1`，断言改成
「reader == 真实布局」，并保留「旧读法与真实布局仍差约 2.1°」的对照），其余 t04 用例与 `curves_read` **没有动**。
建议：把 t04 的 `curves_read` 改成真实布局（它的注释写的就是「我们的 reader 实际看到的值」），那 4 条 saba 比对按
「已知差异 + 有界断言」处理并把理由写进该票 Comments。

**改动文件**：`src/io/vmd_reader.cpp`、`tests/test_03_motion.py`（新增 `InterpolationBlockTest`：独立复现布局后与 JSON
逐键对账，覆盖 tok.vmd、tok-baked-hutao 与全部 fixture，并断言默认块 X/Y 逐位不变）、`tests/test_04_eval.py`（仅那一条 canary）。
vendored nanoem 与 `tools/verify_nanoem_vendor.py` 未改。
