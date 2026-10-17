# 08: 把 sha256 反分散守卫纳入自检档，并把真树上那些红修掉

**What to build:** `tools/check_sha256_implementations.py`（"全仓只有一份 sha256 实现"那条反分散守卫）今天**没有任何判据在真树上跑它** —— `tests/test_60` 只在含 5 个豁免文件的**副本**上跑，于是真树红着也没人知道（实测：真树 rc=1，23 条 [A] 未登记裸调用，全在 `tests/*.py`；在**未改动**的基 `4904178` 上同样红 ⇒ 既有欠账）。这一票把这条守卫接进**自检档**（真树 + 副本上的逐条故障臂），并把今天那些红**全部**修掉。

**Blocked by:** None

**Status:** landed

- [ ] 新增一条**自检档**判据（`tests/test_*.py`，模块顶部带 `SELF-TEST-MODULE:` 标记，并在 `tests/run_all_collect.py` 的 `SELF_TEST_ONLY` 表里登记 —— 两边**双向一致**，快档与全量档都不收它）。形状照 `tests/test_scratch_files_have_one_root.py` 那条先例：**真树**那一条腿 + **副本**上的逐条故障臂（先红 → 修好 → 转绿），并自报扫了多少文件。
- [ ] 真树上 `python tools/check_sha256_implementations.py` **rc=0**：贴 `--table`（逐文件命中表）与 `--list`（豁免登记表）的原始输出。
- [ ] 今天那些红**逐条**给出裁决：走 `tools/hashing.py`（`sha256_file` / `sha256_bytes`，只算字节）的要说清它原来算的是什么；按既有 `EXEMPTIONS` 形状登记的，要写**理由 + 允许几处**（那条守卫是**双向**的：登记数与实测数不符也红）。
- [ ] 反证三条（每条都贴红 → 修好 → 转绿）：① 副本上注入一条裸 `hashlib.sha256(` ⇒ 红并点名 `文件:行`；② 把某条豁免的 count 改错（多一处 / 少一处）⇒ 红；③ 删掉某条豁免登记的文件 ⇒ 红。
- [ ] **不许为了让守卫绿而降低任何判据的判别力**：把"比文件字节"改成"比文件名/比长度"这类一律不行；凡改了某个测试模块的比对方式，在回报里点名那条用例、说清它今天抓的是什么、改后仍抓什么。
- [ ] `mise run test --no-build`（快档）与 `mise run test --tier self-test --no-build`（自检档）全绿，两份结果文件路径都贴出来。

## 备注

- 这条守卫的扫描面是 `tools/` + `tests/` + `scripts/` 下的 `*.py`（**盘上的文件**，不是 git 索引 —— 要挡的正是"新写一处、还没进 git"）。
- C++ 侧那 7 份同形包装的收拢是**另一张票**（04）的事，不在这里做。
- 别动 `tools/check_portable.py`（03b 在改）与 `tools/api_doc.py`（04 在改）。

## Comments

- 落地：分支 `feat/dod-08-sha-guard-runs-in-self-test`（`6256f69`，rebase 后 `faccc24`），已 fast-forward 进 main。
- 真树：`python tools/check_sha256_implementations.py` **rc=0**（23 条 [A] 全部处置：21 条走 `tools/hashing.py` 的 `sha256_file`/`sha256_bytes` —— 同一算法同一批字节；2 条按既有形状登记豁免并写明理由与允许数：`tests/run_all_plan.py` 的那份**当场构造的块划分载荷**（planner 必须在没有 `tools/` 的假仓库里可导入）、`tests/test_76_physics_hang.py` 里那句**散文**提示）。
- 新判据 `tests/test_sha256_guard_runs_in_self_test.py`（6 条，只在自检档收；`SELF_TEST_ONLY` 双向登记）。
- 复核（tech lead，自己跑的）：main 上守卫 **rc=0**；新模块 6/6 绿；`self_test_registry_problems()==[]` 且"带标记的集合 == 表键集"为真；改动的判据只把"自己那份 `hashlib.sha256`"换成唯一那份实现（逐处看过多份 diff），比较方式与判据形状一处未动。
- 反证（它给的，三条都真的红过）：副本上注入一条裸调用 ⇒ 点名 `文件:行`；某条豁免 count 多一处/少一处 ⇒ 红；删掉被登记的文件 ⇒ 红。
