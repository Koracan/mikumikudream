# 30: 按名字找骨与找轨：先量那 30 µs 是什么，再选容器

**What to build:** 写门里“骨名→骨号”与“轨名→轨”两次线性查找换成一次按键的寻址；容器选型必须由**本仓自己的数据形状**上的实测决定，不许因为“某个语言的实现理论上更快”就自造一个字典。

**Blocked by:** 27（票 29 已并入本票）

**Status:** resolved

- [x] 先量那 30 µs 是什么：83 条轨时一次 `motion_delete_key` 里，写门那一段拆成“骨名比较的次数与字节数”、“轨表扫描的次数”、“字符串构造/拷贝的次数”。83 × 30 字节的比较不可能是 30 µs，先找出真正贵的那一项（`std::string` 拷贝？`std::map` 的指针追逐？反复 `c_str()`？）
- [x] 讲清“谁持有这张表”：骨名住在资产里（一份 PMX 一张，模型值不变它就不变），所以“名字→号”应当**随资产建一次、按资产身份缓存**；“有哪些轨”由模型值里那张按骨号索引的键图回答。两张表都不许变成会话上随手加的一格
- [x] 候选至少四种，都在**本仓的数据**上量（206 根骨、83 条带键轨、ASCII 与日文名混合）：
      (a) 现在这样线性扫（先比长度再比字节的 `string_view` 版本）；
      (b) 按名字排好的 `std::vector` 加二分；
      (c) `std::unordered_map<std::string_view, uint16>`（哈希**在构造时算好存着**，查的时候不再算）；
      (d) 手写的桶数组（C# `Dictionary` 那种桶内原地拉链，底层用 `std::vector` 连续存放，构造完就冻结不再插）
- [x] 每个候选给三份读数：①构造一次的成本；②1e7 次查找的 p50/p95；③**端到端**一次 `motion_delete_key` 在 1/10/83 轨上的 p50（同一把尺子 `benchmarks/the_single_key_write_cost.py`）
- [x] 采纳规则：只看端到端。端到端不动，就**不采纳**（哪怕微基准快十倍），并把那份微基准读数留在票里——它是“为什么不采纳”的依据
- [x] 若采纳 (d)，必须交代它相对 (c) 的代价与边界：连续存放带来的迭代器/引用失效、构造期才可插、以及“冻结之后才安全”这条由什么保证；若 (c) 已经够，就不许自造

## Comments

来源：用户提问——“按轨名线性匹配这种开销是不是该用 hash 表？用 `unordered_map` 加自定义 hash，还是仿 C# `Dictionary` 做一个原地拉链的字典？理论上 C# 的实现更好，但自实现对比 STL 的优劣需要实测证明。” 这一票就是那句“实测证明”。

## Answer

读数都在 `mig/c30`（工作树 `.dsh/wt/t-c30`）上取；临时插桩与微基准都在 `.dsh/c30/`，不入库。

### 一，那 30 µs 是什么（拆开的四项）

插桩是临时的一次性构建（在 `DeformSkeleton::find` 与 `the_track_named` 上数次数，已还原）。一次
`motion_delete_key`，被删的是那条 1 个键的探针轨，文档有 N 条带键骨轨：

| 形状 | 骨名 find 次数 | 骨名比较次数 | 比较到的字节 | 轨表扫描次数 | 轨名比较次数 | 轨名比较字节 |
| --- | --- | --- | --- | --- | --- | --- |
| tracks-1（1 轨） | 4 | 4 | 48 B | 3 | 3 | 36 B |
| tracks-10（10 轨） | 22 | 118 | 672 B | 3 | 27 | 216 B |
| tracks-83（83 轨，探针在第 0 位） | 168 | 12 708 | 19 398 B | 3 | 210 | 432 B |
| tracks-83（探针在中间） | 168 | 12 770 | 19 452 B | 3 | 51 | 117 B |
| lamb-long（83 骨轨 + 136 IK 轨） | 440 | 68 258 | 121 108 B | 3 | 3 | 36 B |

拆开看：

- 骨名比较。168 次 find 里 83 次是 `MotionSampler` 的构造（每根带键骨都在骨架里找一遍，那一段的
  增量是 6 353 次比较）；写门自己 1 次，IK 判词 1 次，其余 83 次在写完之后那次派生重建里。**贵的
  是次数不是字节**：每次比较先比长度，长度不等就结束，19 KB 的 memcmp 只发生在同长度的那些对上。
  按本仓数据的布局（`sizeof(Bone) = 216`）微基准说一次线性 find 是 162 ns，168 次约 27 µs；端到端
  实测这段只值约 6 µs —— 产品里这 83 次 find 是背靠背的同一个热数组，比微基准里那圈更省。
- 轨表扫描。每次删键固定 3 次（写门 1 次、`write_a_bone_key` 1 次、`the_motion_with_a_bone_key`
  1 次）；一次扫描走的比较数 = 被删轨在表里的位置 + 1。探针在第 0 位时 3 次扫描只有 3 次比较；在
  中间时是 51-210 次。这一段插桩读数是 1-2 µs。
- 字符串构造/拷贝。一次删键 3 处：`edit.bone = request.bone`、`write.bone = edit.bone`、
  `out->bone.bone = write.bone`，一条 10-21 字节的名字，合计约 90 字节。热路上没有别的拷贝。
- `std::map` 与 `c_str()`。这条路上**一个 `std::map` 都没有**：轨表是 32 叉的持久向量，一次
  `at()` 是 1-2 次 shared_ptr 解引用。热路上 `c_str()` 是 **0 次**（只在拒绝文本与 IK 注记里出现）。

所以 83 轨那 30 µs 的斜率拆成：约 6 µs 骨名比较 + 约 25 µs `MotionSampler::sample()`（为了一根骨
把 83 条轨每条都算一遍，每条 3 趟 `neighbourhood_of`）+ 轨表扫描与写本身的常数。**“83 × 30 字节”
从来不是这笔账**；把比较换成 hash 只能治那 6 µs。

### 二，四种候选的读数

微基准 `.dsh/c30/bench_names.cpp`：真实骨名（206 根，全是日文）、真实布局（`std::vector<mmdm::Bone>`，
216 B/根），查的是 83 条真实带键轨的名字，1e7 次查找、7 轮取 p50/p95，构造 100 次取 p50/p95。

| 候选 | 构造一次 p50 / p95 | 1e7 次查找 p50 / p95 |
| --- | --- | --- |
| (a) 现在这样线性扫（`std::string`） | 0 / 0.1 µs | 172.2 / 191.3 ns |
| (a') `string_view`，先比长度 | 0 / 0.1 µs | 161.9 / 187.0 ns |
| (b) 按名字排好的 vector + 二分 | 8.9 / 10.4 µs | 63.6 / 96.7 ns |
| (c) `unordered_map`（键是自有 string） | 2.3 / 2.3 µs | 16.1 / 18.4 ns |
| (c') `unordered_map<string_view>` | 2.3 / 2.5 µs | 16.1 / 19.4 ns |
| (d) 手写桶数组（连续条目 + 桶内拉链） | 1.3 / 1.4 µs | 11.2 / 13.5 ns |

微基准没有落成 `benchmarks/` 的一条：它量的是解析资产时建一次的表，长期没有第二个人会盯它；这条改动
长期要看的读数就是端到端那条尺子（已经在 `benchmarks/` 里登记过）。

端到端：同一把尺子 `benchmarks/the_single_key_write_cost.py` 的 tracks-N 三档，80 样本/臂，
四种构建交替跑（每档 3-4 次取中位），同一台机、同一份 miku.pmx：

| 候选 | tracks-1 p50 | tracks-10 p50 | tracks-83 p50 | 斜率（83 − 1） |
| --- | --- | --- | --- | --- |
| (a) | 22.05 µs | 26.45 µs | 53.15 µs | 31.10 µs |
| (b) | 24.90 µs | 26.80 µs | 52.90 µs | 28.00 µs |
| (c) | 23.00 µs | 26.40 µs | 48.20 µs | 25.20 µs |
| (d) | 23.40 µs | 27.30 µs | 50.70 µs | 27.30 µs |

最终构建上的官方一跑（40 样本/臂；被量的 `build/mmdm_gui.exe` 的 sha 在读数文件头里）：
tracks-1 20.6 µs、tracks-10 25.5 µs、tracks-83 46.6 µs（冷/暖取小），
`ratio.tracks_83_over_1 = 2.262`。做之前同一条读数：tracks-1 21.8、tracks-83 53.9、2.47。
上面那张 A/B 表在基线 fd315455 上量；收尾 rebase 到 67adde76（两次之间主干动的是画面那一族，
不碰写门），官方一跑在两次基线上是同一档（tracks-83 47.7 → 46.6，比值 2.25 → 2.26）。

### 三，采纳 (c)

`BoneNames` 住在 `DeformSkeleton` 里（资产的一部分，一份 PMX 一张），`load_model_asset` 在
模型读完之后建一次；`DeformSkeleton::find` 先问它，没建过表的手搭骨架仍走老路。会话上**没有加任何一格**。

- 为什么不采纳 (d)：微基准里它比 (c) 快 30%，可这是一次删键 168 次 find 的事 —— 5 ns × 168 ≈ 0.8 µs，
  落在端到端 ±2 µs 的噪声里；三档 A/B 里它的 tracks-83（50.7）反而比 (c)（48.2）高。按“只看端到端”，
  它没有一处可判的赢。它的代价照票面交代清楚：条目连续存放，表一扩容所有引用与迭代器失效，所以只能
  构造期插、插完冻结；“冻结之后才安全”由“表随资产解析一次、之后只读”保证 —— 而这条今天由
  `shared_ptr<const ModelAsset>` 与注释承担，不是类型。既然 (c) 已经够，就不自造。
- 为什么不采纳 (b)：二分每次 63.6 ns，是 (c) 的 4 倍，端到端（52.9）也更差。
- 键为什么是自有 `std::string` 而不是票面的 `std::string_view`：(c) 与 (c') 的读数逐格相同（构造
  2.3 µs、查找 16.1 ns），而 view 会在 `ModelAsset` 被拷贝时指向旧字符串（资产是 `shared_ptr` 的，
  今天没人拷它，但这靠纪律而不是类型）。自有键把这条风险消掉，读数不动。

### 四，轨那张表：不采纳任何容器

一次删键固定 3 次轨表扫描，最坏 210 次比较、约 1-2 µs。要按骨号寻址就得有一张“骨号→轨”的表，而它
只能住在模型值里（`MotionValue::bone_tracks()` 是持久向量）：值是只读的，每写一次就要重建一次表
（83 次哈希约 1.3 µs），比重扫这 83 条轨还贵；要让它随一次写只改一条路径，那是改值的形状，属于票 29
那一刀，不是换容器。会话上不加格。

### 五，判据

`tests/test_429_a_bone_named_is_the_bone_numbered.{cpp,py}`（新标签 `BONENAMES` 进
`tests/instrument_self_report.py`）：仓库自带的模型上每根骨的名字找回它自己的号；一个不在骨架里的名字
两条路都说没有；两根骨共用一个名字时两条路仍交回同一个号（先来那根）；没有骨的骨架两条路都说没有。

改坏 → 红（`BoneNames::build` 里把 `i` 写成 `i + 1`）：

    FAIL: test_the_two_roads_answer_the_same_bone
    AssertionError: 4 != 0 : case 'the-model-this-repository-ships': the built table and the walk over
    the bones answered 4 name(s) differently
    FAIL: test_one_name_two_bones_names_the_first_on_both_roads
    AssertionError: 2 != 1 : two bones share one name, so exactly one of them cannot answer to it: 2 could not
    Ran 5 tests in 0.281s
    FAILED (failures=3)

改回 → 绿：`Ran 5 tests in 0.092s` / `OK`。

### 六，收货

`mise run build`、`mise run test --tier fast`（1493 passed / 0 failed，提交 c9c83518，收尾 rebase 到
d6157823 之后重跑）、`mise run test --tier self-test`（402 passed）、`mise run lint` 全绿。提交一行：
`core: a bone's name answers with its own number from a table the asset builds once`。

### 七，留给票 29 的

斜率已经从 31 µs 降到 25 µs；剩下的 25 µs 几乎全是 `MotionSampler::sample()` 为了一根骨把 83 条轨
每条都算一遍。一次临时构建里把那一趟关掉（已还原），tracks-83 的斜率从约 25 µs 掉到约 0 —— 名字表
已经不在这条斜率上了。`ratio.tracks_83_over_1 = 2.25` 还够不到票 29 的 1.3×，差的正是这一趟采样。
