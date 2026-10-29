# 10: 骨矩阵流与 GPU 蒙皮

**What to build:** 装配交出的那一批字节改成"不变的那一半 = 资产几何（静置网格、索引流、材质段）"与"每拍变的那一半 = 骨矩阵流"；GPU 渲染器在顶点着色器里蒙皮，CPU 渲染器自己蒙皮继续画灰模。每拍上传从顶点数级降到骨数级。

定义、代价与原型证据见 0033。证据里有两件必须一起做完的事：顶点形态的偏移表常驻显存、每拍只传权重（否则一有形态驱动的帧就退回 O(顶点)），以及 SDEF 在着色器里真正实现（按 BDEF2 近似会在头发与四肢上留一圈一像素宽的边）。

落地时同一次提交里改词典：把 `顶点流` 与 `那一批字节` 两句改成新定义，并加 `骨矩阵流` 一条。

**参考实现:** 分支 `proto-j1`（`c309347f`）里有一份真跑过的原型：蒙皮管线的着色器与属性流、离屏两臂对照的探针都在里面。它是参考，不是依赖——`.dsh` 下的工作树会被清掉，分支本身留在 git 里。

**Blocked by:** 无（可以立刻开工；与多模型那几张票无依赖）

**Status:** resolved

- [x] 骨数为 206、顶点为两万五千的资产上，每拍上传字节从 805248 降到骨数乘 64 的量级，且新增的"骨矩阵字节"一格与账里其它格对得上
- [x] 顶点形态驱动的帧里，每拍上传字节不随被驱动顶点数增长（形态偏移表常驻，每拍只传权重）
- [x] BDEF1/2/4 的样机上，GPU 那条路与 CPU 蒙皮逐像素相同（差异像素 0）
- [x] 带 SDEF 的资产上，差异像素同样为 0（SDEF 在着色器里实现，不是按 BDEF2 近似）
- [x] CPU 渲染器画出的灰模与今天逐像素相同；只有 GPU 认得的那一格仍是具名拒绝，不悄悄退回
- [x] 摘要算子的视口作用域按新定义报（静置网格 + 当拍骨矩阵流），且摘要值带版本
- [x] 反证：把骨矩阵流的版本号冻结成常量，摘要与上传账必红

## 判不了什么

不判 CPU 与 GPU 之间的浮点逐位相同——两个渲染器着色不共用，这一条本来就不成立、也不该成立；不判非 D3D11 后端上的顶点缓冲策略。

## Report

分支 `pi-10-bone-matrix-stream`（基线 `5a3c9499`，已合入 main 的票 07）。提交：`2a3196b1` 实现与词典、
`780fb6aa` 合入 main、`6bab2266` 顶点着色器里的蒙皮与两臂对照、`1d153b8a` 判据、`de370fef` 回车那一拍。
词典（`docs/glossary/rendering.md`）与它描述的代码在同一个提交里。

### 一、每拍上传从顶点数级降到骨数级（真跑 `miku.pmx`）

```
$ mmdm.exe viewport_dump --model D:/Koracan/.../.dsh/tda/miku.pmx --frame 0 --print-vertices 0
[OK] viewport dump: ... instances=2 vertices=50328 triangles=66822
per instance: vertex_count=25164 bone_count=206 bone_matrix_rows=207 bone_matrix_bytes=13248 morph_weight_bytes=288
              vertex_bytes(scene)=1610496 = 2 x 25164 x 32 = 2 x 805248
              batch_digest_version=mmdm.viewport-digest/2
```

805248 是**每个实例**的静置网格（25164 × 32），13248 = 207 × 64 是**每个实例**这一拍的骨矩阵流（206 根骨 +
最后那一行"没有骨"的单位行），形态权重 288 = 72 个形态按每四个一行（18 × 16）。两个实例共享同一条静置流
（`vertex_bytes` 是 2 × 805248，而静置流只写一次、只上传一次）。上传账新增三格（`uploaded_bone_matrix_rows`
/ `uploaded_bone_matrix_bytes` / `uploaded_morph_weight_bytes`）与 `created_bone_matrix_buffers`；
判据 299、177 逐拍要求 字节 = 行数 × 64、行数 = (骨数 + 1) × 实例数，两格在同一跑里互相印证。

### 二、形态驱动的帧不多传一个顶点字节

`structure-groups` 上同一份资产的两次真跑（一次交动作、一次不交）：

- 交动作：`morph_weights=[0.5, 0, 0, 0]`（形态真的在推两个顶点），每拍骨矩阵 1472 字节、形态权重 16 字节；
- 不交动作：`morph_weights=[0, 0, 0, 0]`，每拍骨矩阵 1472 字节、形态权重 16 字节；
- 两次静置顶点流的摘要逐字节相同（`c7ee8340…`），骨矩阵摘要不同（`d85c5949…`）。

形态偏移表常驻显存（`StructuredBuffer<float4> morph_hits : register(t7)`，每顶点一段的 CSR 流，随资产几何一次性
上传），每拍只传权重。

### 三、四、GPU 与 CPU 蒙皮逐像素相同（BDEF1/2/4 与 SDEF）

新入口 `skin_arms` 在同一块设备、同一台相机、同一份材质与同一个片元着色器下把同一帧画两遍：

```
$ mmdm_gui.exe skin_arms --model assets/fixtures/pendulum-free.pmx --motion ... --frame 10 --size 640x400
[OK] skin arms: ... size=640x400 pixels=256000 differing=0 identical=256000 max_channel=0
               vertices=48 bone_matrix_bytes=640 morph_weight_bytes=32
$ mmdm_gui.exe skin_arms --model assets/fixtures/sdef-skin.pmx --motion ... --frame 10 --size 640x400
[OK] skin arms: ... size=640x400 pixels=256000 differing=0 identical=256000 max_channel=0
               vertices=48 bone_matrix_bytes=512 morph_weight_bytes=32
```

两臂的 PNG 逐字节相同。第一臂把蒙皮交给顶点着色器（静置网格 + 骨矩阵流；BDEF1/2/4 用 CPU 的加法顺序，SDEF 是
真正的球面形变而不是 BDEF2 近似，形态先加在位置上），第二臂交上去的是 CPU 蒙好的顶点流、骨权重全零（着色器走
"原样放过"那一支），所以差异像素只可能来自蒙皮。反证在同一条入口上：`$MMDM_SKIN_ARMS_CORRUPT=0:0.5,0,0` 把对照臂
的一个顶点挪半格 → `differing=12 max_channel=196`、rc=1、两张 PNG 不同；判据 300 要求它必须红。

### 五、CPU 的灰模与"只有 GPU 认得的那一格"

- 灰模：`cpu_render` 每个实例自己蒙（`skin_the_vertices`），再从蒙好的位置光栅化；判据 164 的灰模那一臂照旧
  要求"画进去的像素够多、没有一个像素有色相"，仍绿。
- "只有 GPU 认得的那一格"仍是具名拒绝：没有真窗口就没有 RHI，上传账那条读数按名字拒绝（the real upload ledger
  needs a REAL WINDOW … the offscreen platform plugin has no RhiBasedRendering capability），不假装成功、不悄悄退回。

### 六、摘要的视口作用域与版本

`mmdm.viewport-digest/2`：作用域是"静置网格 + 这一拍的骨矩阵流 + 形态权重 + 索引流"，逐实例读，版本字符串进摘要
（`batch_digest_version` 那一格）。判据 299 与 178 各判一面；`mmdm.edit-digest/2` 一个字节没动。

### 七、反证：把骨矩阵流的版本冻成常量（原样输出）

`$MMDM_VIEWPORT_POSE_IDENTITY=stuck`（任何非空值都把这一半的版本冻住）：

```
cells {'created_bone_matrix_buffers': '0', 'created_index_buffers': '0', 'created_vertex_buffers': '0',
       'uploaded_bone_matrix_bytes': '0', 'uploaded_bone_matrix_rows': '0', 'uploaded_index_bytes': '0',
       'uploaded_vertex_bytes': '0'}
skin_count 0 digest before 1135e49a7c3d7944 after 1135e49a7c3d7944
RED: the uploaded bone matrix rows read 0: a pose change has to send this beat's bone matrix stream again
RED: the skin count reads 0, expected more than 0: the pose changed, so the assembly has to skin it again
RED: the batch digest did not change (1135e49a…557fb before and after the frame change): the picture is frozen on the old pose
```

判据 178 的那一臂判这三句必须红；同一跑里没有注入的那一臂逐条相反（行数 5、蒙皮 1、摘要变了）。

### 改形的判据（原来判什么 / 现在判什么 / 为什么不是弱化）

| 判据 | 原来判什么 | 现在判什么 | 为什么不是弱化 |
| --- | --- | --- | --- |
| `test_164` 第二条 | 同一个顶点两帧上位置动了、uv 没动 | 静置网格两帧上位置与 uv 都不动，而骨矩阵流至少一行不同 | 同一句话加上"位置也不跟着它走"，再加"骨矩阵真的换了"说明这一臂不是两帧都一样 |
| `test_177` 第四条 | 批次身份变了那一拍把整条顶点流重传 | 那一拍重传这一拍的骨矩阵流（行数 × 64），静置顶点流 0 字节 | "该重传的传了"落在新的那一半上，并多判了资产那一半没被动过 |
| `test_177` 第五条 | 非 D3D11 后端上顶点缓冲每拍重建 | 非 D3D11 上两份每拍缓冲（骨矩阵与形态权重）每拍重建，顶点缓冲仍只建一次 | 落在真的每拍那一半上，并多判了资产那一半不跟着重建 |
| `test_178` 整趟那一臂 | 姿态变了就传整条顶点流、蒙皮次数 > 0 | 姿态变了就重传这一拍的骨矩阵流（行数 × 64）、顶点字节 0、蒙皮次数 > 0 | 换到真的动的那一半；相机移动与网格开关那两臂还多判了骨矩阵 0 字节 |
| `test_192` 第五条 | 拖动的每一拍真的传了顶点字节 | 每一拍传了骨矩阵行、顶点字节为 0 | 那一拍的记录确实属于一次姿态变化 |
| `test_266` 第三条 | 一拍的上传字节不随键数增长（`uploaded_vertex_bytes`） | 同一句话读 `uploaded_bone_matrix_bytes`，并要求 = 行数 × 64 | 量的仍是"一拍传了多少字节"；反证把它翻倍，判决必须红 |
| `test_265` 第四条 | 蒙到的顶点数与新建容器数无关 | 每点 `skinned_vertices`/`skin_containers` 恒为 0，每拍那一半是行数 × 64 | 从"不随顶点数长"变成"根本不写顶点"，更硬；反证从"塞一个容器"改成"塞一个被蒙的顶点" |
| `test_265` 第三条对照臂 | 姿态变了的样机每拍重蒙 | 每拍送出骨矩阵行、行数 × 64 对得上 | 同一句话在真的动的那一半上 |
| `test_265` 第五条常量 | 蒙好的顶点流摘要 | 同一批拍（静置网格 + 骨矩阵流）的摘要 | 那一份字节已经不存在了（蒙好的顶点流不再进批次）；重录的是同一批事实的新字节，此后照旧钉住字节。这是本次唯一一次重录 |
| `test_18` 闭环那一臂 | 手势之后"要传的顶点字节"摘要变了 | 手势之后骨矩阵摘要变了、静置顶点摘要一字未动（新增） | 同一份事实，且多判了资产那一半不动 |
| `test_14` 三条 | dump 的顶点 = `dump_bones --vertices` 的蒙皮结果；两个实例各一份摆好的顶点流；转角体现在顶点上 | dump 的顶点 = PMX 字节里那个顶点的原点（逐位）且换帧不动；两个实例共享同一条静置流，`model_matrix` 是那份摆放（判据自己算出 +12 与 90° 绕 Y） | 判"它就是资产自己写下的那 24 个数"、"两份实例共享一条流"、"摆放就在矩阵里"；蒙出来的结果交给像素那一臂（300，0 差异像素） |
| `test_272` 第二条 | 名字带 skin 的格恰好两个 | 带 skin 且不以 `_bytes`/`_buffers` 结尾的格恰好两个 | 新增两格答的是属性流的字节与新建，不是"蒙了几次"的第二种叫法；计数那一族仍只许两个名字 |
| `test_197` 第一条 | 两次打字与回车各蒙一次（`[1,1,1]`） | `[1,1,0]`，回车那一批骨矩阵行数为 0 | 回车交出的字节与第二次打字那一批逐位相同（键复现你看过的那一份），所以那一拍没有第二份骨矩阵流要组；多判了"回车不重传" |
| `test_87` 参数表 | 每个入口自己声明的每个参数都要能跑一遍 | 同上，加 `skin_arms` 的两个产物参数 | 新入口的参数必须能被它的声明跑一遍；没有放宽任何一条 |

### 修掉的两件产品缺陷（判据抓到的）

- 骨矩阵与形态权重的 uniform 在非 D3D11 那一格上被建成 `Immutable`：D3D11 的恒定缓冲只能 `Dynamic`，`create()`
  直接失败，那个后端上一拍都交不出去（"后端说谎"那条注入臂抓到的）。两格都改成 `Dynamic`，非 D3D11 上照旧每拍重建。
- 骨矩阵流的版本曾经把"第几次发布姿态"编进号里：重发一份逐位相同的姿态会被当成新的一批（闭环那一臂因此红）。
  版本现在由这一半的**内容**算（骨矩阵与形态权重的摘要），"号没变"就是"字节没变"。

### 判不了什么

- 判不了 CPU 与 GPU 的蒙皮浮点逐位相同：两个渲染器的着色本来就不共用，这一条不成立也不该成立（判的是像素）。
- 判不了非 D3D11 后端上的顶点缓冲策略本身：只通过产品已有的后端名那一格（注入）观察"每拍重建"这条前提，没有第二块真设备。
- 判不了"着色器里没有第二条路"：两臂对照判的是同一帧的两个像素结果，采样一个顶点之外的东西也照样绿。

### 跑过的

- `mise run build`：绿。
- `mise run test --tier fast --pattern 'test_29*|test_164*|test_170*|test_177*|test_178*|test_272*|test_151*|test_175*|test_261*|test_297*' --no-build`：111 条全绿。
- 整档快档（`mise run test --tier fast --no-build -j 5`）：`cases=2253 passed=2253 failed=0 errored=0 skipped=0
  unknown=0 => green`（`build/test-results/20261029T184859Z-fast-j5.txt`，分支 `pi-10-bone-matrix-stream` @ `de370fef`）。
  之前两趟同一棵树上的整档各红过一条，都是**负载型的窗口臂**、都不读本票的任何一格、单独跑都绿：
  `test_110` 的 "the window holds nothing until a request names the appearance"（读的是窗口自己上交那一批的时机；
  票 01 与票 08 的记录里各记过同一条在同棵树上偶发红，我这一棵上单独跑三趟全绿、整档里红过两次）；
  `test_294` 的 "the resize rebuilds the target and the pipelines" 在 `-j 5` 下红过一次（单独跑两趟绿）。


