# 08: 一条读数说清这个模型有几条链

**What to build:** 新算子 `ik_chains`：给一个模型（不给就是当前模型），答出它的 IK 链——每一条的名字、目标骨或合成目标、链上诸骨、极向量、目标值住在哪（骨键还是控制器轨道）、哪些帧带键、这一帧驱不驱动。链由 PMX 派生半加手臂链生成半合成，按资产身份缓存在派生存储、按需算。没有任何写面。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 一个有 PMX IK 的模型：答复列出每一条链，derived 与 generated 两类各自可数
- [x] 一条合成链：答复说出它的目标与极向量两个控制器名，以及两者的捕获位置
- [x] 值住哪这件事对每条链都有答案（骨型说那根骨的名字，合成型说"它自己的轨道"）
- [x] 这一帧驱不驱动与"该帧有没有那个键"一致；没有 ik 轨时按 on 答
- [x] 连续调两次，第二次答复说这次是命中缓存而不是重新算
- [x] 读它不写编辑数据、不动撤销、不动游标
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
  版本号按分工由主线在合并时加一（两条链并行，避免撞号）；包内 PYTHON-API 没有入库的渲染物，`--api-json` 已经把 `ik_chains` 渲染进 visible 表。

## Comments

### 做了什么

- `src/eval/ik_chains.h` / `.cpp`（新）：`IkChainPlan` 装两半——模型自带 PMX IK 派生出的约束，与手臂链计划 `IkControllerPlan`；`ik_plan_chains()` 是唯一的取链处（骨架的纯函数）。`IkChain` / `IkChainList` 与 `ik_chains_of()` 是唯一的"给链起名字、把它的静态事实拼出来"处：名字、约束名、两半之分、末端骨、目标与目标的家、极向量、开关骨、链上诸骨、捩り骨、捕获骨与两个捕获位置。放在 eval 而不是算子文件里，是因为 09 按 chain 写值时必须与这里起的名字逐字一致，两处各起一套就是第二个来源。
- `src/eval/ik_generate.h` / `.cpp`：`ik_plan_controllers()` 的 `MotionValue` 参数从来没被读过，删掉。它一走，手臂计划就看得见地只是骨架的函数，按资产身份缓存这一格才站得住。`src/operators/graph_family.cpp` 的那一个调用点跟着改一行。
- `src/operators/derived_store.h` / `.cpp`：新槽 `ChainPlanSlot`（键是资产身份，值是 `shared_ptr<const IkChainPlan>`，带 `builds` 计数、`bytes()`、`let_it_go()`），门是 `chain_plan_for` / `note_chain_plan`；它在账上叫 `chain_plans`，在 cap 的丢弃顺序里排在 `derived_graphs` 与 `controller_graph` 之间（代价是一次骨架派生加一次手臂计划），可丢格子数从 11 到 12。没有另开缓存。
- `src/operators/ik_chains_family.h` / `.cpp`（新）：算子本身。参数只有可选的 `model`；答复读的是资产身份（缓存键）与当前帧（驱动格）。每份答复的顶格：`model`、`model_name`、`frame`、`hit`（这次是不是命中那一格）、`builds`（那一格算过几次）、`derived`、`generated`、`refused`（认不出、被点名拒绝的那几侧）、`chains`。每条链：`name`、`constraint`、`kind`（derived / generated）、`end_bone`、`goal`、`goal_home`（bone / controller）、`pole`、`switch_bone`、`capture_bone`、`goal_rest`、`pole_rest`、`bones`、`twists`、`driven`、`goal_keys`、`switch_keys`。`driven` 就是 motion_sampler 那条 IK 轨的读法（轨道没有键、或者整条轨不在，都按 on），`goal_keys` / `switch_keys` 是那两条轨上带键的帧（同一帧的重复记录合一次）。写面为空是类型保证的（`static_assert(writes_of_implementation<...>.empty())`），`declares_data` 用同一个 writer 跑一份只有一条链的样本，所以声明与答复是一条代码路径；visible 是显式给的。
- `src/operators/families.cpp` 与 `src/gui/operator_table.cpp`：各加一行把这一族注册进两张清单（GUI 自己那张是 `families.cpp` 之外的第二份）。
- `src/operators/ledger_family.cpp`：派生存储的账多了一格，所以那份读数的版本号 9 → 10。
- `tests/test_90_the_chains_are_the_reading.py`（新）：判据。

### 判据在哪

模块 `tests/test_90_the_chains_are_the_reading.py`，六条用例，一台无窗口宿主，一段脚本一次跑完：

- `test_a_model_with_its_own_ik_lists_every_chain`：`arms-without-ik.pmx`（自带两条腿 IK、手臂上没有 IK）答复里每条链都有名字，`derived` / `generated` 两个计数与数组里两类各自的条数相等，两类都至少一条。
- `test_a_generated_chain_names_both_controllers_and_their_capture`：每条合成链的 `goal` 与 `pole` 都是非空且是两个不同的控制器名，`capture_bone` 非空，`goal_rest` / `pole_rest` 都是三位。
- `test_every_chain_answers_where_its_value_lives`：每条链都有 `goal_home`（bone / controller 之一）、非空的 `goal`、`switch_bone` 与 `bones`；骨型目标只出现在 derived 那一半。
- `test_the_frame_is_driven_the_way_the_motions_switch_says`：没有 IK 轨的合成链 `switch_keys` 为空而 `driven` 为真；`single-leg-ik.pmx` 配 `ik-toggle-off.vmd` / `ik-toggle-on.vmd` 两份动作，键在同样的帧上、一份全关一份全开，于是在 0/5/15/30 四帧上 `driven` 分别是假与真。
- `test_the_second_call_is_answered_from_the_store_cell`：连调两次，第一次 `hit=false`、第二次 `hit=true`，`builds` 不动，两次的 `chains` 逐格相同。
- `test_it_writes_nothing`：两次调用前后 `state` 的 `edit_identity` / `undo_depth` / `undo_cursor` / `frame` 都不动；再从 `mmdm --api-json` 的表里读出这条算子：`writes` 是空数组、`visible` 是真。

命令与读数（原样贴 counts 那一行）：

```
$ mise run test --tier fast --pattern 'test_90_*' -j 7
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T072924Z-pattern-j7.txt

$ mise run test --tier fast -j 7
counts: cases=174 passed=174 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T072856Z-fast-j7.txt

$ mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable
```

没有新开 C++ 器械；判据只落在 Python API 接缝（`run_code` + `--api-json`），不读 `src/` 文本、不读时钟、不用 sleep、不钉散文句子，也没有钉死链有几条。

### 越界与跨票

- 链名与寻址（09 要按 chain 写值）：`chains[].name` 的规则是——derived 型用 IK 骨自己的名字（例如 `左足ＩＫ`，就是那根骨在骨键里的名字），generated 型用目标控制器名（例如 `left_arm_ik`）。`constraint` 另给计划里唯一的约束名（`pmx_ik.5.左足ＩＫ` / `arm_ik.left`），同名骨或同名控制器要消歧时用它。09 解析名字时应当把解析函数放在 `eval/ik_chains.{h,cpp}` 里与 `ik_chains_of()` 并排，不要另起一套名字规则。
- 合成链的开关骨：答复里 `switch_bone` 给的是"这条链的开关记在哪根骨的 IK 轨上"——derived 是 IK 骨，generated 是末端骨（手首）。但今天的求解只在末端骨本身带 PMX IK 时才读这条开关（`src/eval/ik_apply.cpp` 的 `a_switch_can_be_off`），而生成手臂链的前提正是链上诸骨都没有 PMX IK，所以合成的链今天永远算"开"：`driven=false` 只出现在读数里，求解不会因此关掉。09/10 要让开关真的生效，需要动那处判断（本票只读那条读法，没动它）。
- `ledger_family.cpp` 的读数版本 9 → 10：派生存储多了一格，那份"逐格报字节"的读数形状变了；票面没写这一行，属于新格子的连带，只改了这一个数。
- `src/gui/operator_table.cpp` 是 `families.cpp` 之外的第二份注册清单，本票两边各加一行。若以后 GUI 改走 `register_every_family()`，两份会合回一处（不在本票）。
- 派生存储里现在有两格持有同一份 PMX IK 派生（`derived_graphs` 与 `chain_plans`）：两者都是骨架的纯函数，不会分叉；13 号票把图那一格搬走之后只剩这一格。
- 票面没写死、自己拍的地方：`refused` 这一格（认不出的手臂侧连理由一起答，模型没手臂时 `generated=0` 也说得清为什么）；每一帧的两个键表拆成 `goal_keys` 与 `switch_keys`（目标值的键与开关的键是两件事，行模型也是两行）；`goal_home` 用 `bone` / `controller` 两个词（沿用约束里那个词表），名字仍在 `goal` 里，所以"骨型说那根骨的名字、合成型说它自己的轨道"是一对字段回答的；`builds` 与 `hit` 一起答，让"命中缓存"既是结论也是计数。
- 没有动 `MMDM_API_VERSION`；没有碰别的票的文件（01-07 那一批与 `ik_writes.cpp` 都没动）。
