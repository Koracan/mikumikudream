# T15 [A] 概念债清理：**同一套引擎数学只有一处实现** + 原 T15 余下那几条

**类：** A（不改产物字节：墙 `--check` 必须 18 条全绿）
**档位：** 建议做　**合并理由：** 全是**字节中立**的整洁工作，同一片代码（`src/physics/*` 的数学与分支），同一条验收（墙 + 形状判据），拆开做只是多几次往返。

## 症状与证据（原 T15 里当时"只回报、没动"的那几条）

- **三份重复的引擎数学**：`src/physics/physics_feasibility.cpp:127-138`/`:56-74`/`:78-96` 与 `src/physics/bullet_physics_stepper.cpp:53-59` 各有一份欧拉分解，另有 Bullet 自带的 `btMatrixToEulerXYZ`（含转置访问）—— 同一条数学三处实现。
- **不可达分支**：`Unknown` 模式（`bullet_physics_stepper.cpp:634`）与 `Unknown` 形状（`:584`）—— 生产读侧已经拒绝它们（`src/io/pmx_reader.cpp:626-633`）。
- **死常量**：休眠阈值在 `disable_deactivation=true`（`:675-680`）时不起作用 ⇒ `body_active`（`src/physics/physics_stepper_impl.h:69`，读于 `:1187`）在所有出厂 profile 里是常量。
- **未用**：`world_built()`（`:1013`）。
- （探针那几处"死局部"在今天的文件里对不上票面行号 —— 那几个变量都在用，**别再动**；审计正文截断与那几条矛盾注释已经由 T01b 的 S6 修掉。）

## 不变量与主人

- **不变量**：同一套引擎数学只有**一处**实现；不可达的分支不许留在生产代码里当"看起来会走到"的样子。
  **产生者**：合并后的那一处实现 + 读侧的枚举。
  **判据**：① 墙（浮点等价 —— 注意 bake 的 manifest 里带 feasibility 读数，所以逐位不同墙就会红）；② 形状判据：扫描"分解欧拉的代码"只许有一处（红臂 = 在别处再写一份必须点名 `文件:行`）；③ 对每条要删的分支，**证明它不可达**（读侧的枚举清单 + 生产路径里没有它的调用者），删掉之后判据仍绿。
  **说法**：ADR-0019（"只说代码做的事"）+ 一条 ADR 修订（由 T08 写）。

## 验收

1. 墙 `--check`：18 条 0 条不同（**这是本票的核心判据**：合并数学必须逐位等价）。
2. 形状判据 + 它的红臂；每条删除的分支的"不可达"证据。
3. 若发现某条分支**可达**（那就不是死代码）⇒ **不要删**，如实回报并给出反例。
4. `mise run test --tier full` 0 fail / 0 skip。

## 边界

归本票：`src/physics/physics_feasibility.cpp`、`src/physics/bullet_physics_stepper.cpp`、`src/physics/physics_stepper_impl.h`、`src/physics/math.h`（若合并落在这里）、`tests/test_77_physics_invariants.py`（或本票新建的模块）、`.scratch/physics-structure/evidence/*`。
**不碰**：`docs/**`、`CONTEXT.md`、`bytewall/*`、`third_party/**`（Bullet 是 vendor，只能调用不能改）。

## Comments

**判官裁决（2026-10-03，T15 并进 master 121bfc5 时写）**

票面要求的三条“删掉”，实际形态是一删一留一否，三条我都在本机自己复核过，全部接受：

1. **Unknown 模式分支：删掉，接受。** 生产路径只有一个场景来源会写出这个枚举（src/io/pmx_reader.cpp:466-469
   的字节映射），而同一份模型在 :630-633 拿它当**拒绝整份资产**的理由。夹具那条路也是先 write_pmx_bytes
   落盘再走 load_model_file，同样过读侧校验。删掉的是“让代码假装这个状态走得到”的那半句。
2. **Unknown 形状分支：不删、收成具名 case RigidBodyShape::Unknown:，接受 —— 这算满足票面的“删掉”。**
   票面那一条的实质是“不可达的分支不许留在生产代码里当‘看起来会走到’的样子”，**不是**“必须把这几行从文件里拿掉”：
   枚举里这个值本身就存在，删掉 default: 不会让状态消失，只会让 shape 变成空指针 —— 那是把“一条不可达分支”换成
   “一次 UB”。具名兜底达到了同一个实质（不再是吞掉将来新增枚举值的 catch-all、注释写明从文件走不到、判据该看读侧那条拒绝），
   所以按**实质**接受。
3. **休眠阈值：可达、不许删，接受。** 我确认那道门还在（bullet_physics_stepper.cpp:786 由
   profile.sleeping.disable_deactivation 把门，字段被 loader 收于 physics_profile.cpp:322、且进水印
   physics_inputs.h:133），一个字节没动是对的判法。

**可行性那三件 double 不合并，接受。** “同一套引擎数学只有一处实现”落地成“每件各一处 + 同一个乘积顺序”，
理由有墙上的原始读数（把 double 那件换成共享的 float 件，两条 manifest 的 feasibility 读数逐位不等）。
“两份文本相同”不是不变量，**约定唯一**才是。

**判官活体反证（我自己重做的两次，不是照抄执行者的）：**

- 反证一：往工作树里**真的**再抄一份轴四元数构造（不是内存副本）⇒ 判据点名 bullet_physics_stepper.cpp:13/14/15，红；还原后干净。
- 反证二：把 src/physics/math.h 的乘积顺序改成 ry * rz * rx 重编 ⇒ 墙上 **4 条真资产产物**红
  （dump-miku-bow-stable.jsonl、bake-real-truth.jsonl、bake-real/manifest.json、miku_baked.vmd），夹具那几条绿 ——
  共享点确实是被吃的那一处；顺带量出墙在“刚体朝向约定”这件事上**只有真资产用例有分辨力**（夹具的 orientation 全是 0，
  改乘积顺序是恒等）。这句话是这次反证的副产品，写在这里存档。

**判官登记的覆盖缺口（不属本票，收尾时补）：** report --h1 是 H1 的**唯一**入口（report_operator.cpp:630），
而字节墙里没有 report 用例 ⇒ **h1 的反推今天不在墙上**。本票的合并是两份**逐字相同**的文本，所以对字节零影响
（墙 18/0 我复核过）；但 h1 既然要吃这份共享数学，它就该有自己的墙用例 —— 收尾重记基线时我会加一条
report/bake-real/h1，并用这次的 ry*rz*rx 漂移证明它**有分辨力**，否则不加。

**票面过时的地方（执行者如实回报，我确认过）：** 票面的 file:line 全部对不上今天的树；world_built() 已由 c89fd94
删掉；btMatrixToEulerXYZ 是 vendor，本仓无人调用（grep 0 命中），不构成“我们的第三处实现”。
