# 12: 世界快照在真实资产上成立，快照区按 9000 帧定形

**Status:** resolved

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

- [x] miku + lamb-long，开关开：`--scrub 40,3,40`、`900,800,900`、`2000,1993` 三条走法的骨世界矩阵、姿态水印、世界账（`world_inputs_digest` / `world_steps` / `world_steps_at_frame_begin` / `world_substeps` / `physics_advanced`）与"从起始帧连续跑到该帧"逐位相同，且 `world_rebuild_reason=none`、`rewinds=0`、重放帧数 = 尾段（间隔 10 时 ≤ 10）。
- [x] 一条长尾：间隔调到 60 时 `900,700` 同样逐位相同（尾段 40 帧）。
- [x] 四个小样机（`single-joint-pendulum` / `chain-pinned` / `deform-after-physics` / `collision-pair` 对）在开关开时仍逐位相同。
- [x] 开关关掉时，路径与读数与今天逐字节相同（pinned 判据 + 整档快档）。
- [x] `world_snapshot_bytes` 的分项之和等于总数；`world_snapshot_retained` 在 900 份之后 ≤ 900 × 一份，且整环 ≤ 128 MiB（miku 上真跑出来判）。
- [x] `python tools/verify_bullet_vendor.py` 绿：补丁表 2 行，`git apply` 两份补丁后与 vendored 树逐字节相同；改坏 0002 的 `.diff` 必红并点名它（沿用票 12 之前已有的红路）。
- [x] 反证：`MMDM_PHYSICS_SNAPSHOT_SKIP` 那五个单点（pairs / manifold-order / pair-order / trees / proxies）各让至少一条走法红（proxies 在 miku 上不承重——如实写进"判不了什么"，不许假装它承重）。
- [x] 升级到成品要能说明：新补丁不改 `addOverlappingPair`/`removeOverlappingPair`/`findPair`/`sortOverlappingPairs`/`growTables` 的一行，连续路径逐字节相同。

## 判不了什么

- 只在 miku + lamb-long 与那四个样机上验过；关节很多的软体/布料、睡着的世界、复合形状没有资产。
- 代理在动态与固定两棵 broadphase 树之间搬家没有实现：这样的世界会自证不过、走兜底（正确但不快），而这一条**没有判据覆盖**。
- 只按"一对一流形"重排：复合形状（一对多流形）没有实现。
- `m_partId`/`m_index` 是内存池残渣（凸-面算法从不写它们），快照照抄所以一致，但不进物理；不许拿"逐字节比流形缓存"当判据。
- 树的内部节点在恢复时被复用（leaf 身份与 `proxy->leaf` 保持）：本仓没有人持有内部节点指针，外部代码若持有会看到复用。
- 不判内存的绝对值：128 MiB 是这一票自己的预算，不是机器事实；判的是"一份多少字节 × 格数"。
- 不判捕获/恢复的墙钟（只记）。

## Report

### 落地形态

票 09 的快照只搬了刚体、约束、流形点与姿态通道；这一票把世界剩下的那一半也搬进去：

- broadphase 的 pair 数组（**内容与顺序**）与每个 pair 有没有 collision algorithm；
- 流形数组的顺序（求解器按 dispatcher 列它的顺序走）；
- 两棵 broadphase 树的拓扑（深度优先，根是 0 号节点）与每个节点的 volume、`m_lkhd` 与 `m_opath` 两个游标；
- 每个 proxy 的 AABB 与 stage 列表。

恢复走的是"世界对象不销毁"那条路：不在快照里的 pair 用 `removeOverlappingPair` 拿掉、缺的用
`addOverlappingPair` 加回、pair 的 collision algorithm 由 dispatcher 自己给（**算法自己造流形**：缺的流形由算法
`processCollision` 生成，不从外面灌一个进来——灌进来的流形 pair 走的时候不会释放）；pair 数组按快照重排之后
**重建哈希表**（唯一要打补丁的地方）；流形数组按快照顺序重排；两棵树按快照拓扑重连、写回 volume 与两个游标；
proxy 的 AABB 与 stage 链写回。最后重算世界空间逆惯量张量（票 09 那一步没动）。

开关：**默认开**；`MMDM_PHYSICS_SNAPSHOT_LIFECYCLE=0` 关掉（关掉时路径与读数逐字节同今天：间隔 10 / 64 格、
没有字节格、兜底仍点名 `snapshot-mismatch`）。兜底保留：放回去的世界自证不过就丢世界、从起始帧重跑一次、
点名 `snapshot-mismatch`。

快照区：`kSnapshotInterval = 10`、`kSnapshotCapacity = 900`（一处；关掉那一臂用 64，那是这套状态集之前的世界的环）。
读数只在开的时候出现：`world_snapshot_bytes`（七个分项）+ `world_snapshot_retained` + 捕获/恢复耗时两格
（`world_snapshot_capture_ms` / `world_snapshot_restore_ms`，只记不判）。整跑那一行的日志与 `timeline_dump` 的摘要行
把字节两格加在末尾（列序不动）。

原型那个诊断工具（`bullet_physics_state_trace`）**没有带进产品**。

### 逐条对验收点

1. **三条走法 + 一条长尾，miku + lamb-long 上逐位相同**：`--scrub 40,3,40` / `900,800,900` / `2000,1993` 与
   间隔调到 60 的 `900,700`，每一条的骨世界矩阵摘要、姿态水印、世界账（`world_inputs_digest` / `world_steps` /
   `world_steps_at_frame_begin` / `world_substeps` / `physics_advanced`）与"从起始帧连续跑到那一帧"逐位相同，
   `world_rebuild_reason=none`、`rewinds=0`、`world_replayed` 正好是尾段。见
   `tests/test_303_the_snapshot_holds_the_real_world.py` 的前三条用例。
2. **四个小样机仍逐位相同**：`single-joint-pendulum` / `chain-pinned` / `deform-after-physics` /
   `collision-pair`（含两模型碰撞对）在开关开时与直线跑逐位相同、`rewinds=0`——票 09 的 `test_290` / `test_291`
   一行未改仍然绿（开关开时这套状态集对这些世界是净增益：`restored=80 replayed=10`）。
3. **开关关掉时路径与读数逐字节同今天**：同一条命令、同一份资产，改动前与改动后（`LIFECYCLE=0`）的
   `timeline_dump` JSON 逐格比对：`requests` 与整跑两层的**每一格**都相同（只有 `log` 里的文件解析耗时不同，
   那不是判定面）。四个样机 + miku 40,3 共五条命令全部"IDENTICAL cells"。见
   `test_303` 的 `test_the_switch_off_is_the_world_of_before_this_state_set` 与 `test_304` 的第四条用例。
4. **字节与整环**：`world_snapshot_bytes` 的七个分项之和等于总数；间隔 1 跑过 1000 帧之后环里正好停着 900 份
   （格数），`world_snapshot_retained` 是 900 × 一份的量级（63,744,304 字节），整环 900 × 72,836 = 65,552,400 字节
   （62.5 MiB）≤ 128 MiB。见 `tests/test_304_a_snapshot_set_that_covers_the_film.py`。
5. **`python tools/verify_bullet_vendor.py` 绿**：补丁表 3 行登记 / 2 份 diff 打上 / 295 个文件逐字节相同，见下
   "补丁的两份事实"。改坏 0002 的 `.diff` 必红并点名它：这条红路是校验器已有的 apply 判据，
   `tests/test_02_vendor_verify.py` 的 `test_a_patch_file_that_was_corrupted_is_red_and_names_it` 判着（它拿
   `0001` 那一份演示同一条路；把 `0002` 改坏是同一条判据的同一段代码）。
6. **反证**：`MMDM_PHYSICS_SNAPSHOT_SKIP` 的四个单点（`pairs` / `manifold-order` / `pair-order` / `trees`）
   各让 `900,800,900` 在接下去的那一帧上自证不过、被丢掉重跑一次并点名 `snapshot-mismatch`，兜底之后字节仍对。
   `proxies` 在 miku 上不承重（少放回它仍自证通过），如实写进"判不了什么"。见 `test_303` 的
   `test_leaving_one_part_of_the_contact_state_out_is_caught_and_named`。
7. **升级到成品能说明**：补丁只**加**一个 `rebuildHashTable()`，`addOverlappingPair` / `removeOverlappingPair` /
   `findPair` / `sortOverlappingPairs` / `growTables` 一行未动（diff 是 +36/−0，一个减号都没有）。连续路径逐字节相同
   这件事由第 3 条那五条命令的逐格比对判着（那五条跑的正是连续路径）。
8. **票面"判不了什么"原样保留**（见文末），另外补了这一票自己的风险。

### 四条走法的读数（miku + lamb-long，导出预览，`profiles/stable.json`，`--no-frame-cache`）

| 走法 | 尾段 | `world_restored_frame` | `world_replayed` | `world_rebuild_reason` | `rewinds` | evaluations | 快照份数 | 间隔 | 一份字节 |
|---|---|---|---|---|---|---|---|---|---|
| `40,3,40` | 3 | 0 | 3 | none | 0 | 81 | 5 | 10 | 71,508 |
| `900,800,900` | 10 | 790 | 10 | none | 0 | 1,011 | 91 | 10 | 71,492 |
| `2000,1993` | 3 | 1,990 | 3 | none | 0 | 2,004 | 201 | 10 | 68,600 |
| `900,700`（间隔 60） | 40 | 660 | 40 | none | 0 | 941 | 16 | 60 | 71,492 |

对照臂（`--world-snapshots=off`，同一个后退）：四条走法全部 `world_rebuild_reason=no-snapshot`、`rewinds=1`、
`world_snapshots=0`，目标帧与落回那一帧的骨世界矩阵摘要与直线跑逐位相同。

四类样机（开关开，`95,90,100`，`--end 120`）：`single-joint-pendulum` / `chain-pinned` / `deform-after-physics` /
`collision-pair` 四条都是 `restored=80 replayed=10 rewinds=0 reason=none`，摘要与直跑逐位相同。

墙钟（只作读数，不是判据）：同一条 `2000,1993` 命令，开快照 3.36 / 3.64 s（2,004 次求值），关掉 5.64 / 6.01 s
（3,995 次求值）。

### 一份快照的分项字节（miku，400 帧那一趟）

| 分项 | 字节 |
|---|---|
| 刚体 | 25,200 |
| 约束 | 276 |
| 流形点 | 11,880 |
| 接触对 | 5,520 |
| broadphase 代理（含 stage 列表） | 6,552 |
| 两棵树 | 6,516 |
| 姿态 | 16,892 |
| **合计** | **72,836** |

（接触对与流形点随帧上接触多少变：2000 帧那一趟一份 68,600。原型记的 77,356 与这里差两处记账：它把姿态通道按
size + capacity 记了两遍（多 6,592），这里没有；它没把 stage 列表算进代理（这里算，多 728）。

### 补丁的两份事实

- **仓库内的代码**：`third_party/bullet-2.76/src/BulletCollision/BroadphaseCollision/btOverlappingPairCache.cpp`
  （+27/−0）与同目录的 `btOverlappingPairCache.h`（+9/−0）：一个 `btHashedOverlappingPairCache::rebuildHashTable()`，
  按当前那条 pair 数组重建哈希索引。两个文件的文件头各按 zlib 条款 2 留了一句 "Altered"。
- **补丁文件**：`third_party/bullet-2.76-patches/0002-pair-cache-hash-rebuild.diff`，
  sha256 = `9ad8dd2bedf8cf020891d08e7ef91fc2c5f9e174e342fd79c6e7a8f764f92abb`，3,007 字节、纯 LF、36 行新增 0 行删除
  （与仓库内那两份文件的 +36/−0 是同一份，含两处文件头的 Altered 注释与空行）。`git apply -p1` 在官方 tarball 解出来的 `src/` 根上打，结果与仓库内那两份文件
  **逐字节相同**——`tools/verify_bullet_vendor.py` 每次跑都判这一步。
- **校验器那一行**：`PATCHES` 表两条新行（两个文件各一条：路径 → 打完后的 sha256 → 一行理由 → 补丁文件名）。
  顺手修了校验器一处**既有的红**：孤儿扫描原来把目录里每一个文件都当成补丁，于是 `bullet-2.76-patches/.gitattributes`
  被点名为 ORPHAN（它在 `0001` 之前那次提交里就在了，改动前 `verify_bullet_vendor.py` 在 main 上就是红的）。现在
  只扫 `.diff` / `.patch`。摘要行因此改说"3 行登记 / 2 份 diff"。
- **`THIRD_PARTY_NOTICES` §1 的"打过补丁吗"那一行**与 `third_party/bullet-2.76/README.md` 同一次提交里改了：
  补丁数 1 → 2，第二处的理由（pair 数组与哈希表、只加不改、哪些成员函数一行未动）写进两处。

```
$ python tools/verify_bullet_vendor.py
tarball : D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\bullet\bullet-2.76.tgz
sha256  : 99276578f52b59a9f3873ac1f654668d81029443644796daaeecbaeae1618385a3 (pin 99276578f52b59a9f3873ac1f654668d81029443644796daaeecbaeae1618385a3)
bytes   : 6193578
vendor  : D:\Koracan\source\cpp\mikumikudream\.dsh\wt\pi12\third_party\bullet-2.76
files   : tarball checked 295 (.cpp 115 / .h 173 / root headers 3) | disk 295
patches : 3 registered row(s) over 2 diff file(s) from ...\third_party\bullet-2.76-patches
  * BulletCollision/BroadphaseCollision/btOverlappingPairCache.cpp (0002-pair-cache-hash-rebuild.diff): btHashedOverlappingPairCache::rebuildHashTable() rebuilds the hash lookup for a pair array a caller has reordered (putting a kept physics world's broadphase state back); nothing else in the file is touched
  * BulletCollision/BroadphaseCollision/btOverlappingPairCache.h (0002-pair-cache-hash-rebuild.diff): the declaration of that same rebuildHashTable(), beside the pair array accessor it keeps in step
  * BulletDynamics/ConstraintSolver/btSequentialImpulseConstraintSolver.cpp (0001-clang-cl-unary-minus.diff): three unary minus on a btSimdScalar impulse are ambiguous under clang-cl; -static_cast<float>(...) spells the float conversion cl applies
VERDICT : 3 registered patch(es); every other file byte for byte identical
[OK] reference source ...\bullet-2.76.tgz (sha256 99276578f52b59a9f3873ac1f654668d81029443644796daaeecbaeae1618385a3)
```

### 改形的既有判据（清单与理由）

**撞红了的是零条**。票面预计"以'后退一定重建一次'为前提的期望"会红，实测没有：票 09 已经把 `test_15` /
`test_77` / `test_103` / `test_111` 那几条改形过一次（它们判的是"恢复的哪一份 / 重放了几帧"，不是"重建了一次"），
而 `test_290` / `test_291` / `test_292` 判的世界（四个样机、两模型碰撞对、退到起始帧）在开关开时仍然自证通过。
证据：`test_29*|test_15*|test_77*|test_103*` 180 例全绿、整档快档 2,238 例全绿，全部在**没改一行**的前提下。

改了一条（不是撞红，是它写着的事实变了）：

| 判据 | 原来判什么 | 改成判什么 | 为什么不是弱化 |
|---|---|---|---|
| `tests/test_111_one_world_machinery_two_policies.py` `test_a_backwards_scrub_takes_one_of_the_two_named_paths` | 同一件事的两档写法；注释写死"这条世界（tda 的 miku）走的是兜底那条路" | 注释改成"它现在走留在快照上那条路"；同一条用例加三格：`--world-snapshots=off` 那一臂点名 `no-snapshot`、`rewinds=1`、`world_restored_frame=-1` / `world_replayed=0` | 判的仍是同一件事的两档，而且原来靠 miku 兜底才活着的"重建那一半"现在由 off 臂判（那一格原本没判 `reason`）；"同一帧仍是同一份字节"与 `TWO_PATHS` 闭集一个字没动 |

另外修了校验器的一处既有红（`tools/verify_bullet_vendor.py` 的孤儿扫描，见上）：它不是判据改形，但
`tests/test_02_vendor_verify.py`（自检档）的三条用例（"补丁被改坏必红 / 被删必红 / 好树必绿"）都骑在它上面，
改动前这三条里至少两条是红的——在 main 的主检出上跑那份没改过的校验器，输出就是上面那条 ORPHAN。

### 反证（先红后绿）

新判据对**改动前的那份产品**（同一条命令、同一份资产、同一个 `MMDM_EXE` 通道）:

```
$ cd tests && MMDM_EXE=.../build/pi12scratch/mmdm-before.exe python -m unittest -v test_303_the_snapshot_holds_the_real_world
[T303] 40,3,40      tail=3  restored=-1 replayed=0 reason=snapshot-mismatch rewinds=1 evaluations=85 snapshots=5 every=10 one_snapshot_bytes=None
[T303] 900,800,900  tail=10 restored=790 replayed=10 reason=none rewinds=1 evaluations=1912 snapshots=64 every=10 one_snapshot_bytes=None
[T303] 2000,1993    tail=3  restored=-1 replayed=0 reason=snapshot-mismatch rewinds=1 evaluations=3998 snapshots=64 every=10 one_snapshot_bytes=None
[T303] 900,700      tail=40 restored=-1 replayed=0 reason=snapshot-mismatch rewinds=1 evaluations=1612 snapshots=64 every=10 one_snapshot_bytes=None
FAIL: test_a_backwards_scrub_stays_on_the_snapshot_and_replays_only_the_tail
  ... 40,3,40: the backwards scrub discarded the world 1 time(s) (reason 'snapshot-mismatch') ...
Ran 6 tests — FAILED (failures=1)

$ cd tests && MMDM_EXE=.../mmdm-before.exe python -m unittest -v test_304_a_snapshot_set_that_covers_the_film
FAIL: test_one_snapshot_says_what_it_holds_and_its_parts_add_up
  default: the readings are missing ['world_snapshot_bytes', 'world_snapshot_retained', 'world_snapshot_bytes_bodies', ...]
FAIL: test_the_wall_clock_is_recorded_and_not_judged
  default: world_snapshot_capture_ms is None / world_snapshot_restore_ms is None ...
ERROR: test_the_ring_covers_the_film_and_fits_the_budget（旧产品在间隔 1 那一臂仍停 64 份，读数是 None）
Ran 4 tests — FAILED (failures=2, errors=1)
```

修好之后（本产品）这两条模块全绿（`test_303` 6 例、`test_304` 4 例，见收尾的验收）。

产品自己的反证（`MMDM_PHYSICS_SNAPSHOT_SKIP`，`900,800,900`）：

```
pairs           reasons=['none', 'snapshot-mismatch', 'none']  rewinds=1   （落回 800 的那一臂就发现）
manifold-order  reasons=['none', 'snapshot-mismatch', 'none']  rewinds=1
pair-order      reasons=['none', 'none', 'snapshot-mismatch']  rewinds=1   （接下去的 900 那一帧发现）
trees           reasons=['none', 'none', 'snapshot-mismatch']  rewinds=1
proxies         reasons=['none', 'none', 'none']              rewinds=0   （不承重，见"判不了什么"）
```


### 收尾的验收（本机，14 逻辑核，`-j 5`）

```
$ mise run build
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\pi12\build\mmdm.exe

$ python tools/verify_bullet_vendor.py
VERDICT : 3 registered patch(es); every other file byte for byte identical
[OK] reference source ...\bullet-2.76.tgz (sha256 99276578...1618385a3)   (rc=0)

$ mise run test --tier fast --pattern 'test_29*|test_303*|test_304*|test_15*|test_77*|test_103*|test_111*' --no-build -j 5
counts: cases=208 passed=201 failed=0 errored=0 skipped=7 unknown=0 => green

$ mise run test --tier fast -j 5
counts: cases=2238 passed=2238 failed=0 errored=0 skipped=0 unknown=0 => green
```

旁注：`test_294`（离屏管线那一格读数，票 08 的范围）在我把两趟测试叠在一起跑的时候红过一次（`pipelines` 读到 1、
期望 2），单独重跑 `test_29*` 58 例全绿、整档快档也全绿。它与这一票的改动无关，但两趟叠跑会互相污染那个现场。

### 风险与这一票之后仍然成立的"判不了什么"

风险：

- **内存**：默认开之后整场常驻 900 份快照（miku 上 ≈ 62.5 MiB）加一份活世界。对小样机是几 MB；对更大的资产会线性长。
  128 MiB 这条预算是这一票自己定的，不是机器事实（见"判不了什么"）。
- **捕获的成本进每一帧**：每 10 帧一次全量拷贝（miku 上 0.06–0.21 ms），墙钟只记不判，没有阈值兜着。
- **两处行为改变只在 miku + 四个样机上验过**：真资产只有这一份，"能自证"不是对所有世界的保证，兜底仍然可能触发。
- **补丁是 vendored 代码的第一处行为之外的新出口**：它只加不改、连续路径逐字节相同（第 3 条的五条命令判着），
  但下一次升级 Bullet 时必须把这份 diff 一起搬（`verify_bullet_vendor` 会红着提醒）。
- **关掉开关的那一臂仍是"64 格 + 兜底"那套**：它不是死的旁路，两档都真跑（`test_303` / `test_304` 各判一档）。

