# 21: `eval_probe` 的自检必须每条都被跑到 —— 现在有一条长期向着红、没人看得见

**What to build:** 把「守护检查必须**被运行到**」和「必须有一条会失败的路径」配成一对；现在前者缺一条。

**Status:** done（两条跨票账都已裁决：deform-after-physics 的 mode-1/2 写回自检 → **票 30**（见 §7）；rest_world_positions 收敛让 single-leg-ik 的诊断数字动 1 ulp → 保留「只留一条」并作为**披露**记账（见 §8））

**发现于**：tech lead 在合并票 05 时独立复核「票 05 有没有偷偷改掉求值结果」这条，
顺手在**改造前的二进制**（master @ `d415855`，含票 01+04）上跑了
`mmdm eval_probe --model assets/fixtures/single-leg-ik.pmx --motion assets/fixtures/single-leg-ik.vmd --frames 5`：

```
[OK]   repeat(fresh stepper, bit-identical): samples=30 differing=0
[OK]   repeat(same stepper, bit-identical after rewind): samples=30 differing=0
[OK]   rest data unchanged (Bone::origin is read-only): bones=6 changed=0 max|d|=0
[FAIL] skin() bind snapshot equals the live rest data: checked=yes vertices=24
       max|delta|=1.49011612e-08 worst_vertex=1
       (skin() with its bind snapshot vs the same skinning rebuilt from the live Bone::origin;
        the snapshot is not load-bearing)
[OK]   pose channel published every frame: frames=5 bones=6
[OK]   mode-0 rigid bodies follow the animated bone: asserted bodies=0
[OK]   mode-1/2 results reach the evaluation in the same frame: physics-driven bones=0
[OK]   physics world is rewound when the frame goes backwards: rewound=yes
[FAIL] eval_probe: at least one check FAILED (see the [FAIL] lines above)
```

**为什么这条红是「隐形」的**：`eval_probe` 的这条自检只在 `tests/test_11_rest_vs_pose.py` 里被消费，
而那个模块对 `eval_probe` 只跑 `chain-hang`（`test_11_rest_vs_pose.py:205`、`:268`），
在 chain-hang 上这条**恰好**是 0 ⇒ 全量测试一直绿。
`single-leg-ik`（有 IK、骨链更长、旋转更大）从来没有被 `eval_probe` 跑过。
`test_11` 的 `RestPoseSkinningAnchorTest` 也只覆盖 `chain-hang` 与 `collision-pair`（`:429`）。

**后果（不是「数字很小所以没事」）**：这条检查比较的是**两份 rest 世界矩阵的算法**——
`eval_probe` 的 `rest_world_matrices` 用「沿骨链累加局部偏移」，而 `skin()` 的 bind 快照用「绝对
`Bone::origin`」。两者在静置姿态下**应当逐位相同**，实测在 single-leg-ik 上差 `1.49e-08`
（float32 在 1~2 量级的 1 ulp）。这与票 14 的硬要求直接相关：
「视口几何只允许来自求值器自己的 CPU 蒙皮（**仓库里只能有一套蒙皮实现**）」——
现在仓库里至少有**两条**算 rest 世界矩阵的路径，只是它们在样例上碰巧同意。

## 要做的事

- [x] 查清 `1.49e-08` 的**来源**，给出证据（是哪一处累加顺序/精度不同），把结论写进注释
      （`src/eval/eval_probe_operator.cpp` 的 `rest_world_matrices` 与 `src/eval/skinning.cpp` 的 bind 快照）。
- [x] **收敛成一条**路径（选一条作权威实现，另一条调用它），并给出「收敛后 single-leg-ik 的
      `max|delta|` 逐位为 0」的原始输出。
- [x] **让它不再隐形**：把 `eval_probe` 的自检在**全部样机**上跑一遍并断言「每条自检都是 OK」，
      样机集合从 `assets/fixtures/manifest.json` 取（不要写死清单）。
- [x] **反证**：人为把两条路径之一改出 1 ulp 的差异 ⇒ 新用例必须红（先红 → 还原 → 转绿）。
- [x] 不许放宽任何既有断言；全量用例数只增不减；`skipped` 不许增加。
- [x] 如果发现「收敛成一条」会改变**任何**既有产物（bake / dump_bones / 蒙皮顶点），
      **停下来报告**，不要顺手改 golden —— 那需要单独裁决。

## 边界

- 拥有：`src/eval/eval_probe_operator.cpp`、`src/eval/skinning.{h,cpp}`、`src/eval/skeleton_evaluator.{h,cpp}`、
  `tests/test_11_rest_vs_pose.py`（只加用例）。
- 若需要动 `src/eval/skeleton_evaluator.*` 的对外行为，先确认它与在飞的票 03（起始帧语义）不冲突：
  **本票排在票 03 之后**。

## Comments

**2026-09-28 实施**：分支 impl/t21-eval-probe-selfchecks，工作树 .dsh/wt/t21，基线 master = 241024f。
（下面所有命令都在工作树根跑；<py> = C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe，3.14.6，pin 死。）

### 1. 来源证据：1.49011612e-08 是「两次舍入」差出来的

定位实验**不调用被测二进制**：只读 PMX 文件里的静置骨原点，用 float32 逐位模拟 C++ 的两个表达式
（每个算术运算后立刻 round 回 float32，不做 double 提升）。

    <py> build/diag/t21_diag_paths.py assets/fixtures/single-leg-ik.pmx

原始输出（6 根骨全打，这里只摘关键几行）：

    PMX 2.0  additional_uv=0 vertex_index_size=2 bone_index_size=1  bones=6 vertices=24
      [3] 左足首            parent=2   origin=(0.5, 0.0799999982, 0)
            局部偏移=origin-parent_origin=(0, -0.339999974, 0)
            A=origin          =(0.5, 0.0799999982, 0)
            B=parent_t+local  =(0.5, 0.0800000131, 0)   |A-B|max=1.49011612e-08
    max|A-B| = 1.49011612e-08   at bone 3 (左足首) component y
      A = 0.0799999982   B = 0.0800000131   A 的 1 ulp = 7.4505806e-09  差值 / ulp = 2.000000

第二步（顶点层面）：拿二进制自己 dump 出来的 pose 世界矩阵 + snapshot 顶点，在 Python 里按
math.cpp / skinning.cpp 的表达式逐位重算蒙皮。

    <py> build/diag/t21_diag_vertices.py build/test-tmp/t21-single-leg-ik.jsonl assets/fixtures/single-leg-ik.pmx

    dump 最后一帧 = frame 4（检查用的 last_pose 就是这一帧的 pose）
      bind=A(绝对 origin) -> 与 dump 的 snapshot 顶点比: max|delta| = 0 at vertex 0  (A 必须逐位 0)
      bind=B(沿链累加) -> 与 dump 的 snapshot 顶点比: max|delta| = 1.49011612e-08 at vertex 1  (B 就是那 1.49e-08)
         vertex 1 的 per-component delta = (0, 1.49011612e-08, 0)

    === 顶点 1 为什么是 1 ulp（不是 0.25 x bind 差） ===
      vertex 1 = BDEF2(bone 2 权重 0.75, bone 3 权重 0.25)，静置 y=0.2（ulp(0.2)=1.49011612e-08）
      bind 在 bone 3 上差 1.49011612e-08；进到顶点 1 要乘 0.25 ⇒ 输入差 ~3.7252903e-09；
      这个差落在 blend 结果的 float32 舍入边界上 ⇒ 输出整整跳 1 ulp = 1.49011612e-08。

结论（**已写进代码注释**：skinning.h 的 bind_world_matrices 上头、eval_probe_operator.cpp 的
rest_world_matrices / rest_world_positions、skeleton_evaluator.cpp 的 skin()）：

* 两条路在**实数上恒等**，差别只在两处 float32 舍入：fl(origin_i - origin_parent) 一次，
  fl(parent_t + 局部偏移) 一次，两次舍入不互为逆运算（减法精确的 Sterbenz 条件只在量级比属于 [1/2,2] 时成立）；
* single-leg-ik 命中的是 全ての親(0) → 左足(1) → ひざ(2) → **左足首(3)** 这条链：
  fl(0.08f - 0.42f) = -0.339999974f（**已舍入**），fl(0.419999987f + (-0.339999974f)) = 0.0800000131f
  ⇒ 与绝对 origin.y = 0.0799999982f 差 1.49011612e-08（= 2 ulp of 0.08）；
* worst_vertex=1 也不是巧合：vertex 1 = BDEF2(ひざ 0.75 / 左足首 0.25)，0.25×bind 差 = 3.7e-09
  落在 blend 结果自己 y=0.2 的舍入边界上 ⇒ 输出整整跳 1 ulp。

### 2. 收敛成一条

* **权威实现** = skin() 原本那条「直接读绝对 Bone::origin」，抽成唯一的 mmdm::bind_world_matrices()
  （skinning.h 声明 + skinning.cpp 实现，公式就是 T(origin)）；
* 三个调用点全部改成调它：
  1. SkeletonEvaluator::skin()（数据 = 它抓的 bind 快照）；
  2. eval_probe 的 rest_world_matrices()（数据 = 跑完之后当场读到的 origin）—— 原来的「沿骨链累加」实现**删掉**；
  3. eval_probe 的 rest_world_positions()（仓库里**第三条**「沿骨链累加」的算法）—— 一起收敛（见 §8）。
* 收敛后的原始输出（票面那条命令，逐字）：

    $ build/mmdm.exe eval_probe --model assets/fixtures/single-leg-ik.pmx --motion assets/fixtures/single-leg-ik.vmd --frames 5
    ...
    [OK] skin() bind snapshot equals the live rest data: checked=yes vertices=24 max|delta|=0 worst_vertex=-1 (skin() with its bind snapshot vs the same skinning rebuilt from the live Bone::origin; both sides go through the single bind_world_matrices() implementation, so only mutated data can differ; the snapshot is not load-bearing)
    ...
    [OK] eval_probe: 8 checks passed (model '左脚ＩＫ', frames 0..4)
    rc=0

⇒ **max|delta| 逐位为 0**（同一命令收敛前是 1.49011612e-08 worst_vertex=1，见票面原始输出）。

### 3. 不再隐形：13 个样机全跑

新模块 tests/test_21_eval_probe_selfchecks.py（4 条用例）。样机集合**从 assets/fixtures/manifest.json 取**
（kind == "pmx"；同名 .vmd 存在就当动作给它）—— 清单里加一个 pmx 就自动进覆盖，**没有写死清单**。
参数 --frames 30 --substeps 2。

    <py> tests/run_all.py --pattern test_21_eval_probe_selfchecks.py

原始输出（普查表 + 结论）：

    [INFO] eval_probe 自检普查：清单里 13 个 pmx，出报告的 13 个，逐机 check 合计 104 条，其中红 1 条（登记在案 1 条）
    [INFO]   single-body-drop.pmx         motion=yes  checks=8 ok=8 红=(无)
    [INFO]   single-joint-pendulum.pmx    motion=yes  checks=8 ok=8 红=(无)
    [INFO]   chain-hang.pmx               motion=yes  checks=8 ok=8 红=(无)
    [INFO]   single-leg-ik.pmx            motion=yes  checks=8 ok=8 红=(无)
    [INFO]   append-chain.pmx             motion=yes  checks=8 ok=8 红=(无)
    [INFO]   collision-pair.pmx           motion=yes  checks=8 ok=8 红=(无)
    [INFO]   collision-pair.b.pmx         motion=none checks=8 ok=8 红=(无)
    [INFO]   pmx21-soft-body.pmx          motion=yes  checks=8 ok=8 红=(无)
    [INFO]   append-translate.pmx         motion=yes  checks=8 ok=8 红=(无)
    [INFO]   deform-after-physics.pmx     motion=yes  checks=8 ok=7 红=mode-1/2 results reach the evaluation in the same frame
    [INFO]   sdef-skin.pmx                motion=yes  checks=8 ok=8 红=(无)
    [INFO]   pendulum-tilt.pmx            motion=yes  checks=8 ok=8 红=(无)
    [INFO]   pendulum-free.pmx            motion=yes  checks=8 ok=8 红=(无)
    Ran 4 tests in 1.237s
    OK

⇒ 覆盖 **13/13** 个样机、每台 **8** 条自检、合计 **104** 条 = **103 OK + 1 红**（那条红见 §7：收敛前就在、
与本票无关，登记在用例的 KNOWN_RED 里）。收敛前 single-leg-ik 那台是「8 条里 1 条红」，现在 8/8 全绿。

### 4. 反证（先红 → 还原 → 绿）

收敛之后两条路共用一个实现，所以「1 ulp 的差」只可能来自**数据**（快照 vs 当场读）。于是把
SkeletonEvaluator::evaluate() 抓快照那行故意改成 perturbed.y = std::nextafter(bone.origin.y, 1.0f)
（**恰好 1 ulp**），重建后跑新用例。

**① 先红**（新用例必须红 —— 红了，而且点名 fixture / 期望 / 实际）：

    FAIL: test_single_leg_ik_bind_snapshot_is_bit_identical
    AssertionError: 5.96046448e-08 != 0.0 : {'checked': True, 'max_vertex_delta': 5.96046448e-08, 'worst_vertex': 13}
    FAIL: test_every_check_is_ok_or_registered_as_known_red
    AssertionError: eval_probe 出现了**没有登记**的自检红：
      single-joint-pendulum.pmx :: skin() bind snapshot equals the live rest data（... max|delta|=5.96046448e-08 worst_vertex=0 ...）rc=1
      single-leg-ik.pmx :: skin() bind snapshot equals the live rest data（... max|delta|=5.96046448e-08 worst_vertex=13 ...）rc=1
      （共 9 台红：single-joint-pendulum / chain-hang / single-leg-ik / append-chain / collision-pair /
        collision-pair.b / pmx21-soft-body / append-translate / deform-after-physics）
    Ran 4 tests in 1.076s
    FAILED (failures=2)

**② 还原**（4 行改回去；按准则里的实测坑 **touch 再重建** —— CopyFile 保留 mtime，复制回去不会触发重链）：

    <python 把 4 行改回> ; touch src/eval/skeleton_evaluator.cpp
    grep -n "nextafter|perturbed" src/eval/skeleton_evaluator.cpp   # 无输出 = 没有残留
    cmd //c "tools\build.bat"                                       # rc=0

**③ 绿**：

    test_every_check_is_ok_or_registered_as_known_red ... ok
    test_every_fixture_produced_a_report ... ok
    test_single_leg_ik_bind_snapshot_is_bit_identical ... ok
    test_the_manifest_actually_lists_models ... ok
    Ran 4 tests in 1.133s
    OK
    [SKIP-CENSUS] 跳过 0 条

**④ 额外反证（登记表不许烂）**：临时往 KNOWN_RED 里塞一条**绿**的自检
（("chain-hang.pmx", "pose channel published every frame")）⇒ 用例必须红：

    AssertionError: 登记在 KNOWN_RED 里的红已经修好了，请把登记删掉（否则登记表会烂成一张『不用再看』的清单）：
      chain-hang.pmx :: pose channel published every frame
    Ran 4 tests in 1.205s
    FAILED (failures=1)

改回来之后用例恢复绿（文件 sha256 与改动前逐位相同）。

### 5. 不许弄红

    cmd //c "tools\test.bat"

    Ran 790 tests in 256.529s
    OK
    [SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
    [SKIP-CENSUS]   0 条：本机所有用例都真的跑了
    [OK] 790 个用例全部通过
    [OK] tests

* **786（基线）+ 4（新增）= 790，OK，skip 0 条**；tests/test_11_rest_vs_pose.py 的 **16 条**
  （`--list` 实测：6+2+2+2+4）全绿，一条断言都没放宽。**更正**：交接口述里那句「既有 11 条」是错的，
  本票面自己从来没写过这个数 —— 一律以 **16** 为准。
* **口径披露**：第一次跑（没建 mmdm_gui.exe）是 Ran 790 / OK / **跳过 27 条**，全是 test_13 / test_28 的
  GUI 用例（skip 理由按准则印了缺哪个文件、找过哪些候选路径、怎么补）。基线「0 条」说明基线那次是
  **带 Qt 建的**，所以我按同一口径重建后重跑：
  MMDM_QT_ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64 cmd //c "tools\build.bat"
  （build/mmdm_gui.exe 生成，rc=0）之后 skip 归零。

### 6. 边界与未做

* 只动了票面授权的 4 个源文件 + 1 个新测试模块 + 本票面；没有碰 src/eval 的其它文件、src/io、src/cli、
  src/gui、tools/**、assets/**、别的票面。
* 诊断脚本放在 build/diag/（build/ 被 .gitignore 覆盖，不进 git）；正文已贴在上面，可原样复现。
* **没有**调整任何既有断言；**没有**改任何 golden / 产物；skin() 的输出逐位不变（它本来就用的绝对 origin）。

### 7. 跨票发现（**已裁决 → 票 30**）：本票跑全样机时**又**暴露出一条长期红（不在票 21 边界内）

deform-after-physics.pmx（manifest 的 serves: C5，下一轮真值采集用的样机）上：

    [FAIL] mode-1/2 results reach the evaluation in the same frame: physics-driven bones=2 max|eval world position - physics position|=1.07703296

* 这条在**收敛前**就是红的（第一次跑全样机时它已经红；同一台上 skin() bind snapshot 反而是 0），
  与 rest/bind 那两条路无关。
* 它判的是「模式 1/2（物理演算 / 物理演算 + ボーン位置合わせ）的结果在同一帧被求值看见」，而这个样机
  专为 C5（物理後変形 0x1000 的两遍次序）造的 ⇒ 归 C5 那条缺口，不属于票 21。
* **没有顺手修**：修它 = 改被测行为去迁就断言（票 21 §6 明令停手的那种）。本票只把它**看得见**：
  登记在 tests/test_21_eval_probe_selfchecks.py 的 KNOWN_RED 里，而登记表两头都钉住（新红失败、
  登记过的红变绿也失败）。
* **裁决（tech lead 2026-09-28）：已开 `票 30`**
  （`.scratch/gui-motion-editing/issues/30-deform-after-physics-frame-order.md`，归 C5 族）。
  票 30 的验收写明：**修好之后必须把这里的 `KNOWN_RED` 登记删掉** —— 本票的登记表是**双向**钉的
  （新出现的红失败、登记过的红变绿也失败），那一步不会静默。本票只负责让它**看得见**。

### 8. **披露**（裁决 = 保留「只留一条」）：收敛 rest_world_positions 让 single-leg-ik 的一个诊断数字动了 1 ulp

rest_world_positions() 原本是仓库里第三条「沿骨链累加」的算法（没有消费者对它的数字做逐位断言，
它只喂 pose_channel.max_position_delta_from_rest 这个自检数字）。收敛它之后，13 台里**只有
single-leg-ik** 的这个数字动了：

    single-leg-ik.json  pose_rest 0.758489121 -> 0.758489136   （其余 12 台逐位不变；同一轮里
                        bind_snapshot 2.98023224e-08 -> 0）

这是**恰好 1 ulp**（0.75 量级的 1 ulp），正是本票要消灭的那类差；它**不是产物**（不是 bake /
dump_bones / 蒙皮顶点 / sha256 金值），tests/test_11_rest_vs_pose.py 对它的断言是 > 0.3（余量一个
数量级），所以没有任何用例因此变化。若你希望**连诊断数字也逐位不动**，把 rest_world_positions()
换回原来的累加写法即可，**但那样做被否决了**。

* **裁决（tech lead 2026-09-28）：保留「只留一条」**（`rest_world_positions()` 收敛到唯一实现），
  本 1 ulp 作为**披露**记账。理由：它是**诊断数字**、不是产物；反过来选会让仓库里**又多一条**
  「静置姿态」的算法 —— 那正是本票要消灭的、也是票 14「仓库里只能有一套蒙皮实现」要防的。
  不能为了一个诊断数字的第 7 位有效数字把第二条实现请回来。
* **没有把新值钉进用例**（钉了就是跨机假红）：`tests/test_21_eval_probe_selfchecks.py` 只断言
  「每条自检 OK / 登记表双向」，`tests/test_11_rest_vs_pose.py` 对它的断言仍是 `> 0.3`。
* 口径：改前 `0.758489121` → 改后 `0.758489136`（single-leg-ik，`--frames 30 --substeps 2`），
  其余 12 台样机逐位不变。
