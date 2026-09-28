# 18: src/io/** 的「文档钉」：文档的说法必须与代码一致

**What to build:** 把「文档写错/写旧」这类事故变成能红的用例，且覆盖整个 `src/io/**`，不写死文件名。

**Blocked by:** 无

**Status:** resolved（E8/E11，分支 chores-bd）

## 两次事故（都是代码对、文档错）

1. **VMD 插值控制点**：`src/io/README.md` 曾写「实际控制点 = `(x/127, (107 - y)/107)`，y 是反着存的」。
   实测（把 0°→90° 的旋转键配成默认块 `(20,20,107,107)`，`mmdm dump_bones` 读第 7/15/22 帧）得到
   **21.0004 / 45.0000 / 66.0006**（严格线性）= `(x/127, y/127)`、**y 不反转**；反向也测了：
   只有在「y 反转」读法下才恒等的块 `(20,90,107,17)` 实测中点 **39.685°**（不是 45°）。
   读侧 `src/eval/motion_sampler.cpp:19`（`v / 127`）、写侧 `src/bake/bake_operator.cpp:269-271`（`* 127`）本来就是这个约定。
2. **PMX 顶点蒙皮**：`src/io/README.md` 写「**SDEF / QDEF 只读不写**」。采集资源那批（`e335674`）已给
   `src/io/pmx_file.cpp` 的 `put_vertex` 加上 SDEF 分支（2 骨索引 + 权重 + C/R0/R1 各 f3；
   `src/fixtures/probe.cpp` 的 `compare_pmx` 逐字段比对 C/R0/R1）—— 只有 **QDEF** 仍然拒绝。
   QDEF 的理由照代码注释写：多写一种「没有真值对着」的格式等于多一个没人验证过的格式，等有需求时按 SDEF 同一形状补。

## 钉子

* `tests/test_io_vmd_curve_semantics.py::test_no_file_under_src_io_states_the_flipped_mapping`：
  递归扫 `src/io/**` 的**所有**文件，归一化（Unicode 减号统一、去空白）后断言没有 `107-y`；
  并要求正确映射 `(x/127, y/127)` 同时出现在 `README.md` 与 `vmd_file.h` 里。
* `tests/test_io_docs_pins.py`（新）：扫 `src/io/**` 的**文档表面**（`*.md` + `*.h`）断言
  不再出现「SDEF 只读 / 不能写 SDEF」这类说法；正向要求 README 写明「SDEF 可写 + QDEF 只读不写/拒绝」；
  并与 `pmx_file.cpp` 交叉核对（写侧拒绝 QDEF 的文案在，README 就必须说 QDEF 只读不写）。
  为什么不扫 `*.cpp`：那里的字符串是**代码事实**（写侧必须如实报错），归代码所有。

## Comments

* 反证（E8）：把 `vmd_file.h` 的注释改回 `(x/127, (107 - y)/107)` -> VMD 那条当场红并点出文件名。
* 反证（E11）：① README 写回「SDEF / QDEF 只读不写」-> 红（点名 README.md）；
  ② 把同一句塞进**另一个文件**（`vmd_file.h` 的注释）-> 照样红（点名 vmd_file.h，证明不是查单个文件名）；
  ③ 把 README 的「（可读可写）」删掉 -> 正向那条红。
* **分支状态备注（重要）**：`chores-bd` 的 HEAD 里 `src/io/pmx_file.cpp` 还没有 SDEF 写侧分支
  （仍报 `SDEF/QDEF skinning is read-only`）。所以这次 README 描述的是**并入 e335674 之后**的现状：
  单看 `chores-bd` 时文档跑在代码前面。`tests/test_io_docs_pins.py` 里两条与代码交叉核对的用例
  用 `skipUnless(写侧有 SDEF 分支)` 标了这一点，**合并后自动生效**，替我们盯住反方向。
  若希望这一处文档跟着代码走，把 E11 这个 commit 摘到 `impl/cli-bake-pipeline` 上即可。

