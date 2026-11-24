# 02: 删键的 IK 锁只放宽一半

**What to build:** 一根局部旋转由开着的 IK 链生产的骨上，删掉一条键不再被拒——删一条看不见的键恰恰是消除它；写旋转仍然被拒，并给出两条出路。按名删与按选择删两条路都据此生效，其余拒绝句子一字不动。

**Blocked by:** None

**Status:** resolved

- [x] 开着链的关节骨上按名删一条键成功；同一根骨同一帧写旋转仍被拒，句子点名那条链
- [x] 键选择里含那条键时按选择删同样成功，删完动作里没有它
- [x] 链已经关掉的那些帧，写旋转照旧允许，与改动前同一份行为

## Comments

子代理改完，根代理独立核过，改动只有 `src/operators/edit_writes.cpp` 里那一处判词：条件是 `driver >= 0 && kind == Set && numbers.has_rotation`，句首不再分"delete / write"两种。

读数（根代理自己那一跑，`.local/tda/miku.pmx` + `.local/lamb/lamb-long.vmd`，206 骨 / 15037 骨键，链 `右足ＩＫ`，关节骨 `右足` 的行 `bone:146`，帧 0 有键且链开着）：

- 写旋转被拒，句子点名 `右足ＩＫ`（目标 `右足首`）与两条出路；
- 按名删成功（`keys_left=38`），之后 `motion_key` 答 `found=false`；
- 选中那条键后 `delete_key` 成功（答出了那一条 `bone/右足/0`），之后 `found=false`；
- 该帧 `ik_key(driven=false)` 之后同一次写旋转成功（`action=replaced`）。

一处附带行为，接受：链开着但该帧本来无键时，删键现在答的是旧的"has no key at frame"那句（以前先被 IK 那句拦下）——两个句子都对，先报"没有这条键"更贴近实情。

全仓没有判据断言"删键在 IK 锁下被拒"（`grep "delete a key on" tests/` 为空），所以这次改动没有适配任何测试；快档 537/537 绿。
