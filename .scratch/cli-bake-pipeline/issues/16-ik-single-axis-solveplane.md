# 16: IK 的单轴 `SolvePlane` 路径未复刻（只做通用三轴解 + 限位盒夹取）

**What to build:** 先用真实 MMD 数据判定"单轴限位 link 上我们与 MMD 差多少"，再决定要不要复刻 saba 的 SolvePlane 分支。

**Blocked by:** 无（判决需要真实 MMD 数据，数据在仓库外）

**Status:** ready-for-agent

## 现状（源码位置）

* `src/eval/skeleton_evaluator.cpp:322-365` 的 `solve_link()` **只有一条路径**：
  取 `axis = cross(末端-原点, 目标-原点)` 的**通用三轴旋转**（`:337-344`），
  再按"PMX 的有限位 = 整条三轴盒子"（注释 `:348-350`）把该骨的**总局部旋转**分解成 XYZ 欧拉角并逐轴夹取（`:351-362`）。
* 文件头 `src/eval/skeleton_evaluator.cpp:8` **明写**了这件事：
  「IK：MMDIkSolver.cpp（但我们**不**复刻它的 SolvePlane 单轴路径与镜像空间，见 solve_link 的注释）」。
* 参考实现确实有这条专用路径：
  - saba `src/Saba/Model/MMD/MMDIkSolver.cpp:305-334`：当 `m_enableAxisLimit` 且**恰好一个轴**的限位非零时，
    直接 `SolvePlane(..., SolveAxis::X/Y/Z)` 然后 `continue`（**不**走通用解）；
  - `MMDIkSolver.cpp:385` 是 `SolvePlane` 的实现（在该轴的垂直平面里解、绕单一轴旋转）。
* 差异的性质：我们绕 `cross(...)` 转完再夹取，saba 直接**只在那个轴所在的平面里**解。
  对单轴限位的 link，我们的解会先产生被夹掉的 Y/Z 分量，再被欧拉夹取抹掉 —— 中间迭代路径与 saba 不同。
* 同源记录：plan §12 已把「镜像空间轴限位、Decompose/SolvePlane」列为 saba IK 差异的来源。

## 证据边界：**没有单轴样机的对账证据**（本票实测）

* 我们**现有**的 saba 对账**把 IK 链排除了**，所以从未比过这条路径：
  - `tests/test_04_eval.py:1299-1315`（`test_single_leg_ik_excludes_the_ik_chain`）显式
    `--exclude-bone 左足`、`左ひざ`、`左足首`、`左つま先`；
  - `tests/test_04_eval.py:1278-1297`（`test_single_leg_ik_fk_only_matches_saba`）整段用 `--no-ik` 跑 FK。
  ⇒ "与 saba 差 <1e-3"只覆盖**不被 IK 驱动**的骨，**不含** IK 链本身。
* 但单轴限位的 link **确实存在**（用我们自己的 `mmdm inspect --format json` 数的：
  `ik.joints[].has_angle_limit` 且 `lower/upper_limit` 恰好一个轴非零）：
  - `assets/fixtures/single-leg-ik.pmx`：1 个 IK 骨、2 条 link → **单轴(X)限位 1 条**、无限位 1 条；
  - `hutao.pmx`：4 个 IK 骨（`左足ＩＫ` / `左つま先ＩＫ` / `右足ＩＫ` / `右つま先ＩＫ`，各 2/2/1/1 条 link）、
    共 6 条 link → **单轴(X)限位 2 条**、无限位 4 条。
  ⇒ saba 在这两处都会走 SolvePlane，我们走通用解：分歧**可触达**，只是**没被对账过**。
* 另外，saba 在**非默认插值曲线**上本来就不是有效 oracle（plan §17 与
  `assets/oracle/README.md` 的「saba 的适用域」一节）：真实动作 `tok.vmd` 上帧 69..75 实测
  **1614/1750 超差、最大 2.217**。所以**不能**靠"跟 saba 对齐"给这条缺口结案。

## 验收前提（★ 别把"差 <1e-3"读成"IK 已经验过了" ★）

* 「与 saba 差 <1e-3」这句话**只覆盖不被 IK 驱动的骨**：现有两条 IK 相关用例一条整段用 `--no-ik` 跑 FK
  （`tests/test_04_eval.py:1278-1297`），另一条把 IK 链的骨**明确排除**
  （`tests/test_04_eval.py:1299-1315` 的 `--exclude-bone 左足/左ひざ/左足首/左つま先`）。
  ⇒ **IK 链本身从来没有与 saba 对过账**，这条结论**不覆盖**它，**不许**被读成"IK 已经验过了"。
* 单轴限位 link **确实存在**（本票实测：`single-leg-ik.pmx` 1 条(X)、`hutao.pmx` 2 条(X)），
  所以 saba 的 SolvePlane 分支在这些 link 上**会**被走到，而我们在走通用解 —— 分歧**可触达**，只是**没被对账过**。
* 因此本票的验收**必须**从真实 MMD 数据开始（下面第 1、2 步），**不能**拿 saba 当判据
  （非默认曲线上 saba 本就不是有效 oracle，见 `assets/oracle/README.md`「saba 的适用域」与 plan §17）。

## 验收思路（判决权在真实 MMD 数据）

真数据在**仓库外**：`.dsh/ground/oracle/oracle.jsonl`（真实 MMD v9.32 x64 + MMDBridge 1.2.4；
`hutao.pmx` sha256 `bdb8fffde42f7527a72f31d670aed8245092a9991a78530a9104599e2a6b104f`、
`tok.vmd` sha256 `7f3ccf050cb376c1917261d32bb003b282fb3b73f3488e857e8e681ede28a184`；
0..120 @30fps，250 骨 × 121 帧 = 30250 采样；provenance 在 `.dsh/ground/oracle/provenance.json`）。
**第三方模型资产只能放仓库外**（ADR-0005）。

1. 用 `mmdm inspect` 定位**单轴限位**的 IK link（hutao 上就是左右膝那两条）。
2. 用真数据比这些 link **及其下游骨**的逐帧世界矩阵：同一模型 + 同一动作 + 同一帧范围跑
   `mmdm dump_bones`，按 `(frame, bone)` 与 `oracle.jsonl` 对齐（比对脚本见 `tests/test_09_oracle.py` 用的那套形状）。
3. 先量"通用三轴解"的现状偏差，**再**复刻 SolvePlane 复量一次：
   - 现状偏差已在噪声量级 ⇒ 结案：把这条差别记成"已知、可忽略"，**不必**实现；
   - 现状偏差可见、而 SolvePlane 明显更接近 ⇒ 才实现。实现时只碰 IK 求解，
     并保住既有契约（帧 0 = FK、`--no-ik` 的行为、IK 开关轨、幂等性）。
4. 判据不许挑帧挑骨；IK 是逐帧迭代的，比较要覆盖整段动作，并显式处理 tok.vmd 的 4 条 IK 开关轨
   （`inspect` 能看到帧与开关）：只对"IK 开着"的帧断言 IK 链，关着的帧应当与 FK 一致。
5. 纪律：**不许**为了让哪边变绿而放宽阈值；先有真数据基线，再定阈值。

## 备注

* 这**不是**"我们实现错了"：我们做了一个**合理的等价近似**（通用解 + 限位盒夹取），
  代价是单轴 link 上会先解出被夹掉的分量。在没有真数据之前改它同样是猜测。
* 本票**只记账**：不改 `src/eval/**` 的任何行为。
