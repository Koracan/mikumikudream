# 55: ★ 自造「内容丰富」的入库动作样机 + 退化形状/夹取样机：把票 51 那 8 个模块改向库内字节 ★

**Status:** proposed（票 51 第一轮的续；★ 本票**碰 @src/** **★ ⇒ 必须在本树真构建）

**决定人**：tech lead（2026-09-29）。票 51 第一轮的裁决：8 个模块**不走"删用例"**，走 ★ **(a2) 用我们自己的生成器造内容丰富的入库样机** ★。

## 为什么（一句话）

票 51 把 21 个模块从第三方资产上摘下来了，但另外 8 个模块把"源动作"当**内容丰富的输入**用（任意骨/任意帧要有键、要有非规范块、要大帧域），而库内那份能驱动完整人物模型的动作只有**一轨**（@左足ＩＫ@、帧 0..120）⇒ 那 8 个模块只能留在第三方依赖上。本票用**我们自己的生成器**造出"内容"来，让判据重新落在**库内字节**上。

## 范围

### A. 新样机 1：@assets/fixtures/content-rich.{pmx,vmd}@（名字待定，随实现改）

从 8 个模块的**实际需要**反推（逐条读它们的 setUpClass / 断言后再定数，不许拍脑袋）：

| 需要的"内容" | 为什么（哪个模块要） | 生成器侧要加的口子 |
|---|---|---|
| **多骨多帧、稀疏 + 局部稠密** | `test_18_keyframing_loop`（任意骨/任意帧上有键）、`test_33_write_back`（帧 518 那类"末帧也有一条键"）、`test_36_session_honesty`（活帧域/收缩）、`test_20_project_file`（未编辑动作逐字节往返） | spec 里逐骨写键（已有能力）+ 帧域放大到 ≥ 600 |
| ★ **非规范 64 字节插值块** ★ | `test_20_project_file` 的"按规范重建块"镜像、`test_32_motion_edit` 的"替换键要带走非规范块"、`test_23/25` 的"原样交还" | `io::VmdBoneKey` 已有 `raw_interpolation` ⇒ spec 加一个"这条键的块 = 我给的 64 字节"的字段 |
| ★ **扁平记录顺序（交错）** ★ | `test_32_motion_edit`（插入槽位 = 扁平下标；`test_23/25` 的交错轨道） | `io::VmdBoneKey::file_record` 已有 ⇒ spec 允许**显式给记录顺序**（生成器按它摆记录） |
| **稀疏 + 非默认曲线** | `test_35_inserted_curve_rule`（两个调用点对同一键写同一组曲线） | spec 允许逐键给四条曲线（已有能力？实现时确认） |
| **付与子/IK 链节** | `test_37_refuse_ik_solved_keys`（拒给 IK 链节/付与子写键）、`test_41` 的反证②（公式要源动作**给付与子**带键） | 复用 `append-chain.pmx` / `single-leg-ik.pmx` 的模型，只加动作？—— **若一条动作要同时覆盖，就造一条"多骨 + 带付与子/链节键"的动作** |

★ 措辞纪律（票 51 正在清摘要）★：notes/manifest/README 里**不许**出现任何第三方资产的**名字 / （摘要值按政策移除） / 字节数 / 样本数 / 统计**。形状存在的理由写成**我们的要求**（"我们的读侧必须处理 X"）；确需历史时只用标准标记「（历史触发点；见证已按政策移除，数字不可再生、不再作为判据）」。

### B. 新样机 2：@assets/fixtures/degenerate-clamp.{pmx,vmd}@ ★ 恢复被删掉的覆盖 ★

票 51 删掉了 `test_08_h1::H1RealMotionModeTest`（零厚度盒 + 持续穿透），并把 `test_05_physics` 的 `clamped == 6` 改成 `== 0`（**夹取路径不再被任何"真实资产"触发**）。本票要把这两族**在库内重新立起来**：

1. **零厚度盒 + 一条持续穿透对**：盒刚体的一个轴尺寸 = 0；两个刚体在 ≥ N 帧上持续互相穿透（"最长穿透对"要被**点名**）。
2. **夹取**：刚体的 angular damping **> 1.0**（触发 clamp）+ 合法的 0.99..1.0 档（反向对照：不许误报）。
3. **极端值**：±inf / 1e30 / friction=0 / restitution=0，原样穿过并点名。
4. ★ 指名判它的用例 ★（写进票面 = "**覆盖已恢复**"，不是"删了就完了"）：
   * `tests/test_08_h1.py@：新用例（退化形状 + 最长持续穿透对被点名）**+ 反证**（把那条盒刚体换成非退化 ⇒ 该断言必须红）；
   * `tests/test_05_physics.py@：新用例（这份样机上真的夹取了、逐根点名、合法高档不误报）**+ 反证**（把阻尼改回 1.0 ⇒ 红）。

### C. 把票 51 那 8 个模块改向库内字节

`tests/test_17_undo.py` / `test_18_keyframing_loop.py` / `test_20_project_file.py` / `test_32_motion_edit.py` / `test_33_write_back.py` / `test_35_inserted_curve_rule.py` / `test_36_session_honesty.py` / `test_37_refuse_ik_solved_keys.py`：
* 源动作/模型改指向新样机（**其中要驱动完整人物模型的那些**保持 `require_miku()` + 新动作；要"内容"的那些改成**自造样机 + 样机动作**）；
* 计数钉子、sha256 钉子、期望文本按新资产**实测**重标定 ⇒ **逐条 旧→新 + 为什么**（附实测值）；
* ★ 不许为绿放宽任何阈值 ★。

### D. 生成物与清单

* `src/fixtures/fixture_specs.cpp@（+ 需要时 `fixture_specs.h@ 的字段、@fixtures_operator.cpp@ 的写出路径）改 spec ⇒ 用 @mmdm generate_fixtures@ **重新生成** `assets/fixtures/**`（**不许手改生成物**）；
* `assets/fixtures/README.md@ / `manifest.json@ 随生成器一起更新（它们由 notes 生成）；
* 生成器的独立字节校验器与 `tests/test_02_fixtures.py` 的"落库字节 == 现生成字节"判据必须全绿。

## 判据

* ★ **主判据** ★：**第三方副本缺席**的前提下，票 51 那 8 个模块**全绿、`[SKIP-CENSUS]` 0 条**。
  ★ 缺席模拟**在副本上做** ★：把整份检出 + 现场拷到**仓库外**，或用临时现场 + `$MMDM_GROUND_DIR`。
  ★ **绝对不许再改共享的 `<主检出>/.dsh/ground/`** ★（票 51 的教训，纪律已进 `41df346`）。
* **样机自己的判据**：新用例钉住它的结构事实（骨数 / 帧域 / 非规范块数 / 交错记录顺序 / 夹取样机确实夹取）；
  ★ 反证 = 破坏样机或改一个数 ⇒ 必须红 ★。
* **夹取/退化形状**：指名哪条用例真的会夹取 + 它的反证（不夹取 ⇒ 红）。
* ★ 本支碰 @src/** ⇒ 在本树**真构建**（@tools\build.bat@ + 显式 `MMDM_QT_ROOT`），**不许** `--allow-stale-binary` ★。
* 全量由 tech lead 跑；**不要 merge/push**。

## 边界

拥有：`src/fixtures/**`（spec/生成器）、`assets/fixtures/**`（**由生成器写**）、`tests/**`、票面。
★ 第 2 类摘要（`docs/**` / `.scratch/**` / `tools/**` / `src/**` 的**文本** / `assets/fixtures/{README,manifest}` 的 notes）**归票 56**，与本票**串行**（两者都要动 `src/fixtures/fixture_specs.cpp`）。
不许碰：`docs/adr/**` 的结论、`AGENTS.md`、`tests/run_all.py` 与 `tests/ground_truth.py` 的既有红/skip 判定、别人的票面。

## 与票 51 的关系

票 51 已在票面 Comments 登记了"哪一条覆盖**没有了**"；本票的目标是把其中**能用自造样机恢复的那几条**变成"**覆盖已恢复**"，并在票 51 的登记表上回填指针。

## Comments —— 55a 实现轮（上半）：新样机 + 重新生成 + 结构判据 + 反证 + 真构建

**做到哪一步**：★ **上半完整收口** ★（生成器 + 生成物 + 结构判据 + 反证 + 真构建 + 窄跑全绿）；
下半（那 8 个模块改向新样机 + 重标定 + 缺席副本上验收）**一个字没动** —— 按 tech lead 的指令另派 55b。

**分支/树**：`impl/content-rich-fixture`，工作树 `.dsh/wt/t55`（基线 `3adbe41`；票面 `0bff039`）。

### §A 交付物

| 文件 | 动作 |
|---|---|
| `src/fixtures/fixture_specs.cpp` | +485/−1：三份新样机构造器 + 生成器侧小工具；`make_fixtures()` **末尾**追加 3 条 |
| `assets/fixtures/content-rich.{pmx,vmd}` | 新（生成器写出，未手工改一个字节） |
| `assets/fixtures/degenerate-clamp.{pmx,vmd}` | 新（同上） |
| `assets/fixtures/two-key-attribution.vmd` | 新（同上；`has_pmx=false`，复用 `single-leg-ik.pmx`） |
| `assets/fixtures/{README.md,manifest.json}` | 随生成器一起更新（+5 / +62 行，全部来自 notes/purpose） |
| `tests/test_55_fixture_shape.py` | 新：三份新样机的**结构判据** + 三条反证（A/B/C） |
| `tests/fixture_bytes.py` | 新：独立字节读出器（PMX 刚体字段**偏移**、VMD 各段、规范插值块的第二实现 + 黄金字节自检） |
| `tests/test_05_physics.py` | +142：`DegenerateClampFixtureTest`（真的夹取 / 逐根点名 / 合法高档不误报 / 极端值 / 行为后果 / 反证） |
| `tests/test_08_h1.py` | +117：`H1DegenerateClampSampleTest`（零厚度盒点名 + 最长持续穿透对点名 + 反证） |
| `tests/test_02_fixtures.py` | +26/−2：三份新样机进「存在且非空 / 魔数 / 独立校验器 / 严格解析器」四条既有判据 |

★ **没碰** ★：`src/**` 的运行时行为（只动 `src/fixtures/**`）、`docs/**`、`AGENTS.md`、
`tests/run_all.py`、`tests/ground_truth.py`、`.dsh/ground/`（**一次都没写**）、别人的票面。没有 merge/push。

### §B spec 加了什么（逐字段）

★ **`Fixture` 结构体一个字段都没加** ★ —— 三样「内容」所需的能力**已经存在**（这正是上一轮侦察的结论）：

* **非规范 64 字节插值块** = `io::VmdBoneKey::raw_interpolation`（写侧原样写出，前提是长度正好 64）；
* **扁平交错记录顺序** = `io::VmdFile::bone_keys` 的**向量顺序就是文件顺序**（`file_record` 是读侧的事；
  生成器只要按帧号铺平地 `push_back`）⇒ **不需要新开关**；
* **逐键四条曲线** = `io::VmdBoneKey::curve[4]`。

新增的只有 `fixture_specs.cpp` 匿名 namespace 里的生成器侧工具：

| 新增 | 作用 |
|---|---|
| `non_canonical_block(curve[4], salt)` | 取规范块，把**固定的那些零位**（下标 2/3/15/31/46/47/61/62）之一写脏（值 1..254）。曲线字段（每条通道 16c+{0,4,8,12}）**一个都不动** ⇒ 读侧解出的曲线不变，只有「原字节」这一档与规范块不同 |
| `content_key(...)` / `content_curves(salt, channel)` | 逐键四条曲线（逐键可区分）；`frame != 0` 的键带非规范原块（帧 0 全部是规范块 ⇒ 同一份文件里两种块都在） |
| `frames_step` / `frames_with_ends` / `ContentBoneSchedule` | 每根骨的帧清单：帧 0 + 中间帧 + **末帧 620** |
| `make_content_rich()` / `make_degenerate_clamp()` / `make_two_key_attribution()` | 三份新样机；追加在 `make_fixtures()` **末尾**（前 7 条的下标被 `make_malformed()` 用下标 3/6 钉着，一个都没动） |

**byte 63 故意不写脏**：它是 VMD 的「物理演算後」位（`src/io/vmd_reader.cpp` 的告警：我们的读侧从 nanoem
拿不到它）；写脏它会把「原字节」这一档与「物理开关」这一档混在一起。

### §C 三份新样机的结构事实（实测；判据在 `tests/test_55_fixture_shape.py`，全部从**字节**独立读）

**1) `content-rich.{pmx,vmd}`** —— 打印行：`[t55] content-rich：骨 16 / 骨键 119 / 骨名 12 / 帧 0..620 / 非规范块 107 / 规范块 12 / 交错段 85`
* PMX：16 骨 / 24 顶点 / 1 形态 / 0 刚体；IK 骨 `左足ＩＫ`（链节 = `左足`、`左ひざ`）；两根付与子（付与率 0.6 / 0.35）。
* VMD：**骨键 119 / 骨名 12 / 帧域 0..620（末帧有键）/ 非规范块 107 / 规范块 12**；IK 键 `0 关 / 300 开 / 620 关`；`tracks = ["bone","ik"]`（无相机/光照/形态段）。
* **稀疏 + 局部稠密**：`センター` 在 480..540 上**逐 2 帧**一条（含帧 **518** —— 盘上那份动作「看得见的那一帧」的位置）；`頭` / `左足首` 只有 0 与 620 两个端点。
* **交错**：扁平记录的「同一骨名连续段」**85 段**（12 条轨 ⇒ 真的按帧铺平，不是按骨名分组）；帧号**非降**。
* 付与子**有自己的键**；IK 链节骨（`左ひざ`/`左足首`）自己的键只落在 **IK 关**的帧 0/620 上。

**2) `degenerate-clamp.{pmx,vmd}`**
* 7 根刚体（实测打印见 `[t55] degenerate-clamp：…` 那一组）：
  * `薄板`：box，半宽 **(0.3, 0.3, 0.0)**（z **恰好 0** ⇒ 零厚度），模式 0；
  * `貫通球`：sphere r=0.15，中心在板面上方 0.05、沿 z 偏 0.06 ⇒ 几何穿透深度 **0.09** > 默认容差 0.05，模式 0 ⇒ **每一帧**都互相穿透；
  * `角減衰`：角阻尼 **2.0**（越界）；`線減衰`：线阻尼 **1.5**（越界）；
  * `合法高`：0.9999 / 0.99（**反向对照**）；`摩擦零`：摩擦 0 / 弹性 0；`巨質量`：质量 **1e30**。
* VMD：骨键 2（帧 0/30，整机**纯平移**，退化对的**相对**几何不受动作影响）+ IK 键 2。

**3) `two-key-attribution.vmd`** —— 见 §G。

### §D 反证（**全部在内存副本上做，仓库字节一个都没动**）—— 原始输出

**A. content-rich：把一块非规范块换成它自己的规范重建**（`test_55_fixture_shape.ContentRichReverseProofTest`）：
```
[t55] 反证 A（上半身@20 的块 -> 规范重建）红：content-rich.vmd 的非规范插值块 = 106，声明的 107
```

**B. content-rich：把骨段记录改成按骨名分组**（交错没了）：
```
[t55] 反证 B（骨段 -> 按骨名分组的顺序）红：content-rich.vmd 的骨段不是按帧号铺平的（帧号出现回退） content-rich.vmd 的记录没有交错：同一骨名的连续段数 12 <= 轨数 12
```

**C. two-key-attribution：把第二根键的块改成与第一根逐字节相同**：
```
[t55] 反证 C（键 30 的块 -> 键 0 的块）红：two-key-attribution.vmd 的两根键插值块**逐字节相同** ⇒ 判不出「段由哪一根键的块管辖」
```

**D. 夹取那一族（★ 真的在判夹取的是哪条用例 ★）**：`tests/test_05_physics.py::DegenerateClampFixtureTest`
（判据本体 = `assert_clamped_exactly_these_two`，被 5 条用例调用；其中
`test_the_linear_clamp_freezes_the_body_in_mid_air` 判**行为后果**、`test_the_legal_high_band_is_not_reported_as_clamped`
判**不误报**）。反证 = 把 `角減衰` 的角阻尼从 2.0 改回合法的 **1.0**（副本上一个 float）：
```
[t05] 反证（角減衰 的角阻尼 2.0 -> 1.0）后的夹取集合 = ['線減衰']（原样是 ['線減衰', '角減衰']）
```

**E. 退化形状那一族**：`tests/test_08_h1.py::H1DegenerateClampSampleTest`。反证 = 把 `薄板` 的 z 半宽
从 **恰好 0** 改成 0.05（副本上 4 个字节）后重新 bake + report：
```
[t08] 反证（薄板 的 z 半宽 0.0 -> 0.05）后的 degenerate_shapes = []
```

### §E 正控：H1 与物理探针在库内字节上的实测（不是「应该会」）

```
[probe] rc=0
[probe] clamped = ['線減衰', '角減衰']
[probe] 線減衰 y range = 1.000000000..1.000000000 (frames 60)          <- 线阻尼夹到 1.0 ⇒ 每步线速度清零，悬在空中
[probe] 角減衰 file/effective = 2/1 | 線減衰 = 1.5/1 | 合法高 clamped=False
[probe][WARN] … rigid body 0 '薄板': box half extents (0.300000, 0.300000, 0.000000) contain a zero: the box is degenerate (zero thickness)…
[probe][WARN] … rigid body 2 '角減衰': PMX angular damping 2 is out of range and Bullet 2.76 clamps it to 1 …
[probe][WARN] … rigid body 3 '線減衰': PMX linear damping 1.5 is out of range and Bullet 2.76 clamps it to 1 …
[h1] report rc=1
[h1] verdict=FAIL degenerate_body_count=1 shapes=[["薄板", "box", "box half extent z == 0 (zero thickness)"]]
[h1] pair 薄板 <-> 貫通球 max_run=31 frames=0..30 degenerate=True reasons=["box: box half extent z == 0 (zero thickness)"] depth=0.0899999961
[h1] non_degenerate=0 all=31
[h1] criterion penetration_not_persistent = FAIL observed=31
```
★ 口径没有被放宽 ★：最长的那一对**唯一**（没有并列 ⇒ 被点名的那一对良定义）、
`max_persistent_penetration_frames_non_degenerate = 0` 与全口径 `31` **分开记账**；
`penetration_not_persistent` 在这份样机上**真的红**（observed 31 > 10）。
这份样机同时红 `displacement_bounded` / `final_velocity_converged`（场景里没有地面，动态刚体一直在落）——
**不在判据里**，也不影响「退化形状 + 持续穿透」这一档。

### §F 重新生成：`assets/fixtures` 的文件清单变化

* 生成：`mmdm generate_fixtures --output-dir <临时目录>`，**0 条 `[FAIL]`**，`[OK]` 里三份新样机逐份：
  `content-rich.pmx 16 bones / content-rich.vmd 119 bone keys / degenerate-clamp.pmx 7 rigid bodies /
  degenerate-clamp.vmd 2 bone keys / two-key-attribution.vmd 2 bone keys`。
* 文件集合：**before 45 个 → after 50 个**；
  * 只在 after：`content-rich.pmx`、`content-rich.vmd`、`degenerate-clamp.pmx`、`degenerate-clamp.vmd`、`two-key-attribution.vmd`；
  * 只在 before：**无**（没有删任何样机）；
  * 内容变化：`README.md`（+5 行）、`manifest.json`（+62 行）—— 都是生成器写的。
* ★ 那 9 份**冻结样机**（`pollution` 非空的历史负例）**没有被覆盖** ★：生成器对它们写出的字节与冻结值不同
  （日志逐份 `[WARN] … 本次生成的字节与冻结值不同 … 已记账的历史负例按值锚定、不重造`），拷回时**整份跳过**。
* `tests/test_02_fixtures.py::test_committed_assets_match_the_current_code` 与
  `test_fixture_channel_discipline.py` 的逐字节判据在重新生成后**全绿**（「落库字节 == 现生成字节」）。

三份新样机的 sha256（= 生成物，未手工改）：
```
6f3086d5cd3738bed72cafc1e07b55e7148c0aeeee200e4a738b2643c7a15800  assets/fixtures/content-rich.pmx
3e6ed14a6c7f52ba05ca1a849bd4b5373a7927c71c383e9869d0a105ab25e6c2  assets/fixtures/content-rich.vmd
33521d8cf20be13af07bf9b5520f4e9de209e861670998636e68778d45f96f0f  assets/fixtures/degenerate-clamp.pmx
bf6466b9c3ef0d13f1180033e0ea0d01d67d780f4265edf9e86eaa2a7ea44381  assets/fixtures/degenerate-clamp.vmd
ff9d72d4c91324790cf72afd3bf802079323f97ba15853e7b14aeca94eef0334  assets/fixtures/two-key-attribution.vmd
```

### §G ★ 采集材料：`assets/fixtures/two-key-attribution.vmd` ★（tech lead 的更正照做）

* **路径**：`assets/fixtures/two-key-attribution.vmd`（名字照更正，一个字没改）；
* **载体**：`assets/fixtures/single-leg-ik.pmx`（`has_pmx=false`，本份只贡献动作）；
* **骨**：`全ての親`（该模型 `bone[0]`，父骨 = -1，**不在任何 IK 链里** —— 腿链由 `左足ＩＫ` 驱动，IK 默认开，
  所以腿骨会被 IK 覆盖，采不到「曲线的形状」）；
* **帧**：**0 与 30**；帧 30 的旋转 = 绕 **+Y 90°**（`q = (0, 0.70710678, 0, 0.70710678)`），另有纯 +Y 平移 2 单位；
* **两根键的块**（都是**规范块**，可被独立重算；两条 hex 是 64 字节原样）：
  * 键 0（帧 0，强「先慢后跳」）= `6e6e00000a0a0a0a78787878787878786e6e6e0a0a0a0a7878787878787878006e6e0a0a0a0a787878787878787800006e0a0a0a0a7878787878787878000000`
    （四条通道都是 `x1=110, y1=10, x2=120, y2=120`）；
  * 键 1（帧 30，强「先跳后慢」）= `0a0a00006e6e6e6e14141414787878780a0a0a6e6e6e6e1414141478787878000a0a6e6e6e6e141414147878787800000a6e6e6e6e1414141478787878000000`
    （四条通道都是 `x1=10, y1=110, x2=20, y2=120`）；
  * 帧 30 的旋转实测 **90.0000°**；两种归属在帧 15 上差几十度（旋转）/ 一个多单位（平移）。
* **段**：形态 / IK / 相机 / 光照段**全空**（只留骨键）；
* **sha256**：`ff9d72d4c91324790cf72afd3bf802079323f97ba15853e7b14aeca94eef0334`；
* **判据**：只有结构（键数 = 2 / 骨名 / 帧 0 与 30 / 两块互不相同 / 三个可选段全空 + 载体骨不在任何 IK 链里）
  —— 在 `tests/test_55_fixture_shape.py`，外加反证 C。★ **归属本身一个字都没判** ★（等采集回来）。

### §H 真构建（**没有用 `--allow-stale-binary`**）

```
MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=<主检出>/.dsh/qt/6.11.2/msvc2022_64 cmd /c "tools\build.bat"
… [OK] D:\…\.dsh\wt\t55\build\mmdm.exe          （BUILD_RC=0）
```
`build/mmdm.exe` 时间戳 **2026-09-29 23:5x**（本次源码之后）；每次窄跑都先过陈旧守卫并打印
`[INFO] 陈旧检查通过：… mmdm.exe mtime=2026-09-29 23:5x …`（**没有任何一次传 `--allow-stale-binary`**）。

### §I 窄跑（我负责的模块；`[SKIP-CENSUS]` 每条都是 **0 条**）

| 模块 | 用例 | 结果 |
|---|---|---|
| `test_55_fixture_shape.py`（新） | 14 | 全绿 |
| `test_05_physics.py` | 30 | 全绿 |
| `test_08_h1.py` | 30 | 全绿 |
| `test_02_fixtures.py` | 19 | 全绿 |
| `test_fixture_channel_discipline.py` | 16 | 全绿 |
| `test_21_eval_probe_selfchecks.py` | 4 | 全绿（清单里 16 个 pmx，逐机 8 条自检合计 128 条，红 0 —— 两份新 PMX 各 8/8） |

另跑了一遍**受影响的既有模块**（都全绿、都 0 skip）：`test_03_inspect` 15、`test_03_motion` 12、
`test_08_manifest` 29、`test_c3c5_collect_assets` 9、`test_02_discipline_docs` 14、
`test_13_oracle_samples` 8、`test_19_vertex_oracle_samples` 7、`test_28_clean_ik_truth_ingest` 13、
`test_48_ingest_witnesses` 13、`test_39_append_fixture_shape` 7、`test_43_near_reach_motion` 9、
`test_42_ik_chain_matches_real_mmd` 13、`test_03_h2_window` 10。共 **20 个模块 / 272 条用例**。
**全量由 tech lead 跑。**

### §J 既有阈值：**一条都没改**

* `tests/test_02_fixtures.py` 只有 **+26/−2**：新增三份样机的名字表 + 三处**加严**（存在性、魔数、独立校验器、
  严格解析器的 `ALL_PMX`）；唯一的 −2 是把 `test_magic_numbers` 的循环拆成「有 PMX 的」与「有 VMD 的」
  两条 —— `has_pmx=false` 的条目没有 `two-key-attribution.pmx`，这是**拆分**不是放宽（对既有 7 份的断言逐字相同）。
* `tests/test_05_physics.py` / `tests/test_08_h1.py`：**纯新增**（+142 / +117，−0）。
* 没有为绿放宽、没有改 `tests/run_all.py`、没有改 `tests/ground_truth.py` 的既有判定。

### §K 与票面的**偏差**（逐条说清）

1. ★ **`±inf` 没进样机** ★（票面 §B.3 写的是「±inf / 1e30 / friction=0 / restitution=0」）。
   理由：**没有可判定的面**。`json::number` 把非有限值写成 `0`（`src/io/json_writer.cpp:114-117`），
   所以 ±inf 在读侧的 JSON 面上与「被静默改写成 0」**无法区分** —— 写进去只能得到一句**没有证据**的话
   （「一个不会失败的检查不是证据」）；而 `friction ±inf / restitution ±inf / size inf` 还有让求解器
   发散的实证风险（`physics_probe` 一旦发散就报 `[FAIL]`）。
   ⇒ 换成**同一意图里可判定的那一档**：`摩擦零`（摩擦 0 / 弹性 0，报告里**点名**且 file == effective）、
   `巨質量`（质量 **1e30**，JSON 里原样透传 `1.00000002e+30`）、`合法高`（0.99..1.0 的合法高档，不许误报）。
   要恢复 ±inf 就得先给它一个可判定的面（那是 `src/**` 运行时行为，不在本票边界内）。
2. `tests/test_02_fixtures.py` 的 `FIXTURES` 名单**没有**并入新样机：那一份的语义是「票 02 那 7 份」，它带的
   「每份的相机轨与 IK 轨都有键」**只对那一批成立**（新样机里 `two-key-attribution.vmd` 刻意只有骨键）。
   新样机走新的 `NEW_PMX_VMD` / `NEW_VMD_ONLY` 两个名字表。
3. 票面「与票 51 的关系」（「在票 51 的登记表上回填指针」）**没做** —— 边界写着「不许碰别人的票面」。
   指针信息在这里：票 51 登记「覆盖没有了」的那两档，本票恢复成
   「**覆盖已恢复**：`tests/test_08_h1.py::H1DegenerateClampSampleTest`（退化形状 + 最长持续穿透对点名）与
   `tests/test_05_physics.py::DegenerateClampFixtureTest`（越界阻尼被夹取 + 逐根点名 + 合法高档不误报）」；
   「曲线归属 == 真 MMD」那一条**仍然没有**，但**采集材料已就位**（§G）。

### §L 停手状态

★ **干净点** ★：生成物与源码一致（`test_committed_assets_match_the_current_code` 绿）、窄跑全绿、
工作树只有上表那些文件；`src/**` 除 `src/fixtures/**` 外**零改动**；`.dsh/ground/` 零写入；
没有半改状态、没有遗留临时文件（临时目录都在 `build/` 下，不入库）。
