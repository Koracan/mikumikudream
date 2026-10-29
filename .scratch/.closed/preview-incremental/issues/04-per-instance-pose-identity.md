# 04: 装配逐实例回答"姿态变了没有"

**What to build:** 装配不再用一个整批姿态号判"要不要重蒙"，改成逐实例：每份实例自带"这一份的姿态是哪一版"，只有变了的那一份被重蒙。姿态号来自上一张票产出的逐模型号，不是从整批号硬凑。

**Blocked by:** 01、02、03

**Status:** resolved

- [x] 两模型工程、只动模型 1：这一拍的蒙皮次数为 1（今天为 2）
- [x] 只动模型 1 时，模型 0 的顶点池写入次数不涨
- [x] 两份都不动时蒙皮次数为 0、批身份不变（沿用今天那条判据）
- [ ] 换一个实例的资产几何之后，只有那一份重蒙 —— **判不了**，见下面 Report 第五节：没有任何算子能在一次会话里给一份已经在场的实例换资产几何（装载、追加、开工程三条路要么换整批、要么多一份实例、要么让求值器把已经在场那几份的姿态号一起重发）。这一条判到的是它旁边那半句（两条实例各带一份几何时不串，test_308 第二条）。
- [x] 反证：把逐实例姿态身份退回整批号，第一条必红

## 判不了什么

不判 GPU 传了多少字节——这一批之后上传仍是整条流的量（静置网格按资产整条传、骨矩阵流按实例整条传，没有一次上传是"半条流"）；不判同资产多实例的复用边界。

## Report

### 一、做了什么（逐条对验收点）

1. **判"要不要重蒙"的那一句从整批一个号改成逐实例**。`ViewportAssembly` 不再留 `bone_stream_version` 那一个整批号：每一份实例手里那一份字节的身份现在写在 `ViewportInstanceData::pose` 上（`InstancePoseIdentity`：模型的号 + 这一份的姿态号），槽按模型的号找（`the_bytes_the_batch_holds`），不按位置 —— `move_model` 换的是位置，号不会换。姿态号读 `session.evaluator().results()[i].pose_serial`（票 03 那一格），不从合并号硬凑。
2. **只有变了的那一份被重写**。逐实例的判据是"同一份模型 + 同一份姿态 + 同一份资产几何（比 `AssetGeometry` 的号，不比指针）"三样都命中就沿用上一批那一份字节（连骨矩阵流与它的版本一起沿用），否则只重写这一份。顶点流池从"按位置一份"改成"按模型的号一份"（`std::map<int, VertexStreamPool>`）：一份实例下一拍可能拿到另一块空闲缓冲，所以身份不许用那块缓冲的地址。
3. **"重发一份逐位相同的姿态"仍然是同一批字节**。除了"姿态号没动"，还留了第二条路：这一拍算出来的骨矩阵流版本与它手里那一份相同，就是同一份字节（票 10 的版本本来就按内容算）。这一条不是给这一票开后门：`tests/test_197` 的第一条判"回车交出的是第二次打字那一批字节，所以那一拍不重组骨矩阵流"，靠的正是它（没有它那一条会从 `[1,1,0]` 变成 `[1,1,1]`）。
4. **那条写入记录只写在一处**。`ViewportAssembly::stream_writes`（模型号，一次写入一个）是唯一的记录；`skin_count` 与 `skin_by_model` 都是它在装配末尾投出来的读者（逐模型那几行按场景次序投影）。这一票不改读数文本（那两格的名字与形状一字未动）。
5. **作废按号说**。`forget_the_batch` 仍只在开工程、空工程两处（`switch_profile` 那一处还在），它现在还把顶点流池一起清掉：模型的号是一份工程自己的，另一份工程里的 #1 不是这里的 #1。`delete_model` 显式 `forget_the_model(号)`（`app_session_edit.cpp`）。`move_model` 不需要作废：装配手里没有位置了，一次重排不是一次批次变化 —— 这比"显式作废"更强，所以 `move_model` 一处一个字没改。`add_model` 那一处 `forget_the_batch` 收掉了：新的一份带着它自己的号，装配找不着那一格就只重写它自己（求值那半边的作废仍在 `refresh_after_edit` 那一句）。
6. **注入两臂**：新增 `$MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1`（每份实例的身份都报整批那个合并号，这一票之前的样子）。票 10 那一条 `$MMDM_VIEWPORT_POSE_IDENTITY=<非空>` 仍然把这一拍的姿态身份冻住（装配于是每一份都命中），它的警告行落在 `ViewportScene::log` 上（`render_frame` 那一条答案会把它印出来）。
7. 身份表里 `pose_serial` 的读者那一行改说"装配的逐实例姿态身份"，`batch_identity` 的推进点那句加上"每实例一份身份"（`src/session/identity_table.cpp`，`tests/test_289` 判的是形状，不改）。

### 二、读数原文（两模型工程、只动模型 1）

`tests/test_307`（appearance 那条读数）：

    [T307] A: first=2 second=0 identity='frame:0/start:0/preview:start-frame/pose:2/edit:1/instances:2/vertices:48/indices:144'
    [T307] B: pose numbers [1, 1] -> [1, 2], rows=[0, 1], skins=1

（第一条：第一拍两份都写、第二拍一次也不写、批身份那八格一个字都不动；第二条：`model_usage` 那两行说
"只动了模型 1"，装配这一拍只写了一份，逐模型那一行是 `0,1`。）

`tests/test_308`（顶点池那几格与两条实例的两份资产几何）：

    [T308] A: writes 2 -> 3, allocations 2 -> 3, rows=[0, 1]
    [T308] D: geometries [1, 2], skins 2 / 0 / 0
    [T308] E: the slots hold over three beats: [1, 2]

（`writes 2 -> 3` 就是"模型 0 的那一池这一拍一次也没写"：场景里两条实例，涨 1。新分配的块涨 1 是那一份
自己的第二块，不是 2。）

### 三、反证原始红

RED-A（**改前**那一枚 `build/mmdm.exe`（基线 `e2832981`）上跑这两个新模块，产品一个字节没改）：

    [RESULT] passed 5, failed 4, errored 0, skipped 0, unknown 0
    [FAIL] test_307...TheAssemblyWritesOneInstanceTest.test_only_the_instance_whose_pose_moved_is_written:
           this run: the beat after an edit that named ONLY model 1 wrote 2 instance(s), expected 1: the other
           model's pose did not move, so its vertex stream must not be written again
           this run: the beat after the edit carries the per-model rows [1, 1], expected [0, 1]: model 0's pose
           did not move and model 1's did
    [FAIL] test_307...TheWholeBatchIdentityGoesRedTest.test_the_injection_that_uses_the_batch_number_is_red:
           the control arm is not green: the counter-proof would spin on nothing
    [FAIL] test_308...OneInstanceAtATimeTest.test_only_the_moved_instance_is_written_again:
           this beat's vertex pool went from 2 to 4 write(s) (+2) with two instances in the scene and one of them
           moved, expected exactly 1: model 0's stream was written again although its pose did not move
           this beat's per-model rows read [1, 1], expected [0, 1]
    [FAIL] test_308...OneInstanceAtATimeTest.test_the_batch_identity_injection_is_red:
           the control arm is not green: the counter-proof would spin on nothing

（全部原文在 `build/t307-t308-red-before-the-change.txt`；同一株树上改完之后这两个模块 9 条全绿。）

RED-B（产品级注入 `$MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH=1`，逐实例身份退回整批号）：

    [T307] C: injected rows=[1, 1] skins=2 -> the injected run: the beat after an edit that named ONLY model 1
              wrote 2 instance(s), expected 1
    [T308] B: injected writes 2 -> 4, allocations 2 -> 4 -> the injected run: this beat's vertex pool went from 2
              to 4 write(s) (+2) ... expected exactly 1

RED-C（改答案里的值，两臂各一条）：

    [T307] D: a doctored reading: the beat after an edit that named ONLY model 1 wrote 2 instance(s), expected 1
    [T308] C: a doctored reading: this beat's vertex pool went from 2 to 4 write(s) (+2) ... expected exactly 1

### 四、改形的既有判据

- **一条也没有改**。撞到的只有一处：`tests/test_197` 的第一条（回车那一拍不重组骨矩阵流，`[1,1,0]`）在
  这一票的第一版实现上红过一次 —— 姿态号在"重发一份逐位相同的姿态"时会前进，而字节没有任何变化。产品的
  处置是加回票 10 那条口径（骨矩阵流版本相同 = 同一份字节），不是把判据从 `[1,1,0]` 改成 `[1,1,1]`：
  那一条是票 10 收窄过的判据，把它放宽等于把"回车不重传"这件事丢掉。
- 新增：`tests/test_307_the_assembly_writes_one_instance.py`（4 条）、
  `tests/test_308_one_instance_at_a_time.py`（5 条）。

### 五、判不了什么

- **"换一份实例的资产几何之后只有那一份重蒙"判不了**。三条会换到资产几何的路都做不到这件事：开工程与
  `switch_profile` 走 `forget_the_batch`（整批作废）；`add_model` 多一份实例，而求值器会把已经在场那
  几份的姿态号一起重发（本票的读数自己说得出：追加一份模型之后，原来那一份的 `pose_serial` 也前进）；
  `delete_model` 与 `undo` 同理。所以装配里"几何的号不匹配就重写这一份"那一支今天没有产品级的读数能与
  姿态那一支分开；test_308 判的是它旁边那半句（两条实例各带一份几何时不串、槽在几拍里不变）。
  重新立它的条件：哪一天有一个算子能给一份已经在场的实例换资产且不动别人的姿态（或者求值器在装载那一侧
  不再重发别人的姿态）。
- 不判 GPU 侧逐实例重传：上传仍是整条流的量，这一票一次上传也没省。
- 不判墙钟：这一族只数次数。
- 不判会话之外那两条装配路（数据路径 `viewport_dump`）的逐实例身份：那一路每次进程一份装配，没有"上一批"。

### 六、跑过的

- `mise run build` -> `[OK] build/mmdm.exe`。
- `mise run test --tier fast --pattern 'test_307*|test_308*|test_62*|test_177*|test_178*|test_272*|test_261*'
  --no-build -j 5` -> `cases=44 passed=44 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 整档快档（`mise run test --tier fast --no-build -j 5`）-> `cases=2283 passed=2283 failed=0 errored=0
  skipped=0 unknown=0 => green`（`build/test-results/20261029T195514Z-fast-j5.txt`）。
- 没有跑全量档，也没有跑自检档：这一票没有动 `tests/` 的机器面（没有新器械、没有新时机名字、没有新
  NamedReading）。
