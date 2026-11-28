# 08: bench 读一次十八个候选的调用

**What to build:** 一条 bench 待测项：一次调用十八个候选、覆盖全部部位对，量它一帧花多少。只出读数、不出 FAIL。同时把"每帧只测动过的骨所在的部位对"那条退路也量出来，供人并排看。

**为什么它是真事：** 三十毫秒一帧是这一轮的承诺，而按纪律它只能进读数、不能进判据。没有那条待测项，承诺就是一句没人量过的话。

**Blocked by:** 07

**Status:** done（门槛判红：读数、最贵那一步与退路在 Report，等产品拥有者裁定）

- [x] `mise run bench <名字>` 出读数，`--list` 里看得到它的参数；不带任何判词。
- [x] 读数里分得开"建帧 / 候选 / 判定"三段，否则归因不了。
- [x] 两条路（全部部位对 / 只测动过的骨所在的部位对）的读数并排可得。
- [x] 三十毫秒那条门槛的判词（红/绿、依据、退路）写进本票 Report。

## Report

### 一句话结论

**红。按 (b) 报：阈值不动，最贵那一步指名道姓。**

* 仓库 + `.local` 里最大的真实资产（`.local/tda/miku.pmx`，25,164 顶点 / 33,411 面 / 17 个材质 / 206 骨）上，
  一次 `try_poses` 调用十八个候选是 **88.59 s**，门槛 30 ms 的 **2,953 倍**。
* 门槛自己点名的"约四十万面"规模（`青雀.pmx`，270,433 顶点 / 465,718 面 / 100 个材质 / 438 骨）上，
  一次调用的**第一次**（建帧 + 一次性的部位事实派生 + 走世界）量到 **6,706.1 s = 1.86 小时**；按这一跑量到的
  单价与 miku 上量到的候选形状，一次调用十八个候选是 **7,074 s ≈ 1.97 小时**，约 **235,800 倍**。

贵的不是建帧、也不是 FK，是 `shallowest_crossing_of` 那一次"(顶点, 部位) 查询"：miku 上 **44.9 µs** 一次、
青雀上 **125.2 µs** 一次（部位越大越贵），而一次调用要做 **1,966,248** 次（miku）到 **56,486,133** 次（青雀）。
降到 30 ms 需要把单次查询降到 **15.3 ns** 或把查询数降到 **668** 次——差三到四个数量级，不是调参能补的。

### 建了什么

| 文件 | 改动 |
|---|---|
| `benchmarks/items/trial_call_cost.py`（新，206 行） | 一条 bench 待测项 `trial_call_cost`：四个臂、一个固定输入、一次性成本排在外面的计时 |
| `.scratch/try-poses/issues/08-…md` | 票面：Status、四条勾选、本 Report |

`src/` 一个字节没动，`MMDM_API_VERSION` 未动（仍是 46），没有新 case，没有引入第二份蒙皮或第二份判定。

### 四个臂怎么读（建帧 / 候选 / 判定三段怎么分出来）

一次 `try_poses` 调用做的事按顺序是：从姿态表取当帧姿态 → 把几何索引铺在当帧的部位上 → 把这一帧自己的所有
部位对读一遍（这一次调用量的尺子的零点）→ 每个候选把自己的子树按 FK 铺开、重蒙它运的顶点 → 重判它动过的
部位对。**从 Python 这一侧看不见内部的三段**，所以三段是用四次调用相减量出来的，每次调用只差一个变量：

| 臂 | 它调什么 | 它付的钱 |
|---|---|---|
| `frame` | 一个候选都不给 | **建帧**：取姿态 + 铺索引 + 当帧自己的 V×(P−1) 次判定 |
| `quiet` | 十八个候选，转一根**没有任何顶点挂在上面**的骨 | 建帧 + 十八次 FK（`quiet` − `frame` 就是**候选**这一段） |
| `moved` | 十八个候选，转一根**带一片肢体的**骨 | 建帧 + FK + 十八次"只判动过的部位对"（`moved` − `quiet` 就是**判定**这一段）|
| `all_pairs` | 十八个候选，转**所有骨上面那根**（每个候选都够到每个顶点、每个部位）| 建帧 + FK + 十八次全模型判定（`all_pairs` − `frame` 是"全部部位对"这条路的判定）|

`moved` 与 `all_pairs` 就是票面要并排的两条路：一条只重判动过的骨所在的部位对（今天产品走的那条），
一条每个候选都重判全部部位对（可裁掉的那条）。`candidates` / `all-pairs-candidates` 是参数，默认 18 / 1。

固定输入（默认那一跑）：标准资产 `miku.pmx` + `lamb-long.vmd`、第 12 帧、导出预览、物理开、
十八个候选是同一个式子给的十八个角（−0.34 到 +0.34，步长 0.04，弧度，绕 y），三根骨按**下标**给、读数里
落它们的名字。

    $ mise run bench --list        （原文一行，这里只有换行是我加的）
    trial_call_cost  surface=cli  module=items/trial_call_cost.py  params: --rounds int=2, --calls int=1,
      --candidates int=18, --all-pairs-candidates int=1, --frame int=12, --moved-bone int=150,
      --quiet-bone int=9, --root-bone int=1, --model-path str='', --motion-path str=''

### 一次性成本怎么排在计时之外（以及它值多少）

测量脚本先做开场（`new_project`、`add_model`、`open_motion`、`switch_physics`、`set_preview`、
`set_frame`、`dump_bones`），再打一次**空候选的 `try_poses`** 当作热身：资产解析、部位事实的派生
（静置基线那一趟全模型自交）、姿态表走完整个帧范围的那一趟世界走动、几何索引的第一次铺开，全在这一趟里付掉。
这一趟**计时但不当样本**，读数里那一格叫 `one_time.us`；它之后的每一次调用都是同一个进程里的稳态。
两头的派生存储读数证明这趟真的付掉了：

    [READING] key=derived.cold.penetration value=0          [READING] key=derived.warm.penetration value=2432947
    [READING] key=derived.cold.pose_table  value=0          [READING] key=derived.warm.pose_table  value=38146486
    [READING] key=derived.cold.world       value=160036     [READING] key=derived.warm.world       value=55274792
    [READING] key=one_time.us value=46122449.6      （第 1 跑；三跑 45,967.6 / 46,122.4 / 45,985.7 ms）

也就是 miku 上的一次性成本 **≈ 46.1 s**：其中部位事实那一趟是 18.6 s 量级的同一种查询，剩下是 7,192 帧的世界走动
（姿态表 38.1 MB、世界 55.3 MB）。**门槛说的是"一次调用"，所以它该被排掉**；但把它记在读数里，读的人才知道
"第一次问一帧"要付 46 s。

### 判据 1：`mise run bench trial_call_cost` 连跑三次的 min / p50 / max（原始输出）

miku（默认资产），每次跑两轮一轮一次调用，三跑共 6 个样本一臂（单位 µs，和读数文件一致）：

    arm           n       min_us       p50_us       max_us   per-run min
    frame         6   17957825.7   18071515.8   18147883.0   18082768.4 17991711.0 17957825.7
    quiet         6   18176491.7   18244459.5   18495787.6   18176491.7 18328952.8 18232981.2
    moved         6   88079893.7   88593822.5   88938930.8   88531227.5 88079893.7 88656417.5
    all_pairs     6   36128544.5   36279217.5   36818413.1   36259692.2 36223498.1 36128544.5

    最大/最小（噪声）：frame 1.06%，quiet 1.75%，moved 0.97%，all_pairs 1.9%

小样机（`assets/fixtures/leg-through-skirt.pmx`，8 顶点 / 4 面 / 2 个材质 / 6 骨），三跑 × 六样本：

    arm           n       min_us       p50_us       max_us   per-run min
    frame        18          9.7         27.8         57.0   31.7 9.7 26.6
    quiet        18         28.9         73.4        170.2   72.3 28.9 73.0
    moved        18         37.4         91.6        128.9   91.9 37.4 90.6
    all_pairs    18         28.8         30.7         69.7   29.1 28.8 32.7

小样机这一档的分辨率就是几 µs（一次调用的固定开销），所以相对噪声到 3–6 倍；能说的只有"几十 µs，离 30 ms
四个数量级"。三段在这一档分得开：`quiet − frame` = 45.6 µs（十八次 FK），`moved − quiet` = 18.2 µs（判定）。
一次性成本在这一档是 2.14 / 3.99 / 3.81 ms。

同一份样机上的答案也证明量的是产品自己的数、不是器械：三跑的 `moved.tiers0` 逐位相同，而且与票 06/07 报告的
那一行逐位相同（`4 / 1.0691757202148438 / 2.609805684092187`）：

    {"hard_to_hard": {"vertices": 4, "deepest": 1.0691757202148438, "depth_squared_sum": 2.609805684092187}, …}

十八个候选的"全部部位对"那条路单独一跑（`--all-pairs-candidates 18 --rounds 1`，n=1）：

    trial_call_cost  frame      1  us     18229226.70
    trial_call_cost  quiet      1  us     18345357.00
    trial_call_cost  moved      1  us     88411814.70
    trial_call_cost  all_pairs  1  us    345389217.60

两条路并排（miku，十八个候选）：**只测动过的 88,411.8 ms** vs **全部部位对 345,389.2 ms**（x3.91）。
逐候选的边际两条路都量到了：`moved` 是 3,899.0 ms/候选，`all_pairs` 是 18,175.6 ms/候选；
`all_pairs` 用 1 个候选单独量是 36,128.5 − 17,957.8 = 18,170.7 ms —— 与 18 个候选量到的边际一致，说明逐候选线性。

### 判据 2：把新读数与基线摆在一起（原文）

基线只有一条：`build/bench-results/20261124T102446Z-one_call_cost.jsonl`（主检出里）。先按交代跑 `readings -- verdict`：

    #20261124T102446Z-one_call_cost (unknown) (tree unknown)@(commit unknown) (no exe cell) (dirty=unknown, branch=unknown)
    counts: cases=None passed=None failed=None errored=None skipped=None unknown=None => green
    note: 61 record(s) of unknown kind are kept: arm, binary, item, premise, reading, round (this reader does not
    know them, and it does not drop them either)

`readings` 这一侧是**测试**读数的读者：bench 的 jsonl 它不是不认识、而是不统计（61 条记录被当作 unknown 保留，
判词 green 是"这个文件里没有 case"而不是"快了"）。`compare` 拿两个 bench 文件去比，比的是那些 unknown 记录本身：

    $ mise run readings -- compare <基线> <新读数>
    changed: unknown kind[7] record : {"fields": {"command": "…python.exe …one_call_cost…" -> {"fields": {"command": "…python.exe …trial_call_cost…
    changed: unknown kind[8] record : {"fields": {"arm": "no_op", "item": "one_call_cost", …" -> {"fields": {"arm": "frame", "item": "trial_call_cost", …
    ... 50 more change(s) (use --all or --limit N)
    [readings] ERROR task failed

**这一条我做不到字面上的"用 readings -- compare 把两份摆在一起"，原因是工具而不是读数：**
`readings` 只统计 case，bench 的记录在它眼里是 unknown；而 bench 这一侧的 `bench-analyze compare` / `matrix`
要求两份文件至少共享一个 (item, arm)，基线与新读数是**两个不同的待测项**，于是它拒绝：

    $ mise run bench-analyze -- matrix <基线> <新读数>
    error: no (item, arm) is shared by two of these files

所以我把它拆成两半贴：(1) `bench-analyze show` 各贴一份；(2) `bench-analyze matrix` 贴同一待测项的三跑
（那是它唯一接受的多文件形状，也正好是噪声的证据）。

基线（`one_call_cost`，主检出的 `20261124T102446Z-one_call_cost.jsonl`，n=357 一臂）：

    item           arm               n  unit   min   p50   MoM   p95  target_upper  side
    one_call_cost  no_op           357  us    0.30  0.40  0.40  0.40             -  -
    one_call_cost  select_key      357  us    4.00  4.20  4.30  4.50             -  -
    one_call_cost  set_frame       357  us    2.00  2.20  2.20  2.60         20.00  under
    one_call_cost  motion_set_key  357  us    5.30  5.50  5.50  6.30             -  -

新读数（`trial_call_cost`，三跑并排，`--stat min`）：

    item             arm        unit  trial-call-miku-1  trial-call-miku-2  trial-call-miku-3
    trial_call_cost  frame      us          18082768.40        17991711.00        17957825.70
    trial_call_cost  quiet      us          18176491.70        18328952.80        18232981.20
    trial_call_cost  moved      us          88531227.50        88079893.70        88656417.50
    trial_call_cost  all_pairs  us          36259692.20        36223498.10        36128544.50

两条读数说的不是一件事，这正是摆在一起的用处：基线量的是**门**（一次空调用 0.30 µs、一次 `set_frame` 2.00 µs），
新的一条量的是**门槛说的那件事**（一次调用十八个候选）。30 ms 折成门是 15,000 次 `set_frame`；一次
`try_poses`（88.59 s）折成门是 **4,430 万次** `set_frame`。

### 判据 3：三档规模各一次读数 + 外推到四十万面的式子

| 档 | 资产（路径） | 顶点 | 三角面 | 顶点侧部位 | 骨 | 骨侧组 | 一次调用十八个候选（只测动过的路） | 谁量的 |
|---|---|---|---|---|---|---|---|---|
| 小 | `assets/fixtures/leg-through-skirt.pmx`（仓内样机） | 8 | 4 | 2 | 6 | 4 | **91.6 µs**（p50，三跑 18 个样本）| `bench trial_call_cost`（三跑）|
| 中（仓库 + `.local` 里最大的一份） | `.local/tda/miku.pmx` | 25,164 | 33,411 | 17 | 206 | 11 | **88.59 s**（p50，三跑 6 个样本）| `bench trial_call_cost`（三跑）|
| 门槛规模 | `D:/Koracan/Blender/Model/Qingque/青雀.pmx`（**不在仓内**） | 270,433 | 465,718 | 100 | 438 | 10 | **7,074 s ≈ 1.97 h**（按这一跑量到的单价；只有 `cold` 是直接量到的）| `mmdm.exe python` 直跑（同一套臂，见 §做偏了的地方 2/3）|

推导的式子（每一项都是量出来的，单位 µs）：

    一次调用的查询数 = V·(P−1)                        建帧那一趟（当帧自己的全模型判定）
                     + Σ_候选 [ p·V + v·(P−p) ]        每个候选：动过的部位 × 全部顶点 + 动过的顶点 × 其余部位
    一次调用的耗时   = q · 查询数 + 18·FK

    V = 顶点数, P = 顶点侧部位（= 材质）数, p = 一个候选动过的部位的角所落在的部位数,
    v = 一个候选动过的顶点数, q = 一次 (顶点, 部位) 查询的实测单价, FK = 一个候选铺开子树与重蒙的实测单价

miku 上量到的四个数：`q = 18,071.5 ms / (25,164 × 16 = 402,624) = 44.885 µs`；`p = 3`；
`v = (3,899.0 ms / 44.885 µs − 3×25,164) / 14 = 813`（占 V 的 3.2%）；`FK ≈ 9.6 ms`。回代：

    402,624 + 18 × (3×25,164 + 813×14) = 402,624 + 18 × 86,868 = 1,966,248 次
    1,966,248 × 44.885 µs + 18 × 9.6 ms = 88.25 s + 0.17 s = 88.42 s ≈ 量到的 88.59 s（差 0.2%）

外推到 270,433 顶点 / 100 个材质，按**同一种形状**（p = 3、v = 3.2%·V = 8,654）：

    V·(P−1) = 270,433 × 99                        = 26,772,867
    18 × (3×270,433 + 8,654×97) = 18 × 1,650,737  = 29,713,266
    合计 56,486,133 次 × 44.885 µs                = 2,535,000,000 µs ≈ 2,535 s ≈ 42.3 分钟

**门槛这一档直接量到的那一段**：`cold` —— 一次 `try_poses` 在这个资产上的**第一次**调用（部位事实的派生 +
25 帧的世界走动 + 当帧自己的全模型判定）—— **6,706,146.2 ms**，读数原文：

    STATE bones=438 frame=12 start=0 last=24 preview=export
    ARM cold        6706146.2 ms parts={'bone_groups': 10, 'vertex_groups': 100} kept=438 followed=0
    INFO cold tiers0={"hard_to_hard": {"vertices": 172916, "deepest": 17.697288513183594,
                     "depth_squared_sum": 1656249.2754662142}, "hard_to_soft": {"vertices": 106990, …

这一趟里同样的 `V·(P−1) = 26,772,867` 次查询走了**两趟**（部位事实的静置基线一趟、当帧自己的判定一趟），
所以单价 `q = 6,706,146.2 ms / (2 × 26,772,867) = 125.2 µs`（走世界那 25 帧混在里面，量级是秒，改变不了这个数）。
按这个单价：**当帧自己那一趟判定 = 26,772,867 × 125.2 µs = 3,353 s = 55.9 分钟**（是 30 ms 的 111,769 倍），
十八个候选的一次调用 = `56,486,133 × 125.2 µs = 7,074 s`。

三处该说清的假设：

1. **q 不是常数，随部位的树变大而变大。** 小样机（每个部位 2 个三角面）量到 3.5 µs 一次，miku（每个部位平均
   1,965 面）44.9 µs，青雀（每个部位平均 4,657 面）125.2 µs。所以拿 miku 的 q 外推得到的 2,535 s 是**下界**，
   青雀那一跑把它顶到 7,074 s。
2. **v 与 p 取的是 miku 的形状**（转一根腿骨，动 3.2% 的顶点、落在 3 个部位上）。青雀的部位更碎（100 个材质），
   p 取 3 是保守的。
3. **建帧那一趟是 V×(P−1)**，它量的是全模型自交（spec 把它列在 Out of Scope），但每次调用都要付一遍。

上面两句放在一起才是这件事的形状：**q 随部位变大而变大**（小样机 3.5 µs → miku 44.9 µs → 青雀 125.2 µs），
所以用 miku 的 q 外推是**下界**——青雀那一跑量到的 q 是它的 2.79 倍，外推的 2,535 s 因此偏小了 2.79 倍，
真数是 7,074 s。

### 判据 4：门槛判词

**红。** 判据是 §Further Notes 那句"一次调用十八个候选、覆盖全部部位对，不超过三十毫秒一帧"，我没有动它。
红在哪一格：

    33,411 面（miku，十八个候选）：              88.59 s / 0.03 s = 2,953 倍
    465,718 面（青雀，十八个候选，按量到的单价）： 7,074 s / 0.03 s = 235,810 倍
    465,718 面（青雀，第一次调用那一个数）：       6,706.1 s / 0.03 s = 223,538 倍
    33,411 面（miku，只算"建帧"，一个候选都不给）： 18.07 s / 0.03 s = 602 倍
    33,411 面（miku，只问一个候选）：              21.97 s / 0.03 s = 732 倍
    33,411 面（miku，走"全部部位对"那条被裁掉的路）：345.39 s / 0.03 s = 11,513 倍

**选 (b)。** 不选 (a) 的理由：把 30 ms 改成一个有依据的数，依据得来自"瓶颈在允许近似的环节"或者"把一次调用
定义收窄"。这里两条都不成立——瓶颈在判定的**精确度**上（有符号距离、最浅正深度、逐三角面），而 spec 明确
不许降采样、不许跳部位对；"收窄一次调用"收到一个候选都不给也还是 602 倍。所以数字不能改，它现在就是一个
"还差三到四个数量级"的事实。

### 判据 5：改前/改后并排

**没有改实现，所以这一条是空的。** 这一票只加了 `benchmarks/items/trial_call_cost.py` 与票面；`src/` 一个
字节没动（`git diff --stat main...HEAD` 只有那两个文件）。没有降采样、没有跳部位对、没有把一次调用的定义
收窄——读数里的每一个数都是今天产品的数。唯一一个"逐位不变"的证据是同一份可执行文件上的：小样机三跑的
`moved.tiers0` 逐位相同，并且与票 06/07 报告的那一行逐位相同（见 §判据 1 末）。

### 判据 6：`mise run test --tier fast -j 8` 整档

    [INFO] tier=fast jobs=8 pattern=test_*.py elapsed=35.4s perf=0
    [RESULT] passed 710, failed 0, errored 0, skipped 0, unknown 0
    #20261128T194753Z-fast-j8 fast …@bc05f9ad … (dirty=yes, branch=try-poses/08-the-threshold, exe-sha256=3423f79d1ef4…)
    counts: cases=710 passed=710 failed=0 errored=0 skipped=0 unknown=0 => green

（`dirty=yes` 说的是那一条当时还没提交的新文件；`src/` 没动，所以那份 exe 就是 `bc05f9ad` 编出来的同一份源。）

### 判据 7：这一节

### 最贵的那一步（指名道姓）与下一轮该动哪里

最贵的一步是 `src/eval/penetration_depth.cpp` 的 `shallowest_crossing_of`，单价 **44.9 µs 一次查询**；一次调用
的查询数是 **1,966,248**，占掉 99.8% 的时间（FK 加蒙皮 0.17 s，占 0.2%）。三段各值多少（miku，p50）：

| 段 | 值 | 占一次调用 | 查询数 |
|---|---|---|---|
| 建帧（当帧自己的全模型判定） | 18,071.5 ms | 20.4% | 402,624 |
| 候选（十八次 FK + 重蒙） | 173.0 ms | 0.2% | 0 |
| 判定（十八个候选，只判动过的部位对） | 70,349.3 ms | 79.4% | 1,563,624 |
| 其中：动过的部位 × 全部顶点 | ≈ 61,100 ms | 69% | 1,358,856 |
| 其中：动过的顶点 × 其余部位 | ≈ 9,200 ms | 10% | 204,768 |

单价为什么是 44.9 µs：`shallowest_crossing_of` 的剪枝条件是 `box_distance(node) >= shallowest`，而
`shallowest` 的初值是 `inf`，只在**找到一个交叉之后**才收紧。而现实里绝大多数 (顶点, 部位) 对**没有**交叉
（miku 第 12 帧硬对硬那一档只有 13,228 个顶点有交叉，查询却有 402,624 次），于是这些查询把那个部位的整棵树
走完（miku 的部位 44–7,299 个三角面，平均 1,965），每个叶子还要算三根法线之和、一次开方、一次点积、一次足点
判定；每一次节点访问还带一次 `sqrt`（`box_distance` 返回真距离，且全程 double）。

这里要说清一件我读代码读出来的、也影响"下一轮动哪里"的事：**"点在部位外"这一类查询今天没有可用的上界**。
判定不要求部位是闭合曲面（顶点在某个三角面的背面、足点落在三角形内就算一次穿透），所以"点在部位包围盒之外"
**不能**直接判成没有穿透——那个点可能正好在某个面的背面几十单位处。因此"给根盒加一条剪枝"不是一处省事的
改动，它得先有一个深度上界，而深度上界是语义。

下一轮该动哪里（按"值多少 ms"排）：

1. **把"动过的部位 × 全部顶点"这一项换掉**（≈ 61,100 ms，69%，最大的单点杠杆）：它拿每个被移动部位去扫
   全模型，是 3 × V 次查询、与 V 成正比。每帧建一次顶点侧的空间索引（与当帧蒙皮同一格、同一身份），
   每个候选只问被移动部位附近的顶点，这一项的规模从 V 变成"附近"。
2. **每帧只付一次"当帧自己的全模型判定"**（18,071.5 ms，20.4%）：它只依赖当帧的蒙皮（派生存储里那一份），
   却每次调用重算一遍；挪进姿态表那一格（同一个身份作键）就能让同一帧的第二次调用省掉它。
3. **把单次查询的常数拿下来**（44.9 µs 里有一次 `sqrt`、double 运算、以及每个叶子的三根法线求和+归一化）：
   这一条不带语义改动，但**只能到常数因子**——没有上界就没有剪枝，"点在部位外"仍要走完整棵树。
4. **把"全部部位对"这条退路留作最后手段**：它今天是 18,175.6 ms/候选，比"只测动过的"（3,899.0 ms/候选）贵
   4.66 倍——裁得动，但裁完仍是 2,953 倍，所以它不是出路，只是把 42 分钟变 9 分钟。

### 每处新注释为什么必须写在那里

只有一处：测量脚本里热身那一行上面的三句。理由是那一趟**计时但不进样本**是这张读数表唯一的"看不见的手"，
不写下来，读的人会以为 88.59 s 里还包着 46 s 的资产解析与走世界；而这一条恰恰是票面要求"必须排除在计时之外"的那一件事。

### 每句新英文串面

- `NAME`：`trial_call_cost`
- `WHY`：`one try_poses call on one frame of the export preview: the call that names no candidate, eighteen candidates that turn a bone carrying no vertex, eighteen that turn a limb, and one that turns the bone above every other - building the frame, turning, and judging, kept apart so each of the three has a number of its own`
- `PARAMS` 的键：`rounds`、`calls`、`candidates`、`all-pairs-candidates`、`frame`、`moved-bone`、`quiet-bone`、`root-bone`、`model-path`、`motion-path`
- 四个臂的 `note`（`frame` / `quiet` / `moved` / `all_pairs`），逐句见 `NOTES`
- 拒绝与失败的句子：`every numeric parameter is a whole number`、`%s is at least 1`、`%s is a bone index and not negative`、`frame is not negative`、`the %s this run names is not a file: %s`、`the measuring process exited %d: %s`、`the measuring process handed back no arm %r`、`the measuring process printed no %s line: %s`
- 读数的键：`one_time.us`、`params.*`、`session.*`、`bones.moved`/`bones.quiet`/`bones.root`、`candidates.angles`、`parts.bone_groups`/`parts.vertex_groups`、`frame.candidates`、`frame.approximation`、`moved.tiers0`、`moved.approximation`、`derived.cold.*`/`derived.warm.*`
- 没有新算子、没有新参数类型、没有新拒绝名：`MMDM_API_VERSION` 仍是 46。

### 做偏了的地方

1. **"全部部位对"那个臂默认只跑一个候选。** 十八个候选要 345.4 s，一次 bench 跑就 6 分钟往上；读数里
   两条都留着：默认那一跑是 1 个候选的边际（`--all-pairs-candidates` 可调），另有一整跑
   `trial-call-miku-all18` 是十八个候选的绝对值（345,389.2 ms）。两条路并排时用的是后者。
2. **"约四十万面"那一档不是仓库资产。** 仓内最大的建模资产是 `miku.pmx`（33,411 面），`.local` 里也没有
   更大的；这台机器上有 `D:/Koracan/Blender/Model/` 下的一批建模资产，最大的是 `Seele.pmx`（985,622 面），
   最接近"约四十万面"的是 `青雀.pmx`（465,718 面，是门槛那句的 1.16 倍）。它们**不在仓库里**，所以默认那一跑
   仍是 miku，那两份要用 `--model-path` / `--motion-path` 指过去；这也意味着那一档的读数**只有这台机器能复现**。
   **青雀那一跑只跑到第二个臂（`cold`）就停了**：第一个臂本身 1.86 小时，后面的 `frame`、`moved_one`
   各还要 56 分钟与 1.5 分钟。所以那一档**直接量到的只有一个数**（`cold = 6,706.1 s`），它给出的单价
   （125.2 µs）是量出来的，而"十八个候选 = 7,074 s"是用这个单价乘上查询数算的（查询数本身由 V、P 与 miku
   上量到的候选形状给出）。这是这一票最该被质疑的一处，也是最容易被下一轮坐实的一处：对同一份资产再跑一次
   `trial_call_cost`（`--model-path` 指过去、`--rounds 1 --calls 1`），两小时半能把它变成一整排直接读数。
3. **青雀那一档没有自己的动作。** 工作树里没有与它骨架匹配的 vmd，所以基准姿态用的是仓内的
   `leg-through-skirt.vmd`（24 帧、骨名对不上，读数里 `session.max_key_frame=24` 且带一条
   `vmd.target_model_name_mismatch` 警告）。这样姿态是绑定姿态；**成本与"哪一帧、动不动"无关**（查询数是
   由 V、P、被移动的顶点集决定的），但这句话本身是推理，不是那台机器上量出来的另一条读数。
4. **"候选"这一段在 miku 上贴着噪声底。** 它是一次调用的 0.96%（173 ms），而三跑之间的抖动是 1.06%；
   所以 miku 上只能说"0.1–0.3 s 量级"。分得开的两处是：小样机上它占一半（45.6 µs / 91.6 µs，那一档判定只有
   18.2 µs，因为 8 个顶点 × 1 个部位没什么可判），以及 miku 上判定相对它的倍率（3,899.0 / 9.6 = 406 倍，
   两个数各自都在噪声之上）。
5. **`readings -- verdict` / `compare` 不是 bench 的读者。** 交代让我先跑 `verdict`，我跑了并把原文贴在上面；
   它把 bench 的 61 条记录当 unknown 保留、判词 green 与"快不快"无关；`compare` 拿两个 bench 文件去比，比的
   是那些 unknown 记录、最后以 `[readings] ERROR task failed` 收场（原文在 §判据 2）。bench 这一侧真正的读者是
   `bench-analyze`（`show` / `compare` / `matrix`），而它**要求两份文件共享一个 (item, arm)**，所以基线与新读数
   摆不进同一张表（它报 `error: no (item, arm) is shared by two of these files`）。我按"各贴一份 + 同项三跑并排"
   交了，这是工具的形状，不是我省了一步。
6. **`root-bone` 的默认值第一次给错了。** 我先按"骨架的第 0 根骨"填了 0（`操作中心`），读数立刻露馅：
   `all_pairs` 用 1 个候选只有 18.20 s，与 `frame` 的 18.15 s 一样——说明那根骨下面什么都没有、根本没判。
   改成 1（`全ての親`，量到够到 205/206 根骨）之后同一个臂是 36.26 s。默认值现在是 1，读数里落了骨名，
   指到别的资产时三根骨按名字核对得出来。
7. **我改了 `benchmarks/items/` 与票面，没改 `src/`。** 所以判据 5（改前/改后并排）在这里是空的：
   没有改实现、没有改判定语义、没有降采样、没有跳部位对，读数的每一个数都是今天产品的数。

### 提交

分支 `try-poses/08-the-threshold`，基于 main 的 `bc05f9ad`；未 merge 回 main、未 push。
