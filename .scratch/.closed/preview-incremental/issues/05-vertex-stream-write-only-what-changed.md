# 05: 顶点流只对变了的实例原地覆写

**What to build:** 交出去的那一批按逐实例身份说清"哪几份的顶点流是这一拍写的"，视口只对它们原地覆写，其余直接复用；批身份文本新增一列说逐实例身份，而 `edit:` 仍是"任一模型动过"的合并号、其余列形状不变。

这一张必须与上一张同一个 agent 连着做：改判据与改产品是同一件事。

**Blocked by:** 04

**Status:** resolved

- [x] 只动模型 1 时，"这拍写了几个实例的顶点流"那一格只加一（新一格读数）
- [x] 批身份文本多出逐实例那一列，`frame:`、`edit:`、`instances:`、顶点与索引计数的形状不变
- [x] 按那几列抽数的既有脚本与读数全部仍然通过
- [x] 那条"批次身份变了就整条顶点流重传"的期望改写为"没变的不重传、变了必须传"，改写后绿
- [x] 反证：把逐实例身份退回整批号，第一条必红

## 判不了什么

不判 GPU 侧逐实例重传——上传字节这一批之后仍是整条流的量；不判外部脚本如何解读新那一列。

## Report

### 一、做了什么（逐条对验收点）

1. **"这一拍写了几个实例的顶点流"成一格读数**。`viewport_skin_cells` 现在印三格：`skin_count`、
   `skin_count_by_model`、`vertex_stream_writes`。第三个不是第二个计数器：票 04 已经把那条写入记录收成一处
   （`ViewportAssembly::stream_writes` —— 一次写入一个模型号），三格都是它投出来的读者（合计 = 它的长度，
   逐模型那几行 = 它在场景次序上的投影，这一格 = 它的长度本身）。外观读数那句话与上传账那句话都从这一处印；
   上传账的 JSON 也多一格 `vertex_stream_writes`（与 `skin_count` 同一处记录）。
2. **批身份文本尾部多一列**：`.../indices:<n>/poses:<模型号>=<姿态号>,...`（一条实例没有时是 `-`）。它排在
   最后：挂在 `instances:` 后面会造出 `instances_poses:` 这样的名字，写在前面的那一格就成了它的前缀。
   那一列报的是**这一份交出去的字节**是哪一版姿态：命中时它仍是那一批字节自己的号（字节没动，号就不动），
   所以"同一拍里只有变的那一份的数会前进"是这一列真的说得出的事，不是它抄了一个整批号。
   `frame:/`start:/`preview:/`pose:/`edit:/`instances:/`vertices:/`indices:` 八格一字未动（`edit:` 仍是
   "任一模型动过"的合并号，spec 第五）。
3. **"没变的不重传、变了必须传"**（`tests/test_177`）：`expected()` 从"身份变了那一拍把整条顶点流重传"
   改写成两句（静置那三族与静置顶点流 0 字节、这一拍的骨矩阵流 = 行数 × 64），并把 `cell_problems` 与那一臂
   的守卫那一段都接到它上面。
4. **这一批没有省上传**。写在票面、判据的自报射程（`tests/test_177` 的两段 docstring 与 `expected()`）与
   01 那张表里 `batch_identity` 那一行之外，还写了这一句：一次真正的上传仍是整条流的量（静置网格按资产
   整条传、骨矩阵流按实例整条传，没有一次上传是半条流）；`upload_vertex_bytes` 那一格是"这一批带着多少
   顶点字节"，不是"传了多少"。这一批省下的是重蒙与写。
5. **改形的既有判据（同一次改形，全部是"$ 锚定的那一串多了尾巴"）**：

   | 判据 | 原来判什么 | 改成判什么 | 为什么不是弱化 |
   | --- | --- | --- | --- |
   | `tests/test_62` 的 `BATCH_NUMBERS`（被 test_177 / test_178 复用） | 八格、`indices:` 结尾 | 九格、`poses:` 结尾（并多一个 `poses` 组） | 同一串仍是"一整批的身份"，新那一列必须与那八格一起在；没有放宽任何一格 |
   | `tests/test_62` 的 `IDENTITY_CELLS` | 八个域必须在 | 九个域必须在（`poses` 加进去；它不进"必须是整数"那一组） | 这一串少了逐实例那一列就不再是这一批的身份 —— 加一格要它在，是收紧 |
   | `tests/control_port_support.py` 的 `BATCH_IDENTITY`（被 test_92 / test_185 复用） | 同上 | 同上（尾部 `/poses:`） | 同上 |
   | `tests/test_59` / `test_106` / `test_107` / `test_110` / `test_175` 各自的 `BATCH_IDENTITY` | 同上 | 同上 | 同上：这五处判的都是"这条身份串的形状"，形状多了**必须**在的那一列 |
   | `tests/test_177` 的 `expected()` 与那一臂 | 批次身份变了那一拍把整条顶点流重传 | 没变的不重传（静置三族 + 静置顶点流 0 字节）、变了必须传（骨矩阵流 = 行数 × 64） | 原来那一句证明的是"换了一拍就把该传的传上去"，现在两句都在，而且加了一条原来没有的：换了拍之后静置那一半一个字节都没动。这是票 10 已经削过一次的那一格，这一票只是把"哪一半真的动"说全 |

   反例臂（`test_177` 第五条：非 D3D11 后端上每拍重建、顶点缓冲只建一次）一个字节没动，仍然绿。
6. 新增：`tests/test_309_the_beat_says_how_many_vertex_streams.py`（4 条）、
   `tests/test_310_the_batch_identity_carries_the_per_instance_poses.py`（5 条）。

### 二、读数原文（两模型工程、只动模型 1）

`tests/test_309`（外观读数那句话里的三格）：

    [T309] A: written 2 / 0 / 1, skins 2 / 0 / 1, rows [1, 1] / None / [0, 1]
    [T309] B: written 0 -> 1, rows [0, 1]

（第一拍两份都写、第二拍什么都不动读 0、只动模型 1 那一拍读 1；三格同源 —— 合计 = 逐模型那几行的和 =
那一格。）

`tests/test_310`（批身份整串）：

    [T310] A: 'frame:0/start:0/preview:start-frame/pose:2/edit:1/instances:2/vertices:48/indices:144/poses:1=1,2=1'
    [T310] B: unchanged -> 'frame:0/start:0/preview:start-frame/pose:2/edit:1/instances:2/vertices:48/indices:144/poses:1=1,2=1'
    [T310] C: 'frame:0/start:0/preview:start-frame/pose:2/edit:1/instances:2/vertices:48/indices:144/poses:1=1,2=1'
           -> 'frame:0/start:0/preview:start-frame/pose:3/edit:2/instances:2/vertices:48/indices:144/poses:1=1,2=2'

（只动模型 1：它那一格 `2=1 -> 2=2`，另一份 `1=1` 没动；前八格的次序与形状一字未动，`instances:`、`vertices:`、
`indices:` 那三个数与产品自己对这份资产报的顶点/索引数乘实例数对得上。）

### 三、反证原始红

RED-A（**票 04 的那一枚 `build/mmdm.exe`**（提交 `f77af15b`，这一票的产品一个字节没改）上跑这两个新模块）：

    [RESULT] passed 1, failed 5, errored 3, skipped 0, unknown 0
    [CASE] test_309...TheBeatSaysHowManyVertexStreamsItWroteTest.test_the_cell_is_one_of_the_readings_and_agrees_with_the_other_two
           status=error: t309-plain (the first beat): the appearance answer carries no 'this beat wrote how many
           vertex streams' cell next to the two skin cells (it should read skin_count=...
           skin_count_by_model=... vertex_stream_writes=...)
    [FAIL] test_310...TheBatchIdentityCarriesThePerInstancePosesTest.test_the_column_sits_at_the_tail_with_one_entry_per_instance:
           the first beat: the batch identity carries the cells ['frame', 'start', 'preview', 'pose', 'edit',
           'instances', 'vertices', 'indices'], expected the first nine to be ['frame', 'start', 'preview', 'pose',
           'edit', 'instances', 'vertices', 'indices', 'poses'] (the eight cells it has always had, in order, and
           the per-instance column at the tail: a column hung right after instances: would read instances_poses:
           and the cell in front of it would become its prefix)
    [FAIL] test_310...TheWholeBatchNumberGoesRedTest.test_the_batch_identity_injection_is_red:
           the control arm is not green: the counter-proof would spin on nothing

（全部原文在 `build/t309-t310-red-before-the-change.txt`。九条里那一条绿的是"什么都不动时整串不变"——
它在两版产品上都成立，因为它判的是不变性，不是那一列在不在。）

RED-B（产品级注入 `$MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1`，逐实例身份退回整批号）：

    [T309] C: injected written=2 (rows [1, 1]) -> the injected run: the beat after an edit that named ONLY model 1
              says it wrote 2 instance(s) of vertex stream, expected 1
    [T310] D: injected 'frame:0/start:0/preview:start-frame/pose:3/edit:2/instances:2/vertices:48/indices:144/poses:1=3,2=3'
              -> the injected run: model 1's pose number moved in the batch identity (2 -> 3) although the edit
              named only model 2: the column is the whole batch's, not that instance's

RED-C（改答案里的值，两臂各一条）：

    [T309] D: a doctored reading: the beat says it wrote 2 instance(s) of vertex stream and the skin total reads 1:
              the two cells are two readers of the same record, so they cannot disagree
    [T310] E: a doctored reading: model 1's pose number moved in the batch identity (1 -> 2) although the edit
              named only model 2

### 四、判不了什么

- 不判 GPU 侧逐实例重传：上传字节这一批之后仍是整条流的量，这一票一次上传也没省（省的是重蒙与写）。
- 不判外部脚本怎么读新那一列：票面只说"只加列不改形状"，读它的人各有各的事。
- 不判上传账 JSON 里那一格在新窗口上的读数：`tests/test_309` 判的是外观那句话里的同一格（账里那一格与它
  同源，但要真窗口才读得到；那一族归 `tests/test_272` 与 04 的边界）。
- 不判墙钟。

### 五、跑过的

- `mise run build` -> `[OK] build/mmdm.exe`。
- `mise run test --tier fast --pattern 'test_309*|test_310*|test_62*|test_59*|test_106*|test_107*|test_110*|test_175*'
  --no-build -j 5` -> `cases=63 passed=63 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 整档快档（`mise run test --tier fast --no-build -j 5`）-> `cases=2292 passed=2292 failed=0 errored=0
  skipped=0 unknown=0 => green`（`build/test-results/20261029T204357Z-fast-j5.txt`）。同一棵树上前一趟 2291/2292，
  红的是 `tests/test_300` 的 `test_the_sdef_sample_comes_out_identical`：256000 个像素里 5 个不同、最大通道差 174，
  判的是 GPU 着色器蒙皮与 CPU 蒙皮的两张图 —— 这一票一处也没有碰那条路（装配不蒙皮、`src/gpu_render` 零改动），
  单独跑两趟都绿（票 10 的记录里 `test_294` 与 `test_110` 也各在整档里红过一次、单独跑绿）。
- 没有跑全量档，也没有跑自检档：这一票没有动 `tests/` 的机器面。
