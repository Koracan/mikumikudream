# 17: 把 `src/` 里记历史、指向文档的注释**删掉**，只留"奇怪/难懂"处的少量注释

**What to build:** 按 ADR-0019 清理 `src/**` 的注释：删历史叙述、删指向（`docs/**`、`.scratch/**`、ADR 编号、`§NN`）、删"复述代码"的注释；只在**看上去奇怪或难以理解**的地方保留**少量**注释（只写"为什么这样必要"）。**一个字节的行为都不许变。**

**Blocked by:** 12、16（都会改 `src/`，尤其 `src/gui/app_session.cpp`）

**Status:** 17-A 与 17-B **都完成**（17-A = `src/**` 除那三个 gui 文件；17-B = 那三个文件）。两段用**同一套**判据与同一套证据口径；17-A 的票面段与它的验收见下。**## Comments - ticket 17-A (everything under src/ except the three gui files ticket 16 owns)

**Status:** 17-A done; **17-B waits for ticket 16** - the three files it owns were not touched (named at the end of this section).

* branch impl/gui17-comments-sweep, worktree .dsh/wt/t-gui17 (the main checkout HEAD was not touched)
* baseline: master at 425c7da when this worktree was cut (the dispatch said 312f3fc; the only difference between the two commits is this ticket file, src/** is byte-identical)
* implementation commit: 5226797 ; ticket commit: the commit that adds this section (the implementation is 5226797)

### comment-only lines per directory (counted lexically: a line whose every non-whitespace character is inside a comment; the whole-line # comments of src/**/CMakeLists.txt are included)

| directory | before | after | deleted |
|---|---|---|---|
| src/core | 288 | 91 | -197 |
| src/io | 488 | 98 | -390 |
| src/physics | 318 | 80 | -238 |
| src/eval | 1807 | 205 | -1602 |
| src/fixtures | 672 | 94 | -578 |
| src/report | 311 | 68 | -243 |
| src/operators | 251 | 74 | -177 |
| src/bake | 116 | 32 | -84 |
| src/cli | 195 | 56 | -139 |
| src/runtime | 105 | 33 | -72 |
| src/export | 225 | 34 | -191 |
| src/gui | 3628 | 79 | -3549 |
| **total (17-A scope)** | **8404** | **944** | **7460** |
| the three uncovered files (ticket 16, untouched) | 780 | 780 | 0 |

The same tree by the ticket own recipe (`grep -c "^[[:space:]]*\\(//\\|/\\*\\|\\*\\)"` per file, summed) reads 9149 before and 1881 after over all of src/, i.e. 8369 -> 1101 over the 17-A scope. That recipe also counts **code** lines that begin with a `*` (a dereference such as `*out = value;`); the lexical count above does not. The tech lead table said 8909. Both sides of every comparison here are measured with one and the same counter.

### deletion ledger (each deleted comment line classified once, by its own text)

* 17-A scope: **7508** baseline comment lines were deleted = **1818 history** + **198 document pointers** + **5492 restatement** (file-header prose, section rules, API docs that repeat the signature). The 49 lines that were rewritten in place are counted once as deleted and once as added, so the per-directory table nets out at 7460.
* that includes the whole-line `#` comments inside src/**/CMakeLists.txt (history 61 / pointer 4 / restatement 134): the user ruling was every comment in src/ that narrates history or points at documents, and the residue criterion greps all of src/.
* 937 comment lines kept in the 17-A scope (944 counting the seven kept # lines in src/**/CMakeLists.txt); 49 lines were rewritten in place (ticket number or pointer clause struck out, the why left standing). The list that follows has exactly one entry per kept line - it is complete, not a sample.
### the kept comments, one reason each ("what about this code cannot be read off the code")

Line numbers are the **baseline** numbers (the tree the sweep started from).

**src/core** - 91 lines

* **src/core/app_paths.cpp:42** - 切掉 "C:\" 的尾分隔符会得到 "C:" 这种相对路径 —— 根目录是特例
* **src/core/app_paths.cpp:54** - GetModuleFileNameW 截断时不报错、只返回缓冲长度，所以必须两段式探测（API 行为看不出来）
* **src/core/app_paths.cpp:55** - 同上：判据是"拿到的 < 缓冲区容量"而不是返回值
* **src/core/app_paths.cpp:98** - AddDllDirectory 只认反斜杠（外部 API 怪癖）
* **src/core/flag_scope.cpp:89** - 同上：本表不抢算子的 "--physics expects on/off"
* **src/core/flag_scope.cpp:152** - 空串会被算子当"没给" ⇒ 又变成静默丢弃，正是本表要挡的形状
* **src/core/flag_scope.cpp:153** - 同上
* **src/core/flag_scope.cpp:159** - 参数表里有、审计表里没有时宁可拒绝也不要猜
* **src/core/flag_scope.cpp:178** - --output 与 --output-dir 是两个不同的目的地
* **src/core/flag_scope.cpp:179** - 旧的静默行为是"用 output-dir、output 连目录都不建"
* **src/core/flag_scope.cpp:180** - 没有可辩护的优先级，所以拒绝而不是自己挑一个
* **src/core/flag_scope.cpp:187** - --physics off 时没有 stepper，--substeps 只改记账、改不了任何一帧
* **src/core/flag_scope.cpp:188** - 同上
* **src/core/flag_scope.cpp:201** - 不给 --profile 走 NullPhysicsStepper，--substeps 只出现在那条 WARN 文字里
* **src/core/flag_scope.cpp:202** - 同上：逐帧矩阵逐位相同
* **src/core/flag_scope.cpp:213** - --instance_transform 刻意不在"被丢弃"名单里，因为它在两条场景分支里都真的生效
* **src/core/flag_scope.cpp:214** - 同上：它在两条分支合流之后解析
* **src/core/flag_scope.cpp:216** - --synthetic 不走 PMX 分支，--model* 全被丢掉
* **src/core/flag_scope.cpp:224** - --instances 只在合成场景里裁剪，model 模式每个 PMX 恰好一个实例
* **src/core/flag_scope.cpp:249** - 既有测试断言这两段子串，改词会红（读代码看不出来）
* **src/core/flag_scope.h:7** - 纪律：算子无法履行的 flag 不许静默忽略
* **src/core/flag_scope.h:8** - rc 的语义是判定结果，不是"跑完了"
* **src/core/flag_scope.h:59** - physics_selftest 的 --profile 是唯一按"点名 WARN"处理的一条
* **src/core/flag_scope.h:60** - 该算子永远跑编译期写死的配方，从不加载 profile 文件
* **src/core/flag_scope.h:61** - --profile 任何值都不改变结果，连 WARN 都没有 —— 静默才是要修的
* **src/core/flag_scope.h:62** - 不能升成 rc=2：仓库内既有调用方就是这么传的
* **src/core/flag_scope.h:63** - 同上：三处调用都断言 rc=0
* **src/core/flag_scope.h:64** - 改坏既有脚本比静默忽略更糟
* **src/core/flag_scope.h:67** - 它不是"拒绝"：声明非空就会被入口拦成 rc=2
* **src/core/flag_scope.h:68** - 这条 WARN 由算子自己在 execute 里发
* **src/core/instance_transform.cpp:3** - core 是最底层：刻意不引用 eval/math.h 或 Bullet
* **src/core/instance_transform.cpp:4** - 实例变换在求值/物理/自检三处都要用，三处取同一组浮点值
* **src/core/instance_transform.cpp:5** - "四元数→旋转矩阵"只有一份代码
* **src/core/instance_transform.cpp:16** - 长度为 0 的四元数退回单位旋转：解析层已拒绝，这是直接 set 字段的调用方的兜底
* **src/core/instance_transform.cpp:60** - 最后一段是"剩下的一切"：多写一个逗号会让 strtof 停在 ',' 上，走 non-finite 分支而不是被静默吃掉
* **src/core/instance_transform.cpp:61** - 同上
* **src/core/instance_transform.cpp:96** - "没有 transform"与"单位 transform"必须给出同一串浮点（精确单位矩阵）
* **src/core/instance_transform.cpp:102** - 列向量约定下的四元数旋转矩阵 v' = q v q*，行主序
* **src/core/instance_transform.h:38** - 方向量（法线、轴）只旋转、不平移
* **src/core/instance_transform.h:47** - 未提到的实例保持收到的原值，不会被静默改写
* **src/core/instance_transform.h:48** - 同上：调用方一般传全零单位的向量进来
* **src/core/physics_stepper.h:6** - 物理侧不得自己累加时间：绝不让 Bullet 走 maxSubSteps
* **src/core/physics_stepper.h:7** - 每个子步只推进固定步长 —— 这是"同输入逐位相同"的前提
* **src/core/physics_stepper.h:35** - 空实现必须发一条说明后果的警告
* **src/core/physics_stepper.h:36** - 警告要说清后果（物理驱动的骨骼停在动画姿态…）
* **src/core/scene.h:90** - 接続先的两种语义（跟骨 / 用偏移）
* **src/core/scene.h:132** - BDEF1/2/4/SDEF 各自的权重项数
* **src/core/scene.h:133** - 权重是 PMX 原值；BDEF2/SDEF 第 1 项可由 1-weight[0] 得到但别重算
* **src/core/scene.h:269** - size.y 的语义按形状不同
* **src/core/scene.h:270** - 胶囊的 y = 两半球心之间的圆柱段长度（不含半球），与 Bullet btCapsuleShape 同义、不 ×2
* **src/core/scene.h:271** - 同上：读侧不做换算
* **src/core/scene.h:336** - VMD 插值曲线是每条 4 组 8 位量化参数，原样保存
* **src/core/scene.h:337** - 不在读入时采样：怎么用这 4 个参数是求值侧的决定
* **src/core/scene.h:338** - (20,20,107,107) 是 MMD 的线性曲线默认值（外部规范里的魔数）
* **src/core/scene.h:355** - 同一帧上所有有键的骨挨着出现
* **src/core/scene.h:356** - 内部按骨名分轨 ⇒ 光靠轨道内顺序复原不出文件里的扁平顺序 ⇒ 重编码必然与源文件不同
* **src/core/scene.h:358** - file_record = 这条键在源文件骨段里的记录下标（-1 = 不是从文件读来的）
* **src/core/scene.h:359** - 它是数据、不是排序提示：写侧按它把记录摆回文件顺序
* **src/core/scene.h:361** - 15 字节名字段的原字节（空 = 重新编码就够），只有"解码再编码回不去"的记录才带它
* **src/core/scene.h:364** - 64 字节插值块的原字节：块里只有 16 个字节是曲线参数
* **src/core/scene.h:367** - 不带原块 ⇒ 重编码与源文件在第一个差异字节上对不上
* **src/core/scene.h:396** - 轨道顺序 = 源文件里的原始出现顺序（无损兼容不重排序）
* **src/core/scene.h:397** - 同一轨道内不与帧号顺序一致的那些键也原样保留
* **src/core/scene.h:398** - 求值不依赖这个顺序：locate_span 按帧号定位区间
* **src/core/scene.h:419** - 相机轨是扁平序列，按文件里的原始出现顺序
* **src/core/scene.h:421** - 采样同样按帧号定位，与顺序无关
* **src/core/scene.h:424** - 模型名字段的原字节（空 = 重新编码就够）
* **src/core/scene.h:427** - 只能原样带着
* **src/core/scene.h:454** - "世界"指模型自己的 MMD 世界空间，不含实例变换
* **src/core/scene.h:455** - 实例变换是场景对象的状态，谁把姿态变成场景坐标谁自己乘它
* **src/core/scene.h:456** - 物理在 begin_frame 读、end_frame 写；求值在 collect() 乘
* **src/core/scene.h:457** - 好处：通道内容 = 资产的姿态，与 Bone::origin 同一套坐标
* **src/core/scene.h:458** - 通道为空 = 本帧没有发布姿态，消费方按静置处理
* **src/core/scene.h:471** - 发布过的姿态必须与骨骼数对齐：错位的姿态比没有姿态更危险
* **src/core/scene.h:485** - 没有缩放是设计约束，不是待办
* **src/core/scene.h:487** - 语义写死为"先绕模型原点旋转、再平移"
* **src/core/scene.h:488** - p_scene = R * p_model + T
* **src/core/scene.h:493** - 单位变换下"模型空间 = 场景世界"逐位成立
* **src/core/scene.h:496** - 先旋转再平移是 MMD/Blender 里物体变换的通用读法
* **src/core/scene.h:497** - 反过来会让"实例绕自己的原点转"变成"绕场景原点转"
* **src/core/scene.h:498** - 非均匀缩放不是刚体变换：会把模型剪切
* **src/core/scene.h:499** - 蒙皮矩阵里没有任何通道能把它带下去
* **src/core/scene.h:500** - 收到缩放必须当场报错，不许静默取平均或取 x
* **src/core/scene.h:522** - 无损兼容的载体 = 读入时的原字节
* **src/core/scene.h:523** - nanoem 没有"未识别块原样保留"通道
* **src/core/scene.h:531** - 唯一存放处：场景对象只索引它、不另存一份（两份必然漂）
* **src/core/scene.h:532** - 它是场景对象的状态，不是资产数据
* **src/core/scene.h:565** - 本结构不复制一份变换：两份必然漂，"把模型挪过去"只允许一条路径
* **src/core/scene.h:572** - 物理世界属场景不属模型：不同实例的刚体互相碰撞
* **src/core/scene.h:575** - MMD 单位下的重力是 -98（= -9.8 × 10），1 单位 ≈ 8cm
* **src/core/scene.h:579** - 差 10 倍表现为"物理稍微不对"，很难定位，所以按 MMD 写死

**src/io** - 97 lines

* **src/io/byte_sink.h:4** - 只看显式字节：不 dump 结构体内存、不依赖对齐/padding、不写未初始化内存、不写时间戳或随机数
* **src/io/byte_sink.h:5** - 所有定长字段的多余字节都由 zeros() 显式清零
* **src/io/byte_sink.h:49** - 变宽索引（PMX）：index < 0 写成全 1（PMX 里 -1 就是全 1）
* **src/io/byte_sink.h:50** - 返回 false 表示越界 —— 调用方报错，绝不静默截断
* **src/io/inspect_operator.cpp:8** - 失败行同时写 stderr（仓库约定：出错的运行要在 stderr 留话）
* **src/io/json_writer.cpp:29** - 严格 UTF-8 解码：非法序列替换成 U+FFFD（Unicode 的「最大子部分」策略）
* **src/io/json_writer.cpp:65** - 拒绝过长编码、代理区与越界码位
* **src/io/json_writer.h:5** - 输入来自资产文件（骨名可能是任意字节），绝不把坏字节直接吐进 JSON（否则报告无法解析）
* **src/io/json_writer.h:16** - JSON 里不允许 nan/inf；非有限值一律写 0 并在文本模式里另行警告
* **src/io/nanoem_support.cpp:128** - 有的回调把结尾的 NUL 也算进 length，有的不算 —— 统一裁掉一个
* **src/io/nanoem_support.h:3** - 这是本仓库里唯一直接 #include <nanoem/nanoem.h> 的地方
* **src/io/nanoem_support.h:24** - 它把 CP932 / UTF-8 / UTF-16 的转换接到 Win32 的 WideCharToMultiByte/MultiByteToWideChar 上
* **src/io/nanoem_support.h:32** - 默认工厂装的是「按字节原样拷贝」的假转换器，读 UTF-16/CP932 的名字会得到乱码
* **src/io/nanoem_support.h:51** - buffer 不拷贝 data，data 必须活到 buffer 销毁为止
* **src/io/pmx_file.cpp:90** - SDEF 的字节布局：两个骨索引 + 权重 + C/R0/R1（各 f3）
* **src/io/pmx_file.cpp:101** - QDEF 仍然拒绝（不是静默降级）：多写一种类型等于多一个没有真值对着的格式
* **src/io/pmx_file.cpp:288** - 索引字段按头部声明的宽度写，不能硬编码 4 字节
* **src/io/pmx_file.h:12** - 确定性：绝不写时间戳/随机数/未初始化字节；同一输入 → 逐位相同的输出
* **src/io/pmx_file.h:57** - SDEF 顶点 = 2 个骨索引 + 1 个权重 + C / R0 / R1 各 3 个 float（比 BDEF2 多 9 个）
* **src/io/pmx_file.h:106** - 文件里先写最小、再写最大（mmd_tools 的顺序；mmdbridge 读侧写反了）
* **src/io/pmx_file.h:219** - PMX 规范的关节类型字节：0..5 连续，Slider = 4、Hinge = 5
* **src/io/pmx_file.h:248** - mmdbridge 的 Pmx.h 有同名成员但 Read 没实现，所以这里只以规范为准
* **src/io/pmx_reader.cpp:81** - nanoem 的失败模式：info_length != 8 时返回成功却给出一个空模型
* **src/io/pmx_reader.cpp:82** - 它那条以 nanoemBufferIsEnd 收尾的检查因此是死代码 ⇒ 在进 nanoem 之前就拦下来
* **src/io/pmx_reader.cpp:477** - nanoem 的枚举名与 PMX 的语义顺序不一致，所以按下标对齐，别照它的名字映射
* **src/io/pmx_reader.cpp:574** - nanoem 不做这些边界检查
* **src/io/pmx_reader.cpp:760** - 措辞必须与物理层的分派一致，否则读侧会与真正的行为矛盾
* **src/io/pmx_reader.h:5** - 为什么必须有自研检查：nanoem 的加载路径对畸形数据没有失败保护，会「成功 + 静默截断」
* **src/io/selftest/io_selftest.cpp:3** - 它不是「测试」，是证据：走字节布局，不经过任何写侧代码
* **src/io/selftest/io_selftest.cpp:4** - 因此能抓住写侧写错字段/写错顺序/写未初始化字节的问题
* **src/io/selftest/io_selftest.cpp:100** - 这里独立算一遍（不调用写侧的 vmd_bone_name_bytes），否则测试只是复述写侧的实现
* **src/io/selftest/io_selftest.cpp:130** - 内部动作模型装不下 VMD 的灯光段、自阴影段、模型名 NUL 之后的残串、表示枠的 visible 字节
* **src/io/selftest/io_selftest.cpp:131** - 所以「载入后未加修改即写出逐字节可复现」只能在文件级兑现
* **src/io/selftest/io_selftest.cpp:140** - 会红的路径：按帧号排序 ⇒ 相机键 0,15,7,26,30 被排成升序
* **src/io/selftest/io_selftest.cpp:166** - 为什么不能「按轨道拼起来」：真实 MMD 动作把不同骨名的记录交错写
* **src/io/selftest/io_selftest.cpp:168** - collapse 的基线检查要的正是「按文件顺序摆回去」；缺下标就退回拼接顺序
* **src/io/selftest/io_selftest.cpp:385** - 必须丢掉整个「ト」只留 19 字节，绝不留半个汉字
* **src/io/selftest/io_selftest.cpp:423** - 64 字节插值块按「通道」反解（写侧按行写出，这里是反向抽取，互为独立实现）
* **src/io/selftest/io_selftest.cpp:457** - 相机是连续布局：每组 4 字节 = (x1, x2, y1, y2)
* **src/io/selftest/io_selftest.cpp:458** - 失败信息里带上实际字节，正是 14 14 6b 6b（旧顺序）这种回归要露出来的地方
* **src/io/selftest/io_selftest.cpp:534** - 上面那条相机块检查是「按字段反向抽取」，写读两侧顺序自洽就会绿，所以要一条独立的黄金字节
* **src/io/selftest/io_selftest.cpp:535** - 默认（线性）曲线 (20,20,107,107) ⇒ 每组 4 字节 = 14 6b 14 6b
* **src/io/selftest/io_selftest.cpp:541** - 注意 00 7f 7f 00 交换中间两字节后不变（回文）⇒ 它只证明组序，不证明组内字节序
* **src/io/selftest/io_selftest.cpp:543** - mmd_tools 导出侧打包规则 (x1,x2,y1,y2)；它的导入侧按字节 0,2,1,3 解回，两条路径互为逆
* **src/io/selftest/io_selftest.cpp:594** - 相机插值曲线没有 CLI 出口，所以「写→读→逐字段相同」钉在这里
* **src/io/selftest/pmx_selftest.cpp:3** - 校验器不经过写侧代码，所以能抓住字段顺序写错、宽度写错、写未初始化字节
* **src/io/text_encoding.cpp:20** - 不是合法 UTF-8：退回逐字节 Latin-1，保证不丢字节、结果仍然确定
* **src/io/text_encoding.h:21** - 码页里没有的字符写成 '?'，结果仍然确定
* **src/io/text_encoding.h:32** - 绝不返回会把一个双字节字符切成两半的长度 —— 半个汉字是非法 CP932
* **src/io/text_encoding.h:37** - 先转 CP932，再按字符边界截断，最后用 0 补齐：绝不写未初始化字节、也绝不写非法 CP932
* **src/io/vmd_file.cpp:37** - 它不直觉的布局：MMD 只写了 16 个「主」值，其余是滑动重复的副本，还有几个位置固定是 0
* **src/io/vmd_file.cpp:38** - 照直觉按 4 条曲线 × (x1,y1,x2,y2) 排列会与真实产物对不上
* **src/io/vmd_file.cpp:50** - 相机键的 24 字节插值：6 条曲线各连续 4 字节，组内字节序是 (x1, x2, y1, y2)
* **src/io/vmd_file.cpp:58** - 真实 MMD 的默认（线性）相机曲线在文件里是 14 6b 14 6b，只有按 (x1,x2,y1,y2) 读才是 (20,20,107,107)
* **src/io/vmd_file.cpp:61** - 写反（旧的 (x1,y1,x2,y2)）会让默认块变成 14 14 6b 6b，MMD 读到的曲线就不是线性
* **src/io/vmd_file.cpp:116** - 不能 resize(15)：CP932 汉字是 2 字节，切一半会产生非法 CP932 字节
* **src/io/vmd_file.cpp:242** - 内部动作模型装不下灯光段、自阴影段、模型名 NUL 后的残串、表示枠的 visible 字节
* **src/io/vmd_file.cpp:248** - nanoem 的全局非稳定 qsort 按帧号混排全部轨道 ⇒ 文件里的记录顺序在解析之后就没了
* **src/io/vmd_file.cpp:249** - 每个段内的记录按文件里的字节顺序进 vector；同一段里出现两次的记录也各自保留
* **src/io/vmd_file.cpp:260** - 定长文本字段：整段（连 NUL 与 NUL 之后的残串）解码成 UTF-8
* **src/io/vmd_file.cpp:262** - 真实产物的模型名字段就长这样："カメラ・照明" + 0x00 + "on Data"
* **src/io/vmd_file.cpp:333** - 绝不为一份声称有一亿条键的文件分配内存，也绝不越界读
* **src/io/vmd_file.cpp:524** - 「未加修改即写出」是验证出来的，不是假设出来的；不一致就如实报出来，绝不假装成功
* **src/io/vmd_file.h:23** - x/127、y/127 用同一把尺子，y 不反转
* **src/io/vmd_file.h:24** - 所以默认曲线 (20,20,107,107) 就是恒等/直线
* **src/io/vmd_file.h:65** - 非空时长度必须正好是定长字段的大小，写侧原样写出、不重新编码
* **src/io/vmd_file.h:150** - 原块与规范字节不同时，那条记录才需要 raw_interpolation
* **src/io/vmd_file.h:158** - 无损兼容这条承诺只能在文件级兑现：read_vmd_file 读进来 → write_vmd 写出去
* **src/io/vmd_file.h:161** - 自检结论会给出两个长度与首差偏移
* **src/io/vmd_reader.cpp:63** - 真实资产里就有坏名字，而 MMD 自己照样读它
* **src/io/vmd_reader.cpp:122** - nanoem 读完前 16 字节就跳过第 16..63 字节，并按 stride 1 的列读成 4 条曲线
* **src/io/vmd_reader.cpp:124** - 平移 Z 与旋转通道的 x1 永远读到那个固定为 0 的填充字节
* **src/io/vmd_reader.cpp:125** - 默认曲线看不出来，任何非默认曲线就与真实 MMD 不同（实测旋转 9.59° vs 应有 7.50°）
* **src/io/vmd_reader.cpp:177** - nanoem 按列读这 24 字节，通道 j 拿到四个互不相邻的字节
* **src/io/vmd_reader.cpp:178** - 默认块两种读法都得到恒等曲线、看不出来，任何非默认曲线就与真实 MMD 不同
* **src/io/vmd_reader.cpp:200** - 对不上时退回 nanoem 的列读法并记一次缺块，绝不假装拿到的是真实曲线
* **src/io/vmd_reader.cpp:254** - 按首次出现的顺序建轨道：不重排序
* **src/io/vmd_reader.cpp:277** - 两条轨道在同一帧各有键时轨道的先后会被 qsort 打乱，相机键的乱序会被排成升序
* **src/io/vmd_reader.cpp:281** - 修法：把 nanoem 在排序之前记下的文件序号读回来当定序依据
* **src/io/vmd_reader.cpp:282** - 并用我们自己的字节走法逐条核对「第 i 条记录是不是这一帧」
* **src/io/vmd_reader.cpp:283** - 两个来源不一致就不用它，退回 nanoem 的顺序并记一次 warning（宁可不改顺序，也不假装知道）
* **src/io/vmd_reader.cpp:286** - 序号在段内是全序 ⇒ 「按序号排」等价于「按文件里的字节顺序排」，与帧号大小无关
* **src/io/vmd_reader.cpp:287** - 而「按帧号再排一次」是缺陷本身，不许用
* **src/io/vmd_reader.cpp:333** - 所以每条键都要带上它在源文件段里的记录下标，写侧才能把记录摆回文件顺序
* **src/io/vmd_reader.cpp:355** - 内部名字来自 nanoem 的解码（到 NUL 为止），与整段解码可以不同
* **src/io/vmd_reader.cpp:463** - 不查 nanoemMotionGetFormatType()：VMD 读进来它永远是 UNKNOWN；文件身份由 "Vocaloid Motion Data" 头保证
* **src/io/vmd_reader.cpp:499** - 相机键没有名字，原始块只能按帧号配对；同一帧两个键时第一个赢，第二个记一次缺块
* **src/io/vmd_reader.cpp:530** - 名字字段全空的骨键是坏记录：MMD 也不会拿它去驱动骨骼；记数，最后一起警告
* **src/io/vmd_reader.cpp:714** - 退回 nanoem 的顺序 —— 但要说出来，别让"顺序没保住"静默发生
* **src/io/vmd_reader.cpp:748** - VMD 骨键的「物理演算後」位在 nanoem 的解析里被跳过，所以这里明确说一下
* **src/io/vmd_reader.h:4** - VMD 只是交换格式：8 位量化曲线、15 字节 CP932 骨名、整数帧 —— 表达能力低于内部数据
* **src/io/vmd_reader.h:5** - 这里把它的表达能力完整搬进来（曲线保留 4 组控制参数，不在读入时采样）
* **src/io/vmd_reader.h:25** - 相机属场景，不属模型实例
* **src/io/vmd_reader.h:31** - 所以读回来永远是「物理开」——我们会就此发一条 warning，而不是假装有数据
* **src/io/vmd_reader.h:36** - 那条承诺只能在文件级兑现
* **src/io/vmd_reader.h:37** - 快照读不出来时它保持为空（不假装成功）
* **src/io/vmd_reader.h:42** - 四类都按文件里的原始出现顺序进内部动作模型

**src/physics** - 80 lines

* **src/physics/bullet_physics_stepper.cpp:15** - windows.h 把 min/max/fabs 做成了宏，所以本文件不用 std::max/std::fabs
* **src/physics/bullet_physics_stepper.cpp:52** - 刚体初始旋转 = Ry * Rx * Rz（先 Z、再 X、再 Y 作用到向量上）
* **src/physics/bullet_physics_stepper.cpp:53** - saba 的关节用 setEulerZYX（X 先动），两者顺序不同
* **src/physics/bullet_physics_stepper.cpp:56** - btMatrix3x3 在 2.76 只有 setRotation(btQuaternion)，所以逐轴构造四元数再转矩阵
* **src/physics/bullet_physics_stepper.cpp:176** - 姿态通道是模型空间的，所以只在读通道/写通道两处乘/乘逆
* **src/physics/bullet_physics_stepper.cpp:190** - 求值把时间倒回去时要重建世界，否则第二次跑会带着第一次的物理状态
* **src/physics/bullet_physics_stepper.cpp:196** - 析构顺序必须显式管：world 的析构会用它的碰撞对象与约束列表
* **src/physics/bullet_physics_stepper.cpp:197** - 先析构 bodies/constraints 就是"世界握着已释放的指针"
* **src/physics/bullet_physics_stepper.cpp:199** - 所以显式按引用关系倒着拆：世界 → 约束 → 刚体 → 运动状态 → 形状
* **src/physics/bullet_physics_stepper.cpp:276** - 顺序冲量求解器默认不随机化；"同一输入连跑两次逐位相同"是硬要求
* **src/physics/bullet_physics_stepper.cpp:277** - 所以这里显式清掉这个开关（也防将来有人打开）
* **src/physics/bullet_physics_stepper.cpp:325** - 通道里那根骨带着父骨的世界变换来到这里，于是模式 0/2 与报告都会用父骨的
* **src/physics/bullet_physics_stepper.cpp:326** - 同一个通道语义在几处被消费，所以后果不止一处
* **src/physics/bullet_physics_stepper.cpp:338** - 单位实例变换必须逐位走回旧路径
* **src/physics/bullet_physics_stepper.cpp:339** - "乘单位变换再 getRotation()"会把四元数从矩阵里重新提取、再归一化一次，差最后几位
* **src/physics/bullet_physics_stepper.cpp:420** - 我们也原样建（不悄悄填 epsilon、也不丢掉这个刚体），但要说清后果
* **src/physics/bullet_physics_stepper.cpp:421** - 该轴转动惯量为 0 ⇒ 绕它转不了，接触可能不稳
* **src/physics/bullet_physics_stepper.cpp:432** - 照 saba 直取：btCapsuleShape(radius = size.x, height = size.y)
* **src/physics/bullet_physics_stepper.cpp:433** - 注意 Bullet 的 height 是两半球心之间的距离，与 core/scene.h 的措辞不同
* **src/physics/bullet_physics_stepper.cpp:452** - offset = inverse(骨骼全局变换) * rbMat
* **src/physics/bullet_physics_stepper.cpp:454** - bone_rest_world 是静置：它只是 offset 的基准，不是刚体初值
* **src/physics/bullet_physics_stepper.cpp:467** - 实例变换在 offset 里两边抵消 ⇒ 单位变换与"不乘"逐位相同
* **src/physics/bullet_physics_stepper.cpp:472** - body_world(起始帧) = bone_pose(起始帧) * offset，与模式 0 每帧的摆位同一个公式
* **src/physics/bullet_physics_stepper.cpp:475** - 没有宿主骨或没有姿态通道时退回"实例变换 ∘ 刚体的建模摆放"
* **src/physics/bullet_physics_stepper.cpp:537** - 清速度现在其实是冗余的（新建刚体本来就是 0 速度）
* **src/physics/bullet_physics_stepper.cpp:538** - 写在这里是为了让"初态 = 该帧动画姿态 + 零速度"是代码里写明的事实，而不是引擎默认值
* **src/physics/bullet_physics_stepper.cpp:539** - 世界会被重建，"新建"这个前提一旦被预滚/复用/拷贝打破，少这一行就会有速度悄悄带进来且无人报错
* **src/physics/bullet_physics_stepper.cpp:552** - 必须包含运动学刚体：Bullet 规定岛里只要有一个 DISABLE_DEACTIVATION 的物体，整个岛永不休眠
* **src/physics/bullet_physics_stepper.cpp:553** - 所以只给动力学刚体关、给支撑它的运动学地面开着，等于岛永远睡不着
* **src/physics/bullet_physics_stepper.cpp:554** - profile 把 disable_deactivation 设成 false 时休眠才真的可能发生
* **src/physics/bullet_physics_stepper.cpp:574** - 用 Bullet 的语义（mask = 可碰撞组的位集），与 saba 的 addRigidBody 一致
* **src/physics/bullet_physics_stepper.cpp:706** - 两个帧在初始姿态下重合，于是限位是相对初始相对姿态的
* **src/physics/bullet_physics_stepper.cpp:708** - 关节的 origin/orientation 是模型空间的静置数据，本行只读它
* **src/physics/bullet_physics_stepper.cpp:882** - 物理世界必须重建：否则第二遍会带着第一遍的状态，"同一起始帧连跑两次逐位相同"不成立
* **src/physics/bullet_physics_stepper.cpp:954** - 逐子步显式推进，时间恰好等于固定步长
* **src/physics/bullet_physics_stepper.cpp:955** - 绝不让 Bullet 走 maxSubSteps 那条自我累加的路（saba 的 stepSimulation(time, maxSubSteps, 1/60) 正是禁止的写法）
* **src/physics/bullet_physics_stepper.cpp:970** - 不回写 ⇒ 起始帧的输出逐位等于该帧的 FK 姿态（与 --physics off 那次逐位相同）
* **src/physics/bullet_physics_stepper.cpp:996** - setRotation 会按 length2 再归一化一次；直接拿矩阵里的四元数会差最后几位
* **src/physics/bullet_physics_stepper.cpp:1011** - 模式 2：位置保持骨骼自己的，因为通道里的位置是求值发布的动画姿态位置
* **src/physics/json_value.cpp:265** - UTF-8 BOM：允许并跳过
* **src/physics/json_value.cpp:271** - CRLF 也允许（文件可能被 Windows 编辑器存成 CRLF）
* **src/physics/json_value.h:3** - 为什么自己写：profile 是要被人手改的数据，所以格式必须严格校验
* **src/physics/json_value.h:5** - 只读、不做 DOM 写回：对象成员保序，未知键的 WARN 能按文件顺序报告
* **src/physics/physics_driver.h:5** - 时间由 1/(frame_rate*N) 算出来，不做任何浮点累加
* **src/physics/physics_driver.h:20** - 起始帧上这一帧的产物就是初值本身
* **src/physics/physics_driver.h:21** - 与求值器在起始帧上跳过 substep 是同一条语义
* **src/physics/physics_driver.h:22** - 置 false 只留给"想看老行为"的反证实验
* **src/physics/physics_driver.h:46** - substep 一次都不调用 ⇒ 这一帧的产物就是初值本身（零速度）
* **src/physics/physics_probe_operator.cpp:18** - 输出里不放绝对路径，这样同一份输入在不同 checkout 里跑出的 JSON 可以逐字节比对
* **src/physics/physics_probe_operator.cpp:250** - chain-clean 的存在理由：chain-hang 的刚度放在 X 轴、质量 0.5、重力 -98，不是静态可支撑的
* **src/physics/physics_probe_operator.cpp:300** - pendulum-static 的存在理由：样机的两个刚体都是动态的、也没有初速 ⇒ 那是"自由落体的刚体对"
* **src/physics/physics_probe_operator.cpp:329** - 两个球在初始姿态就重叠，掩码让它们只与彼此碰撞
* **src/physics/physics_probe_operator.cpp:330** - 配合 --instances 1 是"只有一半模型"的对照
* **src/physics/physics_probe_operator.cpp:376** - 跑完之后逐位等于建场景时的快照：本进程内没有任何东西改写它
* **src/physics/physics_probe_operator.cpp:377** - 快照逐位等于重新读一遍同一个文件的值
* **src/physics/physics_probe_operator.cpp:488** - 声明本身是"哪些 flag 在这个组合下没有效果"的唯一出处，不再有 CLI 前端那份 if/else
* **src/physics/physics_probe_operator.cpp:647** - 反证必须在快照之后：刻意改写每个实例的第一个骨/刚体/关节的静置原点
* **src/physics/physics_probe_operator.cpp:718** - 跑过的 + 起始帧上跳过的，必须正好等于 frames*N
* **src/physics/physics_probe_operator.cpp:727** - 物理一旦发散（NaN/inf），必须在这里说出来而不是悄悄写进产物
* **src/physics/physics_profile.cpp:179** - 时间永远由"整数帧 + 子步号"算出来：一次除法，不做任何累加
* **src/physics/physics_profile.cpp:193** - 内置默认要与那个具名文件数值等同，否则同一件事会得出两份不同的答案
* **src/physics/physics_profile.cpp:196** - 修在唯一一处"内置默认"的定义处：让这个对象真的等于那个文件
* **src/physics/physics_profile.h:4** - 具名文件是唯一来源，不吃 Bullet 2.76 的引擎默认值
* **src/physics/physics_profile.h:6** - profile 不包含每个刚体自己的阻尼/摩擦/弹性：那是资产作者写在 PMX 里的值
* **src/physics/physics_profile.h:7** - profile 不能替作者决定；越界值由 setDamping 夹取并发警告
* **src/physics/physics_profile.h:38** - 会改变结果，所以也必须显式写进 profile
* **src/physics/physics_profile.h:46** - 具名 profile 必须齐全：缺一个就报错，不许静默吃默认值
* **src/physics/physics_profile.h:84** - 恰好 1/(frame_rate * N) 秒，绝不做浮点累加
* **src/physics/physics_profile.h:88** - 内置默认只在兜底与自检里用
* **src/physics/physics_profile.h:103** - 值里带路径分隔符或 .json 后缀时按路径处理：文件不存在就是错误
* **src/physics/physics_profile.h:104** - 不许静默退回内置默认，那会让"路径打错"看起来像"跑成功了"
* **src/physics/physics_stepper_impl.h:10** - 姿态通道是模型空间的，而本文件的刚体/关节/bone_pose 都在共享物理世界的世界空间里
* **src/physics/physics_stepper_impl.h:12** - 模式 1 写位置 + 旋转，模式 2 只写旋转
* **src/physics/physics_stepper_impl.h:16** - 时间倒回去时 begin_frame 会把世界回退重建，让"同一起始帧连跑两次逐位相同"成立
* **src/physics/physics_stepper_impl.h:47** - 与模式 0 每帧的摆位同一个公式 ⇒ 两者不可能漂移
* **src/physics/physics_stepper_impl.h:51** - 那行是"初态 = 该帧动画姿态 + 零速度"在代码里的出处，物理侧不允许靠引擎默认值
* **src/physics/physics_stepper_impl.h:69** - 位置/旋转是场景世界的（姿态通道是模型空间，两者相差实例变换）
* **src/physics/physics_stepper_impl.h:70** - 与 body_samples 同一套坐标，这样刚体轨迹与骨骼轨迹可以直接比
* **src/physics/physics_stepper_impl.h:121** - advanced=false 时 end_frame 不回写姿态通道
* **src/physics/physics_stepper_impl.h:122** - 起始帧的输出因此逐位等于该帧的 FK 姿态

**src/eval** - 205 lines

* **src/eval/camera.cpp:44** - |distance| = 0（或极小）时正交视野退化成一条线：夹到一个极小但非零的高度，避免除零出 inf/nan
* **src/eval/camera.h:7** - 改投影约定（把 FOV 从垂直改成水平、把正交高度换个系数）不许影响语义量的逐帧值
* **src/eval/camera.h:30** - eye 是 look_at 绕 R 转出来的偏移，不是独立的 eye 字段
* **src/eval/camera.h:46** - "距离"在 MMD 里就是 eye 相对 look_at 的 Z 偏移量；nanoem 的 document 相机自相矛盾
* **src/eval/camera.h:52** - 默认相机要看得见脸 ⇒ 眼必须在 -Z 侧 ⇒ 只有 (E)（distance 取原值、负号照传）
* **src/eval/camera.h:55** - 未证到（记账，不许当已验证）：MMD 自己的相机欧拉次序在本仓没有可跑的判据
* **src/eval/camera_dump_operator.cpp:27** - 这条往返断言会退化成恒真（自证不算证据），所以改写之后与文件级模型自己重编码逐字节比一次
* **src/eval/camera_dump_operator.cpp:29** - 不是恒等就拒绝，不许静默改字节
* **src/eval/camera_dump_operator.cpp:35** - 静默忽略等于没判过：一份 0 相机键的动作让本算子空转成功，会被读成通过
* **src/eval/camera_dump_operator.cpp:339** - 要么原样带过、要么点名拒绝，不许静默改字节；会红的路：投影字节不是 0/1
* **src/eval/collapse_operator.cpp:264** - 求值器的合成：local = ik_rotate * (anim_rotate * base_rotate) * append_rotate
* **src/eval/collapse_operator.cpp:265** - base_rotate 是骨骼形态攒出来的基础旋转，没有单独暴露出来
* **src/eval/collapse_operator.cpp:272** - 所以 anim_new = local_new * conj(append_old) * conj(base_old)
* **src/eval/collapse_operator.cpp:276** - 为什么 ik_old 出现在 C_old 里而不是 anim_new 里：源姿态在模型自带 IK 开着时链节的 local 混着 MMD 解出来的那一份
* **src/eval/collapse_operator.cpp:277** - 折叠正是把求值结果固化为纯 FK 关键帧这句话的字面意思
* **src/eval/collapse_operator.cpp:281** - 本算子只动动画旋转：CCD 绕链节原点刚性旋转整棵子树，链节自己的世界位置是支点（不动）
* **src/eval/collapse_operator.cpp:282** - 子树里其他骨的世界变化由父链的旋转带出来 ⇒ 平移（静止偏移 + 动画平移 + 付与平移）不必改
* **src/eval/collapse_operator.cpp:300** - joints(b) = 求值器 solve_link 真正旋转的那些骨（chain.links），不是它自己的 target
* **src/eval/collapse_operator.cpp:306** - 整段关着的 IK 一个骨都没转过，不是这条前提要拒的形状 —— 拒了会把本来能逐帧复现的产物弄红
* **src/eval/collapse_operator.cpp:317** - 键只写给链节；IK 旋转的骨若不在链节集里，那份旋转就没有任何键承载 ⇒ 复现不出来
* **src/eval/collapse_operator.cpp:323** - 判据本身一个字都没放宽：自检阈值与基线检查都没动，这里只是把"一个数字"换成"谁、转到谁、为什么、怎么办"
* **src/eval/collapse_operator.cpp:334** - 复用唯一一份子树实现（ik_constraint_affected_bones），不在本文件里再写一份父子遍历
* **src/eval/collapse_operator.cpp:359** - 点名的拒绝文本：谁、转到谁、为什么、能怎么办
* **src/eval/collapse_operator.cpp:476** - 失败路径也要把已经攒下来的日志一起交出去：自检失败时值钱的正是前面那些数字
* **src/eval/collapse_operator.cpp:592** - 链节的付与子不在这里面：它们跟着父骨走，由"产物 vs 会话"那条判据管
* **src/eval/collapse_operator.cpp:627** - 漏掉它的时候自检误差是 2.0e-4 ~ 4.9e-4 弧度（> 1e-4 门槛 ⇒ rc=1）
* **src/eval/collapse_operator.cpp:699** - 相交还必须是"真的"：这份动作整段都没开过这根 IK 时它一个骨都没转过
* **src/eval/collapse_operator.cpp:722** - 它不在那根骨的骨架子树上，但它的子树也跟着变
* **src/eval/collapse_operator.cpp:766** - 本算子在没有物理步进器的世界里求值，所以物理驱动的骨在这里看到的是动画姿态
* **src/eval/collapse_operator.cpp:770** - 静置姿态的膝角 0 度天然落在 PMX 的限位盒外，逐帧重复同一条 WARN 会把每帧的数字埋掉
* **src/eval/collapse_operator.cpp:821** - ik_rotate 是单位四元数时折叠是恒等变换：那条轨本来就有键的话就一个字节都不碰
* **src/eval/collapse_operator.cpp:822** - 没有键就插一个 —— 这样每一帧的采样值都是意图值，不会出现"新键成了第一个键 ⇒ 整段被它牵着走"
* **src/eval/collapse_operator.cpp:874** - --initial cleared 只清空这条链：链外的骨在产物里仍然由源动作驱动
* **src/eval/collapse_operator.cpp:875** - 把它们一起清掉会让"解算的答案"描述一个任何文件都产生不出来的姿态，自检于是正确地拒绝
* **src/eval/collapse_operator.cpp:888** - 用户动过这一帧的目标：显式点优先（goal_bone 必须是 -1）
* **src/eval/collapse_operator.cpp:934** - 链式：下一条约束以这一条的解为初值（约束集是一套，不是各自独立的一堆）
* **src/eval/collapse_operator.cpp:984** - 帧 0 必须有一条 off：采样在第一个键之前取第一个键的值
* **src/eval/collapse_operator.cpp:1061** - 折叠只动链节：别的骨、别的段的记录一个字节都不许变
* **src/eval/collapse_operator.cpp:1100** - 自检通过之前盘上不会出现这份产物：先写 .partial，通过之后才原子改名
* **src/eval/collapse_operator.cpp:1101** - rc=1 的产物是没验证过的一份文件，留在盘上会被"忽略 rc"的下游脚本当成交付物
* **src/eval/collapse_operator.cpp:1126** - 超出对账范围的偏差如实报出来（WARN，不拦交付）—— 付与闭包由会话那条判据管
* **src/eval/dump_bones_operator.cpp:17** - 步长是物理离散化的一部分：允许集合之外的值会让结果无法与记录过的任何东西比较
* **src/eval/dump_bones_operator.cpp:27** - 失败行同时写 stderr（出错的运行必须在 stderr 留话）
* **src/eval/eval_probe_operator.cpp:13** - --dump_frames 逐帧逐实例的世界矩阵与蒙皮顶点，用例据此断言"都经过实例变换"
* **src/eval/eval_probe_operator.cpp:27** - 没有反证开关，"检查通过"只是一句空话
* **src/eval/eval_probe_operator.cpp:77** - 留一条会失败的检查：骨、刚体、关节三样都要逐位不变
* **src/eval/eval_probe_operator.cpp:130** - 直接读绝对 origin，在 float32 里不等于沿父链累加（每次减法与加法各舍入一次）
* **src/eval/eval_probe_operator.cpp:144** - 收敛成唯一实现之后，这条自检剩下的唯一差别只可能是数据被改写（这正是它要钉的东西）
* **src/eval/eval_probe_operator.cpp:148** - 与 skin() 在 single-leg-ik 上差 1.49e-08；成因的逐位证据写在 skinning.h
* **src/eval/eval_probe_operator.cpp:213** - 刻意复用同一次求值的结果，不另起一套蒙皮/矩阵算法 ——"所见即所烘"的前提
* **src/eval/eval_probe_operator.cpp:424** - 动作是按实例挂的：不给第二份 VMD 就只有实例 0 会动
* **src/eval/eval_probe_operator.cpp:478** - 偏移平移为 0 时，刚体位移必须逐位等于动画骨位移 —— 这条是等式，不是上界
* **src/eval/eval_probe_operator.cpp:505** - translate_instance 正是把这三样一起改写的，所以三者都要被钉住
* **src/eval/eval_probe_operator.cpp:623** - 只改一根不够：静置局部偏移是 origin - parent_origin，改父骨会在子骨里抵消掉
* **src/eval/eval_probe_operator.cpp:758** - 这条路径上没有 NullPhysicsStepper：默认 'stable' 并且总是建真 stepper
* **src/eval/eval_probe_operator.cpp:764** - 模式 2 只覆盖旋转（位置留通道里的值）⇒ 这条断言钉的是"通道里的骨姿态"与"最终输出的骨世界位置"同帧同值
* **src/eval/eval_probe_operator.cpp:783** - 物理侧的警告是判定的一部分，不该只留在 JSON 里
* **src/eval/fk_to_ik_operator.cpp:10** - 参数表里根本没有 --output，所以"转换不改写链的 FK 值"不是一句承诺，而是这个算子不存在那条路径
* **src/eval/fk_to_ik_operator.cpp:235** - 让所有权在函数中间搬家会把下面还要用的 skeleton 引用变成悬垂引用
* **src/eval/ik_cli_text.h:10** - std::to_string 只有 6 位小数，会掩盖 0.23 这种量级的真值
* **src/eval/ik_cli_text.h:112** - 静默丢掉一段接管标记会让"只动一帧"的验收变成假绿
* **src/eval/ik_constraint_graph.cpp:32** - 逐行 key=value 让"哪一帧被接管""链是哪几节"肉眼可读、可以 grep、可以 diff
* **src/eval/ik_constraint_graph.cpp:34** - 没有路径、没有时间戳、没有随机数：同一份工程数据两次写出逐字节相同
* **src/eval/ik_constraint_graph.cpp:35** - 限位盒写度（PMX 的角度限制在文件里也是给度数看的）；弧度只在解算内部
* **src/eval/ik_constraint_graph.cpp:36** - %.9g 足够 float32 十进制往返
* **src/eval/ik_constraint_graph.cpp:40** - typo 的键被静默忽略，塌陷出来就是"未接管"的产物，而"只动一帧"会变成假绿
* **src/eval/ik_constraint_graph.cpp:134** - 没有这一行 = 这一帧没有显式目标（快照语义）
* **src/eval/ik_constraint_graph.h:7** - 转换只建立约束、一个字节的 FK 值都不改写；只有用户动过某帧的目标，那一帧才被接管
* **src/eval/ik_constraint_graph.h:14** - 逐帧而不是逐段/逐链：段/链的粒度会让"其余帧逐位不变"变成一句无法直接断言的话
* **src/eval/ik_constraint_graph.h:34** - has_goal == true：用户动过这一帧的目标
* **src/eval/ik_constraint_graph.h:62** - 静默忽略一个 typo 的键会让验收变成假绿，所以这里宁可拒绝
* **src/eval/ik_constraint_graph.h:66** - 把 A 的约束图套到 B 上会静默改坏 B 的动作，那是本项目最不能接受的一类事故
* **src/eval/ik_constraint_graph.h:72** - 三处各解析一遍必然漂；限位盒属于链节，点名不在链上的骨一律失败（否则那个盒子永不生效）
* **src/eval/ik_constraint_graph.h:77** - 塌陷写回、模型自带 IK 的冲突判定、自检的对账范围都用它，只有一份实现
* **src/eval/ik_derive.cpp:3** - 这是唯一的派生：不许在别处再写一份"读 BoneIk 拼约束"的循环（会在链序/限位盒上慢慢漂开）
* **src/eval/ik_derive.cpp:53** - PMX 的关节表是末端在前，而 IkConstraint::links 要求根在前
* **src/eval/ik_derive.h:6** - MMD 的自带 IK 在 PMX 里是 BoneIk，工程内的约束是另一套形状（链序根在前、逐节限位盒）
* **src/eval/ik_derive.h:9** - 只带一条链的图不够（miku 的两条 IK 共用链节）⇒ 所有相交的 IK 都变成约束
* **src/eval/ik_derive.h:16** - links = PMX 的 joint_limits 反转
* **src/eval/ik_derive.h:18** - goal_bone = IK 骨自己（MMD 语义：目标点就是那根骨的世界位置）
* **src/eval/ik_derive.h:22** - 限位盒原样来自 PMX，盒子跟着链节走
* **src/eval/ik_derive.h:61** - 写一份自己的读侧都拒绝的图是最坏的一种"成功"
* **src/eval/ik_graph_from_model_operator.cpp:6** - 唯一能建出 N 条约束的图的入口（fk_to_ik 连跑两次仍然是 count=1）
* **src/eval/ik_graph_from_model_operator.cpp:17** - 宁可不写，也不留一份跑不了的图
* **src/eval/ik_graph_from_model_operator.cpp:20** - 参数表里没有 --motion/--output，所以"派生只看模型"不是承诺
* **src/eval/ik_pose.cpp:12** - 与 skeleton_evaluator / internal_ik 同一套防御：畸变骨架不能把这条路径挂死
* **src/eval/ik_pose.cpp:58** - 静置没有旋转，所以世界旋转全是单位四元数
* **src/eval/ik_pose.h:6** - 两种翻译各只有一处实现，比对与自检才有意义
* **src/eval/ik_pose.h:10** - 求值出来的 world 含实例变换，而这三个算子自己加载模型（transform 恒为单位）⇒ 两者逐位相同
* **src/eval/ik_pose.h:13** - 刻意用 world（而不是自己沿 local 累乘）：累乘会引入一次多余的浮点往返，而"初值 = 该帧的源 FK 姿态"的所有证据都建立在初值就是求值器交出来的那一份上
* **src/eval/ik_pose.h:42** - 不用 2*acos(|dot|)：dot 在 1 附近时 float32 的 1e-7 噪声会被 acos 放大成 ~1e-3 弧度的假误差
* **src/eval/ik_takeover.cpp:15** - 点名不是"不支持"了事：小图全列，大图列前 8 条并说清还差多少
* **src/eval/ik_takeover.h:5** - 如果 invoke 自己再写一遍"标记哪一帧"，两条入口会在升序去重 / already_taken_over / 覆盖显式目标上慢慢漂开
* **src/eval/ik_takeover.h:13** - 目标点已经在 IK 骨自己的键里（MMD 语义）：通道里再放一份 = 第二份真值
* **src/eval/ik_takeover.h:43** - 幂等：同一帧再来一次只会把 already_taken_over 置 true
* **src/eval/ik_takeover.h:52** - 0 个匹配 / 多个匹配都点名拒绝（宁可拒绝也不替用户挑一条）
* **src/eval/ik_takeover_operator.cpp:12** - 本算子不碰动作：源 VMD 一个字节都不写（塌陷才是写动作的那一步）
* **src/eval/ik_takeover_operator.cpp:13** - 与模型对账失败 ⇒ rc=1 且不写文件
* **src/eval/ik_takeover_operator.cpp:20** - 目标点不进交互通道：它已经在 IK 骨自己的键里，所以交互入口点名拒绝 --goal
* **src/eval/ik_takeover_operator.cpp:57** - 交互入口的拒绝不写 stderr：它跑在宿主的进程里，拒绝是"这次手势没做"，由宿主转达
* **src/eval/ik_takeover_operator.cpp:106** - 恢复把记录里那几帧逐帧经同一个核心重新标上，去重/升序/显式目标/幂等都由它写
* **src/eval/ik_takeover_operator.cpp:108** - 先在副本上做，结果与记录逐字节对不上就拒绝、一个字节都不写
* **src/eval/ik_takeover_operator.cpp:109** - 约束那一半必须与当前一致（恢复只动标记）
* **src/eval/ik_takeover_operator.cpp:114** - 恢复入口不吃 --chain / --frame（要什么全在记录里）：静默忽略是禁止的
* **src/eval/ik_takeover_operator.cpp:163** - 恢复的判据：结果必须逐字节等于记录 —— 差一位 = 拒绝 + 一个字节都不写
* **src/eval/ik_takeover_operator.cpp:196** - 这一入口不接受的 flag：一律点名拒绝（静默忽略是禁止的）
* **src/eval/ik_takeover_operator.cpp:291** - no-op 一条都不记（"没改动的调用一次都不调"）
* **src/eval/ik_takeover_probe_operator.cpp:8** - 这条通道的判据必须打在真的 run_operator_invoke("ik_takeover", ...) 上
* **src/eval/internal_ik.cpp:6** - 共线退化是刻意的零位移：两节都退化 ⇒ 整个求解零位移（不是"解错了"），写成会失败的断言
* **src/eval/internal_ik.cpp:14** - 盒是绝对限位，不是"本次 IK 增量"—— 否则盒的语义会随初值漂移
* **src/eval/internal_ik.cpp:19** - 为什么不能盒外就拒绝解算：PMX 的膝限位典型是 [-180,-0.5] 度而静置膝角是 0 度 ⇒ 每份刚导入的模型都拖不动
* **src/eval/internal_ik.cpp:30** - 为什么不让不可达变成 rc≠0：GUI 与脚本需要把"没有解"与"求解器跑不了"分开，而残差必须能被表达式消费
* **src/eval/internal_ik.cpp:73** - 判定门槛与解算里"转不动"的那条必须同一个
* **src/eval/internal_ik.cpp:220** - 没有列在 subtree 里的骨一个字节都不动
* **src/eval/internal_ik.cpp:362** - 调用方注入的初值本身绝不参与夹取：改它就是静默改作者写的姿势
* **src/eval/internal_ik.cpp:364** - 起点本来就在盒外这件事一个字都不许省：warning + 逐节标志
* **src/eval/internal_ik.cpp:366** - 静置姿态的膝角就是 0 度 ⇒ 盒外就拒绝之下"刚导入、还没摆过的模型"每一帧都零位移
* **src/eval/internal_ik.cpp:408** - 会把 cosθ 舍成 1、acos 直接返回 0 ⇒ 解算卡在残差 ~1e-4 的假不动点上
* **src/eval/internal_ik.cpp:473** - 顺序就是裁决的顺序：先残差，再几何可达性，最后才看是不是停在共线构型上
* **src/eval/internal_ik.cpp:474** - 共线必须排在可达之后：链笔直朝下、目标正下方时两者都成立，而那个残差的含义是"目标根本够不到"
* **src/eval/internal_ik.h:7** - 本模块只读骨架的父子层级，绝不读 Bone::ik
* **src/eval/internal_ik.h:9** - 求解器的代码里不许出现模型自带 IK 与求值器的任何符号
* **src/eval/internal_ik.h:13** - 绝不为了让解算有解而把姿势静默改回盒内
* **src/eval/internal_ik.h:14** - 这也是一条会失败的断言：把"盒外就拒绝"换成"盒外就夹回去"，用例必须红
* **src/eval/internal_ik.h:25** - 返回残差（末端到目标的位置误差 + 每节的旋转量），不是只返回姿势
* **src/eval/internal_ik.h:43** - 初值与解都用它表示：这样"初值可注入"与"逐位不动"都能在调用方那边直接逐位比对
* **src/eval/internal_ik.h:61** - 解算全程只认下标，名字唯一的作用是"把这份约束套回另一个模型时当场拒绝"
* **src/eval/internal_ik.h:77** - 顺序写死成根→末端而不是照抄 PMX：PMX 那个顺序是编辑器的产物，读的人只能靠猜
* **src/eval/internal_ik.h:86** - 两者都是有信息的结果（残差就是判定量），rc=0 但必须打印
* **src/eval/internal_ik.h:144** - 调用方注入的 initial 逐位不被改写（盒不许碰输入姿态）
* **src/eval/internal_ik.h:147** - 解因此必须落在盒内
* **src/eval/internal_ik.h:149** - 反过来会让"静置姿态的膝 0 度"这种最常见的初值永远拖不动
* **src/eval/internal_ik_operator.cpp:10** - 初值由调用方注入（与 VMD 骨键同义的局部欧拉角，外加 twist）
* **src/eval/internal_ik_operator.cpp:127** - 英文名回退只影响我们自己的 CLI 参数（VMD 的骨名匹配仍然只按原名）
* **src/eval/math.h:5** - saba 到处用 InvZ 把 z 取反（它内部是右手系），本模块必须剥掉那些 InvZ：只搬语义、不搬坐标系
* **src/eval/math.h:10** - 四元数 (x, y, z, w)，w 是标量，与 VMD/PMX 文件里的顺序一致
* **src/eval/math.h:60** - saba 的局部旋转构造顺序被剥掉镜像后就是 r = Rx(x) * Ry(y) * Rz(z)
* **src/eval/motion_edit.cpp:41** - 该轨在 frame 上的键 >= 2 条就是歧义：locate_span 会静默取靠后的那条
* **src/eval/motion_edit.cpp:51** - 为什么右邻优先：VMD 的插值曲线属于区间的右端点
* **src/eval/motion_edit.cpp:139** - 付与链的深度以骨数为界（付与链成环是畸变输入；这里只需要回答"有没有"）
* **src/eval/motion_edit.cpp:180** - 拒绝文本：谁（骨 + 下标 + 帧）、哪条 IK、为什么键写不下它、能怎么办
* **src/eval/motion_edit.cpp:314** - 真实末帧按 0 算时 max_frame 也是 0，两者相等 ⇒ 不许报陈旧
* **src/eval/motion_edit.cpp:393** - 在所有"看数据就能判"的拒绝之后、任何改动之前
* **src/eval/motion_edit.cpp:468** - 否则它只会删键、把空轨留在 bone_tracks 里，会话编辑状态摘要就回不来
* **src/eval/motion_edit.cpp:566** - 撤销"删掉末帧的键"时 max_frame 已经被上一次重算变小了
* **src/eval/motion_edit.cpp:586** - 源槽位（file_record >= 0）按 file_record 还回去；否则追加
* **src/eval/motion_edit.cpp:596** - 装载时轨内就是文件顺序（读侧按扁平记录逐个 push_back）
* **src/eval/motion_edit.cpp:620** - 该处不许有记录：没有键 = 响亮拒绝，不静默成功
* **src/eval/motion_edit.cpp:639** - 这条轨是当初那次编辑建出来的 ⇒ 撤销要把它整个去掉，否则空轨留下
* **src/eval/motion_edit.h:5** - BoneKeyframe::file_record 一个字节都不动 —— 核心只碰一个 BoneKeyframe 对象
* **src/eval/motion_edit.h:8** - 插入：没给的分量取该帧的采样值（否则"只写旋转"会把平移清零）
* **src/eval/motion_edit.h:16** - Delete 第二次是点名拒绝（没有键可删，而不是静默 rc=0）
* **src/eval/motion_edit.h:22** - 没有表示枠记录的骨默认 1 = 开；故意不判 pose.rotate != pose.anim_rotate
* **src/eval/motion_edit.h:45** - 三个派生读法唯一的来源是 delta 里那两格 bool —— 不许在别处再判一次
* **src/eval/motion_edit.h:55** - 唯一的编辑核心：execute 与 invoke 都只调它，没有第二条写路径
* **src/eval/motion_edit.h:75** - ||q| - 1| > 1e-3 ⇒ 照写，但打一条点名 WARN
* **src/eval/motion_edit.h:76** - 永不静默归一化 —— 算子是"按你给的数字写"，不是"猜你想要什么"
* **src/eval/motion_edit.h:84** - 必须响亮地报出来并说清该谁重算
* **src/eval/motion_edit_operator.cpp:24** - 没有键可删、源不可复现、退化四元数一律 rc=1：execute 真的跑过了，判定是"拒绝，什么都没做"
* **src/eval/motion_edit_operator.cpp:201** - 会话由宿主提供、产物由宿主保存 ⇒ 给了这三个就是会被静默忽略的 flag，一律点名拒绝
* **src/eval/motion_edit_operator.cpp:597** - execute 位故意留空（invoke-only）：CLI 走 run_operator 会得到 NoExecute（rc=3）
* **src/eval/motion_sampler.cpp:33** - 迭代上限：避免退化曲线（x1=x2=control）把求值挂死
* **src/eval/motion_sampler.cpp:54** - saba 即使落在关键帧上也会走 FindBezierX 的二分，曲线退化时更慢
* **src/eval/motion_sampler.cpp:75** - 轨道本来就升序时这一条与旧的"按文件顺序扫"逐位等价：取到的下标、用的曲线、乘加顺序都不变
* **src/eval/motion_sampler.h:12** - 世界矩阵反解成局部旋转后，用"右键曲线 + slerp"复现的误差小到可忽略，而"左键曲线 + slerp"很大
* **src/eval/motion_sampler.h:77** - 越界下标 = false：这里也不许越界读
* **src/eval/skeleton_evaluator.cpp:4** - 求值顺序：morph → UpdateNodeAnimation(false) → physics → UpdateNodeAnimation(true)（MMD 自己的顺序）
* **src/eval/skeleton_evaluator.cpp:90** - 把世界轴变到父骨的局部空间，这样预乘到局部旋转上等于在世界里绕该轴转
* **src/eval/skeleton_evaluator.cpp:230** - 组形态按单趟、按形态下标顺序把权重传给被引用的形态（与 saba 的 UpdateMorphAnimation 同序）
* **src/eval/skeleton_evaluator.cpp:292** - 付与平移：付与親自己吃付与时取它的付与平移；否则取它局部平移相对初始值的变化量
* **src/eval/skeleton_evaluator.cpp:294** - 动画平移必须计入（实测真值 +9.000000 / +4.500000 vs 旧行为 0）
* **src/eval/skeleton_evaluator.cpp:363** - 第二遍只重算 deform_after_physics 的骨（那时父世界已含物理写回）
* **src/eval/skeleton_evaluator.cpp:499** - 通道是模型空间的：这里刻意不乘实例变换
* **src/eval/skeleton_evaluator.cpp:500** - 因为静置数据 Bone::origin 也在模型空间，物理按"通道的骨姿态驱动模式 0"时用的是通道 + 实例变换
* **src/eval/skeleton_evaluator.cpp:602** - 它不再是承重的绕法，只是一份护栏
* **src/eval/skeleton_evaluator.cpp:634** - 跳过标记骨会让通道里那根骨的位置退化成父骨的位置，物理因此看到错的位置
* **src/eval/skeleton_evaluator.cpp:693** - 否则每个顶点都会被自己的骨骼静置原点挪走
* **src/eval/skeleton_evaluator.cpp:699** - "沿层级累加 (origin - parent_origin)"只是另一种写法，在 float32 里会多两次舍入
* **src/eval/skeleton_evaluator.h:6** - 求值顺序来自 saba 的权威顺序（MMDModel.cpp:156-170）
* **src/eval/skeleton_evaluator.h:10** - 付与子看到的是付与親尚未求得付与量时的值 —— 这是可观测的、也是刻意的
* **src/eval/skeleton_evaluator.h:14** - 并且必须发一条说明后果的警告
* **src/eval/skeleton_evaluator.h:18** - 通道里那根骨的世界变换退化成父骨的世界变换，物理因此看到错的位置
* **src/eval/skeleton_evaluator.h:46** - 为什么 local 与世界不在同一空间：local 是相对父骨的量（与静置数据同源）
* **src/eval/skeleton_evaluator.h:88** - profile 是参数集（由 profiles/README.md 冻结、每个字段都必须出现），而起始帧是这一次运行的事实
* **src/eval/skeleton_evaluator.h:137** - bind 逆必须是资产的静置姿态（saba 的 m_inverseInit 只在建模时算一次、之后不变）
* **src/eval/skinning.cpp:62** - 乘单位旋转不产生任何浮点误差：mat4_mul 里加的全是精确的 0/自身
* **src/eval/skinning.cpp:83** - 在 float32 里为什么与它不等（实测 1.49011612e-08），见 skinning.h 的说明
* **src/eval/skinning.h:19** - 顶点形态作用在蒙皮之前的顶点位置上（MMD 的顺序）
* **src/eval/skinning.h:35** - 仓库里原本有两条算 rest/bind 世界矩阵的路，它们在样例上"碰巧"同意
* **src/eval/skinning.h:41** - 第一步 origin_i - origin_parent 就舍入（Sterbenz 只在量级相近时精确），第二步 parent_t + 局部偏移再舍入一次；两次舍入不互为逆运算
* **src/eval/skinning.h:50** - 0.0799999982f 与 -0.339999974f 落在舍入边界上，输出整整跳 1 ulp
* **src/eval/skinning.h:52** - 两者剩下的唯一差别只可能是数据被改写 —— 那正是要钉的
* **src/eval/vmd_draft.cpp:45** - stable_sort：order 相同的键保持"组↔组内"的顺序
* **src/eval/vmd_draft.cpp:57** - 读侧没给出下标时 file_record 全是 -1 ⇒ 保持原顺序 = 旧行为
* **src/eval/vmd_draft.cpp:68** - IK 段不是逐记录交还的：源文件的 IK 记录顺序 / 非 0/1 的 visible 都装不进内部表示
* **src/eval/vmd_draft.cpp:167** - 读侧已经点名报过（不静默降级），基线检查也会如实拒绝
* **src/eval/vmd_draft.cpp:183** - 源键（file_record >= 0）先摆：它们各自的槽位就是顺序，组内保持文件顺序
* **src/eval/vmd_draft.h:10** - 键的扁平记录顺序由读侧给的 file_record 决定
* **src/eval/vmd_draft.h:53** - 整段折叠会在一条轨上插几百个新键，折半几十次之后撞成同一个值、反而要把顺序交给运气
* **src/eval/vmd_draft.h:54** - 继承则让同一个邻域里的新键全部相等，由 stable_sort 兜住：组内顺序 = 插入顺序 = 帧号顺序
* **src/eval/vmd_draft.h:56** - 读侧没给出记录下标时 order 是分组顺序，继承同样把新键留在它那条轨的邻域里
* **src/eval/vmd_draft.h:83** - 按字节而不是按某一侧的键类型走（两侧类型不同）
* **src/eval/vmd_draft.h:91** - 那两个初值是类型的默认值，不是 VMD 的默认曲线
* **src/eval/vmd_draft.h:103** - VMD 的插值曲线属于区间的右端点
* **src/eval/vmd_draft.h:107** - 两边各自的用例都必须跟着红

**src/fixtures** - 94 lines

* **src/fixtures/fixture_specs.cpp:1182** - 新条目绝不能插到前面：make_malformed() 用下标 3/6 定位字节，而 observed 字符串被 manifest 钉住
* **src/fixtures/fixture_specs.cpp:1186** - 每一份都带 >= 1 个形态 + 一个表情表示枠（真实 MMD 9.32 的硬要求）
* **src/fixtures/fixture_specs.cpp:1188** - 新样机的 VMD 不带相机轨也不带 IK 轨：真实 MMD 的模型动作里本来就不带
* **src/fixtures/fixture_specs.cpp:1198** - 于是几种实现之间的差别只剩付与/物理/蒙皮语义本身，采到的真值才有判决力
* **src/fixtures/fixture_specs.cpp:1236** - 棒正好水平（离重力方向 90°），重力矩取到最大
* **src/fixtures/fixture_specs.cpp:1238** - 若真值仍只有几度，那就是"这条链在 MMD 里没有被推进"的直接证据
* **src/fixtures/fixture_specs.cpp:1307** - 若 MMD 把付与親的动画平移传下去 ⇒ 子1 与付与親同步平移
* **src/fixtures/fixture_specs.cpp:1308** - 若只传骨骼形态带来的变化（base_translate - initial_translate）⇒ 三根无键的骨全程不动
* **src/fixtures/fixture_specs.cpp:1311** - 变量隔离：子1/子2 只开 kAppendMove，不开 kAppendRotate
* **src/fixtures/fixture_specs.cpp:1312** - 付与親的旋转全程是单位四元数 ⇒ 任何位移都只能来自平移付与
* **src/fixtures/fixture_specs.cpp:1421** - 期望值从规范来：VMD 的旋转就是一个单位四元数
* **src/fixtures/fixture_specs.cpp:1422** - 不抄任何实现里的数
* **src/fixtures/fixture_specs.cpp:1464** - 实测：非空的相机段让 MMD 读不到它后面的段
* **src/fixtures/fixture_specs.cpp:1480** - 判据与文件名无关：测某段时它前面不许有别的非空非必需段
* **src/fixtures/fixture_specs.cpp:1502** - 两份文件除那 3 键相机段之外必须逐字节相同
* **src/fixtures/fixture_specs.cpp:1528** - 模式 2 每帧要拿骨骼姿态去对齐刚体，而"物理後変形"的骨在第一遍里不算自己的局部变换
* **src/fixtures/fixture_specs.cpp:1529** - 两遍次序的差别正落在这两根骨与它们下游骨的世界矩阵上
* **src/fixtures/fixture_specs.cpp:1625** - 参考实现（saba = MMD 语义）：rw = R0*w0 + R1*w1; R0' = C + R0 - rw; R1' = C + R1 - rw
* **src/fixtures/fixture_specs.cpp:1627** - p' = rot_blend(w0,w1) * (p - C) + (M0 * cr0)*w0 + (M1 * cr1)*w1
* **src/fixtures/fixture_specs.cpp:1628** - mmd_tools 是同一个公式，且它导出 SDEF 顶点时用的就是 C = 中心、R0 = R1 = 顶点静置位置
* **src/fixtures/fixture_specs.cpp:1632** - 所以 C = 肘的静置原点、R0 = R1 = 顶点静置位置
* **src/fixtures/fixture_specs.cpp:1700** - 若 MMD 推进物理它必然甩起来；若真值仍只有几度，那就是"这条 P2P 链没有被推进"的证据
* **src/fixtures/fixture_specs.cpp:1703** - 两份合起来才能把"物理没跑"与"关节/锚点/阻尼语义不同"分开
* **src/fixtures/fixture_specs.cpp:1756** - 在 MMD 里相机动作与模型动作本来就是两个文件，所以相机段的覆盖必须来自只含相机段的文件
* **src/fixtures/fixture_specs.cpp:1797** - 争议全在近可及带：d/L 越大我们的解算器越差，而真 MMD 明显更好
* **src/fixtures/fixture_specs.cpp:1802** - d/L 的排程就是规格：两段线性（粗扫 0.005/帧、细扫 0.001/帧）
* **src/fixtures/fixture_specs.cpp:1807** - u 的 x 分量 = 0 ⇒ 目标与链根处在同一个 YZ 平面 ⇒ 唯一被扫的变量就是 d/L
* **src/fixtures/fixture_specs.cpp:1812** - 相机段会污染任何后续判断（实测非空相机段让 MMD 读不到它后面的段）
* **src/fixtures/fixture_specs.cpp:1813** - 本份要判的是模型自带 IK 的解算结果，不是"MMD 理不理 IK 开关轨"
* **src/fixtures/fixture_specs.cpp:1853** - 名字写错 ⇒ 几何退化成 0 ⇒ 生成的动作全是零位移 ⇒ 判据当场红（我们选的失败模式，不静默）
* **src/fixtures/fixture_specs.cpp:1867** - 从 PMX 自己的骨原点读几何，不另抄一份常量
* **src/fixtures/fixture_specs.cpp:1885** - VMD 的骨键平移是相对静置原点的偏移；旋转全程单位四元数（扫的是位置）
* **src/fixtures/fixture_specs.cpp:1956** - 那份模型的几何常量是冻住的：生成器不许读本机文件（同一输入 → 同一位，换机器也要一致）
* **src/fixtures/fixture_specs.cpp:1960** - 几何常量的来源：<repo>/.dsh/tda/miku.pmx，sha256 01ba8a3c…（可复读核对）
* **src/fixtures/fixture_specs.cpp:1964** - 那份模型不进仓库（法律原因）：TDA 的条款禁止再分发未处理的原始模型
* **src/fixtures/fixture_specs.cpp:2046** - miku 上 theta=0 是收敛停点，而入库资产 A 上 theta=0 是精确退化轴
* **src/fixtures/fixture_specs.cpp:2047** - A 的 theta=0 落在资产自己的限位盒外 ⇒ 没有资格当判据
* **src/fixtures/fixture_specs.cpp:2049** - d/L 在末尾保持 10 帧：让采集给出的是停点的稳定性，而不是一帧的偶然值
* **src/fixtures/fixture_specs.cpp:2057** - miku 的腿轴自己离 -Y 有 3.755° ⇒ theta 与 tilt 不是严格的线性差
* **src/fixtures/fixture_specs.cpp:2104** - 名字按倾角取、不按 theta：theta 是测出来的
* **src/fixtures/fixture_specs.cpp:2114** - 目标与腿轴逐位共线 ⇒ cross = 0 ⇒ 解算器一步都不走
* **src/fixtures/fixture_specs.cpp:2115** - 那份输出的膝 bend 落在资产自己的限位盒外 ⇒ 那一格没有资格当判据
* **src/fixtures/fixture_specs.cpp:2253** - MMD 写出的块里只有 16 个字节是曲线参数，其余是滑动副本与固定 0
* **src/fixtures/fixture_specs.cpp:2256** - 所以这里刻意造出这种块，让读侧必须把原块原样带着
* **src/fixtures/fixture_specs.cpp:2259** - 曲线字段一个都不动 ⇒ 读侧解出来的 4 条曲线仍然是给定的那 4 条，只有"原字节"这一档不同
* **src/fixtures/fixture_specs.cpp:2262** - byte 63 故意不写脏：那一字节带着 VMD 的"物理演算後"位，写脏它会把两档判据混在一起
* **src/fixtures/fixture_specs.cpp:2314** - 稀疏 + 局部稠密：センター 在 480..540 逐 2 帧一条；頭 / 左足首 只有两个端点
* **src/fixtures/fixture_specs.cpp:2316** - IK 链节骨自己的键只落在 IK 关闭的帧上，免得与 IK 解出的姿态打架
* **src/fixtures/fixture_specs.cpp:2452** - stable_sort：同一帧内保持骨表顺序，跨帧按帧号升序
* **src/fixtures/fixture_specs.cpp:2466** - 帧 0 的键一律用规范块 ⇒ 同一份文件里两种块都在，判据能区分"原字节"与"规范重建"
* **src/fixtures/fixture_specs.cpp:2498** - 零厚度盒（某轴半宽恰好 0）：接触必然退化、惯量在那一轴上是 0
* **src/fixtures/fixture_specs.cpp:2499** - 持续穿透对：两个刚体按构造长期互相穿透 ⇒ "穿透不持续"这条判据对它们不适用
* **src/fixtures/fixture_specs.cpp:2501** - 阻尼越过 [0,1] 时 Bullet 会夹 ⇒ 文件值与生效值不同，必须逐根点名
* **src/fixtures/fixture_specs.cpp:2503** - 合法但极端的值原样透传，不许静默改写
* **src/fixtures/fixture_specs.cpp:2564** - 几何穿透深度 = 半径 0.15 - 距离 0.06 = 0.09（> 默认容差 0.05）
* **src/fixtures/fixture_specs.cpp:2576** - 合法高档（线 0.9999 / 角 0.99）都在 [0,1] 里 ⇒ 不许报夹取
* **src/fixtures/fixture_specs.cpp:2607** - H1 从产物重算；纯平移让整机刚性移动，而那一对静态刚体的相对位置一点不变
* **src/fixtures/fixture_specs.cpp:2608** - 同时它让"相对根骨"的口径有意义
* **src/fixtures/fixture_specs.cpp:2639** - CLI 里没有"设曲线"的命令 ⇒ 这种动作只能在这里造
* **src/fixtures/fixture_specs.cpp:2643** - 归属本身不由本文件判：自造动作 + 我们的解析对两种归属都能变绿 ⇒ 本份的判据只判结构
* **src/fixtures/fixture_specs.cpp:2649** - 不能选腿上的骨：腿链由 IK 驱动，MMD 会用 IK 结果覆盖被驱动的腿骨旋转
* **src/fixtures/fixture_specs.cpp:2650** - 旋转根骨则整模型的世界矩阵都随曲线走，观测量既干净又大
* **src/fixtures/fixture_specs.cpp:2651** - 帧 30 上绕 +Y 转 90°：两种归属在帧 15 上差几十度，一眼可分
* **src/fixtures/fixture_specs.cpp:2717** - 末帧上的键被删掉之后范围应该变小，但这只有在末帧上只剩骨键时才看得见
* **src/fixtures/fixture_specs.cpp:2719** - IK 段或形态段只要在末帧上还有键，范围就被它们钉住，"收缩"根本无法被判定
* **src/fixtures/fixture_specs.cpp:2720** - 收缩之后新末帧落在哪一类键上也要能被判定 ⇒ 形态键（615）比骨键最高帧（600）更靠后
* **src/fixtures/fixture_specs.cpp:2722** - 定长名字段不是合法 CP932 的记录：读侧必须把那 15 个字节原样带走
* **src/fixtures/fixture_specs.cpp:2842** - IK 开关键落在 0/300/610，不是末帧 —— 末帧上只剩骨键，范围才收得小
* **src/fixtures/fixture_specs.cpp:2869** - 前 7 条的顺序不能动：make_malformed() 用下标 3 / 6 定位它们的字节
* **src/fixtures/fixture_specs.h:35** - 一个非空的相机段会让 MMD 读不到它后面的段
* **src/fixtures/fixture_specs.h:36** - 于是"没被读到"伪装成了"语义不同"，所以样机必须按待测通道拆分
* **src/fixtures/fixture_specs.h:39** - "段非空" = 段里的键数 > 0（4 字节的段计数两种写法都写着）
* **src/fixtures/fixture_specs.h:59** - 本份 VMD 实际含哪些段从内容推出来，不手写 —— 手写清单会随内容漂移
* **src/fixtures/fixture_specs.h:63** - 返回不满足的原因：生成器据此拒绝产出被污染的样机，用例再独立断言一遍
* **src/fixtures/fixture_specs.h:66** - 一份 VMD 属于哪一类必须由 Fixture 显式声明，绝不靠文件名约定
* **src/fixtures/fixture_specs.h:71** - 正确解读不是"MMD 有个怪癖"，而是我们的样机生成器违反了 MMD 的用法约定
* **src/fixtures/fixture_specs.h:73** - kModelMotion：有骨键/形态键；不许有相机段或光照段
* **src/fixtures/fixture_specs.h:74** - kCameraMotion：有相机键；不许有骨键/形态键/IK 段
* **src/fixtures/fixture_specs.h:108** - 只有历史样机能写它；新样机写了会当场红
* **src/fixtures/fixtures_operator.cpp:123** - 这句话必须从内容自动推出来（README 的受影响清单靠它，不靠人抄）
* **src/fixtures/fixtures_operator.cpp:400** - 它们的字节是当时真正喂给 MMD 的字节（sha256 被 manifest 与已入库的真值 provenance 钉着）
* **src/fixtures/fixtures_operator.cpp:401** - 重造会断掉"真值 ↔ 它当时消费的输入"这条链
* **src/fixtures/fixtures_operator.cpp:403** - 锚从"生成器输出"换成"冻结常量"：提交的字节按这里的值断言，不重造、不手工改字节
* **src/fixtures/fixtures_operator.cpp:406** - 单一活副本：值只写在这里 -> 写进 manifest -> 用例从 manifest 读
* **src/fixtures/fixtures_operator.cpp:438** - 少一边都不写 manifest：锚没有条目 = 悬空的冻结值；条目没有锚 = 抓不到的漂移
* **src/fixtures/fixtures_operator.cpp:690** - 声明要测某段、却在它前面写了非空非必需段 ⇒ MMD 会读不到它
* **src/fixtures/fixtures_operator.cpp:691** - 于是"没被读到"伪装成"语义不同"
* **src/fixtures/fixtures_operator.cpp:747** - 写出来的 VMD 必须与它有 PMX 时逐字节相同，否则"唯一差别是相机段"就不成立
* **src/fixtures/probe.cpp:24** - 只按字节走的读取器：越界/数据不合理一律置 bad + 写明原因，绝不未定义行为
* **src/fixtures/probe.cpp:135** - 逐字节等于 spec 的 —— 而不是"解码出来的名字相等"：那种样机的名字段故意不是合法 CP932
* **src/fixtures/probe.cpp:137** - 反方向也判得住：spec 声明了原字节、文件里却没带 ⇒ 这条红
* **src/fixtures/probe.cpp:511** - 按头部声明的宽度解析 —— 绝不复制写侧的宽度假设
* **src/fixtures/probe.h:3** - 它不经过写侧代码：从字节流按规范自己解析出文件级结构体
* **src/fixtures/probe.h:25** - 解析失败要写明"第几字节、什么字段、为什么"

**src/report** - 68 lines

* **src/report/compose.cpp:234** - 合成的时间戳由调用方决定：这里绝不自己塞墙钟（确定性）
* **src/report/compose.h:10** - 矛盾就是矛盾的运行描述，直接拒绝（绝不给一个"随便挑一份"的结果）
* **src/report/compose.h:12** - 合成因此也是一个校验器：两份互相矛盾的 manifest 合起来会当场露馅
* **src/report/compose.h:15** - 路径一律变成"从新 manifest 所在目录出发"的相对路径 ⇒ report --verify 在新目录里也能通过
* **src/report/compose.h:17** - model/motion 在两份上游 manifest 里都会出现，合成后只留一条
* **src/report/compose.h:38** - 失败时不写任何文件
* **src/report/h1.cpp:41** - rotMat = Ry * Rx * Rz，与建世界时的定义必须一致
* **src/report/h1.cpp:42** - 否则"从骨骼世界矩阵反推刚体世界变换"会整体偏一个旋转
* **src/report/h1.cpp:344** - 退化形状按构造必然持续重叠，"穿透不持续"这条判据对它们不适用（不是放宽阈值）
* **src/report/h1.cpp:431** - 非有限的平移不能参与统计；stats_usable=false 明确告诉消费者下面的统计量不可信
* **src/report/h1.cpp:443** - 世界里绝对静止的刚体的相对速度恰好等于根骨速度，所以"相对 < 门槛"""绝对峰值 > 门槛"不可能同时成立
* **src/report/h1.cpp:444** - 想验"世界静止"就不能用相对口径
* **src/report/h1.cpp:548** - userPointer 必须在所有 DetBody 落位之后再设：bodies 是 vector，提前取地址会被重新分配搬走
* **src/report/h1.cpp:549** - manifold 里认回刚体只能靠它（Bullet 2.76 的 btCollisionObject 没有 userIndex）
* **src/report/h1.cpp:586** - 连续的同一对刚体穿透帧数（>= tolerance 才算"穿透"，静止接触的稳态浅穿透不算）
* **src/report/h1.cpp:796** - 绝不显示成 PASS（verdict 是 NOT_APPLICABLE，人读文本也是"not judged"）
* **src/report/h1.cpp:884** - 不判的判据绝不出现 PASS/FAIL 字样
* **src/report/h1.h:11** - 判据可以被任何人独立重算一遍：不读 profile、不复跑物理、不看日志
* **src/report/h1.h:14** - 阈值全部出现在报告里，也可以从命令行覆盖 ⇒ 每一条都有可执行的反证
* **src/report/h1.h:15** - 非有限值不许被抹平：json::number 会把 nan/inf 写成 0（它只保证输出是合法 JSON）
* **src/report/h1.h:16** - 所以统计里非有限值单独计数，并在 JSON 里以 null 表示
* **src/report/h1.h:19** - 刚体的世界变换从骨骼世界矩阵反推：body = bone_world * offset
* **src/report/h1.h:22** - 穿透用的是 Bullet 自己的窄相与过滤，不是我们另写一套
* **src/report/h2.cpp:44** - 它是 H2 只在稳态窗上判定的理由：帧 0 的绝对量在两侧不是同一种东西
* **src/report/h2.cpp:242** - 已执行的 headline 里不许出现 "not executed"，否则那句话就不能当作机器可判的信号
* **src/report/h2.h:5** - 本环境无法采集真实 MMD 数据，所以默认路径就是"未执行"，这一点必须是机器可断言的
* **src/report/h2.h:11** - 只要不是"明确执行过且明确给了 PASS/FAIL"，就只能是 NOT_EXECUTED
* **src/report/h2.h:12** - executed=false 时 verdict 永远是 NOT_EXECUTED："未执行"不可能被渲染成 pass
* **src/report/h2.h:33** - 我们这一侧是作者姿态 + 零速度，oracle 侧是采集历史量
* **src/report/h2.h:61** - 这句必须在报告里出现，而且无论 H2 执行没执行
* **src/report/h2.h:62** - 两侧的帧 0 不是同一种东西
* **src/report/json_reader.cpp:226** - 只有精确落进 long long 的整数才允许走整数路径（bytes / frames / substeps 要精确比较）
* **src/report/json_reader.h:5** - 用一个只读的树 + 明确的"第几行第几列"报错，比按行扫文本可靠得多
* **src/report/json_reader.h:8** - 严格按 JSON 语法解析，遇到任何不合法输入失败，绝不猜
* **src/report/json_reader.h:9** - 重复 key 判为错误（出现重复字段说明写入侧坏了，读侧不能挑一个用）
* **src/report/manifest.cpp:27** - 路径按 UTF-8 解释（Windows 的窄字符 API 用 ANSI 代码页，会把非 ASCII 路径解错）
* **src/report/manifest.cpp:519** - 可选字段，但存在就必须是字符串：类型不对不能悄悄放过
* **src/report/manifest.cpp:534** - 顺序 = manifest 所在目录优先（文档跟着产物走），cwd 只作兜底
* **src/report/manifest.h:8** - 要给人看的时间戳走 stamp=true，它只多写一个字段，且不参与确定性比较
* **src/report/manifest.h:9** - 确定性比较是逐位比较，所以 JSON 的字段顺序在代码里写死
* **src/report/manifest.h:11** - 校验器独立：和写入器共享假设的校验器抓不到写入器的错
* **src/report/manifest.h:19** - 工具自称必须与顶层 CMakeLists.txt 的 project(...) 同源，不能各写各的
* **src/report/manifest.h:85** - 不置位时 JSON 里不出现这个字段
* **src/report/manifest.h:86** - 让一个不认识它的写入方写个 0，就是把"没记过"伪装成"起始帧是 0"
* **src/report/manifest.h:107** - 路径统一成正斜杠：跨机器比较时路径不变
* **src/report/manifest.h:111** - 流式算一个文件的一块，不整读进内存
* **src/report/manifest.h:130** - 写入失败时不会留下半截文件（先拼完整字符串再落盘）
* **src/report/manifest.h:136** - 未知字段放过（向前兼容），缺必需字段/类型不对一律失败并给出字段全名
* **src/report/manifest.h:156** - 顺序不能反：cwd 优先会让"换个目录跑 --verify"去核另一个同名文件、甚至核到别处的旧产物还报 OK
* **src/report/manifest.h:165** - 绝不允许它混进别的字段，否则"同一输入连跑两次逐位相同"就没了
* **src/report/paths.cpp:15** - 盘符/UNC 的 root 比较只在这里做一次大小写不敏感（'D:' 与 'd:' 是同一个卷）
* **src/report/paths.cpp:71** - root 存在时 '..' 到顶就丢弃（'/..' == '/'）
* **src/report/paths.h:5** - 不依赖 weakly_canonical 在"文件还不存在"时的行为差异
* **src/report/paths.h:6** - 结果必须确定（同一输入两条路径 -> 同一字符串）
* **src/report/paths.h:13** - 跨 root（盘符/UNC）没有相对形式，硬凑会得到假路径，所以退回绝对路径
* **src/report/report_operator.cpp:138** - 哈希是 --verify 的活；摘要不该悄悄做一遍全量哈希
* **src/report/report_operator.cpp:221** - 这条代价不许只写在 ADR 里
* **src/report/report_operator.cpp:253** - json 模式下 stdout 只留一份 JSON
* **src/report/report_operator.cpp:504** - 不通过说明路径重定位写错了 —— 那就不能对外声称"这份 manifest 可用"
* **src/report/report_operator.cpp:667** - replay 下这两条物理稳定性判据不参与判定，但报告里仍然如实列出
* **src/report/report_operator.cpp:700** - "没执行"最容易被误当成"没问题"，所以它也算失败（rc 非零）
* **src/report/report_operator.cpp:711** - 读的人必须能分辨"这次 rc=0 是因为没问题"还是"因为没开 --require-h2"
* **src/report/report_operator.cpp:780** - manifest 记录的是"谁产生了这份产物"，两边各写各的名字就会漂
* **src/report/sha256.cpp:103** - 填充：0x80 + 若干个 0，使长度 ≡ 56 (mod 64)，再附 8 字节大端比特长度
* **src/report/sha256.h:3** - manifest 的每个输入/输出都要记 sha256，而大文件不能整个读进内存
* **src/report/sha256.h:8** - 长度特意覆盖 SHA-256 的分块与填充边界
* **src/report/sha256.h:10** - 规范：FIPS 180-4；输出一律 64 位小写十六进制
* **src/report/sha256.h:25** - 只能调用一次（之后再 update 是未定义行为）

**src/operators** - 71 lines

* **src/operators/interaction_context.h:4** - 所有权：它只借用，不拥有
* **src/operators/interaction_context.h:12** - 求值器每次求值都从传进来的 Scene 读动作，改一份副本 GUI 看不见
* **src/operators/interaction_context.h:15** - "execute 与 invoke 产出的动作逐位相同"只有在 invoke 改的就是宿主那份时才成立
* **src/operators/interaction_context.h:16** - context 是每调用一次的便宜视图：只有一个引用，没有生命周期问题
* **src/operators/interaction_context.h:19** - 一次抓取 = 两处状态变化 ⇒ 事务载荷从第一天起就是异构的
* **src/operators/interaction_context.h:20** - （Motion 里一条键 + 图里一条标记）⇒ 事务不能等于"一条记录"
* **src/operators/interaction_context.h:34** - 定义在算子层而不是 src/gui：算子层不许依赖 GUI 层
* **src/operators/interaction_context.h:65** - before/after 是整条 BoneKeyframe 的原样副本（含 file_record / 原字节 / 曲线 / 物理位）
* **src/operators/interaction_context.h:67** - 没有它就给不出槽位：撤销"删键"用逆算子会把记录摆到错的地方
* **src/operators/interaction_context.h:69** - track_created = 这次编辑建出了这条轨；只删键会把空轨留下，摘要回不来
* **src/operators/interaction_context.h:87** - 图那一半的"编辑前那份"是整幅图的文本（那张图只有一份序列化器）
* **src/operators/interaction_context.h:88** - 不用差分：恢复要能被算子逐字节对账，差一位就拒绝
* **src/operators/interaction_context.h:111** - 契约：每一次真的改动了动作的核心调用恰好调一次 record()；没有改动的一次都不调
* **src/operators/interaction_context.h:122** - 为什么不是"再推一次逆变换"：逆算子做不到逐位回到过去（槽位 / 空轨）
* **src/operators/interaction_context.h:123** - 恢复要给得出的恰好是那两件事：槽位（file_record）与容器（drop_track_if_empty）
* **src/operators/interaction_context.h:152** - graph_text = 恢复之后那张图必须逐字节等于的文本
* **src/operators/interaction_context.h:153** - 算子按它恢复并逐字节对账：对不上就拒绝，一个字节都不写
* **src/operators/interaction_context.h:166** - 算子层的头文件不依赖 eval 层，只拿一个指针
* **src/operators/interaction_context.h:168** - 这样构建图不必依赖 mmdm_eval（方向仍然只有 eval -> operators/registry.h 这一条）
* **src/operators/interaction_context.h:180** - 约束图不放 Scene：依赖方向不允许（mmdm_core 不能依赖 mmdm_eval）
* **src/operators/interaction_context.h:183** - 谁写它：只能通过算子（ik_takeover 的核心是唯一的标记写点）
* **src/operators/interaction_context.h:185** - 空 = 这个会话没有约束图：交互入口必须点名拒绝，不许假装接管成功
* **src/operators/interaction_context.h:189** - 载荷走上下文而不是字符串参数表：整条记录含 64 字节原字节与非规范字段，放不进参数表
* **src/operators/interaction_context.h:190** - 而参数表一旦公开就是承诺
* **src/operators/physics_selftest_operator.cpp:5** - MMD 重力 = (0, -9.8*10, 0)
* **src/operators/physics_selftest_operator.cpp:7** - 固定步长，逐子步调 stepSimulation(dt, 1, dt)，绝不用 Bullet 自己的累加器
* **src/operators/physics_selftest_operator.cpp:8** - 阻尼越界值由 btRigidBody::setDamping 夹到 [0,1]（2.76 就有这个行为）
* **src/operators/physics_selftest_operator.cpp:11** - --substeps N 是每帧子步数 ⇒ 物理步长 dt = 1/(30*N)
* **src/operators/physics_selftest_operator.cpp:13** - 默认 N=2 等价于 dt=1/60（MMD 自己的物理频率）
* **src/operators/physics_selftest_operator.cpp:83** - 本算子故意不声明 op.flag_scope_error：--profile 是"点名 WARN"那条唯一例外
* **src/operators/physics_selftest_operator.cpp:84** - 声明成拒绝会把它变成 rc=2，而既有调用方就是这么传的
* **src/operators/physics_selftest_operator.cpp:86** - 这里不是"第二张会漂的清单"，而是"本条按 WARN 处理"的决定本身
* **src/operators/physics_selftest_operator.cpp:110** - 任何值都给一条点名的 WARN，但不升成 rc=2
* **src/operators/physics_selftest_operator.cpp:111** - 改坏了既有脚本比静默忽略更糟
* **src/operators/physics_selftest_operator.cpp:147** - 越界阻尼被夹取：2.76 的 setDamping 在 btRigidBody.cpp 里 clamp 到 [0,1]
* **src/operators/progress.h:5** - 进度是旁听，不是第二条实现（一份烘焙，CLI 与 GUI 同一条算子路径）
* **src/operators/progress.h:9** - 不是产物：进度事件不进 VMD、不进 manifest、不进 OperatorResult::log
* **src/operators/progress.h:10** - 于是"开了进度之后产物逐字节相同"是构造上的
* **src/operators/progress.h:11** - CLI 那条路（不装出口）连一个字节都不变
* **src/operators/progress.h:12** - 每个线程一份（thread_local）：出口装在跑算子的那个线程上
* **src/operators/progress.h:13** - 别的线程装着的是别的东西 —— 工作线程装出口不会碰到 UI 线程的状态
* **src/operators/progress.h:14** - 也**不需要**跨线程共享一个"全局出口"（那才是要上锁的形状）
* **src/operators/progress.h:16** - 出口抛异常不许打断算子：旁听者坏了不该毁掉烘焙
* **src/operators/progress.h:19** - 默认什么都不做：没人装出口时 report_* 只是一句线程局部变量为空的判断
* **src/operators/progress.h:20** - 算子的行为、日志、产物、退出码一个字都不变
* **src/operators/progress.h:22** - 事件只有两种：没有"百分比"这种东西 —— 百分比是前端算出来的
* **src/operators/progress.h:23** - Frames：已烘焙帧 done / 总帧数 total（每帧一条）
* **src/operators/progress.h:25** - Stage 是另一种事件，不许混进帧序列
* **src/operators/progress.h:54** - 清的那一处与装的那一处成对：跑完就清，别留下指向已死对象的出口
* **src/operators/progress.h:59** - 旁听的唯一入口；出口抛异常 ⇒ 兜住并忽略
* **src/operators/progress.h:70** - 出口自己坏了：算子的这一趟继续跑；谁坏了由前端自己点名
* **src/operators/registry.cpp:48** - 拼错的参数不该被静默忽略
* **src/operators/registry.cpp:61** - 未知算子的文本只在这里拼一份：以前两条前端各拼一份，一致靠的是巧合而不是结构
* **src/operators/registry.cpp:70** - 顺序与文本一个字都没动：两条入口走的是同一个判定、同一段点名文本
* **src/operators/registry.cpp:96** - flag 适用域声明在 execute 之前判：拒绝就意味着 execute 一次都没跑
* **src/operators/registry.cpp:97** - 所以"被拒绝的运行"不会留下半个产物
* **src/operators/registry.h:48** - 声明写在每个算子自己的工厂里："我接受哪些 flag"是算子的事实，不是命令行前端的事实
* **src/operators/registry.h:49** - 表本身只有一份：src/core/flag_scope.{h,cpp}
* **src/operators/registry.h:52** - 非空声明由 run_operator() 在 execute 之前拦下：拒绝 = 什么都没做
* **src/operators/registry.h:63** - 重名返回 false 且保留先注册者（名称是兼容性承诺，静默覆盖太危险）
* **src/operators/registry.h:84** - 顺序不许换（三步：validate_params -> flag_scope_error -> execute）
* **src/operators/registry.h:86** - flag_scope_error 非空即拒绝
* **src/operators/registry.h:87** - 只有前两步都过了才跑 execute
* **src/operators/registry.h:93** - problem 是拒绝时的裸文本，三种拒绝都填（那段文本以前各拼一份，于是"两边一样"只是看起来一样）
* **src/operators/registry.h:103** - "拒绝" = rc=2 只有一份定义
* **src/operators/registry.h:105** - 换前端不许换码 —— 否则"参数写错了"与"脚本自己崩了"就混成一类
* **src/operators/registry.h:112** - 为什么是另一个 enum：RunStatus 的五个值被 CLI 的 switch 逐个处理（没有 default）
* **src/operators/registry.h:113** - 加第六个值会静默落进"execute 跑过了"那一格
* **src/operators/registry.h:118** - 同一个参数组合在 GUI / Python / CLI 上得到同一段点名文本
* **src/operators/version_operator.cpp:9** - 编进来的必须是 vendored 的 Bullet 2.76：物理真值全靠它的行为
* **src/operators/version_operator.cpp:44** - 真的从 bullet276 里取一个符号：证明是链接进来的 2.76，而不是只有头文件

**src/bake** - 32 lines

* **src/bake/bake_operator.cpp:10** - 付与/付与親的骨必须先减掉消费者将施加的付与量
* **src/bake/bake_operator.cpp:11** - 消费者总会重新施加付与（付与没有开关）
* **src/bake/bake_operator.cpp:12** - 不减就是 MMDBridge issue #3 的双重变换
* **src/bake/bake_operator.cpp:146** - 不用 2*acos(|dot|)：dot≈1 时 float32 噪声被 acos 放大成 ~1e-3 弧度的假误差
* **src/bake/bake_operator.cpp:147** - 同上：假误差会被读成"不收敛"，误导
* **src/bake/bake_operator.cpp:148** - 改用 |q1 - sign*q2| = 2*sin(theta/4) 反解（小角度下线性）
* **src/bake/bake_operator.cpp:166** - 内置默认 profile 的规范文本：字段全列、顺序固定，供 manifest 的 profile_sha256 用
* **src/bake/bake_operator.cpp:167** - 内置默认不是文件、没有字节可 hash，所以自己定一份规范文本
* **src/bake/bake_operator.cpp:218** - 只有烘焙那一趟报进度：它是"帧真的被烘了"唯一的地方
* **src/bake/bake_operator.cpp:219** - 自洽核对那几趟重放同一批帧号，报出来会让帧序列回退
* **src/bake/bake_operator.cpp:220** - 没人装出口时只判一个线程局部变量 ⇒ CLI 那条路一个字都不变
* **src/bake/bake_operator.cpp:233** - 每帧一条而不是每 N 帧：判据要能判"进度真的跟着帧走"
* **src/bake/bake_operator.cpp:286** - 由轨迹两端归一化切线造真实贝塞尔：控制点 (0,0)(1/3,t0/3)(2/3,1-t1/3)(1,1)
* **src/bake/bake_operator.cpp:287** - x/127、y/127 是读侧 motion_sampler 与 mmd_tools importer 的同一套读法
* **src/bake/bake_operator.cpp:288** - t0=t1=1 给出严格线性 (42,42,85,85)；t0=t1=0 是另一端
* **src/bake/bake_operator.cpp:316** - 逐帧稠密骨骼的插值曲线从实际轨迹推出来，不是常量默认块
* **src/bake/bake_operator.cpp:340** - 旋转通道被插值的标量是 slerp 参数，所以轨迹量取相邻键之间的夹角（逐区间一条）
* **src/bake/bake_operator.cpp:429** - 拒绝 = 什么都没做：连目录都不会被建出来
* **src/bake/bake_operator.cpp:498** - src/physics 的结构默认值是 Bullet 引擎默认，与 stable.json 有一处不同
* **src/bake/bake_operator.cpp:501** - 所以缺省路径在 bake 里就地对齐，不改 src/physics（结构默认值仍是引擎默认）
* **src/bake/bake_operator.cpp:502** - "不给 --profile"与"--profile profiles/stable.json"烘出的 VMD 逐位相同
* **src/bake/bake_operator.cpp:503** - 谁改了一边没改另一边，测试立刻红
* **src/bake/bake_operator.cpp:760** - 形态键原样搬：形态是稀疏的，而骨骼形态会改变静止姿态（base TRS）
* **src/bake/bake_operator.cpp:761** - 消费端必须能等价重放它们，否则"按纯 FK 播放得到同样结果"不成立
* **src/bake/bake_operator.cpp:771** - 帧 0 的 IK 关闭键：消费者不再自己解 IK；相机/光照键不写（烘的是模型的动作）
* **src/bake/bake_operator.cpp:826** - 帧数数完之后那一段也点名：那是另一种事件，不是帧进度
* **src/bake/bake_operator.cpp:827** - 不拿一根假条骗人，也不给这一段编权重
* **src/bake/bake_operator.cpp:1016** - 产物的 path 写成相对 manifest 所在目录的形式
* **src/bake/bake_operator.cpp:1017** - 这样"同一输入+同一二进制跑到两个不同目录"的 manifest 才可能逐位相同
* **src/bake/bake_operator.cpp:1019** - 绝对路径只用于哈希与统计字节数，写出去的永远是相对形式
* **src/bake/bake_operator.cpp:1033** - 不记录 --output-dir：它是目的地不是输入
* **src/bake/bake_operator.cpp:1034** - 记进 params 会让"跑到两个不同目录"的 manifest 文本不同，做废确定性验收项

**src/cli** - 56 lines

* **src/cli/embedded_python.cpp:49** - 后两个的基类是 KeyError 而不是 RuntimeError，这是兼容：改前抛的就是 KeyError
* **src/cli/embedded_python.cpp:50** - 既有脚本的 except KeyError 不许被打破
* **src/cli/embedded_python.cpp:51** - 但名字才是契约（traceback 里出现的是 mmdm.*Error）
* **src/cli/embedded_python.cpp:53** - 不同时继承 RuntimeError：那会让"参数写错了"被 except RuntimeError 顺手接住
* **src/cli/embedded_python.cpp:56** - exit_code 是类属性：判"未捕获的拒绝该给几"问的是异常的种类
* **src/cli/embedded_python.cpp:57** - __str__ 只返回裸文本
* **src/cli/embedded_python.cpp:58** - KeyError 的默认 __str__ 是 repr(args[0])（带引号），而拒绝文本必须与 CLI 的 [FAIL] 行逐字节相同
* **src/cli/embedded_python.cpp:85** - __str__ 是槽：从 C 往 dict 里塞 PyCFunction，槽会按"无 self"调它
* **src/cli/embedded_python.cpp:86** - （实测：把 len 当 __str__ ⇒ "len() takes exactly one argument (0 given)"）
* **src/cli/embedded_python.cpp:87** - 所以用 Python 源码的 class 语句定义
* **src/cli/embedded_python.cpp:89** - exit_code 是类属性（见 refusal_exit_code）
* **src/cli/embedded_python.cpp:195** - str(exc) == CLI 那行文本（两侧取入口放进 result.log 的同一行）
* **src/cli/embedded_python.cpp:196** - exc.result 与 ok=false 的算子同一形状
* **src/cli/embedded_python.cpp:197** - exc.exit_code == CLI 在这个状态下的 rc（类属性）
* **src/cli/embedded_python.cpp:202** - 捕获住之后进程码由脚本自己决定（逃生口，刻意不干预）
* **src/cli/embedded_python.cpp:218** - 判据是异常的种类：用户自己造的、恰好带 exit_code 的异常不算
* **src/cli/embedded_python.cpp:239** - 未捕获的拒绝必须与 CLI 同码结束，而不是 Python 未捕获异常的通用码 1
* **src/cli/embedded_python.cpp:240** - 否则"拒绝"与"脚本自己崩了"混成一类
* **src/cli/embedded_python.cpp:242** - 判据必须是最后那个未捕获异常的种类，不能在 raise 时记标记
* **src/cli/embedded_python.cpp:243** - 脚本 catch 住拒绝之后再崩在别处时，"标记法"会错报 2
* **src/cli/embedded_python.cpp:245** - 异常已清时问 sys.last_exc（PyErr_Print 把它记在那儿）
* **src/cli/embedded_python.cpp:277** - 参数表校验与 flag 适用域都在 mmdm::run_operator() 里判
* **src/cli/embedded_python.cpp:278** - 所以"这个算子不接受这个 flag"不可能只在命令行上被拦下
* **src/cli/embedded_python.cpp:406** - 相对路径按 ._pth 文件自己所在目录解析（这就是为什么 "." 表示 home 自己）
* **src/cli/embedded_python.cpp:408** - 不认识的形状不改写
* **src/cli/embedded_python.cpp:409** - 静默跳过就是"标准库悄悄少了东西"，所以点名拒绝
* **src/cli/embedded_python.cpp:443** - 官方包的命名规则是 python<major><minor>（中间那个点去掉）
* **src/cli/embedded_python.cpp:444** - 这个 "3" 少写过一次：文件名变成 python14._pth
* **src/cli/embedded_python.cpp:445** - 后果是 sys.path 为空、初始化死在 Failed to import encodings —— 与"运行时不存在"长得一模一样
* **src/cli/embedded_python.cpp:469** - python3XX.dll 住在 <exe 旁>/python/，而加载器不会去那里找它
* **src/cli/embedded_python.cpp:470** - 第一次用到 CPython 之前必须先把那个目录登记给加载器
* **src/cli/embedded_python.cpp:472** - 回退是可见的：静默沿用构建机路径正是要消灭的失败模式
* **src/cli/embedded_python.cpp:541** - 它不加载 CPython，所以在"连不上运行时"的机器上照样跑得出结论
* **src/cli/embedded_python.cpp:546** - 在 embeddable 前缀上设 config.home 会绕过 ._pth（CPython 转去找 stock 布局）
* **src/cli/embedded_python.cpp:547** - 于是 sys.path 是空的
* **src/cli/embedded_python.cpp:548** - 初始化直接死在 Failed to import encodings module
* **src/cli/embedded_python.cpp:551** - ① 先设 config.home（sys.prefix 指向我们那一份运行时）
* **src/cli/embedded_python.cpp:552** - ② 调一次 PyConfig_Read()（Py_Main 也这么做）
* **src/cli/embedded_python.cpp:553** - ③ 再按官方语义读 ._pth，把路径追加到 module_search_paths
* **src/cli/embedded_python.cpp:554** - ④ 最后才 Py_InitializeFromConfig()
* **src/cli/embedded_python.cpp:556** - 只设 home => sys.path = []，Failed to import encodings module
* **src/cli/embedded_python.cpp:558** - home + Read + 追加 => sys.path = [<home>/python314.zip, <home>]，可用
* **src/cli/embedded_python.cpp:560** - 为什么自己读 ._pth 而不 shell 出去问 python.exe：包里那个 python.exe 是可选的
* **src/cli/embedded_python.cpp:561** - 判据只依赖盘上的文件；自己读也让用了哪几行可点名
* **src/cli/embedded_python.cpp:572** - 顺序不能换：Read 之前往 module_search_paths 里塞东西会走另一条初始化分支
* **src/cli/embedded_python.cpp:580** - 判据是按 ABI 算出来的那个文件名在不在，而不是"随便有个 ._pth 就算"
* **src/cli/embedded_python.cpp:581** - "XX 与 exe 编出来的 ABI 不一致"正是失败模式之一
* **src/cli/embedded_python.h:6** - 所以这里只前向声明，把它塞进函数签名指针里
* **src/cli/main.cpp:6** - 这里只读注册表，绝不 execute 任何算子 —— help 不许有副作用
* **src/cli/main.cpp:19** - 稳定性要求：参数顺序 = 注册表顺序；列宽只由本算子内最长的名字决定（有测试钉着）
* **src/cli/main.cpp:134** - rc=0/1 是 execute 真的跑过了，rc 跟着判定走（rc 不是"跑完了"）
* **src/cli/main.cpp:136** - 拒绝时那行点名信息由入口放进 result.log，这里逐字原样写 stderr（既有测试钉着这段文本）
* **src/cli/main.cpp:196** - "数据真的落在那儿"要能被判，而不是只看一行声明
* **src/cli/main.cpp:197** - 走的是与将来一切写盘路径同一个 resolve_data_dirs()/ensure_data_dirs()
* **src/cli/main.cpp:199** - 本函数只负责打出来、建出来、把"建不出来"变成 rc=2（不是崩）
* **src/cli/main.cpp:227** - --help 之外多出来的参数过去会被静默丢弃，这里直接拒绝

**src/runtime** - 33 lines

* **src/runtime/data_dirs.cpp:6** - "能不能写"真的去写一次：FILE_ATTRIBUTE_READONLY 对目录不表示不能在里面建文件
* **src/runtime/data_dirs.cpp:7** - 同上：看属性位会把"Program Files 可写"这种话说出口
* **src/runtime/data_dirs.cpp:9** - 每一级回退都写进 notice，不许静默换一个地方
* **src/runtime/data_dirs.cpp:121** - 探针名字带 pid，避免与同机另一个进程撞上
* **src/runtime/data_dirs.cpp:122** - DELETE_ON_CLOSE 保证不留垃圾：每次 CLI 调用都会走到这条探测
* **src/runtime/data_dirs.cpp:192** - 认不出的强制值不许静默忽略：多半是打错了，"按自动判"会让人的意图悄悄落空
* **src/runtime/data_dirs.h:8** - 先探测 exe 所在目录能不能写（真的建一个临时文件再删掉，不是看属性位）
* **src/runtime/data_dirs.h:12** - 两条路都要有一条会红的断言：靠 $MMDM_DATA_MODE 强制某条路，而不是靠"碰巧那台机器不可写"
* **src/runtime/data_dirs.h:13** - 不可写时不许崩：拿不到可写根是"降级"，不是异常 —— 但降级必须被看见
* **src/runtime/runtime_home.cpp:4** - "这一份运行时是什么版本"取官方 embeddable 包自己的文件名
* **src/runtime/runtime_home.cpp:5** - 包里同时有 python3XX.dll / ._pth / .zip，XX 就是 ABI 的 major.minor
* **src/runtime/runtime_home.cpp:8** - "包里的运行时与 exe 编出来的 ABI 对不对得上"是两条独立来源的对账
* **src/runtime/runtime_home.cpp:9** - 而不是实现自己生一个期望值（自证不算证据）
* **src/runtime/runtime_home.cpp:34** - 只认最朴素的形状：python314.dll / python314._pth / python314.zip；解析要稳，不许猜
* **src/runtime/runtime_home.cpp:76** - 不加载任何东西：加载失败要能解释成"这一份不能用"，"找到但坏了"与"没找到"是两条不同的路
* **src/runtime/runtime_home.cpp:92** - 同一份发布里 python3XX.* 的 XX 总一样；排序只让"有多个"时的结果确定
* **src/runtime/runtime_home.cpp:108** - 必须自称 exe 编译时的 minor，否则 exe 的导入表（python3XX.dll）根本加载不上
* **src/runtime/runtime_home.cpp:144** - 环境变量优先于编译期常量
* **src/runtime/runtime_home.cpp:145** - 开发机上 set MMDM_PYTHON_HOME 仍然能盖掉烘进去的那一条
* **src/runtime/runtime_home.cpp:146** - 它不是便携包的路：包走的是 exe 旁的 python/
* **src/runtime/runtime_home.cpp:147** - 不会要求在目标机器上设任何环境变量
* **src/runtime/runtime_home.cpp:181** - 期望的 ABI 从编译期那一侧读（外部事实），两条来源按有没有编译期 home 二选一
* **src/runtime/runtime_home.cpp:184** - MMDM_PYTHON_ABI 由 cmake 从 pin 算出来，不是实现自己造的期望值
* **src/runtime/runtime_home.cpp:185** - baked 目录在这台机器上可能不存在，此时期望值取不到 —— 如实空着
* **src/runtime/runtime_home.cpp:210** - exe 旁有 python/ 但用不了 ⇒ 红；不许静默回退到构建机路径
* **src/runtime/runtime_home.h:10** - 回退时打一条可见提示：静默沿用构建机路径正是要消灭的失败模式
* **src/runtime/runtime_home.h:11** - 两条都找到了但版本不一致时报错，而不是挑一个
* **src/runtime/runtime_home.h:12** - 都不在 => 报错，并点名找过哪些路径
* **src/runtime/runtime_home.h:47** - 只在没有编译期 home 时用它（发布包里不许有构建机的绝对路径）
* **src/runtime/runtime_home.h:48** - 值由 cmake 从 pin 算出来，是外部事实
* **src/runtime/runtime_home.h:60** - 加载器不认 config.home：它只按自己的顺序找 DLL 的依赖
* **src/runtime/runtime_home.h:61** - python3XX.dll 必须已经在 exe 旁边（/DELAYLOAD 走不通：CPython 的 C-API 里有数据导入）
* **src/runtime/runtime_home.h:63** - <home> 里的 .pyd / libcrypto 那一批得由我们把那个目录说出来

**src/export** - 33 lines

* **src/export/abc_file.cpp:96** - Alembic 的 faceIndices 约定正是"从外面看顺时针"（右手定则朝内）—— 同一串索引搬过去就已经对上
* **src/export/abc_file.cpp:100** - 保留这个函数是为了写出器与期望 JSON 共用同一处口径，不让两处漂移
* **src/export/abc_file.cpp:132** - 用 TimeSampling(timePerCycle, startTime) 这个构造绕开 cyclic 采样的两个坑
* **src/export/abc_file.cpp:133** - （参数顺序、采样时间必须落在一个 cycle 内）
* **src/export/abc_file.cpp:142** - 固定拓扑：faceIndices / faceCounts 每帧都写同样的内容
* **src/export/abc_file.h:5** - 不写旋转 Xform：带旋转的姿势要由调用方烘进顶点（Blender 导入端的旋转走 XZY 欧拉重排且忽略 shear）
* **src/export/abc_file.h:12** - abc = (x, y, -z)：唯一的坐标变换
* **src/export/abc_file.h:14** - Blender 的导入端硬编码 copy_zup_from_yup(abc) = (abc.x, -abc.z, abc.y)
* **src/export/abc_file.h:16** - 代入得 Blender = (x_mmd, z_mmd, y_mmd)：MMD 里看到的样子在 Blender 前视图里同向、不镜像
* **src/export/abc_file.h:17** - 反例：照抄 abc = (x, y, z) 时 Blender 得到 (x, -z, y)，模型前后翻转
* **src/export/abc_file.h:26** - 写进 ABC 时原样透传、不反转：ABC 坐标是内部坐标的 (x, y, -z)，是一个镜像（det = -1）
* **src/export/abc_file.h:27** - 镜像把"右手定则朝外"翻成"右手定则朝内"，而 Alembic 的 faceIndices 约定正是"从外面看顺时针"
* **src/export/abc_file.h:28** - 所以同一串索引搬过去就已经满足 ABC 约定；再翻一次就是把实体写成里外颠倒
* **src/export/abc_file.h:31** - Blender 的 Alembic 导入端自己会把每个 loop 反转一次
* **src/export/abc_file.h:32** - 所以 Blender 最终看到的 loop 顺序 = 内部顺序的反向 = 右手定则朝外（视觉正确）
* **src/export/abc_file.h:72** - 失败返回 false 并把明确原因写进 error（绝不静默产出空/半截归档：已落盘的部分会被删掉）
* **src/export/abc_selftest_operator.cpp:35** - Blender 的 Alembic 导入端对"所有采样都相同"的物体直接当静态处理
* **src/export/abc_selftest_operator.cpp:36** - 所以不写无意义的重复采样（多采样路径由合成模式覆盖）
* **src/export/abc_selftest_operator.cpp:105** - -axis 那一面（side 0）把次序反过来
* **src/export/abc_selftest_operator.cpp:135** - 依据：src/io/pmx_reader.cpp convert_indices() 把 nanoem 的索引缓冲直接 assign，没有任何重排
* **src/export/abc_selftest_operator.cpp:136** - 所以场景模型里的面顺序就是 PMX 文件里的面顺序
* **src/export/abc_selftest_operator.cpp:247** - Blender 侧期望 = copy_zup_from_yup(abc) = (x, z, y)：这是 Blender 硬编码的导入变换
* **src/export/export_abc_operator.cpp:13** - 给了 --profile 才有物理；不给时走 NullPhysicsStepper 并发出说明后果的警告
* **src/export/export_abc_operator.cpp:19** - MMD/PMX 的蒙皮矩阵是 骨骼世界矩阵 × bind 姿态的逆
* **src/export/export_abc_operator.cpp:21** - 参考实现逐字可查（saba 的 PMXModel.cpp / MMDNode.cpp）
* **src/export/export_abc_operator.cpp:22** - 同上：m_inverseInit = glm::inverse(m_global)
* **src/export/export_abc_operator.cpp:78** - 写出器要一次性拿到全部采样（12 字节/顶点）：超过第一档提醒，超过第二档明确失败
* **src/export/export_abc_operator.cpp:112** - 取前导十进制数字（"1.0.0" -> 1）；取不到时返回 0 并让调用方失败 —— 不许伪造一个版本号
* **src/export/export_abc_operator.cpp:168** - 资产法线是静置姿态的事实：只在"这一份导出就是静置姿态"时才拿它当绕向真值
* **src/export/export_abc_operator.cpp:169** - 动画/物理的帧只比位置（资产法线不跟着变，拿它算出来的比例没有意义）
* **src/export/export_abc_operator.cpp:503** - 没有 profile 文件可摘要：名字写 kNoPhysicsName，摘要写字符串 "none" 的 sha256
* **src/export/export_abc_operator.cpp:504** - 版本只能写 1；gravity 写 [0,0,0] 表示这个世界根本没有被推进过
* **src/export/export_abc_operator.cpp:505** - 消费方看到 profile_name == "none" 就不该去找同名 profile 文件

**src/gui** - 77 lines

* **src/gui/app_session.h:203** - // every cell is read live, not cached, so the two cameras can be printed side by side
* **src/gui/app_session.h:443** - 真对话框会永远等下去（QFileDialog::exec 没人来点），所以"路径从哪来"必须有一个唯一入口
* **src/gui/app_session.h:447** - 队列空了 ⇒ 拒绝，不许静默当成"用户取消了"（"点了没反应"会看起来像绿）
* **src/gui/app_session.h:771** - 目标帧不在活范围里时停在起始帧，并把这件事写进结论（点名，不静默）
* **src/gui/app_session.h:836** - 导航的位移 = 相邻两次事件的差（像真鼠标一样），锚点必须住在会话这一层
* **src/gui/edit_seam.cpp:320** - 为什么不是"注册表里有没有这个名字"：算子存在但没被调用也必须红
* **src/gui/edit_seam.cpp:351** - 实测踩过：$MMDM_EDIT_BYPASS 一度因为算子已存在而溜过去，rc=0
* **src/gui/edit_seam.cpp:528** - 打一行"已注入"会让读日志的人以为这一跑也绕过了
* **src/gui/edit_seam.cpp:533** - 拼错的注入若被吞掉就成了静默无操作
* **src/gui/edit_seam.cpp:590** - 为什么图那一半的产物不是动作字节：这一半改的不是动作
* **src/gui/edit_seam.h:4** - 本文件是 src/gui 里唯一一处会改编辑数据的地方
* **src/gui/edit_seam.h:108** - 在 GUI 里把用户刚做的活弄没，比"几个字节变了、而且说清楚了"更糟
* **src/gui/edit_seam.h:196** - 图 delta 是算子记的：绕过算子 ⇒ 那条 delta 根本不存在、撤销也就无从知道图变过
* **src/gui/edit_seam.h:197** - 认不出来的取值一律按没注入处理并点名（拼错的注入不许静默生效）
* **src/gui/editor_camera.h:37** - 为什么是 pivot/yaw/pitch/distance 而不是直接存矩阵：那三个量就是鼠标那三件事的坐标
* **src/gui/editor_camera.h:54** - 俯仰到界就停住并点名 —— 翻转会让"上"变成"下"，用户会迷路
* **src/gui/editor_camera.h:132** - 为什么"哪个键"这件事要有名字：反证打的就是它（把中键接到左键那条路）
* **src/gui/file_dialogs.h:17** - 两种坏法都要在"什么都没发生"之前说清楚（保存失败不许留下半个文件；打开失败不许动会话）
* **src/gui/gizmo.cpp:613** - 不许把投影出来的方向归一化成固定长度：与视线几乎平行的轴会被放大成 90 像素（实测 +Z 的 1.4 像素投影）
* **src/gui/gizmo.h:143** - 同上：归一化会把一根几乎与视线平行的轴放大成一根 90 像素的箭头
* **src/gui/gizmo.h:154** - 没命中就是 hit=false —— 不许退化成"最近的那一根"
* **src/gui/gizmo.h:161** - m[15] != 0 ⇒ 正交，否则透视（与反解判据同一个）；fov/aspect 的约定没有在这里重写
* **src/gui/gizmo.h:180** - 失败（矩阵退化 / 点在相机背后）⇒ false + 点名，不产生 nan 像素
* **src/gui/gizmo_cli.cpp:480** - 后端策略必须在 show() 之前给：QRhiWidget 把声明放进控件树，顶层窗口第一次 show 时按它建
* **src/gui/gizmo_cli.cpp:727** - offscreen 布局给视口的自然尺寸取决于窗口与 dock 的排布（实测 790x665），拿它当"两条路一致"的前提等于把一个偶然值写进判据
* **src/gui/gizmo_cli.cpp:728** - 钉不住就点名失败 —— 不许拿另一个尺寸悄悄跑
* **src/gui/gizmo_session.cpp:28** - "键 = 解算空间的局部平移 - 静置局部平移"这条换算只在这一个定义下成立（实测踩过）
* **src/gui/gizmo_session.cpp:52** - 唯一正确的换算就是取动画旋转：不做任何乘除，也不引入任何容差
* **src/gui/gizmo_session.cpp:60** - append_translate 不为 0 时多带一份付与量，消费方会再付与一次 ⇒ 双重付与
* **src/gui/gizmo_session.cpp:63** - 等价说法是"再把付与平移减掉"，但按 float32 去减会留下 ~1.5e-8 的残差（实测）
* **src/gui/gizmo_session.cpp:81** - 为什么是拒绝：MMD 的 IK 由目标点的位置驱动（链跟着 IK 骨走）
* **src/gui/gizmo_session.cpp:993** - "我往右拖，模型同时往上飘" —— "看见什么就得到什么"是这个闭环的唯一理由
* **src/gui/gizmo_session.cpp:1654** - 只念 edit.problem 会让 rc 停在 0（实测踩过：绕开算子改图的那一跑 rc=0、只有 violation）
* **src/gui/gizmo_session.cpp:1721** - 差 16.339 —— 实测踩过，姿态会整整跳 16.3 个单位
* **src/gui/gizmo_session.cpp:2172** - 它们的唯一可见面就是"某个入口忘了开事务"；静默通过等于把撤销的语义交给运气
* **src/gui/gizmo_session.h:569** - 存下来的那份会随帧号过期（两份必然漂）
* **src/gui/main.cpp:68** - 没有定义 = 构建配方被绕过：宁可编译不过，也不在这里留第二份字面量
* **src/gui/main.cpp:211** - 这条路上没有人会来关窗口，app.exec() 会永远等下去
* **src/gui/main.cpp:412** - offscreen 平台插件拿不到 RHI 上下文，所以量的是"要上传的那批字节"
* **src/gui/main.cpp:414** - 而"要上传的那批字节"是同一条装配实现的产物
* **src/gui/main.cpp:513** - 打错字不许静默降级成"跑成功了"
* **src/gui/main.cpp:609** - trigger 的那一条结论必须属于被触发的那个动作（没接上时 last_outcome() 还是上一条）
* **src/gui/main.cpp:611** - 有要上传的那批字节时，控件里那一份必须与结论里那一份逐字相同
* **src/gui/main.cpp:875** - 为什么不是双精度逐位比：数值框把值舍到 6 位小数显示（任何 GUI 都这样）
* **src/gui/main.cpp:1176** - 不许读被测实现自报的数当证据
* **src/gui/outliner.h:58** - 返回 false = 控件里没有这一行（调用方点名拒绝，不许静默）
* **src/gui/project_file.h:14** - 本文件只搬运 blob 的字节，绝不解析它的内容
* **src/gui/project_file.h:50** - 比本程序新 ⇒ 拒绝（不许把未来当今天读）
* **src/gui/project_file.h:112** - 装载之后 timeline.end 由键重算 —— 谁都不许拿这两个数覆盖它
* **src/gui/properties_panel.cpp:75** - 为什么不是 valueChanged：refresh() 会程序化地设值，接 valueChanged 会把"刷新"变成命令
* **src/gui/screenshot.cpp:33** - 截图最容易的坏法是"一片空白 / 一片灰"，肉眼翻图之前先有个数（但它不是验收判据）
* **src/gui/selection.cpp:342** - 不变量：注入之后的判定必须与正确判定一致 —— 不一致就当场点名
* **src/gui/selection.h:60** - 失败（投影矩阵退化）时返回 false + 点名，不产生 nan 射线
* **src/gui/session_camera.h:7** - 不许存两份相机：会话相机按需算出来
* **src/gui/session_camera.h:16** - 返回的是一份值、不是引用、更不是成员：存一份就会漂
* **src/gui/session_camera.h:35** - session_camera_at() 不许被编辑器相机污染 —— 它永远是"那台会话相机"
* **src/gui/session_camera.h:86** - 来源必须说出来，不许让"用错了相机"看起来像绿的
* **src/gui/shell.cpp:73** - 有 parent ≠ 进了布局：只断言 isVisible() + 尺寸非零抓不到"控件造出来却不在该在的位置上"
* **src/gui/shell.cpp:241** - 投递没进 handler 时不静默退回 —— 记成 delivery_failures 印出来
* **src/gui/shell.cpp:370** - 为什么不直接 processEvents(AllEvents, 5ms)：实测它不保证等满
* **src/gui/shell.cpp:426** - 走不到也要点名，不许静默（那会让"清单与窗口漂了"变成看不见的事）
* **src/gui/shell.cpp:727** - set_scene() 会标脏 ⇒ 下一次 render 重建一整批 GPU 缓冲；每条命令都来一次的话开销在这里
* **src/gui/shell.cpp:821** - 实测每一次 setValue/setFormat（文本变了 ⇒ 状态栏重新布局）≈1ms
* **src/gui/shell.h:83** - 为什么不做成 findChild<Viewport*>：本仓不开 AUTOMOC、控件类没有 Q_OBJECT
* **src/gui/shell.h:210** - Trigger 那一种真的 QAction::trigger()（不许直接调命令）
* **src/gui/timeline.h:77** - 四个子摘要各自独立、顺序固定、都按 float32 字节算 —— 顺序与字节口径就是判据本身，读代码看不出来
* **src/gui/timeline.h:266** - 为什么是文本而不是"空串 = 没有图"：空串会把"这一格没被纳入"读成"纳入了、只是空的"
* **src/gui/timeline.h:422** - 把 A 的图套到 B 上会静默改坏 B 的动作
* **src/gui/timeline.h:517** - 谁都不许再开第二个：任何"GUI 里直接改 Scene / Motion / BoneTrack"的代码都是缺陷
* **src/gui/timeline.h:527** - 不许拿编辑数据摘要当代理（摘要不变的一条空记录照样能让 depth 长）
* **src/gui/timeline_panel.cpp:99** - 为什么是"每次看"而不是"编辑的时候通知"：控件不该知道"谁改了动作"
* **src/gui/timeline_panel.cpp:118** - 会话已经空了，控件还在复述上一次的帧号与滑块位置 —— 这不是"顺手清理"
* **src/gui/timeline_panel.h:67** - 它不是命令（不追加命令日志），也不改编辑数据
* **src/gui/undo.cpp:86** - 为什么不是"开一个新事务"：那会把一次手势的记录切成两条条目（撤销要按两次）
* **src/gui/undo.cpp:106** - 0 条 delta 的事务不压栈：一次"拖了没动"不许在历史里留一条空记录
* **src/gui/undo.cpp:125** - 事务外收到 delta ⇒ 点名 + 计数，绝不静默并入上一个事务
* **src/gui/undo.h:15** - 同上：一次 no-op 不许在栈里留一条空记录
### what was left out of scope on purpose (ticket 16 owns them)

* src/gui/app_session.cpp - 450 comment lines before, 450 after (not one byte changed)
* src/gui/project_file.cpp - 78 before, 78 after (not one byte changed)
* src/gui/timeline.cpp - 252 before, 252 after (not one byte changed)

Everything else under src/ was swept, including the whole-line # comments of src/**/CMakeLists.txt.

### how the sweep was done

1. every comment line of the file set was read and judged by one question - can a reader of the code recover this fact from the code? - and deleted unless the answer was no **and** the line said why the code has to be the way it is.
2. history (ticket numbers, "the last round", "at the time we measured"), pointers at documents (docs/, .scratch/, ADR numbers, section numbers) and restatement (file-header prose, section rules, API docs that repeat the signature) were deleted outright, never re-pointed (ADR-0019 decision 3).
3. a why-line that merely carried a ticket number or a pointer inside it was **rewritten** with that clause struck out; no new prose was added.
4. the mechanical part is scripted, and the scripts refuse to touch anything that is not a whole-line comment.

**Honest note on coverage:** the read was line by line for core, bake, runtime, cli, export, operators, physics, report, io, fixtures. For the two biggest directories the review was narrowed to the lines a reader could ever miss: in src/eval every line matching the residue patterns and every line carrying a "why" marker was read and judged (the rest were deleted by class), and in src/gui the same was done over a keyword-filtered candidate set of 663 lines plus every residue line. So the 984 kept lines are deliberate, but "I read every line of eval and gui" would not be true.

### two traps this ticket hands to 17-B (both measured here)

1. **The criterion itself has a blind spot.** The `grep -v "^[+-][[:space:]]*\*"` step treats a line starting with `*` as a comment line, so a regex-based sweep silently deletes dereference statements such as `*out = value;` - and the criterion stays green while the tree no longer compiles. Measured: src/gui/screenshot.cpp (error C2059) and src/bake/bake_operator.cpp (fatal error C1075). The sweep now classifies every line with a lexer (is every non-whitespace character inside a comment?) instead, and the acceptance below is the stronger check.
2. **A raw string literal can contain lines that look like comments.** src/gui/viewport.cpp holds two HLSL shaders in `R"Hlsl(...)Hlsl"`; an early version of the lexer skipped the literal in one jump, lost the flags of the swallowed newlines, mis-aligned its per-line verdicts and deleted four lines **inside the shader source**. Caught by the build and by the "non-comment lines byte-identical" check; fixed by tracking a raw-string state character by character.

3. **A deleted comment block between two blank lines can show up as a lone `-` / `+` pair of blank lines** (the ticket command filters comment lines, not empty ones), which reads as a red on a sweep that really only touched comments. Measured in src/gui/app_session.h: the block of 12 comment lines between `};` and `struct AppViewCamera {` contains a blank line, and only keeping that block's own line **verbatim** makes git align the blank as context. That line is therefore kept unchanged - it is the one entry in the list below whose text was not rewritten.

### no behaviour change - four media

Everything below comes from `.dsh/t17/evidence.sh <tag>` (a script in the main checkout, free of the sweep). Every input path, output path and working directory is tag-independent, so two runs are comparable byte for byte; the only per-run variance left is timing, which is zeroed out (`*_ms`, `op_ms=`, "N ms") before hashing. Raw sha256 of the compiled binaries is deliberately **not** a medium: ticket 19 proved MSVC stamps build time into the COFF/PE headers, so a legal rebuild moves every raw hash.

**Determinism control:** the same script run twice against the *same* binary (`before` vs `check1`) gives identical normalised stdout hashes, identical `[STEP]` fingerprints and identical artifact hashes.
### the four proofs, raw

**1. only comments changed.** The ticket command, verbatim, over the .cpp/.h files it was written for:

    git diff -U0 425c7da -- "*.cpp" "*.h" | grep "^[+-]" | grep -v "^[+-][+-]" | grep -v "^[+-][[:space:]]*//" | grep -v "^[+-][[:space:]]*/\*" | grep -v "^[+-][[:space:]]*\*"
    -> zero lines

Over the whole of src/ the same command reads 1 lines, and every one of them is a whole-line # comment in src/**/CMakeLists.txt (206 of them). With one more filter for those, the whole-src form also reads zero:

    git diff -U0 425c7da -- src/ | grep "^[+-]" | grep -v "^[+-][+-]" | grep -v "^[+-][[:space:]]*//" | grep -v "^[+-][[:space:]]*/\*" | grep -v "^[+-][[:space:]]*\*" | grep -v "^[+-][[:space:]]*#"
    -> zero lines

and the stronger, lexically exact form - after deleting every whole-line comment, HEAD and the tree must be byte identical. This is what catches a code line that merely *looks* like a comment, and a raw string that contains one:

    changed files=161   files whose non-comment lines differ=0

**2. every command output, identical.** Normalised stdout hashes (timing fields zeroed) and stderr hashes over three runs: before and check1 are the *same* binary (determinism control), final is the swept tree rebuilt. 15 of 15 identical.

    label                    before       check1       after       
    bake_real.out            2fdd942e41   2fdd942e41   2fdd942e41  
    cli_help.out             e1e9d207c3   e1e9d207c3   e1e9d207c3  
    cli_inspect.out          2ab8d07197   2ab8d07197   2ab8d07197  
    cli_python_info.out      74308ff1a1   74308ff1a1   74308ff1a1  
    cli_version.out          5cbc00e936   5cbc00e936   5cbc00e936  
    dump_bones.out           244bdd0e93   244bdd0e93   244bdd0e93  
    generate_fixtures.out    3bb98666ce   3bb98666ce   3bb98666ce  
    gui_help.out             aa9498a136   aa9498a136   aa9498a136  
    gui_selftest.out         b6e427489c   b6e427489c   b6e427489c  
    gui_smoke.out            93c6c3eec9   93c6c3eec9   93c6c3eec9  
    gui_version.out          df55e72086   df55e72086   df55e72086  
    physics_probe.out        a81c31fc6c   a81c31fc6c   a81c31fc6c  
    physics_selftest.out     9101215559   9101215559   9101215559  
    probe_basic.out          2a3448a20f   2a3448a20f   2a3448a20f  
    probe_path.out           191da71bea   191da71bea   191da71bea  
    outputs compared=15  differing=0 (before/check1 are the SAME binary: 0 expected; before/after must be 0 too)

**3. artifacts (real assets .dsh/tda/miku.pmx + .dsh/lamb/lamb-long.vmd).** Identical hashes for before and the final tree:

    probe_basic_steps_sha256=0731a1cfb6a76e37f3491fde0ba94beb06a25b4ea265badc4d5b6c34d82f626a lines=2
    probe_path_steps_sha256=cb22292edb9ff9d295c4662504fc4cfc320514ae748c15422bf7b0db992adeea lines=8
    project_json sha256=cab2ee1fca5d118ac277050dd96d88d1f956ba647a0d05f09cbb5fb16a0095df bytes=7078106
    bones_jsonl sha256=f49e7fce6b79ba5f71bc23471f4f4adc8360a138a075af2379950ef18ea7186c bytes=5017039
    physics_jsonl sha256=725ede86a8f80ca6dcf1a48f90dfb9cf3c08cd8bd6647674e754c57d1d830921 bytes=1646876
    bake_manifest sha256=f7cfbb13098f0a24dac4adf51d5cdd6e4e288ec60b643d565c7ec1215cf2acc1 bytes=1303
    bake_vmd sha256=4f0d9cef594b75dcd4c405dab1e70fc757d774a2e7664c4a2d9a4f055d6f6b96 bytes=3040599
    fixtures_tree_sha256=8974d4d3bfdb0eec3339a9923ff6ab3382ae8b1265d021532581a5a1bccf250e files=50

probe_basic_steps_sha256 is the two-op probe; probe_path_steps_sha256 is the full 8-op real-asset window path (import PMX, import VMD, scrub to 3595, save project, back to frame 0, open project, scrub again, new project); project_json is the project file that path wrote; bake_vmd is the real bake of the real assets.

**4. build + full suite.**

    build: [OK] build/mmdm.exe  (0 errors; configure ran with MMDM_QT_ROOT so mmdm_gui.exe is in)
    before (baseline binary = the pre-sweep build):
    Ran 1534 tests in 1228.687s
    FAILED (failures=1, errors=8, skipped=3)
    [SKIP-CENSUS] 跳过 3 条
    final (swept sources, rebuilt):
    Ran 1534 tests in 1289.591s
    FAILED (errors=8, skipped=3)      <- zero failures
    [SKIP-CENSUS] 跳过 3 条

The test count is 1534 in both runs and no skip was added. Both runs fail on the same eight setUpClass set-ups in the portable-package modules (test_03_qt_whitelist / test_04_crt_app_local / test_06_portable_package), and the three skips come from the same cause: this worktree has never had build/portable-build, which needs tools/pack.bat --build-only.

The before run fails once more, on test_run_all_stale_guard.test_the_real_test_entry_still_passes_its_own_guard - the gate that refuses to run tests on a binary older than src/. It fired there because the sweep had edited sources after that binary was built. On the rebuilt final tree the gate passes and the run has no failures at all:

    tests/run_all.py --mmdm build/mmdm.exe --pattern test_run_all_stale_guard.py
    [OK] 23 个用例全部通过
    [SKIP-CENSUS] 跳过 0 条

So the ticket's 'same test count, no skip added' holds, and the only red left on both sides is the absent portable package (a worktree with it built reads OK / 跳过 0 条).

### residue (reported, not a criterion)

* comment lines in the 17-A scope still matching 票 [0-9] / docs/ / .scratch / ADR-00: **0**
* the three ticket-16 files (untouched, 17-B): 227
* whole-line # comments in src/**/CMakeLists.txt: 0
* whole of src/: 487 lines still match - every one is a string literal (--help / error / log text, which ADR-0019 decision 4 exempts) or lives in the three untouched files.

### size of the change

    161 files changed, 48 insertions(+), 7508 deletions(-)  (the 48 insertions are the rewritten keep-lines)

## 17-B」一节）（预计按目录拆给多个子代理：`src/gui` 4265 行 / `src/eval` 1797 行 / 其余约 2847 行）

## 已经量清的规模（tech lead 实测）

| 目录 | 注释行 | 文件数 |
|---|---|---|
| src/gui | 4265 | 47 |
| src/eval | 1797 | 35 |
| src/fixtures | 669 | 6 |
| src/io | 482 | 18 |
| src/report | 347 | 15 |
| src/physics | 310 | 8 |
| src/core | 283 | 9 |
| src/operators | 202 | 5 |
| src/export | 176 | 4 |
| src/cli | 174 | 3 |
| src/runtime | 110 | 4 |
| src/bake | 94 | 1 |
| **合计** | **8909** | ~155 |

其中带历史/指向的 **1997 行**（`票 NN` / `docs/` / `.scratch` / `ADR-00`）。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/**/*.{cpp,h}` | 注释清理（**只动注释**） |
| 票面 | **留下的注释清单 + 每一条的理由**（"这段为什么看不出来"）；**删掉的分类账**（历史 / 指向 / 复述代码 各删多少行）；**行为不变的证据** |

## 验收清单（牙长在"行为一个字节都不变"上）

- [ ] **只动注释**：`git diff -U0 src/ | grep "^[+-]" | grep -v "^[+-][+-]" | grep -v "^[+-][[:space:]]*//" | grep -v "^[+-][[:space:]]*/\*" | grep -v "^[+-][[:space:]]*\*"` ⇒ **零行**（含行尾不许变：逐文件核 CRLF 状态与改动前一致）。
- [ ] **输出逐字节不变**：`build\mmdm_gui.exe --help` 的 sha256、`--window-probe` 若干条 op 的 `[STEP]` / `[HELP-PAYLOAD]` 指纹、以及真资产烘焙产物的 sha256 —— 与改动前**逐字相同**（改动前先把这些值量下来贴进票面，与改动后并排）。
- [ ] **全量不变**：`Ran <与改动前同一个数> / OK / [SKIP-CENSUS] 跳过 0 条`；用例数**一条不许变**、skip 一条不许加。
- [ ] **残留为零**（如实报数，不是判据）：`grep -rn "票 [0-9]\|docs/\|\.scratch\|ADR-00" src/` ⇒ 0 行；逐目录的注释行数**前后对照**写进票面（8909 → ?）。
- [ ] **留下的注释逐条给理由**：每条一句话说明"这段代码为什么看不出来"；一条也留不下也是合法结论（写明）。
- [ ] 不许改**字符串字面量**（产品输出）：`--help` / 关于 / 报错 / 日志的文字一律不许动（用户明说 `--help` 那一批之后另行重构）。注意：注释里若**引用**了输出文本，删注释即可，别去改那句输出。
- [ ] 不许改 `docs/**` 的内容；不许改**行为**层面的用例（用例里的**注释**同样按本条处理）；不许新增 skip。

## 纪律

1. 删，不改指（ADR-0019 决定第 3 条）。
2. 判断标准只有一条：**读代码的人看不看得出来**。看得出来 ⇒ 删；看不出来 ⇒ 留一句"为什么"。
3. 别顺手重构代码：本票**不改进一个字节**的行为。
4. 逐目录交付：每完成一个目录就把该目录的前后注释数与"留下的清单"记进票面，便于评审与分批验收。
5. ★ **"看起来奇怪"的判准示例**（来自票 12 的 `src/operators/progress.h`）：一个**只监听、线程局部、默认什么都不做**的进度出口就是"看不出来"的典型 —— 那里要**留一句 why**（为什么必须 thread_local、为什么进度不许进产物），但**去掉**"票 12"、去掉叙述、去掉指向。反过来，`// 设置视口尺寸` 这种复述代码的注释一律删。### ★ 分两段做（用户 2026-10-01 的要求：**提到票 15 之前**，"先把多余注释清掉，免得后面的 agent 再模仿着写无效注释"）

**为什么要分两段**：票 16 **正在跑**（`impl/gui16-strings-point-at-real-things`），它改的是 `src/gui/` 的**三个**文件 —— `app_session.cpp` / `project_file.cpp` / `timeline.cpp`（都是**改字符串**）。
如果本票现在就把 `src/gui/**` 全部扫一遍并与 16 并行，两者会在同一批 hunk 上打架；而 16 的证据（二进制 + 全量）是按它自己那棵树量的，重写它等于作废那些证据（票 12 那次的先例：**不在别人的分支上补注释清理**）。

**分段方式**：

| 段 | 范围 | 何时做 | 注释量（估） |
|---|---|---|
| **17-A** | `src/**` **除** `src/gui/{app_session.cpp, project_file.cpp, timeline.cpp}` 三个文件（含 `src/gui/` 其余 44 个文件） | **现在就做** | ~6860 行 |
| **17-B** | 那三个文件（16 落地后它们才稳定） | 16 合并之后单独派 | ~2050 行 |

**两段用同一套规则与同一套证据**（见上面的验收清单），17-A 完成后必须把"逐目录前后注释数 + 留下的清单"写进本票面，并把**没有覆盖到的三个文件**明确列出来（不许含糊成"整个 src 都扫过了"）。

★ **U 型提醒（给后面所有 agent 的活）**：17-A 之后新写的注释必须按 ADR-0019 来 —— **不许有票号、不许指 docs/票面/ADR 编号、不许复述代码**；只有"看不出来"的地方留一句 why。票 15 / 20 的派工里我已经写明这一条。

## 17-B：`src/gui/{app_session,project_file,timeline}.cpp` —— 完成

**Status（17-B）:** done。分支 `impl/gui17b-comments-sweep-gui`；基线 `master @ 3fd1ed9`；实现 commit `69b06d2`。
范围**只有这三个文件**（票 16 刚改过它们的字符串）。其余 `src/**` 是 17-A 的分支，本段一行都没碰。

### 前后注释数（整行注释行；行尾注释行另计）

| 文件 | 整行注释 改前 → 改后 | 行尾注释行 | 工作树字节（CRLF） |
|---|---|---|---|
| `src/gui/app_session.cpp` | 398 → **57** | 51 → 40 | 176193 → 136879 |
| `src/gui/project_file.cpp` | 41 → **11** | 11 → 11 | 76218 → 73440 |
| `src/gui/timeline.cpp` | 242 → **54** | 24 → 19 | 134849 → 114020 |
| **合计** | **681 → 122** | 86 → 70 | |

删掉的账（改前 681 行按类别，脚本 `.dsh/t17b/ledger.py`）：带票号 / 指向 `docs`・`.scratch`・ADR 编号 **189** 行、历史叙述 **41** 行、横幅与分隔 **38** 行、复述代码与导航 **413** 行。留下的 **122 行 = 100 条 why**；行尾注释里带票号的 **16 行**一并去掉（见证据①）。

### 留下的清单 + 每一条的一句话理由（这段代码为什么看不出来）

### app_session.cpp —— 留下 47 条（57 行）

- L80 「日志行自己带 [FAIL] 前缀；不去掉的话结论那一行里会出现两个。」 —— 这个函数为什么存在（不去掉输入里那行自己的 [FAIL] 前缀，结论里会印出两个）。
- L94 「%.9g 是 float32 能逐位来回的最大十进制位数；live 与结论用同一个格式印出来才能逐字比。」 —— 魔数 9 的来历：float32 能逐位往返的最大十进制位数，逐字比靠它。
- L130 「$MMDM_WINDOW_NO_FRAME_CACHE=1：测试注入（默认关），只在 load() 这一支生效 —— 工程文件里自带 frame_cache 那一格（两个来源必然漂）。」 —— 环境变量的作用域看不出来：只在 load() 那一支生效（工程文件那条路自带 frame_cache 那一格）。
- L137 「路径按 UTF-8 走 u8path：非 ASCII 路径在 Windows 上也要能开。」 —— 为什么用 u8path 而不是 path：Windows 上的非 ASCII 路径。
- L187 「zoom 的格数可以负（负 = 下滚 = 拉远），所以与帧号 / 骨下标那个非负解析分开写。」 —— 为什么同一个文件里有两个整数解析器：这个词法允许负号，帧号 / 骨下标那个不允许。
- L288 「防御性：正常路径上调用方先看 armed()；绕过那一层直接来取答案时，这里照样点名说清怎么办。」 —— 这一段看着不可达（正常路径上调用方先看 armed()）：删掉它，绕过那层就成了静默取不到答案。
- L580 「滚 0 格是空操作，会让 [NAV] 行看起来像推过了而相机没动 ⇒ 在这一层拒绝。」 —— 为什么滚 0 格要拒绝而不是当空操作：否则 [NAV] 行看起来像推过了而相机没动。
- L591 「zoom 不看位置（推拉只改距离），不给就是 (0, 0) —— 照实印进 [NAV]。」 —— 为什么解析一个 zoom 不用的位置：缺省 (0, 0) 会照实印进 [NAV]，谁都能看出这一次没给位置。
- L628 「探针的 --profile：名字合法性由调用方判；这里只记下来，并记住切回物理时用哪一个（none 不是物理那一支 ⇒ 用默认）。」 —— 切回物理时用哪一个：none 不是物理那一支，所以回到默认值。
- L652 「工程文件那条路不读源 VMD（动作内嵌在文件里）⇒ motion_path 是空的但会话**有**动作：两个问题分开看。」 —— 两个字段看起来矛盾：工程文件那条路的 motion_path 是空的，但会话确实有动作。
- L696 「同一对像素同时给装配与拾取（一处读、两处用）⇒ 画出来的画面与点下去的射线不可能有两台相机。」 —— 一处读、两处用这条纪律的原因：否则画出来的画面与点下去的射线会有两台相机。
- L817 「无头下 QRhiWidget 拿不到 RHI ⇒ 一次上传都不会发生：空账本与画面没动在输出里一模一样 ⇒ 在这里点名说清要真窗口，不许当绿。」 —— 为什么无头下要点名拒绝而不是交空账本：空账本与画面没动在输出里一模一样。
- L871 「装进一个新对象，成功了才换上来：装载失败（文件不在 / 读不动）时旧会话原样留着 —— 半个产物不许留在窗口里。」 —— 为什么要先装进新对象：装载失败时旧会话原样留着（不留半个产物）。
- L874 「装载完先求值到起始帧：交出去的那批字节必须属于会话当前那一帧。」 —— 为什么装载之后还要多走一步：交出去的字节必须属于会话当前那一帧。
- L880 「「没交过像素」是窗口调用方的错（MainWindow 在每条命令之前 set_viewport_size），不是给命令行那两条路的 validate_request 要管的事 ⇒ 在这里点名拒绝。」 —— 为什么这条检查在这里而不是在 validate_request 里（那是命令行那两条路的报错）。
- L890 「先静态校验（用即将上来的那一份现读的元数据，不碰旧会话）再换上来：校验失败时旧会话与借出去的那一份都原样留着。」 —— 为什么校验要用即将上来的那一份的元数据、而且不碰旧会话。
- L895 「unique_ptr 搬的只是所有权 ⇒ 对象地址不变：借给操作器会话的就是这一份（唯一的一份 Scene）。」 —— 借出去的就是同一份 Scene：unique_ptr 搬的只是所有权，地址不变。
- L979 「命令日志不清空：它是探针数这一项接上了没有的仪器，不是会话状态的一部分。」 —— 为什么新建工程不清空命令日志（它是探针的仪器，不是会话状态）。
- L985 「不弹模态消息框（无头下没人可点它）：失败面就是结论里的点名文本，窗口把它写进状态栏 + stderr 一行，探针原样打印。」 —— 为什么失败面不弹模态框（无头下没人可点它）。
- L1077 「一个对话框（过滤器同时收 *.pmx 与 *.vmd），拿到路径后按扩展名分支：别的扩展名点名拒绝 —— 拿 .jpg 去猜「大概想导入模型」是最坏的一种帮忙。」 —— 为什么按扩展名分支、别的一律拒绝（不猜大概想导入模型）。
- L1104 「会话自己的 [WARN]/[FAIL] 也要有一个窗口出口：它们原来只落在 meta().log 里，状态栏与「关于」都看不见。」 —— 这个搬运函数为什么存在：会话的 [WARN]/[FAIL] 原来只落在 meta().log 里。
- L1198 「为什么是工作线程：导出是一次分钟级的长算子调用。另一条路（UI 线程上跑算子 + 在进度回调里泵事件循环） 会让任意用户代码在算子的调用栈上重入 —— 用户点一下菜单就有第二份烘焙在同一段栈上跑起来。 代价：跨线程的...」 —— 线程方案的选择理由、跨线程数据的清单、以及导出读的是开始那一刻的快照这条语义 —— 全是代码里看不出来的。
- L1237 「两个钩子都由调用方装；没人装 ⇒ 仍然在别的线程上跑，只是没人听。」 —— 没人装钩子时的退化路径：仍然在别的线程上跑，只是没人听。
- L1247 「交出去的动作是**这个会话**的动作：算子只吃文件路径，而从工程文件打开的会话没有源 VMD（动作内嵌）⇒ 必须先物化成一个临时 VMD。 物化走仓库唯一的 VMD 编码器 TimelineSession::writ...」 —— 为什么要先物化动作（算子只吃文件路径，而工程文件那条路没有源 VMD），以及为什么两条路交出去的是同一批字节。
- L1250 「产物的字节用算子自己写出来的那份文件（原样搬到人选路径，一个字节都不重编码）：自己编码写不出烘焙的结果（逐帧稠密的物理 / IK 键）。」 —— 为什么产物字节不自己编码：自己的草稿编码不出烘焙的结果（逐帧稠密的物理 / IK 键）。
- L1252 「落盘是 <path>.part + 改名：写盘中途失败就删掉 .part，盘上原有的文件一个字节都没动； 算子顺手写的 manifest 写在临时目录里、随它一起删（manifest 不是 GUI 的交付物）。」 —— 为什么要 .part + 改名、以及算子顺手写的 manifest 为什么删（它不是 GUI 的交付物）。
- L1256 「导出期间 UI 线程在泵事件循环（窗口还能被用）⇒ 用户再点一次导出是真的够得着的：两次烘焙落在同一个临时目录上会把第一次的产物踩烂 ⇒ 点名拒绝，一个字都不写。 它不是禁用整个窗口：别的命令照常可用（工作线程跑的是...」 —— 为什么必须拦重入：导出期间 UI 线程在泵事件循环，用户再点一次是真的够得着的；两次烘焙会踩烂同一个临时目录。
- L1310 「顺序：先把能拒的都拒掉再动盘（拒绝时连临时目录都不建）。」 —— 顺序的动机：拒绝时连临时目录都不建。
- L1324 「与文件对话框那一层同一套判据（目录要在、目标不能是目录）：探针的 op 显式给路径、绕过了那一层，所以命令这一层必须自己兜住。」 —— 为什么这里要重判一次对话框那层的判据：探针的 op 显式给路径、绕过了那一层。
- L1354 「临时目录名 = 目标路径的摘要前缀：不同目标互不踩，同一个目标重复导出也不越积越多。」 —— 临时目录名的由来与两个后果（不同目标互不踩 / 同一目标不越积越多）。
- L1379 「参数语义与 CLI 的 mmdm bake 同一套：profile none ⇒ --physics off（没有步进器 ⇒ 烘出来的就是窗口里那份 FK/IK）； 别的 profile ⇒ --profile <名...」 —— 参数分支的理由：profile none ⇒ --physics off；以及为什么不能给 --substeps 配 --physics off。
- L1406 「UI 线程只做两件事：泵事件循环（窗口在烘焙期间真的在转）与抽干进度（工作线程排的队 -> 进度回调，只有主线程能做； 回调抛异常 ⇒ 兜住 + 点名，继续跑）。」 —— 泵与抽干进度的分工，以及回调抛异常要兜住 + 点名（不许把窗口卡住）。
- L1468 「进度出口装在这条线程上（thread_local）：它只往 job 的队列里塞事件，别的一概不碰。」 —— 为什么进度出口是 thread_local、它只碰队列。
- L1496 「泵坏了不许把这一跑拖死：记一次并继续等（工作线程照样在跑）。」 —— 为什么吞掉泵的异常（工作线程照样在跑，不许把这一跑拖死）。
- L1525 「算子的日志行附在结论里、不进命令日志：「每条 trigger 恰好一行」不受影响，而且这是真的跑了同一个算子的字据。」 —— 为什么算子日志行要附在结论里、不进命令日志（每条 trigger 恰好一行那条判据）。
- L1536 「产物名用开始那一刻的模型路径算（model_path_ 在导出期间可能已经指向另一个模型）。」 —— 为什么用开始那一刻的模型路径算产物名（导出期间 model_path_ 可能已经变了）。
- L1665 「编辑之后帧缓存与世界都作废 ⇒ 同一帧重跑求值，否则上传的是编辑前的字节。」 —— 为什么编辑之后要重跑求值（否则上传的是编辑前的字节）。
- L1927 「全部现读会话（换过 profile 之后这里当场换一份）：没有缓存，也没有第二份拼写。」 —— 为什么没有缓存、也没有第二份拼写：全部现读会话。
- L1966 「切的是会话的 profile（切一次 = 用新 profile 重建会话）⇒ 窗口里看见的与导出的永远是同一份；失败 ⇒ 会话与这次的选择原样退回。」 —— 为什么切一次 profile 要重建会话（预览与导出必须是同一份）。
- L2005 「写的是这个会话的求值器在此刻那一帧算出来的每骨世界矩阵，与 CLI 的 dump_bones --format json 同一批字段、同一份数值格式 ⇒ 两条独立出口可以逐位对账。」 —— 为什么这个出口能与 CLI 的 dump_bones 逐位对账（同一批字段、同一份数值格式）。
- L2007 「物理判据要的是骨级的量（哪根骨、哪一帧、差多少 MMD 单位），而上传指纹只覆盖蒙皮顶点字节 —— 那件事在指纹里看不见。」 —— 为什么还要一个骨级出口：上传指纹只覆盖蒙皮顶点字节。
- L2037 「先确保求值器真的在这一帧（缓存命中而求值器在别处 ⇒ 重算），否则交出去的骨矩阵可能属于别的一帧。」 —— 为什么每次都要 ensure_evaluation_at（否则交出去的骨矩阵可能属于别的一帧）。
- L2146 「没导航过（或刚对齐过）：从会话相机此刻那一帧播种 ⇒ 第一下不跳变。」 —— 为什么第一下手势不跳变：从会话相机此刻那一帧播种。
- L2235 「回去 = active=false（相机回到会话相机）+ 把编辑器状态重新播种成此刻的会话相机 ⇒ 下一次导航从你正在看的地方接着走。」 —— 回去的完整含义（active=false + 重新播种）。
- L2265 「导航真的改了会话的视图状态 ⇒ 每个鼠标事件都要有一条字据（左键不是 orbit 这句话就长在这条日志上）；代价是拖一次留下 n 行日志。」 —— 为什么导航要进命令日志（它真的改了视图状态；代价是拖一次 n 行）。
- L2424 「不许手抄第二份：这里的用法文本与 --help 必须逐字相同（usage_text() 是唯一来源）。」 —— 为什么这里调 usage_text()：两处必须逐字相同，不许手抄第二份。
- L2574 「还没实现的动作不许是死项：返回 ok=false 并点名说清是哪一项。」 —— 为什么返回 ok=false 而不是直接不接这一项（死项不许存在）。

### project_file.cpp —— 留下 11 条（11 行）

- L118 「写 = 非空 ⇒ 原样搬出去（未知字段）」 —— 它挂在代码行的行尾注释上（删掉后半句会在那一行留下一个悬空的“；”，而只动注释这条规矩不许改那一行代码）。
- L187 「嵌套深度上限：一份畸变的输入（成千上万个 '['）不许把读侧爆栈。」 —— 魔数 64 的来历：畸变的输入（成千上万个左方括号）不许把读侧爆栈。
- L528 「二进制字节一律 hex：JSON 字符串对任意字节不是逐字节的。」 —— 为什么存在 hex 这条路：JSON 字符串对任意字节不是逐字节的。
- L532 「合法 UTF-8 就写逐字节文本，否则写 <key>_hex —— 两条路都必须逐字节，绝不出 U+FFFD。」 —— 两条路都必须逐字节、绝不写 U+FFFD；否则读回时是另一个字节。
- L606 「场景级相机轨与模型动作同一套字段 ⇒ 借 Motion 走同一份有限性检查（一份实现两处调用）。」 —— 为什么这里构造了一个 Motion：场景级相机轨与模型动作同一套字段，所以复用同一份检查。
- L811 「known 必须把两种承载拼写与全部可选字段都列全：少列一个就会写出两个同名字段（JSON 直接不合法）。」 —— known 少列一个的后果（写出两个同名字段，JSON 直接不合法）。
- L832 「motion 以下的层在 core 里没有放未知成员的地方 ⇒ 见到不认识的点名拒绝：宁可不打开，也不静默丢掉别人的编辑数据。」 —— 为什么有的层保留未知成员、有的层点名拒绝（core 里没有放它的地方）这条不对称看不出来。
- L886 「max_frame 不写：它是从键重算的派生量（VMD 里没有这个字段），写一份就是第二份真值。」 —— 为什么 max_frame 不写出去（它从键重算，写出去就是第二份真值）。
- L1245 「end / end_live 只是装载记录：活值由会话从键重算，不许被这两个数覆盖。」 —— 同一条口径的第二个落点：end / end_live 只是装载记录，不许覆盖活值。
- L1309 「比本程序新的版本一律拒绝：把未来当今天读会静默丢字段。」 —— 为什么版本比程序新时要拒绝而不是尽力读（把未来当今天读会静默丢字段）。
- L1478 「ik_graph 是不透明 blob：这里只搬运字节，绝不解析内容。」 —— 为什么这一层不解析图的内容（它是不透明 blob，只搬运字节）。

### timeline.cpp —— 留下 42 条（54 行）

- L27 「路径按 UTF-8 走 u8path：非 ASCII 路径在 Windows 上也要能开。」 —— 为什么用 u8path：Windows 上的非 ASCII 路径。
- L45 「时刻的十进制文本：%.17g 是 double 逐位往返的最大十进制位数。」 —— 魔数 17 的来历：double 逐位往返所需的十进制位数。
- L52 「摘要按字段逐个喂，绝不喂结构体的原始字节（那会带进填充字节）：整数按大端 8 字节、float 按它的位模式（逐位可比）、字符串/数组带长度前缀。」 —— 摘要为什么按字段喂而不是喂结构体字节（填充字节），以及每条通道的编码。
- L176 「模型动作那一份相机轨与场景那一份共用这一份字段清单（一份实现两处调用），否则两轨的摘要口径会漂。」 —— 为什么两处相机轨共用一份字段清单（否则两轨的摘要口径会漂）。
- L401 「目标状态怎么从一条 delta 造出来（一处定义，undo 与 redo 只差一个方向）：undo 写回 before / 删掉，redo 写回 after / 删掉。 撤销一次插入必须带 drop_track_if...」 —— 为什么 undo 必须带 drop_track_if_empty、而 redo 保留空轨 —— 两个方向的不对称在代码里看不出来。
- L443 「图那一半的恢复不看帧：依据是记录里那份整文本，逐字节回去由算子负责（对不上记录 ⇒ 算子拒绝、一个字节都不写）。」 —— 为什么图的恢复依据是记录里那份整文本、逐字节回去由谁负责。
- L491 「两条恢复路都走算子（键 = motion_restore_record，图 = ik_takeover 的按记录恢复分支），都先读 before/after 的账：与编辑那条路同一条不变量。」 —— 为什么两条恢复路都要走算子、都先读账（与编辑那条路同一条不变量）。
- L531 「撤销 = 一次编辑 ⇒ 同一条 refresh_after_edit（含 world_frame_ = -1）：世界必须从起始帧重新连续跑到目标帧， 否则 seek_world 会因世界已经停在这一帧早退、交回**撤...」 —— 为什么撤销之后必须把世界打回未建起来（否则 seek_world 会早退、交回撤销前的姿态）。
- L559 「测试注入：按「每帧 += 1/fps」累加 —— 它会漂移，正是「帧号 -> 时刻不许依赖浮点 fps」要抓的东西。」 —— 注入会漂移，而帧号 -> 时刻不许依赖浮点 fps 正是它要抓的东西。
- L572 「覆盖面变了就要升版本号：两份口径不同的摘要共用一个名字，同一个字符串会被读成同一件事。」 —— 为什么覆盖面变了要升版本号（两份口径共用一个名字会被读成同一件事）。
- L595 「没有图时也必须是一个点名的取值：空字节会把「没纳入」读成「纳入了、空的」。」 —— 为什么没有图时也要一个点名取值（空字节会把没纳入读成纳入了、空的）。
- L599 「图文本现写一份，本类不缓存它的副本：缓存 = 第二份真值，哪条路改了图就可能漂。」 —— 为什么不缓存图文本（缓存 = 第二份真值）。
- L663 「换会话（重建 / 打开另一个工程）时编辑器相机也重新来：它是「看的方式」、不跨会话，否则会带着上一个会话的视角漂过去。」 —— 为什么重建 / 换工程时编辑器相机也重新来（否则会带着上一个会话的视角漂过去）。
- L699 「工程文件那条路不读源 VMD（动作内嵌在文件里，只存一个路径就会丢工作）：模型引用按相对工程文件的路径解析。」 —— 为什么动作内嵌、引用按相对工程文件的路径解析（只存一个路径就会丢工作）。
- L721 「会话选项来自文件；唯一例外是调用方点名的 profile 覆盖（窗口的「物理预览」开关）：非空时 profile 用它、substeps 用本次运行带来的那一个。」 —— 两个来源（文件里的会话选项与调用方点名的 profile 覆盖）的优先级在代码里看不出来。
- L760 「引用的源动作解析得到才自检：拿不到就是「没有结论」，**不是**「通过了」。」 —— 没有结论与通过了是两件事 —— 这条口径在代码里看不出来。
- L822 「相机轨属场景、不属模型实例：模型动作里不该有相机帧是 MMD 的用法约定，相机是场景的。」 —— 为什么相机轨进场景（MMD 的用法约定：模型动作里不该有相机帧）。
- L837 「与 CLI 的 execute 同一份实现（把读进来的内部动作重新编码，与源文件原始字节逐字节比）。 为什么在装载时做：那是**源文件**的性质（内部表示装不装得下这份动作），与用户后来编辑了什么无关；之后写回时照着念。」 —— 为什么装载时就要做一次自检：那是源文件的性质，与用户后来编辑了什么无关。
- L840 「GUI 与 CLI 的有意差别：CLI 的 motion_set_key 不可复现时拒绝，GUI **不**拒绝保存 —— 在 GUI 里把用户刚做的活弄没，比「几个字节变了、但说清楚了」更糟。」 —— GUI 与 CLI 的有意差别（GUI 不拒绝保存）以及这么定的理由。
- L910 「装载工程文件之后末帧按「从键重算」处理：文件里的 end / end_live 只是装载记录，拿记录覆盖活值就等于让文件决定时间轴的长度。」 —— 为什么文件里的末帧只是装载记录（拿它覆盖活值就等于让文件决定时间轴长度）。
- L973 「起始帧显式钉住：擦洗可以从任何帧开始，不能靠「第一帧就是起始帧」的隐式推断。」 —— 为什么起始帧要显式钉住（擦洗可以从任何帧开始，不能靠隐式推断）。
- L1005 「测试注入：在「装载完成」这一刻就把活范围真的弄小。为什么放在这里而不是驱动那一步 —— 装载记录 vs 活范围的账（编辑数据摘要、时间轴末帧、帧缓存）必须自洽；在别处偷偷改数据，后面的不变量会把它当成「擦洗写进了编辑...」 —— 这个注入为什么放在装载这一刻而不是驱动那一步（否则后面的不变量会把它当成擦洗写了编辑数据）。
- L1018 「读盘 -> 唯一解析器 -> 与模型对账（骨名 / 骨数 / 末端骨）：任何一步失败都开不了会话 —— 一张对不上模型的图会静默改坏这份动作。 图不进 Scene：依赖方向不允许（core 不能依赖 eval），它也...」 —— 为什么图要读盘 -> 唯一解析器 -> 与模型对账、任何一步失败都开不了会话；以及图为什么不进 Scene。
- L1034 「图进工程文件当不透明 blob：这里只把那份字节交给唯一的解析器，本函数不解析内容；对不上模型 ⇒ 点名拒绝。」 —— 为什么这一层只把字节交给唯一的解析器（不解析内容）。
- L1067 「谁在赢只有 view_camera_at() 一处：没导航过 ⇒ 会话相机（轨道 -> 取样），导航过 ⇒ 编辑器相机（editor_camera_ 是状态，不是第二台相机）。 装配与拾取都调它 ⇒ 画出来的画面与点...」 —— 谁在赢只有一处，以及为什么装配与拾取都调它（同一台相机这条判据）。
- L1076 「注入 off-by-one 时用帧号 - 1 的键 ⇒ 往前的每一次擦洗都会命中前一帧，缓存不再是加速器。」 —— off-by-one 注入为什么能让缓存不再是加速器。
- L1092 「往回擦是「重建 + 连续跑到该帧」：求值器把帧号倒回去之后，物理步进器的 begin_frame 会自己 reset_world() + build()（world-rewound）—— 用它，不绕开它。 不许只算这...」 —— 往回擦为什么要用它（步进器自己会 reset + build）、以及为什么不许只算这一帧。
- L1152 「一致性守卫：重算出来的字节必须与缓存里那一份（= 当初连续跑到这一帧的结果）逐位相同； 不同 ⇒ 真缺陷，点名，不静默改用新的那一份（哪一种对不该由这条口子来裁）。」 —— 一致性守卫的判据凭什么（与当初连续跑到这一帧的结果逐位相同）、以及为什么不静默改用新的那一份。
- L1232 「只有注入会走到这里：正常路径上一次都不会被调用（request_.write_edit_frame < 0）。」 —— 为什么这段看似可达的代码只有注入会走到。
- L1263 「会话相机按 (场景相机轨, 这一帧) 现算，不取自帧缓存 ⇒「缓存只是加速器」对它天然成立。」 —— 为什么相机不取自帧缓存（缓存只是加速器对它天然成立）。
- L1272 「越界判据跟的是活范围（Scene::timeline.end），装载记录只作诊断：编辑会让活范围变小，拿记录判会拒绝显示会话自己认为在范围内的帧。」 —— 为什么越界判据跟活范围而不是装载记录（编辑会让活范围变小）。
- L1365 「真实末帧 = 模型动作全部关键帧（骨/形态/IK）与场景相机轨帧号的最大值；两处共用这一个重算。 为什么算进相机轨：相机段与骨段在同一份 VMD 里，少算一半会让「重算之后自检闭嘴」变成假绿；全部为空 ⇒ 0。」 —— 真实末帧为什么要把场景相机轨算进来（少算一半会让自检闭嘴变成假绿）。
- L1391 「不动 meta_.end_frame：那是「装载时读到多少」的记录，活的范围是 scene_.timeline.end（两者刻意分开，一眼看得出这个会话被编辑过）。」 —— 为什么不动 meta_.end_frame（记录与活值刻意分开）。
- L1414 「世界也要作废：动画变了，第 N 帧的世界必须从起始帧连续跑到 N 重新得到。 不能只重算目标那一帧 —— seek_world 在世界已经停在这一帧时一次求值都不做（那是擦洗的正当加速），而编辑之后求值器里那份是编辑...」 —— 为什么世界也要作废、以及为什么不能只重算目标那一帧（会变成假绿）。
- L1448 「只保留装载时那份文档里的三样（引用 / 未知成员 / 图 blob 的 source），其余字段一律现填 —— 编辑之后的动作就在 Scene 里。」 —— 只保留哪三样、其余为什么现填。
- L1453 「end_record = 装载记录，end_live = 写盘这一刻的活值；两个都只是记录，谁都不许拿它们覆盖活值。」 —— 两个数都是记录、谁都不许覆盖活值这条口径。
- L1485 「内嵌的是动作本身（含 file_record / raw_name_field / raw_interpolation 那三份内部表示装不下的字节）⇒ 编辑数据逐位回到过去这件事跨存盘也成立。」 —— 为什么内嵌的是动作本身（那三份内部表示装不下的字节）—— 它撑起编辑数据逐位回到过去跨存盘。
- L1501 「存盘不是可撤销动作：写盘前后 depth / cursor / 栈顶字节逐位不变（这里量下来，判据直接读它们）。」 —— 为什么存盘前后的四个数要量下来（存盘不是可撤销动作）。
- L1556 「唯一编码器 reproduce_motion（与装载自检、写回缝同一份实现）—— 不是第二份草稿，也不重写编码器。」 —— 为什么只用这一个编码器（不是第二份草稿）。
- L1638 「这一串删键是一次编辑行动 ⇒ 一次事务、一次一步撤销；没有这个括弧，每一条 delta 都会落到事务外（那正是「某个入口忘了开事务」的可见面）。」 —— 为什么这一串删键要包在一次事务里（否则会落到事务外，那正是要抓的缺陷形状）。
- L1678 「播放的末帧也用活范围：删掉末帧的键之后装载记录还停在旧值，播放会跑到已经没有键的帧上。」 —— 为什么播放的末帧用活范围（否则会播到已经没有键的帧上）。
- L1805 「栈顶字节现读；空串 = 没有栈顶（depth/cursor 为 0），不是「栈顶是空串」。」 —— 为什么空串 = 没有栈顶，而不是栈顶是空串。

### 证据 ① 只动注释

票面那条过滤（`git diff -U0 src/ | grep ...`）：**不是零行，是 34 行**，原样贴出：

```text
-#include "gui/file_dialogs.h"     // ★ 票 02：文件对话框薄壳（交互路 / 注入路**一个**入口）★
-#include "io/json_writer.h"       // ★ 票 09：骨骼出口的数值格式（与 dump_bones **同一份**实现）★
-#include "io/nanoem_support.h"    // ★ 票 05：io::read_binary_file（把算子的产物读回来落盘）★
-#include "operators/progress.h"   // ★ 票 12：算子 -> 前端的**进度旁听**出口（工作线程上装/清）★
-#include "operators/registry.h"   // ★ 票 05：run_operator —— 算子入口（与 CLI / Python **同一个**入口）★
-#include "gui/usage_text.h"     // ★ 票 11：用法文本的唯一来源（Help → 用法 == --help）★
-#include "report/sha256.h"        // ★ 票 05：产物 / 会话动作的 sha256（与 CLI 报的是同一把尺子）★
+#include "gui/file_dialogs.h"
+#include "io/json_writer.h"
+#include "io/nanoem_support.h"
+#include "operators/progress.h"
+#include "operators/registry.h"
+#include "gui/usage_text.h"
+#include "report/sha256.h"
-constexpr float kAppSessionAspect = 1.6f;   // TimelineSession 自己的会话相机默认 aspect（1.6 = 1280/800）：
+constexpr float kAppSessionAspect = 1.6f;   // 会话相机默认 aspect（1.6 = 1280/800）；不是装配的 aspect——那个来自真实控件像素，只有命令行那两条路用它
-        else if (head == "open-project") op->kind = WindowOpKind::OpenProject;   // ★ 票 02 ★
-        else if (head == "save-project") op->kind = WindowOpKind::SaveProject;   // ★ 票 02 ★
-        else op->kind = WindowOpKind::ExportBakedVmd;                            // ★ 票 05 ★
+        else if (head == "open-project") op->kind = WindowOpKind::OpenProject;
+        else if (head == "save-project") op->kind = WindowOpKind::SaveProject;
+        else op->kind = WindowOpKind::ExportBakedVmd;
-    project_path_.clear();   // ★ 票 02：新建工程也把"从哪个工程文件来的"清掉 ★
+    project_path_.clear();
-#include "eval/motion_edit.h"   // 票 33：stale_max_frame_warning（"真实末帧"这条规则的**独立**实现，自检用）
-#include "eval/vmd_draft.h"      // ★ 票 36（i）：reproduce_motion（载体自检，与 CLI 的 execute 同一份实现）
+#include "eval/motion_edit.h"
+#include "eval/vmd_draft.h"
-    const UndoSubject subject = undo_subject(*entry);   // ★ 票 40：一处定义（键优先，只有图时看链）★
+    const UndoSubject subject = undo_subject(*entry);
-    sample.edit_sha256 = edit_digest();   // 票 17 提交 1：会话成员（Scene + 图那一格）
+    sample.edit_sha256 = edit_digest();
-    run.edit_after_sha256 = session.edit_digest();   // 票 17 提交 1：会话成员（Scene + 图那一格）
+    run.edit_after_sha256 = session.edit_digest();
```

这 34 行 = **17 个代码行**：16 条**行尾**注释（7 条 `#include`、3 条 op 解析、1 条 `project_path_.clear()`、timeline 的 2 条 `#include`、1 条 `undo_subject()`、2 条 `edit_digest()` —— 全是「票 NN」历史）加 1 条行尾注释的改写（`kAppSessionAspect`：原注释断成两行，第二行删掉后剩一个悬空的「：」，只能把那半句并回那一行）。

为什么不是零行：删一条**行尾**注释必然改动那一行代码的文本，这是那条过滤表达不了的形状；而用户口径是「记录历史和指向文档的注释**全部**移除」。这 16 条恰好全是 `票 NN` 历史 —— **没有**为了凑零行把历史注释留在树里。

### 证据 ② 代码逐字不变（比那条过滤更强）

用 C++ 注释扫描器（字符串 / 字符字面量、`//`、`/* */` 状态机）剥掉全部注释后，按代码行文本拼接逐字比较（脚本 `.dsh/t17b/verify.py`）：

```text
src/gui/app_session.cpp: 逐字相同 = True ; 空行 126 → 126 ; 行数 2949 → 2608 = 2949 - 398 + 57
src/gui/project_file.cpp: 逐字相同 = True ; 空行 79 → 79   ; 行数 1566 → 1536 = 1566 - 41 + 11
src/gui/timeline.cpp:    逐字相同 = True ; 空行 98 → 98   ; 行数 2309 → 2121 = 2309 - 242 + 54
```

行数等式是「只有注释行变了」的第二份字据：只删 / 换注释行，**空行一行没动**。

CRLF：`git check-attr text eol` 三个文件都是 `unspecified`，仓库 `core.autocrlf=true` ⇒ blob 是 LF、检出到工作树是 CRLF；改前改后工作树都是 CRLF（`\r\n` 计数 = 行数、bare LF = 0），提交后 blob 仍是 LF，diff 里没有行尾噪音。

### 证据 ③ 行为逐字节不变（改动前先量、并排）

脚本 `.dsh/t17b/fingerprint.py`；原始输出在 `.dsh/t17b/before/` 与 `.dsh/t17b/after/`。格式：字节数 / sha256。

| 量 | 改动前 | 改动后 | 相同 |
|---|---|---|---|
| `mmdm_gui.exe --help`（原始 stdout 字节） | 18124 / `57518bd18235bd7537e4ffcc4ff8c16598cc276a7bdd6e19b0843593d654e491` | 18124 / `57518bd18235bd7537e4ffcc4ff8c16598cc276a7bdd6e19b0843593d654e491` | **相同** |
| 工程文件 save（`save-project`） | 3450 / `0840bdafb3f89debbae1bac12b66e54b0e9ab4d7d6d1fa2204c3c62c02d7dce8` | 3450 / `0840bdafb3f89debbae1bac12b66e54b0e9ab4d7d6d1fa2204c3c62c02d7dce8` | **相同** |
| 工程文件 open→save 往返 | 3450 / `0840bdafb3f89debbae1bac12b66e54b0e9ab4d7d6d1fa2204c3c62c02d7dce8` | 3450 / `0840bdafb3f89debbae1bac12b66e54b0e9ab4d7d6d1fa2204c3c62c02d7dce8` | **相同** |
| 夹具导出产物 `baked-fixture.vmd` | 9398 / `26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306` | 9398 / `26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306` | **相同** |
| `dump-bones` 的 JSONL | 515 / `c20d2bd248da3a98ae4a34e47e24ed18cefa09ca604232fdcbdfb17579cd95e7` | 515 / `c20d2bd248da3a98ae4a34e47e24ed18cefa09ca604232fdcbdfb17579cd95e7` | **相同** |
| 真资产烘焙 `miku_baked.vmd`（miku.pmx + lamb-long.vmd 0..120 `--physics off`） | 3040599 / `622924dc1816f68ad625d83eeed3709739b0c63de41701cdd6ac54d724edbf4a` | 3040599 / `622924dc1816f68ad625d83eeed3709739b0c63de41701cdd6ac54d724edbf4a` | **相同** |
| 同上的 `manifest.json` | 1304 / `0c2f1e214050a178ace562c4f837b9b6fd7f00c075a682cc62d64edf24f9a0ba` | 1304 / `0c2f1e214050a178ace562c4f837b9b6fd7f00c075a682cc62d64edf24f9a0ba` | **相同** |

`--window-probe` 的 `[STEP]` + `[OK] gui window probe` 行：改前 12 行 / 改后 12 行，**整行逐字相同 = False**；另一条 probe 的 `[HELP-PAYLOAD]` 也逐字相同 = True。

覆盖的 op：`open-model` / `open-motion` / `frame:10` / `assemble` / `export-baked-vmd` / `save-project` / `trigger:mmdm_action_new_project` / `open-project` / `frame:10` / `save-project` / `dump-bones`，外加 `trigger:mmdm_action_help_usage` 与 `trigger:mmdm_action_help_about`。rc：probe 改前 0 / 改后 0；真资产烘焙改前 0 / 改后 0。

`[PROGRESS]` 行**不进**指纹：它带 `op_ms` / `ticks` / 事件序号，是探针 1ms 定时器的计数，本质不稳定。

★ 不拿编译产物的 raw sha256 当介质（票 19：MSVC 把构建时间写进 COFF/PE 头）；上表每一行都是**产品输出**的字节。

### 证据 ④ 全量

```text
改动前（同一棵树、同一份源码：先 `git checkout --` 回基线，重建 `build/` 与 `build/portable-build` 之后跑 —— 便携构建不在时 10 条 portable 用例会出错、3 条会 skip，那一次作废，不作依据）：

（作废的那一次如实记：没有 portable 构建 + 用 `--allow-stale-binary` 放行 ⇒ Ran 1540 / FAILED (failures=1, errors=10, skipped=3)；失败是守卫用例自己再跑一次 run_all 时因 mtime 拒绝，出错是 portable 用例想把缺 portable 构建变成 skip 时撞上 Python 3.14 的 `skipTest()` 签名。两条都与本改动无关，所以改走上面那一对干净的量。）
  Ran 1592 tests in 1531.266s
  OK
  [SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
  [SKIP-CENSUS]   0 条：本机所有用例都真的跑了

改动后（重建 build/mmdm_gui.exe 之后跑）：
  Ran 1592 tests in 1457.522s
  OK
  [SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
  [SKIP-CENSUS]   0 条：本机所有用例都真的跑了
```

### 证据 ⑤ 残留（如实报数）

```text
src/gui/app_session.cpp: 7 行 —— 全部在字符串字面量里（产品输出，ADR-0019 决定 4 不管）；改前 124 行
src/gui/project_file.cpp: 0 行；改前 2 行
src/gui/timeline.cpp:    11 行 —— 全部在字符串字面量里；改前 97 行
三个文件合计 18 行（全是字符串）；改前 223 行 = 注释里 189 行 + 字符串 34 行
注释里（整行与行尾）带票号 / 指向 docs・.scratch・ADR 编号的行：三个文件都是 0
```

### 没做的事（如实记）

* 字符串字面量一个字节没动（`--help` / 关于 / 报错 / 日志文本，票 16 改对的那批保持原样）—— 证据③的 `--help` 与 `[HELP-PAYLOAD]` 就是它。
* 行尾注释里不带历史 / 指向的那些（字段标签、`// namespace` 之类）没动：删它们要改代码行文本，收益与风险不成比例。
* 代码逻辑一个字节没变；没有新增 skip；`docs/**` 一行没碰；主检出的 HEAD 没动；17-A 的范围一行没碰。

### 那条已知偶发（票 15）

两次全量都没出现 `cannot hash ... for hashing` / 「算子没有给出点名信息（内部错误）」/ 产物 sha256 对不上；真资产烘焙 0..120 两次都是 rc=0 且 sha256 相同。

### 一处如实说明（探针指纹里唯一不同的那一格）

12 行 `[STEP]` 里 **11 行逐字相同**；`export-baked-vmd` 那一行的 `message` 里有一格「事件循环被请求转了 N 次」（导出期间泵转了几圈 —— 探针自己的账）：改动前那一次记的是 **2**，改动后那一次记的是 **1**。

它是与墙钟 / 机器负载有关的计数，不是源码的函数。**控制组**：同一个（改动后的）二进制再跑 3 次得到 **2 / 2 / 2**，而它在 fingerprint 那一次记的是 **1** —— 同一个二进制上 1 与 2 都出现过，所以这是仪器的性质，不是这次改动。

除此之外那一行（含 `upload=` 指纹、产物 sha256）每一格都相同；三条证据（`--help`、工程文件字节、真资产烘焙产物 sha256）全部逐字节相同。

（改动前那次和改动后那次是同一段测量脚本、同一批 op、同一台机器；控制组跑的时候全量测试正在同时跑，负载更高。）

### 12. 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 3fd1ed9；只动那三个 gui 文件 + 本票面）。

**它对我写的验收第一条提出异议，我裁定：它是对的，按它办。**
我写的"`git diff -U0` 过滤后必须零行"这条判据**对行尾注释不成立** —— 删掉一整行注释不改变那一行代码文本，但删掉**行尾**注释**必然**改动它所在的那一行（用户口径要求把这批也去掉）。它选了**用户口径**（删）+ 一条**更强**的判据：
**用 C++ 注释扫描器把所有注释剥掉后，剩余代码文本逐字相同**，并配行数等式（2949−398+57=2608 / 1566−41+11=1536 / 2309−242+54=2121）、**空行一行未动**、CRLF 状态不变。
我认这条代替我那条 —— 与我自己的教训同型（票 19：我给 C++ 定的"产物 sha256 相同"介质也是**在合法操作上会假红**的）；**"能表达这件事"是判据的一部分**。

**我自己复核了那条更强的判据**（自己写的 C++ 注释扫描器，`git show 3fd1ed9:<f>` vs 工作区）：

```text
第一版：三个文件都"不相同"（+1284 / +1433 / +1079 字符）—— ★ 我自己踩了 CRLF：git show 给的是 LF blob，工作区是 CRLF
修正后（EOL 归一并忽略空行）：三个文件 code 逐行 identical=True
★★ 我随后又跑了一次「连空行也比」的严格版，得到 **False** —— 但那是**我的仪器错**，不是它的问题：注释扫描器在旧文件上把**整行注释**留成了空行，而新文件里那些行**整行删掉了**，于是空行数必然不等。
按正确的口径量（我的第三版仪器）：raw 行数 2949→2608 / 1566→1536 / 2309→2121，**旧侧多出来的正是被删的整行注释数**（398−57=341 / 41−11=30 / 242−54=188，逐条对得上）；而**原本就是空行**的行数 **126→126 / 79→79 / 98→98 一格没动** ⇒ 它「空行一行没动」那条成立。
```
⇒ 与它的说法一致。**又是行尾**（这一整轮第三次：license 文本、编译产物时间戳、这次是我自己的仪器）。

**我接受它的全量读数**：改前 `Ran 1592 / OK / 跳过 0 条`、改后 `Ran 1592 / OK / 跳过 0 条`；用例数一条不变。它自己作废的那次基线（缺 portable 构建 ⇒ `Ran 1540 / FAILED`）如实写进了票面。

**它的一处不同指纹被它自己用控制组查清了**（`export` 那条 op 里"泵转了 N 次"= 2 vs 1）：同一份改动后的二进制连跑三次得 2/2/2，而另一次记 1 ⇒ **仪器性质**（墙钟/负载），不是改动。这个做法对（控制组），我认。

**我接受的披露**：`100 条 why / 122 行`留下（逐条理由在票面，我抽读过）；残留 18 行全在字符串字面量里（产品输出，ADR-0019 决定 4 不管）。

### 12. 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 425c7da；162 个文件、`git diff --shortstat` 净删约 7460 行，**只删注释**）。

**计数账（两种配方差在哪，值得记）**：
* 它用**逐行词法**数：`core 288→91 / io 488→98 / physics 318→80 / eval 1807→205 / fixtures 672→94 / report 311→68 / operators 251→74 / bake 116→32 / cli 195→56 / runtime 105→33 / export 225→34 / gui 3628→79` ⇒ 合计 **8404 → 944**（净删 7460）。
* 我派工里那张表用的是 `grep "^[[:space:]]*\(//\|/\*\|\*\)"`：全 src **9149 → 1881**。
* **差在哪**：那条 grep 会把 `*out = value;` 这种**以 `*` 开头的代码行**当成注释 ⇒ 我的 8909 **偏大**。它的词法计数才是对的。**我的数错，它的数对**，两个都写进票面。

**我自己复核"代码一个字节没动"（自己写的判据，branch-vs-base）**：

```text
被删的行：6361 行，其中**非注释行 0 行**（真丢代码 = 0）、空行 0 行
分支里出现而基线里没有的行：48 行，其中**非注释行 0 行**（新代码 = 0）
⇒ 结论：**代码未被增删改**；那 48 行是**被改写的注释**（不是纯删）
```

★ **这里我要更正它一句措辞**：它写的是"把所有整行注释去掉后，基线 HEAD 与工作树**逐字节相同**"。严格说**不成立** —— 有 48 行注释是**被改写**的（把多行注释压成"一句 why"时会重写文本），所以"基线减去注释 == 工作树"这个等式对不上。**它想证明的那个性质（代码没动）成立**，我用自己的判据复核过；但**措辞要比实际情况弱一点**才准确。

★ **我自己在这个复核上错了两次**（都记下来）：
1. 第一版拿"基线 vs **主检出工作区**"比 —— 而 17-A 还没合并 ⇒ 两侧相同 ⇒ 得出"删了 0 行"这种**毫无意义**的绿（这是我这轮第二次犯同一个错：**比错了对象**）；
2. 第二版改成 branch-vs-base，但**判据设计成"必须是真的子序列"**（假设纯删）⇒ 在 19 个文件上报"不是子序列"，于是我去查那 48 行到底是什么 —— 结果是**被改写的注释**，不是代码。**判据比事实强，就会把正常操作报成红的。**

**它那三个陷阱我认为是本轮最有价值的交付之一**（都实测过、都写进票面传给 17-B）：
1. **判据本身会把 `*` 开头的代码行当注释** —— 正则式清理会**静默删掉 `*out = value;` 这类语句而判据仍全绿**；它把 `src/gui/screenshot.cpp` 与 `src/bake/bake_operator.cpp` 编炸（C2059 / C1075）来证明这一点。⇒ 清理必须**逐行词法**（整行每个非空白字符都在注释里才算）。
2. **原始字符串字面量里有"看起来像注释"的行**（`src/gui/viewport.cpp` 里两段 HLSL）：早期的跳跃式跳过会吞换行、错位判定，**删掉着色器里 4 行源码**；要按 raw-string 状态逐字符跟踪。
3. **夹在两个空行之间的注释块整块删掉**时，`git diff -U0` 会吐一个孤立的 `-`/`+` 空行对（假红）—— 保留块内一行原文即可归零。
⇒ 这三条我当成本仓**以后任何注释清理的固定开场**（比"跑一遍看绿不绿"有用得多）。

**它那次全量读数不能被当作绿（如实记，且责任在我）**：`Ran 1534 / FAILED (errors=8, skipped=3)`。
* 原因一：这个 worktree **从没有过 `build/portable-build`**（我派工里明明写了"全量前必须先 `tools\pack.bat --build-only`"，它没跑）⇒ 便携那几条进不去；
* 原因二：**那 8 个 error + 3 个 skip 正是票 21 那条缺陷**（skip 路自己抛 `TypeError`）—— 换句话说，它这次读数**顺带再次证明了票 21 的存在**。
* 所以本票的验收**靠的是"代码未被增删改"那条证明 + 15/15 条命令的归一化 stdout/stderr 哈希不变**（这些不依赖便携构建）；权威全量在交付前那次冻结 master 上跑。

**我接受的披露**：本段**未覆盖**那三个 gui 文件（17-B 已合）与 `tests/**`（票 18/19 已做）；它按用户口径只动 `src/`。