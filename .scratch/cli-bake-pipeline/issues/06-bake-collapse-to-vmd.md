# 06: 烘焙：塌陷为纯 FK 并写出 VMD

**What to build:** 把模拟结果变成一个「任何消费者按纯 FK 播放都得到同样结果」的动作文件。这是本产品的旗舰交付物。

**Blocked by:** 04, 05

**Status:** done（票 11 合流后的收尾已完成：注释对齐姿态通道、内置默认对齐 `profiles/stable.json`。端到端验收的**成立范围**在 Comments 里写清了：稠密动作全绿，稀疏动作 `tok.vmd` 的偏差被证明**在我们自己的 reader 里就已存在**，不是烘焙引入的）

- [x] 一条命令把场景的模拟结果写成 VMD
- [x] 物理骨骼逐帧稠密；非物理骨骼保持原有的稀疏关键帧，不被无谓展开
- [x] 插值曲线是真实贝塞尔，随运动变化，而不是常量默认块
- [x] 帧 0 写出 IK 关闭键
- [x] 受付与/付与親影响的骨骼写逆变换后的局部值，使消费者重新施加付与后不再二次变换
- [x] 每个模型实例各出一份 VMD
- [x] 端到端验收（脚本：`tools/blender_bake_check.bat` + `tools/compare_bake_blender.py`，手动运行）

## Comments

### 分支 / sha

分支 `t06-bake`：

* `7148200` t06a：算子 + 写出 + manifest（`src/bake/CMakeLists.txt`、`src/bake/bake_operator.cpp`）
* `6cc6ae4` t06b：验收（`tests/test_06_bake.py`）+ 无头 Blender 往返脚本（`tools/blender_dump_bones.py`、
  `tools/blender_bake_check.bat`、`tools/compare_bake_blender.py`）
* `d090849`：manifest 的产物路径记成相对形式、不记 `--output-dir`（否则"跑到两个目录"的 manifest 文本必然不同，
  确定性验收项自相矛盾）
* `ad41dd5`：票面 Comments 第一版（发货点 1）
* **t06c（发货点 2，sha 见交付说明 = 本票 Comments 所在的那个提交）**：票 11 合流后的收尾 —— 两处注释对齐姿态通道；内置默认对齐 `profiles/stable.json`
  （+ 一条能失败的等价性测试）；票面 Comments 第二版。基准 = `t11-rest-pose`（票 11 的唯一分支，它已经
  合过 `impl/cli-bake-pipeline` 的 `d8499c6`：票 10 的曲线读法修正 + 我的 t06 验收测试收紧）。

第一版（`ad41dd5`）的 checkout 复跑证据留在正文里（⑥ 的反例），第二版的复跑见 ⑥ 末尾。

### 样机基线（票 02 返工之后）与哪些数字重标过

票 02 的样机返工（`t02b-fixture-rework`，最后一段 = 定稿）把 15 份样机里的 14 份字节改了。
本票的分支已 merge `impl/cli-bake-pipeline` 到定稿点，`assets/fixtures/manifest.json` 的
sha256 = `76d73a344c6141e2ca43b52b6893f721fbe65330a2ddf3e0fbff4def70158f32`。重标过的：

* **③（物理进了产物）**：单摆样机整个换了形状，数字全部重标（见 ③）。
* **① 的 4 份样机自洽行**：在定稿样机上重跑（`tools/test.bat` 里那 4 条用例全绿，容差按模型尺度）。
* **④ 的稀疏性数字**：用的是 hutao + tok.vmd，与样机无关。
* **② 的 Blender 表**：喂的是 hutao + tok.vmd / tok-baked-hutao.vmd，**样机返工不影响**；
  且我在定稿树上重新烘了一遍 tok.vmd，产物与票 11 基线**逐位相同**（`7455ffb4…`），
  所以那张表的 hutao 行不需要重标（表里的"源动作 tok.vmd"一行补了当前树复测的 113,443，见下）。

### 算子（名字与参数）

**算子名就是 `bake`**（plan §5 冻结）：

```
mmdm bake --model <pmx> --motion <vmd> --output-dir <dir> [--profile <name|path>] [--substeps N]
          [--start <f>] [--end <f>] [--physics on|off] [--ground-truth <jsonl>] [--stamp 0|1]
```

* `--output` 是 `--output-dir` 的同义参数（plan §5 用后者，票面写的是前者）。
* 缺省 `--profile` 时用**内置默认**（= `profiles/stable.json` 的编译内等价物，见下面第 7 条：缺省路径会把
  与文件不同的那一处字段就地对齐）并 **发 [WARN]**；manifest 里 `profile_name`/`profile_version`/`profile_sha256`
  三者齐全（内置默认没有文件字节可 hash，用它的**规范文本**的 sha256）。
* `--physics off` 拔掉物理步进器（检查物理**确实**进了产物用的 A/B 开关）。
* `--ground-truth <jsonl>` 额外写一份与 `dump_bones --format json` **同格式**的逐帧世界矩阵，供外部比对。
* **产物命名规则**：每个模型实例一份 VMD，名字是 `<模型文件主干名>_baked.vmd`（`--model a/b/hutao.pmx`
  → `hutao_baked.vmd`），与 `manifest.json` 一起落在 `--output-dir`。manifest 的 `outputs[].path` 记的是
  **相对 manifest 所在目录**的形式（就是文件名），绝对路径只用于算 sha256/字节数 —— 这样"跑到两个不同目录"
  的 manifest 才可能逐位相同（plan §6.1 硬要求 1；票 08 的 `tools/check_determinism.py` 正是这么比的）。

### 怎么塌陷的（实现要点）

1. 先用**同一个** `SkeletonEvaluator`（`make_bullet_physics_stepper(profile)`）把整个区间求一遍 ——
   这是 ground truth，含 IK 与物理。求值与物理之间的接缝是**姿态通道**（`core/scene.h` 的 `PoseChannel`，
   票 11）：求值把"物理之前"的姿态发布到 `ModelInstance::pose`，物理读它（模式 0 跟随骨骼的驱动）并把
   模式 1/2 的结果写回它，求值再吃回来做"物理之后"那一遍。**静置数据 `Bone::origin` 全程只读**；
   烘焙只读 `evaluator.results()` 的 `BonePose.translate/rotate/world`。
2. 决定每根骨的键集合：
   * **逐帧稠密**：模式 1/2 刚体的宿主骨、模式 1 宿主骨的**直接子骨**（保守冗余，见下面第 8 条）、
     IK 链的 link、`deform_after_physics`、有生效付与/付与親的骨；
   * **沿用源动作**：其余纯 FK 骨 —— 键帧与四条插值曲线**原样保留**（一个键都不多加）；
   * 两样都没有的骨：产物里没有键。
3. **逆变换**：逐帧、按变形层级顺序把"消费者会重新施加的付与量"算出来，写
   `anim' = final * inv(base * append')`（旋转）与 `anim'_t = final_t - base_t - append'_t`（平移）。
   付与量本身依赖付与親**在产物里的**值，所以用**写文件 → 读回 → 纯 FK 重放 → 修正**迭代
   （上限 8 轮，收敛阈值 1e-6），本轮残差直接就是"消费者重放与我们的偏差"。实测 2 轮收敛。
4. 帧 0 一条 IK 关闭键（模型里每根 IK 骨一项，`enabled=0`）；源动作的 IK 开/关轨道**不搬**。形态键原样搬；
   相机/光照键不写。
5. 稠密骨的插值曲线从**最终轨迹**推（Hermite → 贝塞尔，再按 VMD 的 8 位量化落字节），不是常量默认块；
   稀疏骨用源动作的曲线（票 10 之后 reader 按真实布局读，四条通道都能原样写回）。

### 验收命令与实测数字（都在票 11 合流后的基线上重跑过）

**① 自洽（必要但不充分）**：`bake --ground-truth gt.jsonl` 之后
`dump_bones --motion <烘出的 vmd> --output rp.jsonl`，逐 (帧, 骨) 比 4x4 世界矩阵的全部 16 个数。

| 输入 | 帧 | 样本 | max &#124;Δ&#124;（MMD 单位） | 对应旋转角 |
|---|---|---|---|---|
| hutao.pmx + tok.vmd（稀疏源 2028 键） | 0..518 | 85,161 | **1.686e-07** | 3.097e-07 rad |
| hutao.pmx + tok-baked-hutao.vmd（稠密源 123,280 键） | 0..518 | 123,328 | **2.384e-07** | 3.097e-07 rad |
| 4 份样机（drop / leg-ik / append-chain / pendulum） | — | 164 等 | < 1e-5 | — |

阈值：内部收敛判据 1e-6（位置）与 1e-6 rad；上表残余就是 **float32 的 VMD 键 + 四元数归一化** 的噪声下限
（同一个旋转的 1e-7 弧度在 80 单位的摆臂上会放大成 1e-5 单位，所以 `tests/test_06_bake.py` 的容差按模型尺度取
`1e-5 * (1 + extent/10)`）。

**② 外部读取器（无头 Blender 5.2.1 + mmd_tools）**：

```
tools\blender_bake_check.bat <hutao.pmx> rest  <out>\bl_rest.jsonl 0 0
tools\blender_bake_check.bat <hutao.pmx> <烘出的 hutao_baked.vmd> <out>\bl_pose.jsonl 0 518
<python> tools/compare_bake_blender.py --ours-rest <dump_bones 无动作> --ours-pose <bake --ground-truth> \
        --blender-rest <bl_rest.jsonl> --blender-pose <bl_pose.jsonl> --tol 1e-5 [--skip-file <skip.txt>]
```

比的是**形变矩阵** S(f) = W(f)·W(rest)^-1（蒙皮真正用到的东西）：mmd_tools 给每根骨一套固定基底 K，
Blender 的 W_bl = D·W_mmd·K，K 在 S 里被消掉，所以 S 只差 mmd_tools 的导入约定 D = 0.08·(x, z, y)
（`core/pmx/importer.py:127`）。同时报骨骼头部位置（只差 D）。

实测（519 帧 × 250 骨 = 129,750 样本，tol 1e-5）。**同一份动作**的"源文件直接喂 Blender" vs
"烘焙产物喂 Blender"这样对照着看，才能把"烘焙引入的"与"两侧 reader 本来就不同的"分开：

| 喂给 Blender 的东西 | 样本超差 | worst 形变偏差 |
|---|---|---|
| 源动作 `tok-baked-hutao.vmd`（**稠密** MMD 烘焙动作） | 16,549 / 129,750 | 1.986e-01（86 根付与/IK 骨） |
| 由它烘出的 VMD（票 11 基线重跑，13,697,257 B，sha `dbddf08c…`） | 16,556 / 129,750 | 1.986e-01（同样的 86 根） |
| 由它烘出的 VMD，**排除对照组也一样超差的那 86 根骨** | **0 / 85,116** | **2.997e-06**（位置 1.383e-06） |
| 源动作 `tok.vmd`（**稀疏**、给另一个模型的动作） | **122,731**（票 11 基线）→ **113,443**（当前树复测） | 2.701 → 1.495 |
| 由 `tok.vmd` 烘出的 VMD（票 11 基线） | 113,309 / 129,750 | 1.495 |
| 由 `tok.vmd` 烘出的 VMD（**票 11 之前**的旧基线，同一份源） | 115,330 / 129,750 | 1.058 |

结论（都在票面 Comments 里留了命令与数字）：

* **稠密动作**这条路径成立：把对照组（源动作在 Blender 里也一样偏的 86 根骨）排除后，85,116 样本**一个都不超差**，
  worst 形变偏差 2.997e-06（位置 1.383e-06，Blender 单位 = MMD 单位 ×0.08）。那 86 根骨是 mmd_tools 用自己的 COPY_ROTATION 约束重施加付与、用自己的 IK 解算器导致的
  语义差异（付与骨 0.10~0.20、腿 IK 链及其下游 0.004），**排除清单是量出来的**，不是手写名单。
* **反证**：`--flip-y` 把 Blender 一侧的 y 行取反 → 立即大面积超差（worst ≈ 2.0），检查会真的失败。
* **稀疏动作 `tok.vmd` 这条路径不成立，但原因不在烘焙**：Blender 直接读**源文件** `tok.vmd` 就已经大面积超差
  —— 也就是说"我们的求值"与"mmd_tools 重放同一份源文件"本身就不一致，烘焙只是忠实复制了我们这一侧的求值
  （自洽 1.686e-07）。**两个读数必须说清是哪一份对照**（我在定稿树上把两条都复测过，同一棵、同一份
  Blender dump，唯一的差别是我们这一侧跑不跑物理）：

  | 对照（源动作 tok.vmd） | 样本超差 | worst |
  |---|---|---|
  | **读者对读者**（我们 `dump_bones --motion tok.vmd`：NullPhysicsStepper；Blender 的 dump 关掉 PHYSICS） | **113,443 / 129,750** | 1.495（`右中指先` 帧 71） |
  | **我们带物理 vs Blender 无物理**（`bake --ground-truth` 的 gt.jsonl） | **122,731 / 129,750** | 2.701（`hattassel_3_1` 帧 171） |

  * 上表第一行才是**公平的读者对照**：同一份源动作烘出来的产物在同一个对照下是 **113,309**（差 **134** 个样本
    = 0.1%）—— 烘焙几乎是恒等变换。
  * 第二行**不是**读者对照：Blender 侧一根刚体都没有，这个差异主要由物理贡献（见"Blender 没有开刚体物理"那条）。
  **（本条归因已被票 12 推翻，此处保留原判断并标注，以免后来人读到已知为假的前提。）**
  ~~（a）`tok.vmd` 的键序不是单调的，取样器按文件顺序扫 → 帧 71 用 61→74 段~~
  **票 12 的更正**：`nanoem` 对骨键/形态键/表示枠键都按帧号 `qsort`（`nanoem.c:5322/5354/5480`），读侧给出的轨道
  **永远是升序**（366 骨轨 + 62 形态轨无一条非单调）；`右ひじ` 帧 71 修前修后都是 **130.2742°**（= `slerp(q69,q74)`），
  即"取 61→74 段"**不成立**。本条归因作废。
  （b）两侧插值算法不同（我们 slerp，Blender 每个四元数分量独立贝塞尔 + Nlerp），而这份动作相邻键之间的
  旋转动辄 >90°，Nlerp 与 slerp 的差被放到最大 —— **这一条才是真正的分歧源**（见 plan §16：待真实 MMD 数据仲裁）。
  **记账更正（我在定稿树上复测后改的，tech lead 让我核这条措辞）**：我票面早先与票 12 都把
  122,731 → 113,443 之差归给"**已合入的票 10**（读侧按真实布局读插值块）"。**这个归因不成立**：
  两个数字可以在同一棵树、同一份 Blender dump 上同时逐位复现，唯一差别是我们这一侧**跑不跑物理**
  （113,443 = `dump_bones` 无物理；122,731 = `bake --ground-truth` 带物理）。所以那个差是
  "带物理 vs 不带物理"，与读侧、与键序都无关。原句留在这里以便对照：
  ~~"本条量的 122,731 与票 12 后来量的 113,443 之差，来自已合入的票 10"~~。**两条都在 `src/eval`/`src/io`（不是本票的文件），
  且票 11 之前就存在**（旧基线的烘焙产物同样超差）。这是**reader/采样器的语义差异**，要单独开票：
  它同时影响 `dump_bones`（票 04/09 的 oracle 链路）与任何"与 MMD/Blender 对齐"的验收。

**③ 物理确实进了产物**：`single-joint-pendulum`（0..40）给 profile 与 `--physics off` 烘出的 VMD **字节不同**
（同长度 9,398 B，sha256 不同）；ground truth 的世界矩阵**逐帧**比：

* 41 帧**每一帧**都有差异（最早分歧帧 = 帧 0，与票 11 的相位一致：帧 k 包含本帧自己的子步）；
* 帧 0 = **0.1281**、峰值 = **1.1501**（帧 6 的 `先端`）、末帧 = **0.6458** —— 差异随时间长出来（峰值 / 帧 0 ≈ 9×），
  但峰值落在**摆动最猛的早期**而不是末帧。
* **因为票 02 的返工项 ④**（单摆从"两个动态刚体互钉、整体自由落体"改成"静态支点 + 一根真的摆起来的棒"，
  实测 23 次变向、半周期 6~7 帧）—— 旧样机上这条差异是"单调爬到末帧"的形状（实测峰值 **91.28 在帧 40**、
  帧 0 = 0.0816），本票原来的断言 `worst 落在帧 40` 钉的其实是旧样机那个"没有可绕之物"的缺陷。
  现在断言换成**形状**：帧 0 必须已有差异且只有一帧的量级（`1e-3 < 帧0 < 0.2`）、`peak > 5×帧0`、
  **每一帧都 > 1e-6**、峰值帧 `≤ 10`、末 10 帧峰值 `> 2×帧0`（"差异延续到尾部，不是开头动一下"）。
* **反证**（这条形状断言不是"反正都会绿"）：把旧样机（`4c958ca` 的 `single-joint-pendulum.*`）捞出来
  在同一个用例口径下重量一次 —— 峰值在帧 40（91.28），`峰值帧 ≤ 10` **会红**；而 `帧0 > 1e-3`（0.0816）
  与"每帧都有差异"在旧样机上照样绿。也就是说这条断言真的在区分"摆起来了"与"整体自由落体"。

**④ 稀疏性**（hutao + tok.vmd，519 帧）：

* 250 根骨里 **161 根逐帧稠密** = 83,559 键（其中：物理刚体宿主 119、模式 1 宿主骨的直接子骨 104、
  IK link 6、deform-after-physics 0、生效付与 22 —— 类别互相重叠）；
* **80 根纯 FK 骨 = 1,602 键，等于源动作里属于它们的键数**；
* 9 根骨没有键（静止姿态）。
* 产物 9,455,890 B；同一模型的**全稠密**源 tok-baked-hutao.vmd 是 13,697,257 B。
* 稠密骨的曲线随轨迹变化：`single-joint-pendulum` 的 `棒` 有 41 个键、**33 个互不相同的曲线块**，且都不是
  常量默认块；`single-body-drop` 的 `落下物` 是 30 个互不相同的块。

**⑤ 确定性**：`tests/test_06_bake.py::test_two_runs_are_bit_identical` 用票 08 的 `tools/check_determinism.py`
跑两次（两个不同目录）→ **产物与 manifest 逐位相同**（rc 0）。手动复核（票 11 基线，全区间，两个不同目录）：
`hutao_baked.vmd` 两次都是 `7455ffb4ad4a2081f52b7c1c9113d4e47abad24021cd60aa6a4228d4209fe40b`，
`manifest.json` 两次都是 `ca00c7c27778925f8ab294999e4eb87eee627775bbbab79b842beeb4410699d6`。

**⑥ 测试**：`tools/test.bat`（定稿样机 `f9934b4` 之后的树）= **309 个用例，本票 12 个全绿**；
其余 **12 条红全部属票 02 返工票面列的"打破清单"**（`test_05_physics` ×6、`test_05_profile` ×1、
`test_07_export_abc` ×1、`test_08_h1` ×3、`test_08_h2` ×1），按 tech lead 的分派归 t05/t07/t08，
本票**没动**它们（定稿样机的哈希是 `76d73a34…`，见上面的"样机基线"一节）。
从版本库 `git worktree add --detach .dsh/wt/checkout-t06 t06-bake`（发货点 3）checkout 出来的干净树里
（干净的全量重编译 + `tools/test.bat`）复跑一遍同样的结果。

**一条操作陷阱（给后面的人）**：`tools/test.bat` 是"先 build 再跑用例"，但**build 失败时它不中止**。
我这边出现过一次：我自己有别的 `mmdm.exe` 进程还没退干净 → 链接步被文件锁挡住 → 整套用例**拿着旧 exe 跑**，
于是多出一条假红（`test_02_fixtures.test_committed_assets_match_the_current_code` 报"committed 与刚生成的不一致"，
其实是旧二进制生成的 README 措辞旧）。判据：日志里搜 `ninja: build stopped: subcommand failed`；
确认链接步真的过了之后再读用例结果。这次实测：换新 exe 后那条自己变绿，红数从 13 回到 12（= 别人的清单）。
反例留存：同一棵 checkout 在 `6cc6ae4`（t06a 之后的 manifest 还带 `output_dir` 与绝对产物路径）上跑，
`test_two_runs_are_bit_identical` **确实会红**；把缺省路径的 `split_impulse` 对齐那一行注释掉，
`test_builtin_default_matches_the_named_stable_profile` **确实会红**（实测："9398 vs 9398 bytes"）。

### 偏离（与 plan/票面的字面要求不同，或票面没写但必须做的决定）

1. **IK 链的 link 也是逐帧稠密**（票面只说"物理骨骼稠密、非物理骨骼稀疏"）。理由：ADR-0004 要求写终值 + 帧 0
   关 IK，关了 IK 之后链上每帧解出来的旋转**只能**落在键里；否则稀疏键之间就是"用源动作的曲线插值"，
   与 IK 的解不一致。IK 骨自己（`左足ＩＫ` 等）仍然是稀疏的。`single-leg-ik` 实测：`左足`/`左ひざ` 31 键
   （稠密），`左足ＩＫ` 2 键（稀疏，= 源动作）。
2. **有生效付与的骨也逐帧稠密**（理由同上）。这份骨在 hutao 里是 22 根。票面要的"非物理骨骼键数与源动作
   同级"对**纯 FK 骨**成立（80 根 / 1,602 键 = 源动作同级）。
3. **相机/光照键不写**：烘的是"模型的动作"。形态键原样搬。
4. **源动作的 IK 轨道被替换**成帧 0 的关闭键（发 [WARN]）；源动作里名字不在本模型上的骨轨/形态轨**丢弃**并 [WARN]。
5. **manifest 的 outputs 用相对路径**；`--output-dir` **不**记进 `operators[].params`（否则确定性验收项自相矛盾）。
6. ~~已知的 reader 限制：Z/R 的 x1 字节永远读成 0~~ —— **票 10 已修复**（真实布局 = 4 个 16 字节通道块、
   块内 stride 4）。票 10 之后 reader 四条通道都能正确读，烘焙也就四条通道都能原样写回；
   票 06 的测试原来是"对 Z/R 只比 x1 以外的三个值"的迁就写法，**已被 tech lead 在集成分支上收紧成四通道全比**
   （`tests/test_06_bake.py` 的 `reader_curve` 改成真实布局）。此处不再有偏离。
7. **默认 profile 与 `profiles/stable.json` 的差异已按 tech lead 的决定修掉**：两者只差
   `solver.split_impulse`（`src/physics` 的结构默认值是 Bullet 引擎默认 `true`，`profiles/stable.json` 显式写
   `false`，`profiles/README.md` 说明了为什么）。决定是**以 stable.json 为准**，所以 `bake` 在缺省路径上
   就地把该字段对齐到文件的值（**没有**改 `src/physics`，那是票 05 的文件；结构默认值仍是引擎默认，
   "内置默认"这个语义由 bake 负责），并加了一条**能失败**的测试：
   `test_builtin_default_matches_the_named_stable_profile` 断言"不给 `--profile`"与
   "`--profile profiles/stable.json`"烘出的 VMD sha256 相同、manifest 除 profile 字段外相同。
   注：tech lead 的指示里把目标值写成了 `true`；文件里实际是 `false`，我按指示的**判据**（"以 stable.json 为准"
   + "那条逐位相同的测试"）对齐成 `false`。反过来（把 stable.json 改成 `true`）要动 `profiles/` 与
   `profiles/README.md`（票 05 的文件），本票没动。
8. **模式 1 宿主骨的"直接子骨也逐帧稠密"这条规则现在是保守的冗余**（本次收尾只改注释、不动行为）。
   历史原因：票 11 之前物理把结果写回**静置数据** `Bone::origin`，子骨的静止偏移因此逐帧变，稀疏键表达不了。
   票 11 之后物理走姿态通道、`origin` 只读，子骨自己的局部量不再随物理变化。实测（hutao + tok.vmd，0..30，
   物理 on/off 各烘一次）：104 根子骨里 **90 根自己就是物理宿主骨**（本来就算 `physics_driver`、稠密），
   剩下 **14 根纯子骨**的局部量整段只变 **8.9e-07**（同一轮不同帧）/ **1.7e-06**（on vs off）——
   都是 float32 噪声，也就是这些骨写出去的每一个键都是同一个值。删掉这条规则是**行为变更**（键数会少一截，
   稀疏性数字会更好看），要单独做实测与验收。
9. ~~物理写回比求值晚一帧~~ —— **票 11 已修复**（姿态通道：求值发布姿态 → 物理含本帧自己的子步 → 吃回），
   帧 k 的产物包含帧 k 自己的子步。但 **`--start` 仍然改变产物**：物理世界在 `--start` 那一帧重建、
   速度状态从零开始，所以 `--start` 是"从这一帧开始模拟"而不是"截取"。实测：`single-joint-pendulum`
   烘 0..40 与烘 10..40，重叠区间的世界矩阵最大差 **39.23**（帧 40 的 `棒`，124 个样本）。
   （`src/eval/skeleton_evaluator.cpp` 里"从哪一帧开始跑不再改变结果"那句注释，对**静置数据只读**成立，
   对**物理轨迹**不成立 —— 这条只是记一笔，不是本票的文件。）

### 未取得硬证据的部分

1. **Blender 侧的 86 根骨**：已用对照组证明"同一份源动作在 Blender 里也一样偏"，但**没有**逐字段查清
   mmd_tools 的 COPY_ROTATION 约束语义与 MMD 的付与在哪些情况下必不相等（比如 `ratio<0`、
   `translation+orientation` 同时开、付与链嵌套）。因此"任何消费者按纯 FK 播放都得到同样结果"这条在
   **mmd_tools 这一侧只对 164/250 根骨有硬证据**；MMD 本身没验（机器上没有 MMD）。
2. **稀疏动作 `tok.vmd` 的 122,731 个超差样本**：已定位到"两侧插值语义不同"这个层面（slerp vs Blender 的分量贝塞尔+Nlerp；**票 12 已推翻其中"键序"那条归因**），
   但**没有**判定哪一侧与 MMD 真机一致（没有 MMD），也**没有**逐点扫描确证是哪一条主导（只做了
   `右ひじ` 帧 71 的手工核：文件顺序 …61, 74, 69… 与 `motion_sampler.cpp` 的 break 逻辑对上了）。
   这属于 `src/eval`/`src/io` 的既有语义问题（票 11 之前就存在，旧基线的烘焙产物同样超差），需要单独开票。
3. **Blender 没有开刚体物理**（`import_model` 的 types 不含 PHYSICS）：这是**刻意的**——要证的是 ADR 的
   "纯 FK 重放"，而 MMD 永远会自己跑物理。因此**没有**证据表明"在 MMD/Blender 里带着物理播放烘出的 VMD
   也会得到同样结果"（模式 2 的物理骨会被物理覆写）。这条需要另一张票。
4. **只比整数帧**：稠密骨每帧一键所以不受影响；稀疏 FK 骨在非整数帧上的插值差异没有逐点比过
   （第 5 条与 ② 的 `tok.vmd` 行是它的一个极端例子）。
5. **曲线推导的"正确性"只钉到性质级**：断言了"不是常量默认块""随轨迹变化""稀疏骨逐字节保住源曲线"，
   没有与任何外部实现（MMD 的曲线编辑 UI）对过"这条曲线该长什么样"。
6. **物理参数扫描**：只用了 `stable` 与内置默认，没有扫 substeps=1/2/4 的稳定性。

### reanchor-after-t18：本票的复核（2026-09-28）

* 12 条用例的断言**全部是形状/不变量**（帧 0 的上界、最早分歧帧、峰值位置、尾部仍在动、逐位确定性），
  没有一条把"最差值"钉成数字 ⇒ **一条都没改**。
* 唯一被票 18 影响的记录数字是 `test_physics_profile_changes_the_artifact` 注释里的峰值：
  单摆样机的 VMD 带非默认曲线 ⇒ 峰值 `1.150` → **1.14193 @ frame 6**（帧 0 的 `0.128` 逐位未变）。
  已就地更新并写明原因；同时给该用例加了一行 `[INFO] pendulum physics vs none: …` 打印，
  让注释里的数字**可核对**（原来只能靠读代码重算）。
* `test_real_asset_end_to_end`（hutao + tok.vmd，孤立 `worst < 1e-4`）在票 18 之后仍绿 ⇒ 不需要重锚。
