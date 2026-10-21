# 11: 内部算子见证：同一次状态上走两臂

**What to build:** 一条内部算子（OperatorVisibility::Internal），在**同一次状态**上把「整趟求值」与「只走物理写回之后那一趟」各走一遍，答两格 digest 与相等与否。这条算子对用户不可见，但进帮助文本。快路的那一趟（物理写回之后那一趟的求值）作为产品里一条可调用的路径落地，生产路径这一批还不改用它（那是 07 的活）。

**为什么它是真事：** 07 要省掉的正是「同帧续走时重跑一遍产物逐位相同的那一趟」。少做的那一半与省掉的那一半若不逐位相同，这一批就是在偷偷改用户看到的动态；而「逐位相同」这件事在产品里必须有一条自己开口的见证，否则判据只能去读源码或者跑两次恰好一样的运行。见证单独成票，它是一份可单独审阅的改动，先落地还能让 07 的判据先红一次（07 还没接进生产路径之前，那条判据本来就该红）。

**Blocked by:** 无（可以立刻开始）

**Status:** resolved

- [x] 内部算子答出两格 digest 与相等与否；判据只判那两格相等。
- [x] 两臂取自**同一次状态**（不是两次运行恰好一样）：同一份输入、同一份编辑数据、同一帧。
- [x] 对用户不可见（不进用户面的开关表），但进帮助文本。
- [x] 摘要只在被点名时算：这条算子自己点名要 digest，默认路径上一条摘要都不算（ADR-0038）。
- [x] 反证：把快路故意算错一处（例如漏掉物理写回之后那一趟），那条逐位相同的判据必须红并点名是哪一格 digest 不等。

## Report

### 落在树里的东西（逐个文件）

**产品**

1. `src/eval/skeleton_evaluator.h` / `src/eval/skeleton_evaluator.cpp` —— 物理写回之后那一趟成为产品里一条**可调用的路径**：
   - 新增 `bool SkeletonEvaluator::republish_the_physics_pass(Scene &)`：**只走物理写回之后那一趟**（物理姿态 + 物理之后那一趟），跑在**上一次求值留下的那份常驻状态**上。它不重新采样动作、不跑 FK、不推进物理。状态不属于这份场景时（换了场景/模型，或编辑数据动过）它拒绝并说清理由，什么都不重发。
   - 新增 `BoneState::fk_local`：FK 那一趟产出的局部矩阵。物理写回捕获的是**它**，不是写回自己重算的那一份 —— 只走写回之后那一趟的那条路必须捕获同一份局部，否则两臂读到的世界不同（见反证 B）。
   - 求值器现在留着自己的运行时（`evaluate()` / `republish_after_physics()` 结束时把那份逐模型运行时放进新增的 `Resident`；采样缓存被换掉时那份状态跟着丢，因为它指着那个采样器）。
   - **生产路径这一批没有改用新路径**（那是 07 的活）：`src/session/timeline_world.cpp` 仍走 `republish_after_physics`。
2. `src/eval/physics_fast_path_probe_operator.cpp`（新）—— 内部算子 `physics_fast_path_probe`（`OperatorVisibility::Internal`，只走 execute 那条路，答案带数据 `data_json`）。
3. `src/eval/operator_list.cpp` —— 注册。

**判据与被撞到的既有判据**

4. `tests/test_173_the_two_arms_on_one_state.py`（新，8 条）—— 本票的判据。
5. `tests/test_32_invoke_identity.cpp` —— 既有判据（内部算子名单）：名单加了 `physics_fast_path_probe`；红的那句话现在同时点名「注册表说的」与「这张表说的」。
6. `tests/test_27_invalid_params_exit_code.py` —— 既有判据把**每一条**内部入口都真跑一遍（"an internal entry that is not driven by this criterion is an internal entry nobody proved is still callable"）：新算子登记进去（`single-leg-ik.pmx` / `.vmd` / 帧 20，答案里那行 `[OK] physics_fast_path_probe: the two arms agree`）。
7. `tests/test_122_operator_answer_carries_data.py` —— 既有判据（声明了答案数据那一半、却既不是会话动作也不是普通可见算子的那张名单 `EXTRA_DECLARERS`）：加了新算子与理由。

### 两臂是什么（判据判的就是这两格）

算子一次调用里做的事：

1. 读 PMX 与 VMD（同一份输入、同一份编辑数据），搭一份场景；用**内置**物理 profile（`stable` 的那组值，编在二进制里，不读盘上的 profile 文件）。
2. 把世界从第 0 帧重放到目标帧：每一帧一次整趟求值（`evaluate()`），目标帧那一次**留下常驻状态**。
3. 那一拍：物理在同一帧上再走一轮子步（`continue_substeps`），姿态通道里于是有一份**新的写回** —— 这正是生产里同帧续走的那一拍。
4. **快臂**：`republish_the_physics_pass(scene)` —— 只走物理写回之后那一趟（常驻状态上）。
5. **整趟臂**：`republish_after_physics(scene, frame)` —— 整趟求值（重新采样动作、重新跑 FK，再走物理写回之后那一趟）。
6. 答两格 digest（每根骨头的世界矩阵与局部矩阵 + 每个模型的 morph 权重，逐字段喂进 sha256）与「相等与否」。

两臂取自**同一次状态**：同一份场景、同一份编辑数据、同一帧、同一份新的物理写回。**快臂先走**（整趟臂会建一份自己的运行时并换掉常驻状态；顺序反过来就变成拿快臂跟自己比）。

答案那一行（原始输出）：

```
[OK] physics_fast_path_probe: the two arms agree on one state (frame 30 of assets/fixtures/deform-after-physics.pmx with assets/fixtures/deform-after-physics.vmd): whole=b89f6d64d728e8299a2ff4bbdf7d1f913324348cb0441cb628ed2f4d5889f472 fast=b89f6d64d728e8299a2ff4bbdf7d1f913324348cb0441cb628ed2f4d5889f472 equal=yes (the whole evaluation trip and the trip after the physics write-back produced the same bytes)
```

### 判据判什么

`tests/test_173_the_two_arms_on_one_state.py` 只判那两格 digest 相等（外加「这条算子对用户不可见但进帮助文本」那三件同形的事）：

- 射程自报：每个失败消息都写清它判的是「同一次状态上两臂走出来的两格 digest」，并点名判了什么 / 期望什么 / 实际拿到什么。
- 两个状态：`deform-after-physics`（掉下去的刚体：那一拍真的把骨头挪了）与 `chain-mode2-hang`（只转不走的刚体：写回捕获的是 FK 那一份局部）。
- 它不读 `src/` 下任何文本（跑的是产品自己的 exe，读的是它自己打出来的那几行）；默认路径上一条摘要都不算（这条算子自己点名要 digest，`test_104` / `test_107` 保持绿）。

### 反证（红 → 修好 → 绿）

**反证 A：快路漏掉物理写回之后那一趟**（票面举的那个例子）。改坏：`republish_the_physics_pass` 里那一趟（物理写回 + 物理之后那一趟）整趟不做。

红（产品自己开口，点了名是哪一格不等）：

```
[FAIL] physics_fast_path_probe: the two arms differ on one state (frame 30 of .../assets/fixtures/deform-after-physics.pmx with .../assets/fixtures/deform-after-physics.vmd): the fast arm's digest 77e8fc61753f71456c882a1be4be571251427392612aad230974313f1bf85556 is not the whole evaluation trip's digest b89f6d64d728e8299a2ff4bbdf7d1f913324348cb0441cb628ed2f4d5889f472 equal=no (the trip after the physics write-back produced other bytes than the whole evaluation trip)
```

红（判据那一层）：

```
FAIL: test_the_two_digests_of_that_one_state_are_equal (state='deform-after-physics')
AssertionError: 1 != 0 : the witness did not conclude (rc=1):
[FAIL] physics_fast_path_probe: the two arms differ on one state ... the fast arm's digest 77e8fc... is not the whole evaluation trip's digest b89f6d... equal=no ...
FAILED (failures=4)
```

修好（那一趟放回去）后绿：

```
[OK] physics_fast_path_probe: the two arms agree on one state (frame 30 of assets/fixtures/deform-after-physics.pmx with assets/fixtures/deform-after-physics.vmd): whole=b89f6d64d728e8299a2ff4bbdf7d1f913324348cb0441cb628ed2f4d5889f472 fast=b89f6d64d728e8299a2ff4bbdf7d1f913324348cb0441cb628ed2f4d5889f472 equal=yes ...
Ran 8 tests in 0.322s
OK
```

**反证 B：快路捕获了另一份局部**（07 真会踩的那一类）。改坏：物理写回捕获 `st.local`（写回自己重算出来的那一份）而不是 FK 那一份 `st.fk_local`。

红（`chain-mode2-hang` 那个状态；只转不走的刚体正是靠这份局部）：

```
[FAIL] physics_fast_path_probe: the two arms differ on one state (frame 20 of .../assets/fixtures/chain-mode2-hang.pmx with .../assets/fixtures/chain-mode2-hang.vmd): the fast arm's digest bfd1a7a4f12689ed59c14495e673a5871425440e03a7f82383216d6c90534345 is not the whole evaluation trip's digest 56aae4ffa062f7f0fc5484d09e0c059f75d5acb0ea835925c3d14afb7096fdc2 equal=no (the trip after the physics write-back produced other bytes than the whole evaluation trip)
FAILED (failures=3)
```

修好（捕获 `st.fk_local`）后绿：两格都是 `56aae4ffa062f7f0fc5484d09e0c059f75d5acb0ea835925c3d14afb7096fdc2`（`equal=yes`），判据 8/8 绿。

### 撞到的既有判据（在本票里改期望 + 补反证）

**`tests/test_32_invoke_identity.cpp`（内部算子名单）**：注册表多了一条内部入口，那张表没跟上 ⇒ 红。红（原始输出，点了名「注册表说的」与「这张表说的」）：

```
[FAIL] decl: exactly the acceptance instruments are internal (beat_schedule
gizmo_dump
ik_takeover_probe
physics_fast_path_probe
timeline_dump
viewport_dump
); this list says (beat_schedule gizmo_dump ik_takeover_probe timeline_dump viewport_dump)
```

（同一趟里 `mise run test --pattern "test_83*"` 红：`[RESULT] passed 9, failed 2 ... => not green`。）

修好（名单加上那一条）后绿：

```
[ ok ] decl: exactly the acceptance instruments are internal (beat_schedule
60/60 检查通过
```

（`mise run test --pattern "test_83*"`：`[RESULT] passed 11, failed 0 ... => green`。）

**`tests/test_27_invalid_params_exit_code.py`**（每一条内部入口都要被真跑一遍）：新算子不在那张驱动表里 ⇒ 抛 `KeyError`（"an internal entry that is not driven by this criterion is an internal entry nobody proved is still callable"）。登记进去之后绿：`[RESULT] passed 42, failed 0 ... => green`。

**`tests/test_122_operator_answer_carries_data.py`**（声明了答案数据那一半的名单）：新算子声明了答案带数据，却不在 `EXTRA_DECLARERS` 里 ⇒ 红（`the registry declares physics_fast_path_probe and the exit does not list it` 一族）。登记进去之后绿：`[RESULT] passed 16, failed 0 ... => green`。

**`tests/test_84_api_json_exit.py`**（可见/内部两分与注册表那份对账）：这条是被**我改红**的 —— 我把 `test_32` 那条消息改成「两份名单都点名」，而读那条消息的判据按行尾的 `)` 断句，于是它把多出来的话当成了名字。改法：期望那份名单用空格连写（`); this list says (...)` 那一行以 `)` 收尾，断句在那里），两边仍然都点名。改完绿：`[RESULT] passed 40, failed 0 ... => green`。

### 验收

- `mise run test -j 4`（快档整跑）：**通过 3095 / 失败 0 / 出错 0 / 跳过 0 / 未判定 0**（368.0 s），结果文件 `build/test-results/20261021T171052Z-fast-j4.txt`（机读孪生 `.jsonl` 同名）。
- `mise run test --tier self-test -j 4`（动了 `tests/` 那一半）：**通过 442 / 失败 0 / 出错 0 / 跳过 0 / 未判定 0**（208.4 s），结果文件 `build/test-results/20261021T171519Z-self-test-j4.txt`。
- 窄跑：`test_172*` 8/0、`test_27*` 42/0、`test_83*` 11/0、`test_122*` 16/0、`test_84_api_json_exit*` 40/0、`test_104*` 6/0、`test_107*` 14/0、`test_121*` 10/0、`test_71*` 9/0、`test_01_cli*` 24/0。
- 全量档没有跑（按派单，全量档由 tech lead 串行跑认证）。

### 给 07 的三条（产品里的事实，不是建议）

1. **快路必须捕获 FK 那一份局部。** 物理写回捕获的那份局部（`st.physics_local`）决定只转不走的刚体（`mode 2`）读到的世界。快路跑在常驻状态上，它捕获的是上一次求值留下的那一份；若捕获的是写回自己重算出来的那一份，两臂读到的世界就不同（反证 B）。这一条已经落在 `skeleton_evaluator.cpp` 里（`st.fk_local`），07 直接用那条路即可。
2. **「漏掉物理之后那一趟」这条反证，本见证抓不到。** 只漏掉 `evaluate_pass(true)`（物理之后那一趟）而保留物理写回的快路，本见证**仍然绿**（两个状态都绿，已实测）。原因在产品里：那一趟唯一能改产物的地方是「重解物理后变形 IK 骨的 IK」，而仓内没有任何一份资产有这样的骨头（`deform-after-physics` 的物理后变形骨没有 IK；真实资产 `miku.pmx` 的 206 根骨头里一根都没有）。要覆盖这一路，得有一个带「物理后变形 IK 骨」的状态 —— 仓内没有，本票没有造（那要在算子里另起一份与产品无关的合成场景）。
3. **见证的两臂是「整趟求值那一趟」与「物理写回之后那一趟」，物理的推进在两臂之外。** 所以快路接进生产路径时，那一拍的物理推进仍由物理侧负责（`continue_substeps`），算子判的是两臂的产物逐位相同，不是那一拍有没有重跑整趟（那是 07 自己的计数判据）。

### 与派单/票面不一致的地方（报告，不静默选一条）

1. **「整趟求值」这一臂的取法**：票面写「整趟求值」与「只走物理写回之后那一趟」。两臂若都在同一拍上跑，整趟求值会**自己再推进一次物理**，两臂的物理状态就不同了（那不是同一份状态）。所以本票把「物理的推进」放在两臂之外（那一拍 = 物理在同一帧上再走一轮子步），整趟那一臂取产品里现成的那一趟（`republish_after_physics`：重新采样动作 + 重新跑 FK + 物理写回之后那一趟），快臂取新落地的 `republish_the_physics_pass`。**两臂仍是同一次状态**（同一份输入、同一份编辑数据、同一帧、同一份新的物理写回），差的那一半正是 07 要省掉的那一半。
2. **「用户面的开关表」**：本仓的用户面清单有两处 —— 命令行的 `mmdm --help` 算子清单（只列 `Visible`）与窗口那一侧的入口表（`src/gui/entries.cpp`，本算子不在其中，它是命令行那一条）。判据判的是前者（清单里没有它）+ 帮助文本里有它 + 注册表把它记成 `internal`。窗口那一侧没有另立判据（那要起一个窗口，而这条算子根本不是窗口入口）。
3. **摘要的实现**：`src/report/digest.h` 那个 `DigestBuilder` 住在 `mmdm_report` 库里，而 `mmdm_report` 链 `mmdm_eval` —— 算子住在 `src/eval/` 的话链不成（成环）。所以算子直接用 `core/sha256.h`（本仓唯一那一份 sha256 实现）逐字段喂字节。喂进去的形状与 `DigestBuilder::floats` 一致（同样的字节、同样的次序），但那几行喂字节的代码是这条算子自己的。
4. **新判据的编号**：`tests/test_173_the_two_arms_on_one_state.py`。收尾时改了号：同批的 06 号票已经用了 172（`tests/test_172_the_bone_report_is_built_when_asked.py`），两个 172 会让读数文件的名字看着像同一个模块。
