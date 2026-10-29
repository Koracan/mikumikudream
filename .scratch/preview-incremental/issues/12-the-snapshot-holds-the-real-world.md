# 12: 世界快照在真实资产上成立，快照区按 9000 帧定形

**Status:** ready-for-agent

**What to build:** 票 09 落的"就地恢复"在四个小样机上逐位精确，但真实资产 miku（`.dsh/tda/miku.pmx`，90 刚体 / 69 关节 / 206 骨）配 lamb 的 `.dsh/lamb/lamb-long.vmd` 上放不回去：产品走兜底（丢世界、从起始帧重跑、点名 `snapshot-mismatch`），于是"快照"对真实使用场景没有任何保证。原型已经答清原因并把答案跑通：缺的不是刚体与流形点（票 09 那几格够了），而是**接触对的内容与顺序、流形数组的顺序、两棵 broadphase 树的拓扑与两个游标**，以及一条让"重排过的 pair 数组"与哈希表同步的 Bullet 补丁（26 行、2 个文件、+27/−0）。这一票把它落进产品，并把快照区按"覆盖 9000 帧、miku 上占用 ≤ 128 MiB"定形。

**参考实现（参考，不是依赖）:** 分支 `proto-bullet-snapshot` @ `a7d72fdb`，两个提交。归因、放回路线、patch、读数与风险都在它的报告里，产品化从头核对，不照抄诊断工具。

**Blocked by:** 无（票 09 已合入；原型已答"能"）

## 要做的

1. 快照补上缺的那几类状态，恢复时按 `proto-bullet-snapshot` 的路线放回：接触对（内容 + 数组顺序）、流形数组顺序、两棵 broadphase 树的拓扑与每个 volume、`m_lkhd` / `m_opath` 两个游标、proxy AABB 与 stage 列表。恢复之后重算世界空间逆惯量张量（票 09 已有，别丢）。
2. 默认**开**：`MMDM_PHYSICS_SNAPSHOT_LIFECYCLE=0` 可关（关掉时路径与读数逐字节同今天）。兜底保留——放不回去的世界仍然丢世界、从起始帧重跑、点名 `snapshot-mismatch`，不许拿一份不是"从起始帧跑到这一帧"的字节冒充。
3. **Bullet 补丁的两份事实**：仓库内改动的代码 + `third_party/bullet-2.76-patches/0002-<slug>.diff`。要求对官方 tarball 原始代码 `git apply` 之后与仓库内修改后代码**逐字节相同**；`tools/verify_bullet_vendor.py` 的 `PATCHES` 表加一行（相对路径 → 打完补丁后的 sha256 → 一行理由 → 补丁文件名），校验器已有的 apply 判据会自动把它钉住。`THIRD_PARTY_NOTICES`（§1 的"打过补丁吗"那一行，补丁数 1 → 2）与 `third_party/bullet-2.76/README.md` 同一次提交里改；被改的 vendored 文件按 zlib 条款 2 在文件头留一句"altered"。
4. **快照区定形**：间隔 10、格数 900（覆盖 9000 帧；miku 上一份 76.7 KB，整环 65.8 MiB，预算的 51%；尾段上限仍是 10 帧）。两个数各是一处事实：一处是`kSnapshotInterval`/`kSnapshotCapacity`，另一处是读数里的 `world_snapshot_bytes` / `world_snapshot_retained`。
5. 读数（只在开关开时出现，别在默认关时多一格）：`world_snapshot_bytes` 与它的分项（刚体 / 约束 / 流形点 / 接触对 / broadphase 代理 / 两棵树 / 姿态）、`world_snapshot_retained`。捕获与恢复的耗时**只记不判**。
6. **改 ADR 0032 的决定段**：它今天写着"流形对象本身的生死不在可写回的出口里，所以有的世界放回去之后重放不出原来那一帧…退回重建"。原型把这条事实改掉了——接触对与树是能写回的（一处 26 行的补丁让重排过的 pair 数组与哈希表同步）。决定段按新事实写，证据段加 miku + lamb 的读数（四条走法逐位相同、一份快照 76.7 KB、`900,800,900` 的兜底消失）。**不要**在 ADR 里写原型分支名。

## 验收

- [ ] miku + lamb-long，开关开：`--scrub 40,3,40`、`900,800,900`、`2000,1993` 三条走法的骨世界矩阵、姿态水印、世界账（`world_inputs_digest` / `world_steps` / `world_steps_at_frame_begin` / `world_substeps` / `physics_advanced`）与"从起始帧连续跑到该帧"逐位相同，且 `world_rebuild_reason=none`、`rewinds=0`、重放帧数 = 尾段（间隔 10 时 ≤ 10）。
- [ ] 一条长尾：间隔调到 60 时 `900,700` 同样逐位相同（尾段 40 帧）。
- [ ] 四个小样机（`single-joint-pendulum` / `chain-pinned` / `deform-after-physics` / `collision-pair` 对）在开关开时仍逐位相同。
- [ ] 开关关掉时，路径与读数与今天逐字节相同（pinned 判据 + 整档快档）。
- [ ] `world_snapshot_bytes` 的分项之和等于总数；`world_snapshot_retained` 在 900 份之后 ≤ 900 × 一份，且整环 ≤ 128 MiB（miku 上真跑出来判）。
- [ ] `python tools/verify_bullet_vendor.py` 绿：补丁表 2 行，`git apply` 两份补丁后与 vendored 树逐字节相同；改坏 0002 的 `.diff` 必红并点名它（沿用票 12 之前已有的红路）。
- [ ] 反证：`MMDM_PHYSICS_SNAPSHOT_SKIP` 那五个单点（pairs / manifold-order / pair-order / trees / proxies）各让至少一条走法红（proxies 在 miku 上不承重——如实写进"判不了什么"，不许假装它承重）。
- [ ] 升级到成品要能说明：新补丁不改 `addOverlappingPair`/`removeOverlappingPair`/`findPair`/`sortOverlappingPairs`/`growTables` 的一行，连续路径逐字节相同。

## 判不了什么

- 只在 miku + lamb-long 与那四个样机上验过；关节很多的软体/布料、睡着的世界、复合形状没有资产。
- 代理在动态与固定两棵 broadphase 树之间搬家没有实现：这样的世界会自证不过、走兜底（正确但不快），而这一条**没有判据覆盖**。
- 只按"一对一流形"重排：复合形状（一对多流形）没有实现。
- `m_partId`/`m_index` 是内存池残渣（凸-面算法从不写它们），快照照抄所以一致，但不进物理；不许拿"逐字节比流形缓存"当判据。
- 树的内部节点在恢复时被复用（leaf 身份与 `proxy->leaf` 保持）：本仓没有人持有内部节点指针，外部代码若持有会看到复用。
- 不判内存的绝对值：128 MiB 是这一票自己的预算，不是机器事实；判的是"一份多少字节 × 格数"。
- 不判捕获/恢复的墙钟（只记）。
