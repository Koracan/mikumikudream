# 03: 编辑只让被编辑的那一份模型失效

**What to build:** 编辑版本与运行态的失效落到逐模型：改一份模型的键，只有那一份的采样器与运行态重建，另一份保持驻留并继续命中。为工程编辑数据准备的那一个"整体编辑版本"仍然存在，但它不再单独决定谁被重建。

**Blocked by:** 01、02

**Status:** resolved

- [x] 两模型工程、只改模型 1：模型 0 的运行态与采样器重建次数都不涨（01 给的读数）
- [x] 同一操作下模型 1 的两格各涨一次
- [x] 改回原值后，两份模型的姿态水印与逐位结果与改动前相同
- [x] 关掉物理与帧缓存时，这一操作的逐位结果与今天相同
- [x] 反证：注入"任一模型变了就整批丢"，模型 0 的两格必涨

## 这一票把编辑的形状钉死了（主控定）

第 2 条"模型 1 的两格各涨一次"只在一种编辑形状下成立：**给一份没有轨的骨写一个键**（新建一条 `BoneTrack`
→ 容器地址与条数变 → 采样器的 `MotionIdentity` 变 → 那一份的采样器重绑，`src/eval/motion_edit.cpp` 里那条路）。
改**已有键的值**两份都不会重绑（`MotionIdentity` 只看容器地址与条数，键的值是每次采样时按容器读的），于是那种编辑
在这一票的两格上一个字节都不会动（票 02 的枪二就是这一条）。判据因此把旋钮定死成前者：`tests/test_305` 与
`test_306` 都写在那根**没有轨**的骨上（`棒`，动作文件只驱动 `支点`，读的是资产字节），并在用例里判这一根骨真的
没有轨——换了资产就红，不会悄悄变成"改已有键的值"而读起来还是绿的。

## 判不了什么

不判画面变化；不判墙钟；不判装配侧是否就此少蒙了一次（那是下一张票）。

补（落地之后能说清的）：不判重排/删除一份模型那件事（运行态的指针相等仍是它的判据，逐槽只是把同一句问在
那一份上）；不判"算子报了改、字节其实没动"的那一种编辑；不判控制端口那条不点名模型的收尾刷新把版本记在谁
头上（见 Report 最后）；不判求值器那一条注入的警告行从哪儿读（`model_usage` 不印它，判据用数证明注入生效）。

## Report

### 一、做了什么（逐条对验收点）

1. **编辑版本落到逐模型**。`TimelineSession` 多了一格 `model_edit_versions_`（一份模型一个号，按场景次序，
   随模型列表的三个门——追加、删除、挪位置——一起长、一起挪、一起删）。推进点仍然只有一处：
   `note_edit_data_may_have_changed(std::optional<std::size_t> model)`——点了名就推进那一份的号，没点名就是
   场景自己的编辑数据动了（顺序、镜头轨、一份模型进/出）。那个整体号 `edit_version_` 还在、还在同一处推进，
   外面的`edit:` 一个字没变（spec 第五）。逐模型号由 `edit_version_of(i)` / `model_edit_versions()` 读，
   落在 `model_usage` 每一行的 `edit_version` 格里。
2. **写回引用不再涨版本**（票面点名的那处缺陷）。`scene_for_write_back()` 与 `ik_graph_for_write_back()`
   只交引用；版本由"编辑真的走完了"那一侧推进：`recompute_the_range(model, why, the_edit_data_changed)`
   （`refresh_after_edit(model, changed)` 是它唯一的公开门），`the_edit_data_changed` 来自算子自己报的
   `changed_edit_data`（`set_controller_value` / `set_key_curve` / `delete_key` / 形态落笔四条路把它传进来，
   ADR 0010 的口径）。图那一格（`set_ik_graph_text` / `clear_ik_graph`）与场景那几格（开会话、换 profile、
   一份模型进/出/挪、撤销里没有点名模型的那几种 delta）各自在自己那一段推进。
3. **运行态逐模型**。`SkeletonEvaluator` 的驻留状态从"一个 vector 加一份 models/bone_counts，任一份不匹配就整批
   重建"改成 `Resident::slots`：一份模型一个槽，槽的身份仍是"这个 ModelInstance 的地址 + 它的骨数"（与今天同一句
   判据，只是问在那一份上）。`sampler_for` 换掉一份采样器时只丢**那一份**的槽（并且先丢槽、再换缓存，旧槽指着
   的采样器才不会先死）；`keep_the_state` 只重建不持有的那些槽，计数仍进票 01 的 `model_usage()` 同一个门。
4. **姿态号逐模型**。`ModelEvaluation` 多一格 `long long pose_serial`：哪一份模型的姿态逐位动了就推它自己的号，
   别的模型发布不影响它（`collect_poses` 里一份一判）。整批那一个 `pose_serial_` 收掉了：`pose_serial()`
   现在是这几格的和（一处事实，一个读者都不必改名字），所以批身份 `pose:` 仍是单号、仍随"任一份姿态动了"前进，
   但没有第二个计数器与它对齐。`hold_the_frame`（帧缓存命中交回一份旧姿态）按**当前**的号往前推，绝不把缓存里
   那一个旧号搬回来。
5. **反证两臂**（形如既有 `$MMDM_MODEL_*`，各一处读环境变量）：
   - `$MMDM_MODEL_SLOTS_FROM_THE_BATCH=1`：任一模型的身份一动就丢掉整批的槽与采样器（这一票之前的形状，
     并且把采样器那一半也一起丢，于是模型 0 的**两格**都涨），求值器自己 `add_warning` 一行说这是测试注入。
   - `$MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH=1`：每一行改报那个合并号，逐模型姿态号那一格必红。
6. **票 02 的收尾契约**保住了：两模型工程、只动模型 1（那一根没有轨的骨）之后
   `runtime_builds_per_model=1,2`（模型 0 那一格回到 1）、`sampler_builds_per_model=1,2`；两只都不动时两格都不涨。

### 二、两模型读数原文

改**后**（`build/mmdm.exe` @ 本分支，跑 `tests/test_305` / `test_306` 打出来的原文）：

    [T305] A: before=[{'index': 0, 'runtime_builds': 1, 'sampler_builds': 1, 'edit_version': 0, 'pose_serial': 1},
                       {'index': 1, 'runtime_builds': 1, 'sampler_builds': 1, 'edit_version': 0, 'pose_serial': 1}]
              after =[{'index': 0, 'runtime_builds': 1, 'sampler_builds': 1, 'edit_version': 0, 'pose_serial': 1},
                       {'index': 1, 'runtime_builds': 2, 'sampler_builds': 2, 'edit_version': 1, 'pose_serial': 2}]
    [T305] B: models=2 runtime_builds=3 sampler_builds=3 runtime_builds_per_model=1,2 sampler_builds_per_model=1,2
    [T305] C: edit versions [0, 0] -> [0, 1]
    [T305] D: two reads -> [{'index': 0, 'runtime_builds': 1, 'sampler_builds': 1, 'edit_version': 0, 'pose_serial': 1},
                             {'index': 1, 'runtime_builds': 1, 'sampler_builds': 1, 'edit_version': 0, 'pose_serial': 1}]
    [T306] A: poses [1, 1] then [1, 1]; digest 3764bf47adc785d30d457c5e1e0cb4d02c181ffa3bdbff57c85a22f9fe473160
    [T306] B: [1, 1] -> [1, 2]
    [T306] C: digest 3764bf47adc785d30d457c5e1e0cb4d02c181ffa3bdbff57c85a22f9fe473160
                    -> 40f1552a88a7cba1875b8f2e8d3047e4c1becb527bfec99a449a1cabfff104d8
                    -> 3764bf47adc785d30d457c5e1e0cb4d02c181ffa3bdbff57c85a22f9fe473160;
              bytes 93e1a2d5013277469e1c1e992ad36d14351e4fc2c3119f3677c115e4e65aca37
                 -> 93e1a2d5013277469e1c1e992ad36d14351e4fc2c3119f3677c115e4e65aca37

改**前**（同一份两模型工程、同一条写键命令，跑在票 01/02 那一枚 `build/mmdm.exe` 上，exe-sha256=
`ec3e32724bc0db4cf4bbfdc4d1f2a68df4c21c962a9ce0c70c5187191690bf85`）：

    BEFORE rows   = [{"index": 0, "runtime_builds": 1, "sampler_builds": 1},
                     {"index": 1, "runtime_builds": 1, "sampler_builds": 1}]
    BEFORE columns= models=2 runtime_builds=2 sampler_builds=2 runtime_builds_per_model=1,1 sampler_builds_per_model=1,1
    AFTER  rows   = [{"index": 0, "runtime_builds": 2, "sampler_builds": 1},
                     {"index": 1, "runtime_builds": 2, "sampler_builds": 2}]
    AFTER  columns= models=2 runtime_builds=4 sampler_builds=3 runtime_builds_per_model=2,2 sampler_builds_per_model=1,2

模型 0 那一格 `1 -> 2` 就是这一票要消掉的那件事；改完之后它是 `1 -> 1`。（改前那一枚的采样器那半本来就分开，
所以本票的反证把"整批丢"做成**槽与采样器一起丢**，票面那句"模型 0 的两格必涨"才成立。）

### 三、反证原始红

RED-A（**改前那一枚 exe** 上跑这两个新模块：读数里没有那两格，票面要的每一条都红）：

    [RESULT] passed 0, failed 10, errored 1, skipped 0, unknown 0
    [FAIL] test_305...TheEditedModelIsTheOnlyOneInvalidatedTest.test_the_two_models_answer_with_their_own_rows:
           this run: a model_usage row carries no whole number in ['edit_version', 'pose_serial']
           (it reads {'index': 0, 'runtime_builds': 1, 'sampler_builds': 1})
    [FAIL] test_306...ThePoseNumberBelongsToItsModelTest.test_only_the_edited_model_pose_number_moves:
           this run before the edit: model_usage[0] carries no whole number in 'pose_serial'
           (it reads {'index': 0, 'runtime_builds': 1, 'sampler_builds': 1}): every model answers with its own pose number
    （全部 11 条的原文在 build/test-results/20261029T182930Z-pattern-j5.txt）

RED-B（产品级注入 `$MMDM_MODEL_SLOTS_FROM_THE_BATCH=1`，同一份判据必红并点名模型 0）：

    [T305] E: injected [2, 2] -> the injected run: model 0 reports runtime_builds=2 after an edit that named
              ONLY model 1 (it read 1 before): the other model's state was rebuilt with it, so the invalidation
              is still the whole batch's

    the injected run's own sentence: models=2 runtime_builds=4 sampler_builds=4
    runtime_builds_per_model=2,2 sampler_builds_per_model=2,2

RED-C（产品级注入 `$MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH=1`）：

    [T306] D: injected [2, 2] -> [3, 3] -> the injected run: model 0's pose number moved (2 -> 3) although the
              edit named only model 1: one model's pose publish moved another model's number, so the number is
              the batch's

RED-D（改答案里的值，两臂各一条）：

    [T305] F: a doctored reading: model 0 reports runtime_builds=2 after an edit that named ONLY model 1
              (it read 1 before): ...
    [T306] E: a doctored reading: model 0's pose number moved (1 -> 2) although the edit named only model 1: ...

同一份判据在不注入、不改数时是绿的（上面第二节那六行），所以红的不是判据本身。

### 四、改形的既有判据与理由

- `tests/test_289_the_identity_table.py`（唯一改形的既有判据）：它那张名字闭集是"票 01 点名的那十个身份"，
  这一票多了一个**逐模型编辑版本**（枚举值 + `table()` 一行，票 01/07 的契约），所以 `WANTED` 多一个名字、
  抬头多一句说明。为什么不是弱化：它判的三件事一字未动（十个名字一一对上、每行都答得出四件事、除点过名的
  那一行外每个身份只有一个推进点），多出来的那一个名字**也要过同样三道关**——而那三关它今天全过。
- 没有别的既有判据被改。票面点名的那些撞车现场，实际跑下来**都还是绿的**：
  `test_265*`（单模型上两格恒 1：一份模型一个槽，第一次仍是各 1）、`test_266*`（计数取代秒表那一族）、
  `test_15_timeline.py`（`edit:` 仍是单号；一次不写的 scrub 里它不动——这正是"写回引用不再涨版本"那一刀）、
  `test_107*`、`test_123*` / `test_125*`（本票没有加会话格：那两格是 `model_usage_rows` 里多两个**字段**，
  不是新的 NamedReading）、`test_239*`、`test_263*`、`test_272` / `test_287` / `test_296`。
- 新增：`tests/test_305_the_edit_invalidates_one_model.py`（6 条）、
  `tests/test_306_the_pose_number_belongs_to_its_model.py`（5 条）。

### 五、给 04 的契约（逐实例姿态身份）

- 逐模型姿态号住在 `ModelEvaluation::pose_serial`：`session.evaluator().results()[i].pose_serial` 就是第 i 份
  模型此刻那一份姿态的号。**装配侧按实例读它**，不许自己凑，也不许拿合并号当实例身份。
- 合并号 `SkeletonEvaluator::pose_serial()` 是这几格的和（不再是独立计数器）：批身份 `pose:` 那一格仍读它，
  04 把那一格换成逐实例那一列时，删掉它就可以，没有第二处要对齐。
- 号只增不减；`hold_the_frame`（缓存命中交回旧姿态）给的是**当前 + 1**，不是缓存里那个旧号——所以 04 拿它当
  实例身份时，"命中之后没变"仍等于"号没动"。
- 逐模型编辑版本读 `TimelineSession::edit_version_of(i)` / `model_edit_versions()`；合并号 `edit_version()` 与
  `edit:` 那一格不变。资产换了没有仍读 `asset_id`（票 07 的契约），这两件事不同源、互不替代。
- 反证缝：`$MMDM_MODEL_SLOTS_FROM_THE_BATCH=1`（整批丢运行态与采样器）、
  `$MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH=1`（每行报合并姿态号）。

### 六、本票留下的账

- 运行态槽的身份仍是"模型地址 + 骨数"：重排/删除一份模型只重建被挪动的那几槽，指针一换就重建——比今天细，
  但"谁该重建"这件事没有新判据。
- 撤销里只有骨键、形态键、控制器轨、模型 IK 开关与图这几种 delta 点得出自己那一份模型；一份模型进/出/挪那几种
  只推进合并号（它们本来就是场景的编辑数据）。
- 控制端口那条不点名模型的收尾刷新（`AppSession::refresh_after_edit()`，用于 `writes_edit_data` 的算子）把
  版本记在当前模型头上；那些算子自己点名的那一份可能在别处。这一票的判据都走 `set_controller_value`（它自己
  点名的那一份），所以判不出这一条。
- 求值器那一条注入的警告行走的是求值器自己的 `add_warning`（`appearance` 的会话面不印求值器警告），
  所以 305 用数证明注入生效，不判那句话。

### 七、验收读数（这一趟真跑的）

- 分支 `pi-03-per-model-edit-version`；提交 `d093df7b`（产品）、`73351420`（判据）、本文件那一笔在分支顶端
  （它自己写自己的 sha 会立刻作废，所以这里不写）。
- `mise run build` -> `[OK] build/mmdm.exe`，exe-sha256=`e05bb3064c59b0a23e9b0922a9f605ff6f7dda81fda7c34d35bce606bab8d78f`
  （下面三条跑用的都是这一枚；提交之后重跑 `mise run build` 说"nothing was rebuilt"，即提交的字节就是这一枚）。
- `mise run test --tier fast --pattern 'test_26*|test_30*|test_15_timeline*|test_107*|test_123*|test_125*|test_287*|test_289*'
  --no-build -j 5` -> cases=175 passed=175 failed=0 errored=0 skipped=0 unknown=0 => green
  （`build/test-results/20261029T184645Z-pattern-j5.txt`）。
- `mise run test --tier fast --no-build -j 5`（整档快档）-> cases=2261 passed=2261 failed=0 errored=0 skipped=0
  unknown=0 => green（`build/test-results/20261029T184259Z-fast-j5.txt`，同一枚 exe）。
- 提交之后在同一棵树上再跑一次 `test_305*|test_306*|test_289*` -> cases=18 passed=18 failed=0 errored=0
  skipped=0 unknown=0 => green（`build/test-results/20261029T184948Z-pattern-j5.txt`，`dirty=no`，同一枚 exe；
  这次与上两次只差本文件最后几行文字）。
- 改前那一枚（票 01/02 的 `build/mmdm.exe`，exe-sha256=`ec3e3272…`）上跑这两个新模块：
  cases=11 passed=0 failed=10 errored=1（`build/test-results/20261029T182930Z-pattern-j5.txt`）。
- 整档快档只跑了一次（收尾那一次）；没有跑全量档，也没有跑自检档——这一票没有动 `tests/` 的机器面
  （没有新器械、没有新时机名字、没有新 NamedReading），改的只是两个新模块与一条闭集里的名字。
