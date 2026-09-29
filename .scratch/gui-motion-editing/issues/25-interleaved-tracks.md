# 25: 交错轨道的 VMD —— 内部动作模型要能表示「文件里的扁平记录顺序」

**What to build:** 让**真实 MMD 动作**里「不同骨名的记录交错出现」这种文件也能被读进来、原样写出去
（进而 `collapse` 的逐字节基线检查不再拒绝它）。

**Status:** resolved

**Blocked by:** None —— 但它是**票 10/11 的前置**：真实动作文件在这条限制下会被正当地拒，于是「整段动作转换 → 塌陷导出」在真资产上跑不通。

**发现于**：票 23。`src/io/vmd_reader.cpp` 现在按文件里的原始出现顺序建**每条轨道内部**的键，
但内部动作模型（`core/scene.h` 的 `Motion`）的表示是「**按骨名分轨**」的；
当源文件把两条轨道**交错**写（真实产物 `那份第三方动作见证` 就是：文件里 `棒@（数字按政策移除） 支点@0, …` 混着走），
内部分轨之后再也复原不出原来的记录顺序 ⇒ `io::write_vmd` 写出来必然不同 ⇒
`collapse` 的「先重编码、再与源文件原始字节比」基线检查**正当地拒绝**（这正是判据没被放宽的证据）。

## 要做的事

- [x] 让内部表示能承载「文件里的**扁平记录顺序**」：**选了「给 Motion 加记录级顺序索引」那条路**
      （`BoneKeyframe::file_record` / `MorphKeyframe::file_record`），没走文件级快照。
      两条路的代价对照、以及为什么选它，见下面 Comments 的「两条路的代价」。
      顺带把两处「语义字段装不下、真实产物又必须整文件往返」的原字节也原样带上
      （`raw_interpolation` / `raw_name_field` / `raw_model_name_field`）——
      没有它们 `那份第三方动作见证`（（数量按政策移除）非规范插值块 + （数量按政策移除）非法 CP932 名）与 `那份第三方烘焙见证`
      （byte 46 的模型名残串）仍然过不去（判据没动，卡的是内部表示装不下）。
- [x] 正向验收：`那份第三方动作见证`（（数量按政策移除） / （体积数字按政策移除） / （数量按政策移除）骨记录拼成 （数量按政策移除））**整文件读→写
      `cmp` 相同**（两条缝都验：`mmdm_io_selftest` 的文件级往返 + `collapse` 的基线检查）；
      手工样机（**测试内按字节手写**，`assets/fixtures` 一个字节没动）也 `cmp` 相同。
      真值现场走 `tests/ground_truth.py`（缺现场 ⇒ skip，带全部候选与取回命令）。
- [x] `collapse` 对这类文件**不再拒绝**：`那份第三方动作见证` rc=0、产物逐字节相同；
      `那份第三方烘焙见证`（票 10 记的 byte 46）也 rc=0、逐字节相同。
- [x] **反证①**：去掉「扁平顺序」（读侧不填 `file_record` ⇒ 退回按骨名分轨输出）⇒ 正向那两条
      **都红**（`collapse.source_not_reproducible` 首差 byte 354 / byte 165；`io_selftest` 的内部顺序两条红；
      `test_25` 4 条红、`test_23` 2 条红），还原 ⇒ 全绿。三次原始输出在 Comments。
- [x] **判据一个字都没放宽**：基线检查仍是「与源文件的原始字节逐字节比」（`collapse_operator.cpp` 那一行
      没有改过），并且留了「**仍然会被拒**」的用例（`tests/test_25_interleaved_tracks.py::StillRefusedTest`
      + `tests/test_23_vmd_key_order.py` 那条同名反证）与**反证②**（把判据放宽成「只比骨段」⇒ 它们变绿，
      而且被放过去的那份产物 `cmp` 与源文件差在 byte 190）。见 Comments 的「例外清单的变化」。
- [x] 求值结果一个 bit 都不许变：`test_12_key_order.py`、全部 bake 金值、oracle 用例与整套 `Ran 786` 全绿
      （顺序本身不影响求值 —— `locate_span` 不假定升序；新增用例 23 条 ⇒ `Ran 809`）。

## 边界

- **拥有**：`src/io/**`、`src/core/scene.h`（**只许追加**）、`src/eval/collapse_operator.cpp`（仅当选了快照那条路）、
  `tests/**`（优先新建）、`.scratch/gui-motion-editing/issues/25-*.md`。
- **不许碰**：`src/cli/**`、`src/operators/**`、`src/bake/**`、`src/physics/**`、`src/report/**`、`src/gui/**`、
  `src/eval/internal_ik.*`、`cmake/**`、`tools/**`、`scripts/**`、`assets/**`、`profiles/**`、`docs/adr/**`、
  `tests/run_all.py`、`tests/ground_truth.py`。


## 从票 10 折过来的一项（tech leader 记账，2026-09-28）

票 10 的「规模账」要求**在真资产上量一次产物体积与写入耗时**。票 11 试了，结论是**量不出来，而且卡在本票**：

* 真采集 `那份第三方动作见证`（（数量按政策移除） / （体积数字按政策移除））在塌陷那一步被**正当地拒绝**：
  `collapse.source_not_reproducible ... first difference is at byte 354 ... tracks interleaved`
  （票 23 修的是轨道**顺序**，不是**交错**）；`那份第三方烘焙见证`（（体积数字按政策移除））同样在 byte 46 被拒。
  ⇒ **真资产连塌陷都进不去**。
* 能量到的是前两步（那份第三方模型见证 （数量按政策移除） + `那份第三方动作见证`）：`fk_to_ik` **（数字按政策移除） ms**、`ik_takeover --frames all` **（数字按政策移除） ms**；
  约束图 635 → 12379 字节（约 22.6 B/帧）。
* 公式仍是线性的：约等于（链节骨数）x（帧数）x 111 字节 ⇒ 真实 2 节链 + 519 帧约 **+115 KB**
  （票 10 的 "~0.6 MB" 对应 ~6 节链）。

**所以：体积/耗时那条验收跟着本票走** —— 本票让交错文件能塌陷之后，顺手在真资产上量一次并写回票面。
在那之前保持稠密写（票 10 裁决 2），不要为了省体积去收窄。

## 量完了（2026-09-28，本机；`那份第三方动作见证` （数量按政策移除） / （体积数字按政策移除） + `那份第三方模型见证` （数量按政策移除））

| 跑的东西 | rc | 产物体积 | 耗时（中位，5 次） |
|---|---|---|---|
| `collapse` 不带 `--bindings`（= 读进来 + 写出去） | 0 | **228034 字节 = 源文件**（`cmp` 逐字节相同） | **145 ms**（min 135 / max 173） |
| 同一条 io 缝：`mmdm_io_selftest` 读→写→自检 | 0 | 228034 字节 | 117 ms |
| `fk_to_ik`（链 `左腕,左ひじ` / end `左手首`） | 0 | 约束图 635 字节 | 110 ms |
| `ik_takeover --frames all` | 0 | 约束图 12354 字节（23.8 B/帧） | 114 ms |
| `collapse --bindings`（整段折叠） | 0 | **331375 字节**（+103341） | **725 ms** |

* **公式逐字节对上**：`+103341 = 931 条新插的骨键 x 111 字节`（2959 - 2028）。
  票 10 写的「(链节骨数)x(帧数)x111」= 2x519x111 = **115218** 是它的上界，差的那 107 条是源动作里
  `左腕` / `左ひじ` **本来就有**的键。⇒ 线性公式成立：
  产物 = 源 + (帧数 x 链节骨数 - 源里已有的键数) x 111 字节。
* 自检：`max_position_error=4.82e-06 / max_rotation_error=9.35e-07`（门槛 1e-4）。
* 副产品：这份 331 KB 的稠密产物**自己**再塌陷一次（不带 bindings）也逐字节相同（159 ms）——
  「写出去的产物自己也是可复现的」。
* **一条新发现（不在本票范围，报给票 10/08 的账上）**：换**腿链**（`左足,左ひざ` / end `左足首`）时
  `collapse` 的自检**拒绝**（`max_position_error=0.875` MMD 单位 /
  `max_rotation_error=0.574` rad，全部落在 `左足首` / `左つま先` / `左足首D` / `左足先EX`）。
  原因可解释：那份第三方模型见证 自带的 `左つま先ＩＫ` 会旋转我们这条链**之外**的骨（`左足首`），
  而整段折叠只写我们链上的链节骨 ⇒ 消费者重放（那些 IK 关）复现不出源姿态。臂链没有这条（那份第三方模型见证 没有手臂 IK）。
  ⇒ 「折叠」的正确性依赖「与影响集相交的模型自带 IK 的**关节集 ⊆ 我们的链节集**」。这条以前**不可达**
  （真资产在基线那一步就被拒），现在可达了 —— 正如票 10 当初预料的：本票是它的前置。


## Comments（实施者 2026-09-28；分支 `impl/t25-interleaved-tracks`，基线 `241024f`）

### 两条路的代价（票面要求写清）

| | **A. 给 Motion 加记录级顺序索引**（选它） | B. 让塌陷走文件级快照 |
|---|---|---|
| 改哪 | `core/scene.h`（追加）、`src/io/vmd_reader.cpp`（填）、`src/io/vmd_file.*`（写侧认原字节）、`src/eval/collapse_operator.cpp`（写侧按 file_record 摆回） | 只改 `src/eval/collapse_operator.cpp`：collapse 改从 `io::read_vmd_file` 的 VmdFile 出图 |
| 内存 | 每条键 +（体积数字按政策移除）（`file_record`）；原字节**只在真的对不上时**才带（那份第三方动作见证：（数量按政策移除） x 64 + （数量按政策移除） x 15 ≈ （体积数字按政策移除）；那份第三方烘焙见证 只有模型名那条） | VmdFile 常驻一份（那份第三方动作见证 （体积数字按政策移除） / 那份第三方模型见证 （体积数字按政策移除））+ 内部 Motion + 求值状态 |
| 耦合 | 内部表示多两列数据；顺序知识**只有一份**（读侧填、写侧用）；所有 Motion 消费者看得见它们（默认值 ⇒ 不填就是旧行为） | collapse 要对**两套表示**做同一件事（键 + IK 记录 + 写回），顺序知识分裂成两份；ADR-0010「导出面零开销」的「一份实现」被破 |
| 对既有消费者 | 无行为变化（默认 -1 / 空 ⇒ 与旧行为逐字节相同；12 份样机与全部 bake 金值不动） | collapse 的产物跟着快照走，08/10 的「只动指名道姓的那几个键」要重写 |
| 判据 | 基线检查**一个字没动**（仍「重编码 vs 源文件原始字节」），而且它**证明的是内部表示真的能往返** | 基线退化成「文件级快照自己重编码」——**不再证明内部表示能往返**，正是票面第 1 条纪律最容易被偷走的那一步 |
| 反证 | 「去掉 file_record」⇒ 正向两条红（见下） | 「去掉 file_record」对 collapse **不可见**（快照不经过内部表示）⇒ 反证失去对象 |

结论：选 **A**。B 的代价不只是「多一份内存」，而是**把这条承诺的证明对象换掉了**。

### 改了什么（一处一行）

* `src/core/scene.h`（**只追加**）：`BoneKeyframe::file_record / raw_name_field / raw_interpolation`、
  `MorphKeyframe::file_record / raw_name_field`、`Motion::raw_model_name_field`。
* `src/io/vmd_file.h/.cpp`：`VmdBoneKey::raw_*`、`VmdMorphKey::raw_name_field`、
  `VmdFile::raw_model_name_field`（空 = 旧行为）；两个「规范字节」的唯一实现
  （`canonical_bone_interpolation_block` / `canonical_fixed_text_field`）读写两侧共用；
  `parse_vmd_bytes` **只在原字节与规范字节不同**时才留原字节。
* `src/io/vmd_reader.cpp`：骨/形态键填 `file_record`（= 该记录在段里的下标）；
  按「记录下标 + 帧号核对」把快照里那几条「装不下」的原字节搬到内部表示上，核对不上就计数 +
  `vmd.raw_record_not_carried` 警告（不假装知道是哪条记录）。
* `src/io/selftest/io_selftest.cpp`：内部顺序那条检查从「按轨道拼」改成「按 file_record 重排」。
* `src/eval/collapse_operator.cpp`：`VmdDraft` 的骨键带 `order`（源键 = 记录下标；
  新插的键**继承同轨邻居的 order** ⇒ 落在它那条轨的邻域里、同邻域的新键按帧号排），
  `to_vmd_file` 对骨/形态键各做一次 `stable_sort` 摆回文件顺序。
* `src/io/README.md`：例外清单三条 → 两条。
* 测试：新增 `tests/test_25_interleaved_tracks.py`（12 条）；`test_23_vmd_key_order.py` 那两条反证换形态
  （交错 → 装不下）并新增两条正向；`test_08b` / `test_10` 的「不可复现源」反证同样从「交错」换成
  「visible 字节 = 2」。`assets/fixtures` 一个字节没动。

### 反证①（去掉扁平顺序）：三次原始输出

* **红**（读侧临时 `keyframe.file_record = -1`，`touch` + 重建之后）：
  `[FAIL] 那份第三方动作见证: the internal motion keeps the file's bone record order` +
  `[FAIL] 那份第三方动作见证: the internal motion keeps the file's morph record order`；
  `collapse` 对 `那份第三方动作见证`：`rc=1  collapse.source_not_reproducible ... first difference is at byte （数字按政策移除）`（不留产物）；
  对手写样机：`rc=1 ... first difference is at byte 165`；`test_25` 4 条红、`test_23` 2 条红。
* **还原**（复制回源文件 + `touch` + 重建）：`io_selftest rc=0`（内部顺序两条 `[OK]`）、
  `collapse rc=0`、`cmp` 两条都 IDENTICAL、`test_25` 12 条 `OK`、`test_23` 11 条 `OK`。

### 反证②（放宽判据）：三次原始输出

* **红**（`if (baseline_bytes != source_bytes)` 临时换成「只比骨段」，`touch` + 重建之后）：
  `visible=2` 的样机 `rc=0`、`collapse.baseline ... identical=true`，而
  `cmp` 说产物与源文件 **differ: byte 190**（放宽 = 把被改过的字节交出去）；
  `test_25` 5 条红（StillRefusedTest 全部 + 放宽可检出性那条）、`test_23` 1 条红（就是那条同名反证）。
* **还原**（复制回 + `touch` + 重建）：`visible=2` 又被拒（`rc=1, first difference is at byte 189`、不留产物）、
  `test_25` 12 条 `OK`、`test_23` 11 条 `OK`。

### 例外清单的变化（票 23 登记的四类）

| 票 23 的四类 | 本票之后 |
|---|---|
| ① 骨键 （体积数字按政策移除）块里没建模的 （数量按政策移除）字节（那份第三方动作见证 （比率数字按政策移除），首差 byte （数字按政策移除）） | **原样交还**（`raw_interpolation`）—— 不带它 那份第三方动作见证 过不去 |
| ② 非法 CP932 的定长名字段（那份第三方动作见证 （数量按政策移除）骨名；那份第三方烘焙见证 的模型名残串） | **原样交还**（`raw_name_field` / `raw_model_name_field`）—— 同上 |
| ③ `visible` / `enabled` 非 0/1 | **仍然被拒**（`rc=1，first difference is at byte 189`，落在骨段之外） |
| ④ VMD 0001 | **仍然被拒**（`nanoem rejected the motion: NANOEM_STATUS_ERROR_INVALID_SIGNATURE`） |

另外还拒：**灯光段 / 自阴影段**（内部动作模型没有这两个通道）与「IK 段记录顺序装不下」的文件。
① ② 从「例外」变成「原样交还」**不是放宽判据**：判据一个字没动，变的是内部表示**多带了两处原字节**；
正因为它们被带上，③ ④（+ 灯光/自阴影）才成为仅剩的例外 —— 它们正是反证②的靶子。


## 裁决记录（tech lead，2026-09-28；本票 9569607 已合并为 `94590c9`）

### 裁决 ① 接受「四类例外里两类升级成原样交还」 —— **这不是放宽判据**

tech lead 原话要点：**判据**（collapse 的基线：重编码 vs 源文件的**原始字节**）**一个字没动**；
变的是**读侧能原样带上哪些字节**。要么 `那份第三方动作见证` 逐字节交还（本票头号验收），
要么那 146 条非规范插值块与 4 条非法 CP932 名字段继续被拒 —— **这两件事在逻辑上不可兼得**，
论证已被接受。

「判据仍然会咬」现在有**两个**证据，缺一不可：

1. 仍在拒的三类：`visible` / `enabled` 非 0/1（首差 byte 189 / 214）、
   灯光 / 自阴影段（byte 173 / 177）、VMD 0001（`NANOEM_STATUS_ERROR_INVALID_SIGNATURE`）——
   rc + 点名文本都在 `tests/test_25_interleaved_tracks.py::StillRefusedTest` 里钉着；
2. **反证②**：把判据临时放宽成「只比骨段」⇒ 那份 `visible=2` 的样机**被放过去**（rc=0），
   而且交出去的产物 `cmp` 与源文件 **差在 byte 190**。
   ⇒ 关键在那一条：它证明**新的反证形态自己是有牙的**，而不只是「换了个例子」。

### 裁决 ② 腿链那条**不属于本票**：已开票 31，并挂到票 10 的验收上

* 票 31：`.scratch/gui-motion-editing/issues/31-fold-boundary-model-own-ik.md`
  「折叠的正确性边界 —— 模型自带的 IK 把影响链**之外的骨**转起来时，纯 FK 产物复现不出源姿态」。
  它要求**先给出可判定条件**（哪些骨会被模型自带 IK 转到、是否 ⊆ 链节集），不满足时给**点名的拒绝**
  （哪几个 IK 骨、各自转到哪些链外的骨、**用户能怎么办**），然后才是「是否放宽折叠范围」那个
  **产品决定（先报 tech lead）**。
* 票 10 的 Answer 末尾已加指针：**票 10「验收 3」的适用范围要加上这条前提**（折叠正确性的前提是
  「与影响集相交的模型自带 IK 的关节集 ⊆ 我们的链节集」）。
* **交叉引用**：本票只负责「让真采集能进塌陷」（以前不可达 ⇒ 这条第一次露出来）；
  它是 collapse（ADR-0004/0010 主线）的正确性边界，**归票 31**，不在本票里修。

#### 为什么改了 `test_23_vmd_key_order.py` 的一条断言（形态换了，不是放软）

半年后只看 diff 的人会看到「一条别人的守卫被换了」，所以把账写在这里：

* 那一条旧形态是 **「轨道交错 ⇒ 必须被拒」**（`test_collapse_still_refuses_a_source_it_cannot_reproduce`）。
  本票之后**交错本来就该绿了**（`file_record` ⇒ 写侧摆回文件顺序），旧断言继续留着才是错的
  （它会把正确的行为判成失败）。所以断言没删、**判据也没动** —— 换的是**反证的形态**：
  从「内部表示装不下**顺序**」换成「内部表示装不下**字节**」（表示枠记录的 `visible = 2`，
  内部只有 `bool`）。
* 同名的反证现在钉在：`tests/test_25_interleaved_tracks.py::StillRefusedTest`（5 条，含放宽可检出性）
  + `tests/test_23_vmd_key_order.py::TheJudgementWasNotRelaxedTest` 那条同名用例。
  正向那半另加了 `test_25` 的 5 条（文件级 + 内部扁平顺序 + collapse + 真资产两条）。
* **计数（收紧不是放松）**：`tests/test_23_vmd_key_order.py` 里含 `assert` 的行
  **43 → 52**（`self.assert` 41 → 50），用例 **9 → 11**；`test_25` 新增 **12** 条；
  全量套件 **786 → 800** 条、`[SKIP-CENSUS]` 仍是 **0 条**。
  即：一条「会变绿」的旧反证被换成两条更严的新反证（② 那条还能抓住判据被放宽），总数只增不减。

### 裁决 ③ 保留「文件级读也带原字节」这条通道（**维持现状，不退回**）

tech lead 原话要点：退回「文件级只建模 16 个字节」会让**顺序知识分裂成两份**（破 ADR-0010 的
「一份实现」），并且会把 collapse 的**证明对象**从「内部表示能逐字节往返」换成「快照自己往返」——
而前者是**更强**的命题，正是本票要说住的东西。「你选的路是对的」。

⇒ 代码不动。这条选择的守门人就是**反证①**：读侧不填 `file_record` ⇒
`io_selftest` 的内部顺序两条红 + `collapse` 的首差回到 byte 354（还原后全绿）。

### tech lead 收下 / 不用补的四条（不改代码）

1. 没量到「纯写入耗时」（只量到整次 collapse 与纯 io 重塌陷）；
2. 反证① / ② 是**手工源码级**实验（仓库内的钉子：反证② 的「放宽可检出性」那条用例）；
3. IK 段仍不是逐记录交还（诚实拒绝，未静默改字节）；
4. 不设 `MMDM_QT_ROOT` 时 27 条 GUI 用例会 skip（干净克隆的合法状态）——
   `[SKIP-CENSUS] 0 条` 是在带 Qt 构建的前提下量到的。

### 体积/耗时账（tech lead 复核意见）

`+103341 == 931 × 111` **逐字节对上**，差值 107 条解释成「源里本来就有的键」——
是把公式**证实**到字节，不是「大致符合」。（原始数字见上一节「量完了」。）
