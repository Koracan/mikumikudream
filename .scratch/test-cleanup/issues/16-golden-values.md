1	# 16: 数值 / golden §7：实测带与实测值改成规范 / 相对关系
2	
3	**What to build:** 按 `audit-03-remaining.md` §7 的 1、2、4、5、6 行改四个模块；§7 的资产 / 规范事实留。
4	
5	**Status:** ready-for-agent
6	**Status:** done
**Type:** task
7	**Worktree:** `.dsh/wt/tc16`（branch `test-cleanup/16-golden`）
8	**Files:** `tests/test_05_physics.py`、`tests/test_03_start_frame_semantics.py`、`tests/test_04_eval.py`、`tests/test_55_fixture_shape.py`。其它文件禁止改。
9	**Depends on:** 无
10	
11	- test_05_physics：反弹次数 `15..30` 改成同一跑内"有地面 vs 无地面"的相对关系或产品自报计数；`1e-5` 容差改成同跑两侧之差或 Bullet 规范界。
12	- test_03_start_frame：`0.27203917` 改成从 `g`、`dt`、子步数算出的期望位移。
13	- test_04_eval L910：重锚 golden 改成从曲线块字节 + 规范算；需要一次行级判读。
14	- test_55_fixture_shape：实测带改成同跑相对关系（越界样本 > 0 且夹紧后角度 < 越界前）或规范硬界（180 度那类）。
15	- 改不出来（上游确实没有）的，删并写清判不了什么；不许保留"实测值 + 余量"。
16	
17	**Acceptance:**
18	- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_05_physics*|test_03_start_frame*|test_04_eval*|test_55*' -j 2` 绿。
19	- [x] 每条改写都有产品级/资产级反证：换一种正确实现仍绿，改坏数值红。
20	- [x] 只改上述文件；`## Readings` 写清期望值的新上游；提交并回报 branch + sha。
(End of file - total 20 lines)

## Readings

分支 `test-cleanup/16-golden`。`mise run build` 退出 0。验收跑两次全绿：`build/test-results/20261026T154322Z-pattern-j2`、`20261026T154614Z-pattern-j2`，各 `cases=36 passed=36 failed=0`；提交后在干净树上再跑一次 `20261026T154828Z-pattern-j2`（`dirty=no`，`@238c47c9`）同样 `cases=36 passed=36`；模块计数 test_03_start_frame_semantics 2 / test_04_eval 14 / test_05_physics 13 / test_55_fixture_shape 7。第二刀（删平均半周期带，见未决 4）之后单跑 `--pattern 'test_05_physics*' -j 2`：`20261026T155520Z-pattern-j2` `cases=13 passed=13`；提交后在干净树上跑整条验收 pattern（`20261026T155728Z-pattern-j2`，`dirty=no` `@450148a8`）`cases=36 passed=36`。

### 期望值的新上游

| 行 | 改前 | 改后 | 新上游 |
|---|---|---|---|
| §7-4 `test_03_start_frame_semantics` | `ONE_FRAME_FALL = 0.08163011`（实测），`TWO_FRAME_FALL` 是死常量 | `fall_after_substeps(profile, substeps, steps) = abs(g)*h^2*steps*(steps+1)/2`，`h = 1/(frame_rate*substeps)` | `g` / `frame_rate` / `substeps` 全取探针自报的 `profile.gravity`、`profile.frame_rate`、`run.substeps`；容差取该量的 1%（起始帧不走子步是整帧，100%） |
| §7-1 `test_05_physics` L230-231 | `15 <= len(reversals) <= 30` | 两臂：同一夹具各 150 帧，第二臂的 profile 把 gravity 乘 4，零穿越数应等于 `base*sqrt(g_scaled/g_reference)`，容差 3 | T = 2*pi*sqrt(L/g)（摆周期随重力按 1/sqrt(g) 缩放）；3 = 两臂各自的窗口两端各可能漏一次穿越、缩放臂放大 sqrt(4) 倍。绝对重力量级仍由 `FallingBodyTest` 判 |
| §7-2 `test_05_physics` L260 | `abs(speed(0)-speed(1)) < 1e-5`（实测 2.15e-6 的 4.6 倍余量） | 每帧镜面残差与自身尺度之比 <= 1e-2，x 与 vx 各一条 | 两个实例同形、同高度、静止起步、重力沿 y、地面是 y=0 平面 => 整场关于初始 x 中点镜面对称，残差只能来自接触求解顺序与舍入，真正的推力不对称是半量级 |
| §7-5 `test_04_eval` L910 | 注释里的 `0.1139` / `0.0363`（重锚时量的） | 参数差由 `misread_parameter_gap(bone_keys)` 从块字节 + VMD 内插规范算；负控的界取 `ORACLE_TOL`（比较器容差，与正的臂同一个数），不再另写 `1e-3` | 块字节的 4 个 16 字节通道块（块起点 16*c、块内 stride 4）与 saba 的转置读法，两者在同一段时间上的贝塞尔参数差 |
| §7-6 `test_55_fixture_shape` | 票面点的 docstring | 未改（见未决 1） | 那一句在 `tests/test_79_physics_long_range.py` L3，已归票 21b；本模块的数字全是夹具声明 / 资产事实 / 产品默认容差，没有实测带 |

### 反证

绿腿（换一种正确实现仍绿）：

- cadence：`--substeps` 1/2/4 三档零穿越数 24->48、23->46、23->46，期望都恰好等于观测；重力 ×2 得 33（期望 32.5269）、×0.5 得 16（期望 16.2635），容差 3。
- mirror：substeps 1/2/4 的最坏 vx 残差比 8.5e-07 / 8.2e-07 / 9.0e-04，最坏位置残差 1.5e-07 / 1.5e-07 / 1.4e-04（界 1e-2）。
- start frame：substeps 1/2/4 的实测落体 0.108815610 / 0.081629992 / 0.068032682 对期望 0.108888889 / 0.081666667 / 0.068055556（1% 内）。
- saba：原封 `chain-hang` 动作上差距 0.151527553（配对样本 427）对界 `ORACLE_TOL = 1e-3`。

红腿（消息是断言自己打出来的）：

- cadence 改坏读数（缩放臂自报 gravity 98 而实际按 392 摆）：`23.0 not less than or equal to 3 : the swing cadence has to follow T = 2*pi*sqrt(L/g): 23 zero crossings at gravity 98 and 46 at 98, so the scaled arm has to land within 3 of 23.0 ... measured 46`。
- cadence 资产级（`single-joint-pendulum.pmx` 副本把 joint type 2 改成 0，p2p 不再拉住杆，杆直接自由落体）：0 次穿越 => `0 not greater than 0 : the reference arm does not cross the pivot even once`。
- mirror 改坏读数（给实例 1 每帧 vx 加 0.1，即只推一侧）：`0.09999999999999998 not less than or equal to 0.01899394012 : ... the x velocity residue ... at frame 0`。加 0.01 不红（是尺度的 5e-3，比界还小），所以反证取 0.1。
- start frame 改坏读数（起始帧样本停在作者姿态 y=初始位置）：`1 != 0.9183333333333333 within 0.0008166666666666666 delta (0.08166666666666667 difference)`。
- saba 资产级（把 `dual_read_block` 构造出来的动作喂给负控）：`0.0 not greater than 0.0 : on this motion the padding misread moves no curve parameter at all`。
- saba 产品级读法（报告的 `max_abs_err` 置 0，等价于产品照抄 saba 的转置布局、与原封动作一致）：`0.0 not greater than 0.001 : on the untouched motion saba must differ from us by more than the tolerance the aligned arm is held to`。

反证脚本落在 `build/test-tmp/tc16-explore/`（未入库，`mise run clean` 会带走）：`cp05.py`、`cp05b.py`（physics）、`cp0304.py`（start frame 与 saba）。

### 未决

1. §7-6 与 Files 打架：票面引的那句 docstring（`越界样本 <= 400`、`最坏 <= 125 度`）不在 `test_55_fixture_shape.py`，在 `test_79_physics_long_range.py` L3（`git log -S"越界样本"` 落到 2866d6c0 / 62771478），而票 21b 已把 test_79 的死常量与这句收走。`test_55_fixture_shape.py` 里没有实测带，所以一个字未改。
2. `test_05_physics` L253-254 的 `5.0 < mean_interval < 8.0` 是同一族的实测带，但不在 §7 第 1、2 行内，没动。按本票的尺子它该写成"两臂半周期之比 = sqrt(k)"（cadence 判据已经隐含这一条）。
3. 摆的绝对半周期比 2*pi*sqrt(L/g) 慢 4.6%（插值半周期 6.487 帧 vs 规范 6.201）：杆是胶囊刚体（size 0.05/0.2，绕 z 转 -45 度）挂在 p2p 上，复摆惯量加离散子步把周期推长，本票没能从资产 + Bullet 规范把它算成一个能用的界，所以绝对周期仍不判，cadence 只判"随 profile 重力按 1/sqrt(g) 缩放"。要立绝对周期，得先把胶囊惯量口径（MMD 的 size.y 是圆柱长还是总长）与 p2p 的 ERP 效应量清楚。
4. 第二刀（同族补刀）：`test_05_physics` L253-256 的 `5.0 < mean_interval < 8.0` 删了。它是"实测半周期带"，而两个候选上游都立不住：① 绝对量——资产 + 规范给的理想半周期是 `pi*sqrt(L/g)*30 = 6.201` 帧（L = 资产里 pivot(0,1,0) 到 rod(0.3,0.7,0) 的 0.42426），按同跑报的振幅 21.6 度乘椭圆修正得 6.257；再把杆当声明出来的胶囊刚体（r=0.05、size.y=0.2、绕 z 转 -45 度，绕 z 的横向惯量 0.0077）算复摆得 6.411；实测插值半周期 6.487，多出来的 1.2% 是 p2p 软约束与离散子步的，任何 spec 都不给界，能装下今天这个数的带就是实测带 + 余量。② 同跑两臂之比——重力 ×4 臂与参考臂的半周期之比在 substeps 1/2/4 上量到 2.092 / 2.028 / 2.038，对 `sqrt(4) = 2` 偏 +4.6% / +1.4% / +1.9%（乘椭圆修正后 +3.4% / +0.75% / +0.17%，再乘辛普勒欧拉 `(omega*h)^2/24` 修正也不收敛），偏差随合法子步数摆动且不是规范量；而这条关系已经由上面 §7-1 的零穿越计数（±3 次）判着，再写一条 5% 的比值带就是同一件坏事的第二个判据（spec 准则 §0.1）。另外"半周期随振幅衰减而缩短"这条比值判据在 substeps 1 上有 3/24 条腿翻转（效应 0.1% 级别，是量测噪声），也不能立。
   覆盖没了的是"摆的绝对摆动快慢"：今天没有任何判据判它（`FallingBodyTest` 只判 g 的量级、chain-hang 判垂链几何），所以"摆被算成 3 倍快/慢"这种失败不再红。重新立的条件：产品把摆的有效长度或惯量作为读数报出来（哪怕只是 `physics_probe` 的 `rigid_bodies[*]` 里一格），那时就能拿 `2*pi*sqrt(I/(m*g*d))` + 椭圆振幅修正判绝对半周期；或者这份夹具的杆换成点质量（惯量可忽略），复摆那 2 项就退回理想摆。
   删掉这条带的另一个证据：它在合法 profile 输入上就会红——把 gravity 换成 ×2 / ×4 / ×0.5（摆仍由重力驱动，产品面完全合法），平均半周期分别 4.562 / 3.178 / 9.267 帧，全在 5.0..8.0 之外，说明它钉的是"今天的 stable profile"而不是"摆对不对"。
5. `--substeps 4` 在 collision-demo 上会撞既有的 `frames_with_cross_model_contacts >= 3`（只有 2 帧），这与本票的行无关；镜面判据本身在 substeps 4 上仍是绿的（9.0e-04 对 1e-2）。先用过"float32 eps x steps"那种界，被 substeps 4 的合法臂打红（23 倍），所以改成同跑相对关系。
5. 一条判不出旧覆盖的读数：`UNRESOLVED` 无。四处改写都仍能被产品级 / 资产级反证打红（见上）。
