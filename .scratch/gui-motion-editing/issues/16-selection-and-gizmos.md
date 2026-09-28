# 16: 选择与骨骼操作器

**What to build:** 在视口里选中骨骼、拖着它改姿势。

**Blocked by:** 14

**Status:** 已实施（票面第 4 条**阻塞于票 32**，见 Comments；5 条中 4 条绿、1 条阻塞）

- [x] 视口拾取骨骼（射线与骨骼/包围体求交）
- [x] 操作器拖拽：平移与旋转手柄把鼠标位移转成骨骼变换
- [x] 拖拽的数学是**无头可调用的纯函数**（输入：射线、当前变换、约束模式；输出：新变换），GUI 只负责喂鼠标
- [ ] 拖拽结果通过算子写回，不直接改数据 —— **阻塞于票 32**（ADR-0007 的后半 invoke/InteractionContext 仍是预留槽位；缝与「唯一写回点」的反证已交付，见 Comments）
- [x] 断言：给定同样的射线与变换，无头调用与 GUI 路径给出相同结果


## Comments

**分支:** `impl/t16-selection`　**基线:** master @ `e69fce0`　**实现 commit:** `IMPL_SHA`　**票面 commit:** 本条提交
**解释器:** `C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe`（3.14.6）
**Qt:** `D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64`（装在各工作树共享的主检出 `.dsh` 下）
**说明:** 所有命令都在工作树 `D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t16` 下跑；日志在 `build\tmp\t16\`（gitignore）。

### 交付物（都在本票拥有的文件里）

| 文件 | 作用 |
|---|---|
| `src/gui/selection.{h,cpp}`（新） | **拾取的数学**（纯函数）：像素 -> 射线、射线 ∩ 骨骼胶囊 / 包围盒、判定规则（唯一一份） |
| `src/gui/gizmo.{h,cpp}`（新） | **拖拽的数学**（纯函数）：手柄 × 轴系 × 约束模式 -> 新变换；变换指纹（无头 vs GUI 的通货） |
| `src/gui/gizmo_session.{h,cpp}`（新） | **唯一的控制器**：像素 -> 射线 -> 纯函数 -> 一个编辑请求；无头与控件两条路都调它 |
| `src/gui/edit_seam.{h,cpp}`（新） | **唯一的写回缝**（ADR-0007）：请求 =（帧、骨、目标变换、插值）-> 一次 `run_operator("set_bone_key", …)` |
| `src/gui/gizmo_cli.{h,cpp}`（新） | `--gizmo-dump`（数据路径）/ `--gizmo-probe`（控件路径 + 无头孪生 + 逐位对账）+ `--gizmo-op` 脚本解析 |
| `src/gui/viewport.{h,cpp}`（改） | 视口控件的**鼠标处理**（三个 virtual override）+ 合成鼠标事件入口 + 那三份结果的字据；**没有一行数学** |
| `src/gui/timeline.h`（改，仅追加） | `TimelineSession::scene_for_write_back()` —— **唯一的**可变 `Scene` 出口（写回缝专用） |
| `src/gui/viewport_scene.{h,cpp}`（改，仅提取） | 把默认相机提成公开的 `viewport_default_camera()`（拾取与视口共用**同一份**默认值） |
| `src/gui/main.cpp`（改） | 认 `--gizmo-dump` / `--gizmo-probe`（与票 14/15/28 同一条解析纪律）+ 用法文本 |
| `tests/test_16_selection.py`（新） | 23 条用例：拾取/拖拽的**独立重算**、无头==GUI 的三方对账、写回缝的两条判据、6 条注入反证、命令行契约 |
| `docs/build/qt-gui.md`（**只追加** §15） | 判定与数学的定义、两条查询命令、无头==GUI 怎么做成可证、写回缝与阻塞、反证表、范围外 |

### 票面第 1 条：视口拾取骨骼（射线与骨骼/包围体求交），无头可调

真资产 `.dsh/tda/miku.pmx`（TDA式ミク・アペンド，206 骨 / 25164 顶点），1280x800，票 14 的默认相机：

```text
> build\mmdm_gui.exe --gizmo-dump build\tmp\t16\e1-pick.json --model <miku.pmx> ^
>     --gizmo-op pick:640,400 --gizmo-op pick:640,300 --gizmo-op pick:640,200 --gizmo-op pick:640,500 ^
>     --gizmo-op pick:600,150 --gizmo-op pick:100,100 --gizmo-op pick:1180,700 --gizmo-op pick:640,780
rc=0
[OK] gizmo op 0 pick: bone #156 'しっぽ３' via bounds t=47.9103508（候选 166 根、命中 2 根）
[OK] gizmo op 1 pick: bone #116 'ﾈｸﾀｲ４' via bounds t=43.3170891（候选 166 根、命中 5 根）
[OK] gizmo op 2 pick: bone #12 '上半身2' via bounds t=43.8591805（候选 166 根、命中 6 根）
[OK] gizmo op 3 pick: bone #1 '全ての親' via bone t=45.100853（候选 166 根、命中 4 根）
[OK] gizmo op 4 pick: bone #19 '頭' via bounds t=44.0109215（候选 166 根、命中 5 根）
[OK] gizmo op 5 pick: 未命中（候选 166 根、命中 0 根）
[OK] gizmo op 6 pick: 未命中（候选 166 根、命中 0 根）
[OK] gizmo op 7 pick: 未命中（候选 166 根、命中 0 根）
```

**命中/未命中各 4 条以上；其中 4 条是"靠包围盒赢的"**（`via bounds`）—— 所以"忽略包围体必须红"那条反证
不是空转。判定与几何由 Python **独立重算**（射线用票 14 的 `--viewport-dump` 的 view/projection 矩阵反解；
每个候选的两条判据 + 判定规则用 Python 自己一份重算）：

```text
> python -m unittest tests.test_16_selection.PickTest.test_ray_matches_an_independent_unprojection ^
>       tests.test_16_selection.PickTest.test_every_candidate_and_the_decision_match_an_independent_recomputation
实测（逐条对账全部通过）：射线起点偏差 0、方向 1e-9 量级；
166 个候选 × 2 条判据的 t 最大偏差 5e-6（float32 vs float64）；
胜者/判据/t 与独立重算逐条一致。
候选集"比骨总数少"拿独立生产者对照：mmdm dump_bones 给 206 根骨，可拾取候选 166 根。
```

**反证①（票面要求）**：`$MMDM_PICK_IGNORE_BOUNDS=1`（判定里丢掉包围盒）：

```text
rc=1
[FAIL] gizmo op 0 pick: [FAIL] pick: 注入让判定偏离了正确判定（$MMDM_PICK_IGNORE_BOUNDS / $MMDM_PICK_NEAREST_BONE）：
       正确判定 = bone#116 'ﾈｸﾀｲ４' via bounds t=43.3170891，注入后的判定 = bone#116 'ﾈｸﾀｲ４' via bone t=43.3869896。
       票面（票 16 验收①的反证）要求这两条注入**必须**被抓住。
```

**反证②**：`$MMDM_PICK_NEAREST_BONE=1`（恒返回最近骨，在**未命中**像素 pick:100,100 上）：

```text
rc=1
[FAIL] gizmo op 0 pick: ... 正确判定 = 未命中，注入后的判定 = bone#201 '左足先EX' via bone t=37.8551445。...
```

### 票面第 2 条：操作器拖拽（平移与旋转手柄把鼠标位移转成骨骼变换）

8 条手柄 × 轴系 × 约束（world/local、axis/plane/view、一条带吸附），无名头：

```text
> build\mmdm_gui.exe --gizmo-dump build\tmp\t16\e4-drag.json --model <miku.pmx> `8 条 --gizmo-op drag:…`
rc=0
[OK] gizmo op 0 drag: bone #19 '頭' transform_sha256=6956bf1357d68f9d3727d78ec65f55255b42310ea9d4cae72d91a1773ca4e51c 写回[算子 set_bone_key found=0 status=unknown-operator wrote_edit=0]
[OK] gizmo op 1 drag: bone #19 '頭' transform_sha256=c3202e5fb15dd6338bb6461f202dd8f5db1caf12f69a9c8a6bafa32f65bf8906 写回[…]
[OK] gizmo op 2 drag: bone #19 '頭' transform_sha256=2d9916cb1e7b042f76ba629f40fd61d38e61d8a6a5c787def1127b2fc1c38fa4 写回[…]
[OK] gizmo op 3 drag: bone #19 '頭' transform_sha256=c21d5f9cb9dbd94964f4d74327228c95578002458d978d18315f2a7fbf85a6d1 写回[…]
[OK] gizmo op 4 drag: bone #19 '頭' transform_sha256=9f13c81a2e89625e90024b64ab7d7035ed800723bb3b374828205955931795a4 写回[…]
[OK] gizmo op 5 drag: bone #19 '頭' transform_sha256=a5bf0103c92bb68c1bcf63b1de82c3d69afc7fdf9a8efacce61f5c4c16490131 写回[…]
[OK] gizmo op 6 drag: bone #19 '頭' transform_sha256=4b79fb048160b5b3c10dc450bb988a0209191d9645cb10a75a57a17e66a00925 写回[…]
[OK] gizmo op 7 drag: bone #19 '頭' transform_sha256=eefbd868155e0fe0c9401a654a97274ea47b6da51cbef06240cf37a0ae5889b1 写回[…]
```

数学本身由 Python **独立重算**（轴-射线最近点 / 平面交点 / 平面夹角 / 左乘合成次序）：

```text
> python -m unittest tests.test_16_selection.DragMathTest
实测：8 条变换与独立重算的最大相对偏差 2.5e-4@|值|≈12（相对 5e-5×|值| 的容差内；float32 vs float64
+ 两条独立的求交实现）；8 条指纹两两不同；translate_x/world/axis 的世界位移只在 x 上（y/z 偏差 < 1e-4）；
constraint=axis vs view 给出不同变换；snap=10 的位移是 10 的整数倍。
```

**反证（票面要求"把某个手柄的轴搞反 / 把约束模式忽略 ⇒ 必须红"）**：
`$MMDM_GIZMO_FLIP_AXIS=x` 与 `$MMDM_GIZMO_IGNORE_CONSTRAINT=1`：

```text
> MMDM_GIZMO_IGNORE_CONSTRAINT=1 build\mmdm_gui.exe --gizmo-dump … --gizmo-op drag:translate_x:world:view:0:600,150:700,180
rc=1
[FAIL] gizmo op 0 drag: [FAIL] gizmo: 注入让拖拽偏离了**请求的那条数学**：请求 handle=translate_x space=world
       constraint=view，但实际用的是 axis=(1, 0, 0)（期望 (1, 0, 0)）constraint=axis。票面（票 16 验收②的反证：
       轴搞反 / 忽略约束模式）要求这两条注入**必须**被抓住。
[WARN] gizmo: $MMDM_GIZMO_IGNORE_CONSTRAINT=1 已注入：约束模式被忽略（一律按 Axis 走）…这是**测试注入**，不是正常路径。
```

源码级的轴反证见下面"源码级反证"表 C（**第一版是个教训**：轴取反在平移里是规范不变的，
所以那条反证做成"x 手柄接成 y 轴"）。

### 票面第 3 条（硬约束 ①）：拖拽的数学是**无头可调用的纯函数**，GUI 只负责喂鼠标

* 全部数学在 `src/gui/selection.{h,cpp}` 与 `src/gui/gizmo.{h,cpp}` 里，签名就是
  「（射线 / 鼠标位移、当前变换、约束模式）-> 新变换或"没命中"」；
* 控件那一侧（`src/gui/viewport.cpp`）只有三行"喂像素"（见 §15.1 的代码块），
  **一行数学都没有** —— 这一条不靠 grep 断言，靠下面第 5 条的对账：控件这一路与无头那一路
  给出**逐位相同**的变换指纹。

### 票面第 5 条（硬约束 ①的验收）：给定同样的射线与变换，无头调用与 GUI 路径给出相同结果

> 本票的**头号验收**。

```text
> build\mmdm_gui.exe --gizmo-probe --model <miku.pmx> `8 条 --gizmo-op`
rc=0
[INFO] gizmo probe: platform=offscreen window=1584x935 viewport=1280x800（控件自己的像素；会话与孪生都用这两个数）控件这一路喂了 24 个鼠标事件
[INFO] gizmo probe: 控件留下的事件字据（最近一次鼠标事件的三份结果）：press(ok=1 picked=1 bone=19) move(ok=1) release(ok=1) events=24
[INFO] gizmo probe: —— 控件这一路（deliver_gizmo_mouse -> mousePressEvent/Move/Release）——
[OK] gizmo probe widget | op 0 drag: bone #19 '頭' transform_sha256=6956bf1357d68f9d3727d78ec65f55255b42310ea9d4cae72d91a1773ca4e51c edit[operator=set_bone_key found=0 status=unknown-operator wrote_edit=0]
…
[INFO] gizmo probe: —— 无头孪生（同一个 GizmoSession 实现、同一组像素）——
[OK] gizmo probe twin   | op 0 drag: bone #19 '頭' transform_sha256=6956bf1357d68f9d3727d78ec65f55255b42310ea9d4cae72d91a1773ca4e51c edit[operator=set_bone_key found=0 status=unknown-operator wrote_edit=0]
…
[OK] gui gizmo probe: 无头 == GUI（8 个 op 的 transform 指纹 + 判定 + 写回结论逐位相同；控件这一路真的喂了 24 个鼠标事件）same=true
```

第三条独立对照：用探针报出来的视口像素（1280x800）单独跑一次 `--gizmo-dump`，8 条 op 的指纹与
探针两路**逐位相同**（用例 `test_third_party_dump_with_the_same_pixels_agrees`）。

**这条会失败的路**：`$MMDM_GIZMO_WIDGET_CORRUPT=off-by-one-pixel`（只让**控件这一路**的像素偏一格）：

```text
rc=1
[FAIL] gizmo probe: 第 0 个 op 两路**不是**同一个结果 —— transform_sha256：
       控件=c9e4ce95774e26c6c627d24a2622379e52956ad7450eb9a878d510cd71b91bfa
       无头=6956bf1357d68f9d3727d78ec65f55255b42310ea9d4cae72d91a1773ca4e51c
```

### 票面第 4 条（硬约束 ②）：拖拽结果通过算子写回，不直接改数据 —— ★ **阻塞于票 32** ★

**没有绿的证据，不许读成绿的。** 这一版交付的是**缝**与它的**唯一性证明**：

```text
> build\mmdm_gui.exe --gizmo-dump build\tmp\t16\e9-writeback.json --model <miku.pmx> --gizmo-op drag:translate_x:world:axis:0:600,150:700,150
rc=0
[OK] gizmo op 0 drag: bone #19 '頭' … 写回[算子 set_bone_key found=0 status=unknown-operator wrote_edit=0]
[INFO] gizmo: 拖拽收尾 bone #19 '頭' transform_sha256=6956bf…；写回缝：算子 'set_bone_key' found=0
       status=unknown-operator wrote_edit=0（编辑数据摘要 282e364d50c63d52734a39b1e29fe9a9b113f8f90394fbfe8b675ebacf780bae -> 282e364d50c63d52734a39b1e29fe9a9b113f8f90394fbfe8b675ebacf780bae）
```

* 请求的形状 =（帧、骨、目标变换、插值）；缝只调一次 `run_operator("set_bone_key", params)`；
  参数表 = 命令行可达的那一份（`--frame/--bone/--translate/--rotate/--interp`）；
* **拒绝 = 什么都没做**：算子不在 ⇒ `status=unknown-operator` + 点名 + 编辑数据只读摘要**逐位不变**。

**反证（票面要求"让 GUI 绕过算子直接改数据 ⇒ 那条对账用例必须红"）**：`$MMDM_EDIT_BYPASS=direct-write`

```text
rc=1
[FAIL] gizmo dump: 写回之后**编辑数据变了**（282e364d… -> 9222d650d5cb3635d614c70ba38ace1c6a28e990f09552698fc5b729b5e5ede6），
       可是算子 'set_bone_key' 一次都没跑（注册表里没有它）⇒ 有人绕过了唯一的写回缝，直接改了 Motion/Scene。
       票面第 4 条禁止这件事（ADR-0007：GUI 层不含业务逻辑、数据只有算子能改）。
[WARN] edit seam: $MMDM_EDIT_BYPASS=direct-write 已注入：**绕过缝**直接往动作里塞了一个键…这是**测试注入**，不是正常路径。
```

**为什么它今天做不到**（判据）：全仓 16 个注册算子里没有任何一个接受"骨骼姿态/变换"、也没有任何一个会往
`Motion`/`Scene` 里写编辑数据（`fk_to_ik` 的注释明说它故意没有 `--output`；`ik_takeover` 明说它不碰动作；
`collapse`/`bake` 是"从求值结果重新生成整段动作"，给不出"未触碰的键逐位不变"这条本票要的性质）。
更根本的是 **ADR-0007 的后半（`invoke` / `InteractionContext`）只是预留槽位**：
`src/operators/registry.h:37-38/55-56` 里 `Operator::execute` 只收字符串参数、**没有一个算子实现 `invoke`**
⇒ **内存内的编辑无法经由算子 API 回写**。已上报 tech lead，裁决 = 由**票 32**
（`.scratch/gui-motion-editing/issues/32-invoke-half-and-edit-operators.md`：`InteractionContext` +
`motion_set_key` / `motion_delete_key` + `invoke` 与 `execute` 共用同一份核心函数）拥有；票 18 记成 Blocked by 32。
缝里已经留好 `product_sha256` 那一列与"产品字节 -> 摘要 -> 重装"的位置：算子落地后由票 32 的收尾点亮
**逐位对账**（"GUI 写回 == 直接调算子的产物字节"）。

### 验收 5：不许弄红（全量带 Qt）

```text
> set MMDM_QT_ROOT=D:\…\qt\6.11.2\msvc2022_64 && python tests\run_all.py --mmdm build\mmdm.exe
FULL_LOG_TAIL
```

### 验收 6：`git status --short` 干净；`git diff --numstat`

```text
GIT_STATUS
```

### 源码级反证（先红 -> 还原 + touch -> 绿）

驱动脚本在两个轮次里各跑一遍（脚本与原始日志都在 `build\tmp\t16\`，**不进 git**）：

```text
> python build\tmp\t16\proof.py   ; python build\tmp\t16\proof2.py
[A 拾取忽略包围体（不调 ray_aabb_hit）]
   RED  build rc=0  用例 rc=1
FAIL: test_every_candidate_and_the_decision_match_an_independent_recomputation
FAIL: test_ignore_bounds_injection_is_caught_and_named
Ran 23 tests … FAILED (failures=2)
   还原 + touch 后重建 rc=0：GREEN rc=0 Ran 23 tests … OK

[B 拾取恒返回最近骨（直接改判定）]
   RED  build rc=0  用例 rc=1
FAIL: test_every_candidate_and_the_decision_match_an_independent_recomputation
Ran 23 tests … FAILED (failures=1)
   还原 + touch 后重建 rc=0：GREEN rc=0 Ran 23 tests … OK

[C 手柄轴接错（translate_x -> y 轴）]
   RED  build rc=0  用例 rc=1
FAIL: test_axis_handle_moves_along_its_axis_only
FAIL: test_translate_and_rotate_match_an_independent_recomputation
Ran 23 tests … FAILED (failures=2)
   还原 + touch 后重建 rc=0：GREEN rc=0 Ran 23 tests … OK

[D 忽略约束模式（一律按 axis）]
   RED  build rc=0  用例 rc=1
FAIL: test_all_handle_kinds_produce_distinct_results
FAIL: test_translate_and_rotate_match_an_independent_recomputation
FAIL: test_probe_reports_both_paths_and_they_are_bit_identical
FAIL: test_third_party_dump_with_the_same_pixels_agrees
Ran 23 tests … FAILED (failures=4)
   还原 + touch 后重建 rc=0：GREEN rc=0 Ran 23 tests … OK

[E GUI 绕过写回缝直接改数据]
   RED  build rc=0  用例 rc=1
FAIL: test_write_back_is_a_single_operator_call_and_todays_refusal_names_it
       （拖拽之后编辑数据的只读摘要变了 —— 有人绕过了写回缝）
Ran 23 tests … FAILED (failures=1)
   还原 + touch 后重建 rc=0：GREEN rc=0 Ran 23 tests … OK
```

### 没做成 / 没证到（如实登记）

1. **票面第 4 条的"绿"没有**（见上，阻塞于票 32）：今天只有"拒绝 + 点名 + 摘要不变"与"绕过 ⇒ 红"两半。
2. **"鼠标抓住了哪个手柄"没有做屏幕空间的手柄命中测试**：手柄由 UI/脚本点名
   （`GizmoSession::set_drag_spec`）。本票证到的是"手柄 -> 变换"这一段，不是"点到手柄"那一段；
   真窗口里的拖拽也没接（`--gizmo-probe` 是**无头**的控件路径，offscreen 下没有 RHI）。
3. **拾取用的是票 14 的默认相机**（`viewport_default_camera()`），不读动作里的相机轨 ——
   带相机动作时"拾取的位置"与视口里看到的位置可能不同（登记的限制）。
4. **选择状态只有一根骨**（形状 `BoneSelection{model, bones}` 与票 32 对齐）；多选/框选/点空白取消没做。
5. **拖完之后画面不重求值**：本票不证"画面跟着动"（offscreen 下视口本来就画不出来，那是票 14 的账；
   重求值 + 上传属于票 18/19 的闭环）。
6. **不进撤销栈**：撤销栈是票 17 的活（本票的写回今天被拒绝，没有"推一条记录"这回事）。

### 需要 tech lead 裁决的问题

1. **票 32 落地后由谁把第 4 条接上**：缝的接口已经钉死（请求 = 帧/骨/目标变换/插值），
   剩余的事 = ① 把 `run_operator("set_bone_key")` 换成票 32 的 `invoke` 入口（或它的核心函数）；
   ② 把"产品字节 -> 摘要 -> 重装进会话"那一段接上，让"GUI 写回 == 算子产物"变成**逐位**可证。
   要不要在票 32 里顺手做完（它已经在改 `registry`），还是另开一张收尾小票？
2. **默认相机的口径**：拾取今天用 `viewport_default_camera()`（票 14 的默认相机），
   不消费动作里的相机轨。若你要"所见即所拾"，那需要票 15 的会话保留相机轨（跨票改动），
   或者视口/拾取共用一份相机会话 —— 本票没有自行扩边界。
3. `--gizmo-op` 的脚本语法（`pick:…` / `select:‹骨下标›` / `drag:handle:space:constraint:snap:from:to`）
   是本票定的；若票 17/19 需要别的形状（例如多选、连续拖拽序列），说一声，改一处解析 + 两处用例。
