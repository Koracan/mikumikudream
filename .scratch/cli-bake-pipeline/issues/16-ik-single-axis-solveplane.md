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

## Comments

### 2026-09-28 · **资源已就绪、等真值**（分支 `prep-next-collection`，commit `e335674`）

本票的判决需要真数据，而旧的单一样本**分辨不出**两种原因。现在把能分辨的最小对照补上了
（★ 均为自造样机、共用同一份 `single-leg-ik.pmx`，**没有**碰任何第三方资产）：

| 文件 | 是什么 | 唯一变量 |
|---|---|---|
| `assets/fixtures/ik-toggle-on.vmd` | 我们自己写的、IK 段 3 帧（0/15/30）**全程 enabled=1** | ↓ 两份**除 IK 段外逐字节相同** |
| `assets/fixtures/ik-toggle-off.vmd` | 我们自己写的、**全程 enabled=0** | （差异只有 3 个字节，全在 IK 段里；用例逐字节断言前缀相同） |
| **用户要在 MMD 里自己存一份** `mmd-authored-ikoff0.vmd` | **MMD 自己写的**、只在帧 0 打了「IK 关」键（= bake 打的形状） | 写的人不同 |

* **为什么第三份是决定性的**：前两份只能证明"我们写的东西 MMD 理不理"，分不清"MMD 忽略该轨"与
  "我们写错了"。第三份由 MMD 自己写出同一个形状 ⇒ 三者组合即可定位：
  * 我们 all-off **仍解 IK** + MMD 自存那份**仍解 IK** ⇒ **MMD 忽略这个段**；
  * 我们 all-off **仍解 IK** + MMD 自存那份**停止解 IK** ⇒ **我们写这个段写错了**（字段布局/骨名字段）；
  * 两份**都停止解 IK** ⇒ 上一次真值的前提有问题（例如样机的 IK 骨名与显示名不一致）⇒ 回头查样机。
* ★ **对 ADR-0004 的影响（本票要写进结论的东西）**：`docs/adr/0004-bake-collapses-to-pure-fk.md`
  的 bake 机制里有一条「**发 IK 关闭键**」。若第一行成立（MMD 忽略该段），这条机制在 **MMD 里失效**：
  消费者重新解 IK 会覆盖烘进去的 FK 值，而**两边都不报错**。
  注意 ADR-0004 现在引的依据是 **mmd_tools**（`core/vmd/importer.py:557-584` 按首帧状态应用）——
  也就是说"**mmd_tools 认、MMD 不认**"是一个必须记账的**实现分歧**，不能拿 mmd_tools 当 MMD 的证据。
  复刻 SolvePlane（本票的主体）之前，先把这条承重假设钉死。
* **采集配置**（可直接用，三个目录各一份，产物互不覆盖）：
  `.dsh/ground/collect/ik-toggle-on/`、`.../ik-toggle-off/`、`.../ik-toggle-mmd-authored/`
  `mmd_oracle_collect.config.json`（帧 0..30、骨骼级、共用 `single-leg-ik.pmx`）。
  第三份的 **GUI 步骤**（在 `ボーン` 面板的 `IK` 栏取消勾选 `左足ＩＫ`、按 `登録`、
  `ファイル → モーションを保存` 存到哪）写在 `.dsh/ground/collect/README.md` **§3.4**。
  ★ 那份动作文件本身也要交回来（我们要把它的 IK 段与我们的**逐字段对比**）。
* **顺带补的一份**：`.dsh/ground/collect/ik-vertex-window/`（`single-leg-ik.pmx` + `ik-toggle-on.vmd`，
  **帧 15..29**、`vertices="all"`）—— 本仓库**第一次顶点级蒙皮对账**（IK 在两侧都在解的窗口）。
  ★ 必须 w_morph = 0（我们的 CLI 没有"设形态权重"的入口）。
* **我们这一侧的实测**（`dump_bones`，不带物理）：all-off 的帧 0..30 里 `左足首` 一直停在静置 (0.5,0)，
  all-on 的同一帧跟着 IK 目标走 ⇒ **我们确实按轨办事**；两侧在 IK 链上的最大位移差 **1.4472**。
  所以"MMD 每帧都解 IK"这条真值如果属实，**差异在我们这边**（我们太听话），不是读不出轨。
* **未证项**：`ik-toggle-on/off.vmd` 只是 `single-leg-ik.vmd` 的 IK 段改写（派生自既有资产），
  共用**已经载入验证过的** `single-leg-ik.pmx`；因此这两份动作本身没有"载入"问题，**但第三份是用户
  手工产出的**，它的内容在采到之前不存在（配置里的 `motion_path` 指向一个还没生成的绝对路径，
  `provenance.json` 会把它与实际 sha256 一起记下来）。
* 本票**仍然只记账**：不改 `src/eval/**` / `src/io/**` 的任何行为（SDEF 的写侧扩展是票 14 的事）。

