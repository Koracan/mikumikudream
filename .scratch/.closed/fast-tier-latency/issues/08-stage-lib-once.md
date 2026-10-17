# 08: `Lib/` 只搬一遍（六份物理拷贝 → 一份 + 六条目录联接）

**What to build:** `tests/test_01_python_home.py` 给每条用例造一份"最小运行时"，其中 `Lib/` 是**整棵物理拷贝**（`:108`），六条用例各来一遍 ⇒ 一次整跑把**同一条不可变的树搬六次**。改成：一棵**共享**的 `Lib/`，每条用例的 `runtime/Lib` 是一条**目录联接**（junction）。

**本票的理由是冗余清理与鲁棒性，不是墙钟**（诚实收益见下）。

**Blocked by:** None（与 `python-pin` 票 02 无依赖：02 会把这份树的体量变小，**只改数字、不改设计**）

**Status:** ready-for-agent

- [ ] 先**复核载重前提**：`Lib/` 在八条用例里没有任何一条写过（判官已核一遍，见「已核的前提」，你动手前再核一遍）。**若将来有用例要写 `Lib`，它必须能走"自己拷一份"的出口** —— 这个出口要么在实现里存在，要么在注释里写清怎么加
- [ ] `stage_runtime()`（`:102-113`）长出"共享 `Lib`"模式：共享那棵只 staging 一次；每条用例的 `runtime/Lib` 用 `mklink /J` 建联接，**不是** `shutil.copytree`
- [ ] 联接的创建要**幂等**，且**绝不落在已存在的目录上**（`stage()` 已经先 `shutil.rmtree(root)`，保持这个顺序）；`mklink` 的 rc 要检查并点名
- [ ] `test_a_broken_runtime_next_to_the_exe_is_red_by_name`（`:229-231`）那条 `shutil.rmtree(runtime)` **必须照样过**：删的是联接、共享那棵活着（票 07 已实测，本票在树内再复验一次）
- [ ] **该模块判的东西一个字不许变**：六条用例的断言、`._pth` 语义与 `make_pth`、ABI 那条、坏运行时那条 —— 联接对 CPython 与 `mmdm.exe` 的 `python/` 发现必须完全透明
- [ ] 证据①**正控**：改前/改后各一次 `python tests/run_all.py --pattern "test_01_python_home.py"`，贴 `[RUN]` / `[RESULT]` / `[BLOCK]`，**带负载前提**（`LoadPercentage` 采样 + "无本仓 mmdm/cmake/ninja 进程"）
- [ ] 证据②**"共享是真的"**（可红的账）：数 TMP 下的**物理**文件数与体积 —— 改前 ≈6×`Lib`，改后 ≈1×`Lib` + 6 份小份；并在共享那棵里放一个标记文件，从每条用例的 `runtime/Lib` 里都读到它
- [ ] 证据③**反证**：把联接换成"真的、空的 `Lib` 目录"⇒ 该模块必须**红**（证明那六条用例真的**穿过**它读，而不是碰巧还留着副本）；还原后绿
- [ ] 证据④顺带记：`setUpClass` 的 `rmtree(TMP)` 也从"删上一轮留的 6 棵"变成"删 6 条联接" —— 改前/改后各贴一次"上一轮留下的文件数/体积"与 setup 耗时
- [ ] 不许：加 `skip`、删断言、改 `WINDOW_COLD_START_BUDGETS`（该模块 `window_cold_start_budget=-`，本来就没有这一笔）、动 `tests/run_all.py`
- [ ] 票面点名但**不**顺手改：全仓只有这一处 `copytree(<前缀>/Lib)`（已核：`tests/` 下唯一一处是 `:108`）

## 为什么（冗余，不是墙钟）

- **一条不可变的树，搬六遍。** 八条用例里六条各调一次 `self.stage()`（`:148` clean / `:174` info / `:191` pth-name / `:211` pth-effects / `:229` broken / `:253` abi），每条一次 `shutil.copytree(<前缀>/Lib, …)`；而**没有任何一条改过它**。
- **代价随"前缀里有多少文件"走，不随机器有多忙走**：票 07 实测同一台机器只换前缀 ⇒ **5.4x**（j=1）/ **3.9x**（j=8）。`Lib/` 只搬一遍之后，这个乘数从 6 变成 1 —— 换一台机器、换一份更胖的 `Lib` 也不会再放大。
- **磁盘 churn 同样是六倍**：票 07 量到上一轮会留下 ≈66400 文件 / ≈2.4 GB，`setUpClass` 的 `rmtree` 要 **9.5s**（j=8 整跑那一次）。联接之后这 9.5s 与 2.4 GB 一起塌下去。
- **诚实收益**：折到 8 工位打包地板，`python-pin` 02 落地前 ≈ (74.4−19.1)/8 ≈ **6.9s**，02 落地后 ≈ (19.1−3.2)/8 ≈ **2s**；而**墙钟可能一点都不动** —— 票 07 已证这个模块**不是尾巴**（t=0 起、t=74.4 止，而整跑 152.4s 才结束），整跑高于地板的那 13.8s 是调度与收尾损失，不是它的锅。**所以本票不拿墙钟当理由，也不声称墙钟收益。**

## 已核的前提（判官核过一遍；你要再核）

- 六处 `self.stage(...)`：`:148` / `:174` / `:191` / `:211` / `:229` / `:253`（用例名依次 clean / info / pth-name / pth-effects / broken / abi）。
- **唯一会破坏 staged 树的是 `:231` 的 `shutil.rmtree(runtime)`**（"坏运行时"那条，删掉整个 `runtime/`）⇒ 联接必须能被 `rmtree` 干净摘掉、共享那棵不受影响。
- 该模块里**没有任何一行写 `Lib`**：`Lib` 只出现在 `:61` / `:64`（探测候选前缀）、`:108`（copytree）、`:112`（写的是 `._pth`，不是 `Lib`）。
- `copytree(<前缀>/Lib)` 在 `tests/` 下**只有 `:108` 这一处**（`tests/test_02_python_embed.py:94` 调的是 `modules/python_embed.stage_runtime`，那是解官方 embeddable 归档，另一种机制）。
- 全仓 `tools/` 与 `tests/` 里**没有任何 `mklink` / junction 用法**（已核：两处都是空）⇒ 这是本仓第一次引入联接，所以机制本身要带一条"它真的生效"的反证（证据③）。

## 票 07 已经验过的事实（原始输出，别重验）

```
mklink /J rc=0  Junction created for ...\case-runtime\Lib <<===>> ...\shared-Lib
  os.path.islink(Lib) = False   os.path.isdir(Lib) = True   realpath resolves to the target: True
shutil.rmtree(runtime) SUCCEEDED
after rmtree: shared target still there = True (1 file(s))
```

硬链接不行（前缀在 C:、暂存目录在 D:，跨卷不能硬链），目录联接可以；目录联接**不需要管理员权限**（symlink 需要）。

## 边界

- 归本票：`tests/test_01_python_home.py`（共享 staging 的 helper 放同文件内）。
- **不碰**：`tests/run_all.py`、别的模块的同类手法（没有第二处）、`src/**`、`docs/**`、`mise-tasks/**`、`tools/**`、别的票与 spec。
- 不声称全量档收益（本 spec 不测量它）；不改 `-j` 默认值；不做"给所有模块通用的运行时缓存"（那是另一件事）。
