# 06: 烘焙：塌陷为纯 FK 并写出 VMD

**What to build:** 把模拟结果变成一个「任何消费者按纯 FK 播放都得到同样结果」的动作文件。这是本产品的旗舰交付物。

**Blocked by:** 04, 05

**Status:** done（Blender 端到端一条：**自洽部分全绿**；Blender 侧有 86 根骨的偏差被证明是 mmd_tools 自身的重放语义差异，见 Comments 的"未取得硬证据的部分"与"偏离"）

- [x] 一条命令把场景的模拟结果写成 VMD
- [x] 物理骨骼逐帧稠密；非物理骨骼保持原有的稀疏关键帧，不被无谓展开
- [x] 插值曲线是真实贝塞尔，随运动变化，而不是常量默认块
- [x] 帧 0 写出 IK 关闭键
- [x] 受付与/付与親影响的骨骼写逆变换后的局部值，使消费者重新施加付与后不再二次变换
- [x] 每个模型实例各出一份 VMD
- [x] 端到端验收（脚本：`tools/blender_bake_check.bat` + `tools/compare_bake_blender.py`，手动运行）

## Comments

### 分支 / sha

分支 `t06-bake`（基于 `impl/cli-bake-pipeline` 的 `96f84b0`）：

* `7148200` t06a：算子 + 写出 + manifest（`src/bake/CMakeLists.txt`、`src/bake/bake_operator.cpp`）
* `6cc6ae4` t06b：验收（`tests/test_06_bake.py`）+ 无头 Blender 往返脚本（`tools/blender_dump_bones.py`、
  `tools/blender_bake_check.bat`、`tools/compare_bake_blender.py`）
* `d090849`：manifest 的产物路径记成相对形式、不记 `--output-dir`（否则"跑到两个目录"的 manifest 文本必然不同，
  确定性验收项自相矛盾）+ 本文件（票面 Comments）。

发货点 = `d090849`（`6cc6ae4` 那次 checkout 复跑会因为上面这条而红，见 ⑤ 与 ⑥ 的实测）。

### 算子（名字与参数）

**算子名就是 `bake`**（plan §5 冻结）：

```
mmdm bake --model <pmx> --motion <vmd> --output-dir <dir> [--profile <name|path>] [--substeps N]
          [--start <f>] [--end <f>] [--physics on|off] [--ground-truth <jsonl>] [--stamp 0|1]
```

* `--output` 是 `--output-dir` 的同义参数（plan §5 用后者，票面写的是前者）。
* 缺省 `--profile` 时用**内置默认**（= profiles/stable.json 的编译内等价物）并 **发 [WARN]**；manifest 里
  `profile_name`/`profile_version`/`profile_sha256` 三者齐全（内置默认没有文件字节可 hash，用它的**规范文本**
  的 sha256，并把这件事写进日志；见"偏离"里的一个发现）。
* `--physics off` 拔掉物理步进器（检查物理**确实**进了产物用的 A/B 开关）。
* `--ground-truth <jsonl>` 额外写一份与 `dump_bones --format json` **同格式**的逐帧世界矩阵，供外部比对。
* **产物命名规则**：每个模型实例一份 VMD，名字是 `<模型文件主干名>_baked.vmd`（`--model a/b/hutao.pmx`
  → `hutao_baked.vmd`），与 `manifest.json` 一起落在 `--output-dir`。manifest 的 `outputs[].path` 记的是
  **相对 manifest 所在目录**的形式（就是文件名），绝对路径只用于算 sha256/字节数 —— 这样"跑到两个不同目录"
  的 manifest 才可能逐位相同（plan §6.1 硬要求 1；票 08 的 `tools/check_determinism.py` 正是这么比的）。

### 怎么塌陷的（实现要点）

1. 先用**同一个** `SkeletonEvaluator`（`make_bullet_physics_stepper(profile)`）把整个区间求一遍 ——
   这是 ground truth，含 IK 与物理。
2. 决定每根骨的键集合：
   * **逐帧稠密**：模式 1/2 刚体的宿主骨、模式 1 宿主骨的**直接子骨**（物理把世界位置写回宿主骨的
     `origin`，子骨的静止偏移因此逐帧变）、IK 链的 link、`deform_after_physics`、有生效付与/付与親的骨；
   * **沿用源动作**：其余纯 FK 骨 —— 键帧与四条插值曲线**原样保留**（一个键都不多加）；
   * 两样都没有的骨：产物里没有键。
3. **逆变换**：逐帧、按变形层级顺序把"消费者会重新施加的付与量"算出来，写
   `anim' = final * inv(base * append')`（旋转）与 `anim'_t = final_t - base_t - append'_t`（平移）。
   这不是解析一步到位的：付与量本身依赖付与親**在产物里的**值，所以用**写文件 → 读回 → 纯 FK 重放 → 修正**
   迭代（上限 8 轮，收敛阈值 1e-6），本轮残差直接就是"消费者重放与我们的偏差"。实测 2 轮收敛。
4. 帧 0 一条 IK 关闭键（模型里每根 IK 骨一项，`enabled=0`）；源动作的 IK 开/关轨道**不搬**（否则帧 15 之类会把
   IK 重新打开，消费者会用自己的解算器再解一遍）。形态键原样搬（骨骼形态会改静止姿态）；相机/光照键不写。
5. 稠密骨的插值曲线从**最终轨迹**推（Hermite → 贝塞尔，再按 VMD 的 8 位量化落字节），不是常量默认块；
   稀疏骨用源动作的曲线，因此消费者在键之间插出来的值与我们的采样器一致。

### 验收命令与实测数字

**① 自洽（必要但不充分）**：`bake --ground-truth gt.jsonl` 之后
`dump_bones --motion <烘出的 vmd> --output rp.jsonl`，逐 (帧, 骨) 比 4x4 世界矩阵的全部 16 个数。

| 输入 | 帧 | 样本 | max &#124;Δ&#124;（MMD 单位） | 对应旋转角 |
|---|---|---|---|---|
| hutao.pmx + tok.vmd（稀疏源 2028 键） | 0..518 | 85,161 | **1.192e-07** | 2.999e-07 rad |
| hutao.pmx + tok-baked-hutao.vmd（稠密源 123,280 键） | 0..518 | 123,328 | **4.768e-07** | 2.995e-07 rad |
| assets/fixtures/single-joint-pendulum（摆臂 80 单位） | 0..40 | 164 | 1.150e-05 | — |
| fixtures 其余三份（drop / leg-ik / append-chain） | — | — | < 1e-5 | — |

阈值：内部的收敛判据是 1e-6（位置）与 1e-6 rad；上表的残余就是 **float32 的 VMD 键 + 四元数归一化** 的
噪声下限（同一个旋转的 1e-7 弧度在 80 单位的摆臂上会放大成 1e-5 单位）。`tests/test_06_bake.py` 里的容差
按模型尺度取 `1e-5 * (1 + extent/10)`。

**② 外部读取器（无头 Blender + mmd_tools）**：

```
tools\blender_bake_check.bat <hutao.pmx> rest  <out>\bl_rest.jsonl 0 0
tools\blender_bake_check.bat <hutao.pmx> <烘出的 hutao_baked.vmd> <out>\bl_pose.jsonl 0 518
<python> tools/compare_bake_blender.py --ours-rest <dump_bones 无动作> --ours-pose <bake --ground-truth> \
        --blender-rest <bl_rest.jsonl> --blender-pose <bl_pose.jsonl> --tol 1e-5 [--skip-file <skip.txt>]
```

比的是**形变矩阵** S(f) = W(f)·W(rest)^-1（蒙皮真正用到的东西）：mmd_tools 给每根骨一套固定基底 K，
Blender 的 W_bl = D·W_mmd·K，K 在 S 里被消掉，所以 S 只差 mmd_tools 的导入约定 D = 0.08·(x, z, y)
（`core/pmx/importer.py:127` 的 `Vector.xzy * scale`）。同时报骨骼头部位置（只差 D）。

实测（519 帧 × 250 骨 = 129,750 样本，tol 1e-5）：

* **烘出的 VMD：16,556 样本超差，集中在 86 根骨**（捩/目/肩C 等付与骨 0.10~0.20，腿 IK 链与其下游 0.004）。
* **对照组（把源动作 tok-baked-hutao.vmd 直接喂给同一个 Blender 脚本）：16,549 样本超差，还是那 86 根骨**，
  逐个骨的偏差数字一模一样（top10 完全相同）。也就是说这 86 根骨的差异是 **mmd_tools 重放同一份 VMD 时的
  语义差异**（它用自己的 COPY_ROTATION 约束重新施加付与、用自己的 IK 解算器），**不是烘焙引入的**：
  烘焙只多了 7 个样本（129,750 里的 0.005%）。
* 把这 86 根骨排除后（`--write-skip-file` 产出排除清单、再 `--skip-file` 用上）：**85,116 样本 0 超差**，
  worst 形变偏差 **2.728e-06**、worst 位置偏差 **2.258e-06**（Blender 单位，即 MMD 单位 ×0.08）。
* **反证**：`--flip-y` 把 Blender 一侧的 y 行取反 → 立即大面积超差（worst 1.997），检查会真的失败。
* Blender 的 IK 与 MMD 不同这条限制照样成立：上表的"腿 IK 链及其下游"就是它；要比就得排除 IK 链骨
  （或只比 IK 关闭的区间）。本次用"对照组也算超差的骨"来排除，比手写 IK 骨名单更硬：排除清单是**量出来的**。

**③ 物理确实进了产物**：`single-joint-pendulum`（0..40）给 profile 与 `--physics off` 烘出的 VMD **字节不同**
（同长度 9,398 B，sha256 不同）；ground truth 的世界矩阵最大差 **76.03**（帧 40 的 `棒`，正是模式 1 刚体的宿主骨），
而帧 0 的同一根骨两侧完全一致（<1e-6）——差异是**随时间长出来的**，不是标定差。

**④ 稀疏性**（hutao + tok.vmd，519 帧）：

* 250 根骨里 **161 根逐帧稠密** = 83,559 键（其中：物理刚体宿主 119、模式 1 宿主骨的直接子骨 104、
  IK link 6、deform-after-physics 0、生效付与 22 —— 类别互相重叠）；
* **80 根纯 FK 骨 = 1,602 键，等于源动作里属于它们的键数**（源动作 2,028 键，其余落在稠密骨或本模型没有的骨上）；
* 9 根骨没有键（静止姿态）。
* 产物 9,455,890 B；同一模型的**全稠密**源 tok-baked-hutao.vmd 是 13,697,257 B（那份源动作 123,280 键，
  烘出来 123,328 键）—— 1,602 vs 83,559 就是票面要的那条"不被无谓展开"的界线。
* 稠密骨的曲线随轨迹变化：`single-joint-pendulum` 的 `棒` 有 41 个键、**33 个互不相同的曲线块**，且都不是
  常量默认块；`single-body-drop` 的 `落下物` 是 30 个互不相同的块。

**⑤ 确定性**：`tests/test_06_bake.py::test_two_runs_are_bit_identical` 用票 08 的 `tools/check_determinism.py`
跑两次（两个不同目录）→ **产物与 manifest 逐位相同**（rc 0）。手动复核：hutao+tok 全区间跑两次
`hutao_baked.vmd` 的 sha256 都是 `5bd1854c0a8db1720bb749f5491e90a01ad4e52bfd92db788ab181df848f805e`。

**⑥ 测试**：`tools/test.bat` → **210 个用例全绿**（199 基线 + 本票 11 个）；从版本库
`git worktree add --detach .dsh/wt/checkout-t06 t06-bake` checkout 出来的干净树里、在发货点 `d090849` 上
（干净的全量重编译 + `tools/test.bat`）复跑一遍也是 **210 个用例全绿**。
反例留存：同一棵 checkout 在 `6cc6ae4`（t06a 之后的 manifest 还带 `output_dir` 与绝对产物路径）上跑，
`test_two_runs_are_bit_identical` **确实会红**（manifest 的 sha256 不同），说明②⑤两条不是"检查太松"。

### 偏离（与 plan/票面的字面要求不同，或票面没写但必须做的决定）

1. **IK 链的 link 也是逐帧稠密**（票面只说"物理骨骼稠密、非物理骨骼稀疏"）。理由：ADR-0004 要求写终值 + 帧 0
   关 IK，关了 IK 之后链上每帧解出来的旋转**只能**落在键里；否则稀疏键之间就是"用源动作的曲线插值"，
   与 IK 的解不一致。IK 骨自己（`左足ＩＫ` 等）仍然是稀疏的（它只被动画驱动，没人改它）。
   `single-leg-ik` 实测：`左足`/`左ひざ` 31 键（稠密），`左足ＩＫ` 2 键（稀疏，= 源动作）。
2. **有生效付与的骨也逐帧稠密**（理由同上：付与量逐帧由付与親决定，稀疏键表达不了逆变换）。这份骨在 hutao 里
   是 22 根。票面要的"非物理骨骼键数与源动作同级"对**纯 FK 骨**成立（80 根 / 1,602 键 = 源动作同级）。
3. **相机/光照键不写**：烘的是"模型的动作"；相机是另一条轨（`dump_bones` 也是这么分的）。形态键原样搬。
4. **源动作的 IK 轨道被替换**成帧 0 的关闭键（发 [WARN]）；源动作里名字不在本模型上的骨轨/形态轨**丢弃**并 [WARN]。
5. **manifest 的 outputs 用相对路径**（见上）；`--output-dir` **不**记进 `operators[].params` —— 否则确定性验收项
   自相矛盾（跑到两个目录 manifest 文本必然不同，而票 08 的比较器是逐位比）。
6. **已知的 reader 限制（票 10 的地盘，本票不改）**：nanoem 解析骨键时只读 64 字节插值块的**前 16 字节**，
   所以 Z/R 两个通道的 `x1` 字节（第 2/3 字节）读出来永远是 0。烘焙把"读到的曲线"原样写回，因此对**真实 MMD
   产物**（那两个字节本来就是 0）无损；对"第 2/3 字节非 0"的非常规文件会丢那两个字节。
   `tests/test_06_bake.py` 把这条钉住（X/Y 逐字节相同、Z/R 的 (y1,x2,y2) 相同），没有假装它不存在。
   注意它**不影响**自洽：我们的求值器读源文件时用的是同一套读法，所以重放仍然逐帧一致。
7. **默认 profile 与 profiles/stable.json 数值不等价（跨票发现，属票 05）**：内置默认	extbf 与
   profiles/stable.json 烘出来的 VMD **不同**（`9a7a8730...` vs `738888c6...`）；把 stable.json 的
   `solver.split_impulse` 从 `false` 改成 `true` 之后**逐位复现内置默认**（同一个 `9a7a8730...`）。
   也就是说两者只差这一个字段，而票面的要求是"缺省用 profiles/stable.json 的内置等价物"。
   本票**没有**改 `src/physics/**`（那是票 05 的地盘），只在日志与 manifest 里把实际来源说清
   （`profile_origin=builtin-default` 与它的规范文本 sha256）。请 tech lead 决定谁去对齐。
8. **物理写回 `bone.origin` 的那套接缝**（票 05/04 的接口缺口）照旧：帧 f 的物理位置在帧 f+1 的求值里生效
   （差一帧）。烘焙如实复制了这套行为，所以 `--start` 变了产物就会变（物理从 `start` 那一帧才开始跑）。

### 未取得硬证据的部分

1. **Blender 侧的 86 根骨**：已用对照组证明"同一份源动作在 Blender 里也一样偏"，但**没有**逐字段查清
   mmd_tools 的 COPY_ROTATION 约束语义与 MMD 的付与在哪些情况下必不相等（比如 `ratio<0`、
   `translation+orientation` 同时开、付与链嵌套）。因此"任何消费者按纯 FK 播放都得到同样结果"这条在
   **mmd_tools 这一侧只对 164/250 根骨有硬证据**；MMD 本身没验（机器上没有 MMD）。
2. **Blender 没有开刚体物理**（`import_model` 的 types 不含 PHYSICS）：这是**刻意的**——我们要证的是 ADR 的
   "纯 FK 重放"，而 MMD 永远会自己跑物理。因此**没有**证据表明"在 MMD/Blender 里带着物理播放烘出的 VMD
   也会得到同样结果"（模式 2 的物理骨会被物理覆写）。这条需要另一张票。
3. **只比整数帧**：键之间的连续插值（Blender 的 Nlerp vs 我们的 slerp、Blender 的 F-curve 求值 vs
   `vmd_bezier_eval`）没有逐点比过；稠密骨每帧一键所以不受影响，但稀疏 FK 骨在非整数帧上会有差异。
4. **曲线推导的"正确性"只钉到性质级**：断言了"不是常量默认块""随轨迹变化""稀疏骨逐字节保住源曲线"，
   没有与任何外部实现（MMD 的曲线编辑 UI）对过"这条曲线该长什么样"。
5. **物理参数扫描**：只用了 `stable` 与内置默认（以及它们的一个字段差异），没有扫 substeps=1/2/4 的稳定性。
6. `--start` ≠ 0 时产物与"从 0 烘再截断"不同（第 8 条）；这一点只做了逻辑推导，没有构造专门的验收用例。
