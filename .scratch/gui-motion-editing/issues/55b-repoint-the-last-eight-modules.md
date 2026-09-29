# 55b: ★ 把票 51 最后 8 个模块从被清除的第三方资产上摘下来（用票 55a 造好的库内样机）★

**Status:** done（票 55 的**下半**；上半 = 票 55a 的三份新样机 + 结构判据 + 反证 + 真构建）

**决定人**：tech lead（2026-09-29）。上半由 55a 在 `impl/content-rich-fixture`（工作树 `.dsh/wt/t55`）上做；
下半（这 8 个模块改向库内字节 + 重标定 + 缺席副本上验收）按 tech lead 指令另派 55b。

**分支 / 工作树**：`impl/repoint-the-last-eight`，worktree `.dsh/wt/t55b`（基线 `658c1e7` = master）。

## 为什么（一句话）

票 51 把 21 个模块从第三方资产上摘下来了，但另外 8 个把"源动作"当**内容丰富的输入**用
（任意骨 / 任意帧上有键、要有非规范 64 字节块、要大帧域、末帧上要有键），而当时库内那份能驱动完整人物模型的动作
只有**一轨**（@左足ＩＫ@，帧 0..120）⇒ 它们只能留在第三方依赖上。票 55a 用**我们自己的生成器**造出了"内容"（
`content-rich.{pmx,vmd}` 等），本票把这 8 个模块**逐条**改到那批库内字节上，并把每一条锚点按新资产**实测**重标定。

## 范围与纪律

* 拥有：`tests/**` 的这 8 个模块（+ 必须跟着动的最小面）、`assets/fixtures/shrinkable-tail.vmd`（**新样机**，见下）、
  `src/fixtures/**` 的生成器侧、票面。
* ★ **绝对不许改共享的 `<主检出>/.dsh/ground/`** ★ —— 本票**一次都没写**（缺席模拟整场在**仓库外的副本**上做）。
* ★ 不许为绿放宽任何阈值 ★；只允许改**锚点数值**，且逐条 旧 → 新 + 为什么 + 新资产上的实测值（见 §C）。
* ★ 本支碰 @src/** ⇒ 已在本树**真构建** ★（`tools\build.bat` + 显式 `MMDM_QT_ROOT`），全程**没用**
  `--allow-stale-binary`、**没有**刷 mtime。
* 没有 merge / push；全量由 tech lead 跑。
* ★ 本轮新加一份样机 `assets/fixtures/shrinkable-tail.vmd` ★ —— tech lead 裁决 (A)：`content-rich.vmd` 的
  IK 关关键在**末帧 620**，而 `true_max_key_frame()` 把 IK 段算进去 ⇒ 在 content-rich 上"删掉末帧骨键 ⇒ 活范围缩小"
  **构造不出来**（实测：`end_frame 620 live 620 edit_records_after 12`）。裁决 (A) 的 7 条要求逐条见 §B。

## §A 交付物

| 文件 | 动作 |
|---|---|
| `src/fixtures/fixture_specs.cpp` | +160：新构造器 `make_shrinkable_tail()`（id `shrinkable-tail`，`has_pmx=false`，`serves="17,20,33,36"`）+ 注册为 `make_fixtures()` 末条 |
| `src/fixtures/probe.cpp` | +29：独立校验器捕获**无条件**的 15 字节原名字段 + raw 感知的逐字节对账（否则新样机的两条非法名字段没法自校验） |
| `assets/fixtures/shrinkable-tail.vmd` | 新（**由生成器写出**，未手改一个字节；12508 字节，sha256 `f86a4ccb…7beda`） |
| `assets/fixtures/{README.md,manifest.json}` | 随生成器一起更新（+1 行 / +14 行，全部来自 notes/purpose；措辞按裁决 (3)） |
| `tests/test_02_fixtures.py` | +3/−1：`shrinkable-tail` 进 `NEW_VMD_ONLY`（"存在且非空 / 魔数 / 独立校验器 / 严格解析器"四条既有判据各多一份样本） |
| `tests/test_55_fixture_shape.py` | **追加**（既有判据一个字没动）：新样机的结构判据（骨键数 111 / 帧域 620 / 末帧上只有两条骨键 / 非规范块 99 / 形态键 615 / IK `[0,300,610]` / 非法名字段 `[605,608]` / 载体模型拥有全部轨名）+ **活范围收缩判据**（删末帧两条骨键 ⇒ 620→615）+ **反证 D** |
| `tests/test_fixture_channel_discipline.py` | +18/−4：新增记录数读出器 `vmd_model_key_counts()`（原判据用 `read_vmd_names`，它对非法 CP932 名字段会抛 `UnicodeDecodeError`） |
| `tests/test_17_undo.py` `test_18_keyframing_loop.py` `test_20_project_file.py` `test_32_motion_edit.py` `test_33_write_back.py` `test_35_inserted_curve_rule.py` `test_36_session_honesty.py` `test_37_refuse_ik_solved_keys.py` | 8 个模块改读库内字节 + 锚点重标定（§B/§C） |

★ **没碰** ★：`.dsh/ground/**`（一次都没写）、`docs/**`、`AGENTS.md`、`tests/run_all.py` 与
`tests/ground_truth.py` 的既有红/skip 判定、`tests/test_55_fixture_shape.py` 的**既有**断言、
别人的票面。

## §B 裁决 (A) 的 7 条 —— 逐条落地

| # | 要求 | 落地 |
|---|---|---|
| 1 | 不许改 `content-rich.*` 与既有断言，只能追加 | `content-rich.{pmx,vmd}` **字节未动**（sha256 与 55a 一致）；`test_55_fixture_shape.py` 只追加（diff 全是 `+`） |
| 2 | 骨键铺到 620 / 交错 / 大帧域；IK 关关键在 **610**；**1** 条形态键在 615；**2 条**非法名字段；把"活范围可收缩"钉成判据 | `make_shrinkable_tail()`：12 条轨（骨名全部是 `miku.pmx` 的原名）+ 1 条名字段非法的轨；**111** 条骨键 / 帧域 0..620 / 76 个交错平铺段 / **99** 条非规范块 / IK `[0关,300开,610关]` / 形态键 `615` / 非法名字段 `[605,608]`；判据 = `test_55_fixture_shape.py::ShrinkableTailStructureTest`（含 `tail_range_after_deleting_the_last_frame() == 615`） |
| （数字按政策移除） | 措辞纪律（notes/README 写"我们的读侧必须处理 X"，不许第三方名字/摘要值/字节数/统计） | `assets/fixtures/{README.md,manifest.json}` 的新条目只有我们自己的数（（比率数字按政策移除）/（比率数字按政策移除）/（比率数字按政策移除）/608）与"我们的活范围是**派生量**"这类写法；无任何第三方名字与统计 |
| 4 | 会动的反证：把 IK 键从 610 挪回 620（副本上）⇒「活范围可收缩」必须红 | 两条都做了：① 样机内部反证 D（`ShrinkableTailReverseProofTest`，内存里补丁，判据文本「活范围收不小」）；② **字节级**：仓库外副本上把那条 IK 记录的帧号 610→620 ⇒ `test_55_fixture_shape` / `test_33` / `test_36` **各自红**（§E-2） |
| 5 | 新样机的骨键数 / 帧域 / 非规范块数 / 形态键数 / 名字段数钉进 `test_55_fixture_shape.py` | 常量 `SHRINKABLE_BONE_KEYS=111` / `SHRINKABLE_LAST_FRAME=620` / `SHRINKABLE_NON_CANONICAL=99` / `SHRINKABLE_MORPH_FRAME=615` / `SHRINKABLE_RAW_NAME_FRAMES=[605,608]` + `SHRINKABLE_IK_FRAMES=[0,300,610]` / `SHRINKABLE_TRACKS=13` |
| 6 | 碰 @src/** ⇒ 真构建、不许 `--allow-stale-binary` | 本树真构建（`BUILD_RC=0`，显式 `MMDM_QT_ROOT`）；本票所有窄跑与缺席模拟**都没用**那个开关 |
| 7 | 只许改锚点数值；判据本体要改就停下来报告 | 只改了数值 / 名字 / 措辞；判据本体（断言结构、阈值方向、正控-反证配对）**一条都没改**。唯一"非锚点"的改动是 `test_20_project_file.py` 里**测试自己的独立解析器**的一个 bug 修正（§C-3），它让既有自校验 `offset == len(data)` 真正生效（**收紧**，不是放宽） |

## §C 锚点 旧 → 新（逐条：为什么 + 新资产上的实测值）

★ 通用理由 ★：源动作从**被清除的第三方副本**换成**随仓库走的入库样机**（`assets/fixtures/content-rich.{pmx,vmd}`
与 `assets/fixtures/shrinkable-tail.vmd`）。所有数字都是在新资产字节上**实测**的（下面每条的"实测值"）。

### C-0 两个新"源动作"的实测形状（后面每条的实测值都出自它们）

| | `content-rich.vmd` | `shrinkable-tail.vmd` |
|---|---|---|
| 字节数 / sha256 | 13373 / `3e6ed14a…` | 12508 / `f86a4ccb…7beda` |
| 骨键 / 轨数 / 交错平铺段 | 119 / 12 / 85 | 111 / 13 / 76 |
| 非规范 64 字节块 | 107 | 99（= 除帧 0 那 12 条之外每一条） |
| 非法 CP932 名字段 | 0 | 2（帧 605 / 608） |
| 形态键 | 0 | 1（帧 615） |
| IK 开关键（帧,开关） | 0 关 / 300 开 / **620 开** | 0 关 / 300 开 / **610 关** |
| 末帧 / 末帧上的骨键 | 620 / 12 条 | 620 / **只有 2 条**（センター / 頭） |
| 删掉末帧骨键后的活范围 | 620（IK 键钉住） | **615**（形态段给出） |
| 模型名字段 | 内容豊富 | 内容豊富 |

### C-1 `tests/test_18_keyframing_loop.py`（24 例）

| 锚点 | 旧 | 新 | 为什么 |
|---|---|---|---|
| 源动作 | `（已移除的本机第三方见证现场）`（5 处 `gt.require`，每类各一处） | `assets/fixtures/content-rich.vmd`（模块级常量 `CONTENT_MOTION`） | 不再读被清除的副本 |
| `MOTION_FRAME` | 518 | **518（未改）** | content-rich 的 センター 在 480..540 上逐 2 帧一条 ⇒ 518 上有作者的键（实测：是） |
| `POSE_FRAME` | 517 | **517（未改）** | 517 前后都有键、它自己没键（实测：バーサ 517 无键） |
| `HEAD_BONE` / `HEAD_PARENT` | 頭 / 首 | **未改** | 両骨都在 miku.pmx 里（父骨离原点很远这条前提不变） |

### C-2 `tests/test_37_refuse_ik_solved_keys.py`（15 例）

| 锚点 | 旧 | 新 | 为什么 / 实测 |
|---|---|---|---|
| 主采样器的动作 | `gt.require(*WITNESS_REL)`（那份第三方动作见证） | `CONTENT_MOTION` = content-rich.vmd | 不再读被清除的副本 |
| 解析器落底长度（那份"真资产"） | （体积数字按政策移除） | **13373** | 新样机的字节数（实测 `os.path.getsize`） |
| 帧 | 518 | **518（未改）** | content-rich 在 300..620 之间 IK 是**开**的 ⇒ 帧 518 上 IK 开着（付与子那条判据的前提；模块自己的 `CarrierPremiseTest` 复算：IK 开/关一对上 左ひざ 的局部差 = **1.99999964**，非链节 左つま先 = 1.06e-06） |
| 模型 | `require_miku()` | **未改** | 第三类资产（**缺 ⇒ 红**，没有 skip 这条路） |

### C-3 `tests/test_20_project_file.py`（21 例）

| 锚点 | 旧 | 新 | 为什么 / 实测 |
|---|---|---|---|
| 源动作 | `gt.require(*WITNESS_REL)` | `SHIPPED_SOURCE` = shrinkable-tail.vmd | 需要"末帧上恰好两条骨键 + 形态段给出新末帧" |
| 末帧（装载记录） | 518 | **620** | 实测：骨键/形态键/IK 的最大帧 = 620 |
| 收缩后的活值 | 515 | **615** | 实测：删掉末帧 620 上那两条骨键后，剩下的骨键最高 600、形态键 615、IK 最高 610 ⇒ 615 |
| 删掉的骨键条数 `SHRINK_DELETED` | 2 | **2（未改）** | 末帧上仍然恰好两条（センター / 頭） |
| 源文件字节数 | （体积数字按政策移除） | **12508** | 实测 `os.path.getsize` |
| 非规范块 | （旧值按政策移除） | **99** | 实测（本文件自己的规范重建 + 逐条集合相等，不是"≥N"） |
| 名字段非法 | （旧值按政策移除） | **2** | 实测（严格 `cp932` 解码失败；帧 605 / 608） |
| 形态段条数（注释） | （旧值按政策移除） | **1** | 实测 |
| 模型名字段 | `"Yelan"` | `"内容豊富"` | 新样机头里的那 20 字节 |
| 工程文件里的 `"end"` | 518 | **620** | 同上（末帧） |
| 工程文件 `"start"` 补丁 | `'"start": 0,'`→`"start": 5,`（不变） | **未改** | 与资产无关 |
| ✱ 独立解析器：IK 段步长 | `offset += 9 + links * 6` | `offset += 9 + links * 21` | 表示枠一条 = 4+1+4+链节数×(20 字节名字 + 1 字节开/关)（与 `io/vmd_file.cpp` 同一个布局）。**旧资产一条 IK 键都没有 ⇒ 那条 `offset == len(data)` 自校验从未真的跑过**；换成带 IK 段的样机后它当场红（读了 473251 / 共 12508）。修的是**测试自己的独立解析器**，判据本体一个字没动 —— 修完这条自校验从"碰巧"变成"真切"（收紧） |

### C-4 `tests/test_17_undo.py`（20 例）

| 锚点 | 旧 | 新 | 为什么 / 实测 |
|---|---|---|---|
| 源动作 | `gt.require(*WITNESS_REL)` | `SHIPPED_SOURCE` = shrinkable-tail.vmd | 需要"删掉末帧的键 ⇒ 范围长回去" |
| 末帧 | 518 | **620** | 实测（同上） |
| 末帧上的骨键条数 | 2 | **2（未改）** | 实测：センター / 頭 |
| 撤销后长回的末帧 | 518 | **620**；删后 615 → 一次撤销后 620（实测打点：`末帧 620（2 条记录）：删后 max_frame 615 -> 一次撤销后 620`） |
| 载体（`pick_delete_target`） | 运行时从源动作里挑（旧资产上挑到的是 センター@518 一类） | 新资产上挑到 **頭@620**（源里扁平下标 110 / 帧邻居槽位 4 ⇒ 差 **106**，> 阈值 50 ⇒ 判据不空转） | 同一条"源槽位离帧邻居很远"的规则，靶子换人；实测打印：`判据1 载体 頭@620：源里扁平 110 / 帧邻居槽位 4（差 106）` |

### C-5 `tests/test_32_motion_edit.py`（26 例）

| 锚点 | 旧 | 新 | 为什么 / 实测 |
|---|---|---|---|
| 动作 / 模型 | 那份第三方动作见证 + 那份第三方模型见证 | `content-rich.vmd` + `content-rich.pmx` | 两个都不再读被清除的副本 |
| 左腕 的右邻帧 `following[1]` | 20 | **50** | 实测：content-rich 的 左腕 键在 0,50,100,…,620 |
| 插入槽位的扁平下标 | （旧值按政策移除）（左腕@0 / 新键 / 右邻） | **4 / 5 / 6** | 实测：新样机的扁平记录顺序里 左腕@0 是下标 4（0..3 属于 センター/上半身/回転付与子/左ひざ），插在它后面 ⇒ 5；下标 6 是 左ひじ@0（没被挤走） |
| 非规范块的靶子 | "票 25 记的两个计数" | **107**（断言仍是 `>= 100`） | 实测（本文件自己的规范重建） |
| 载体自检行 | `那份第三方动作见证` + `那份第三方烘焙见证` 两行 | **一行** `content-rich` | 两份第三方副本 → 一份入库样机（覆盖变瘦，见 §G） |
| 交错平铺段 / 骨记录 / 骨名 | （三个计数按政策移除） | **85 / 119 / 12** | 实测（同上；断言只用"段数 > 轨数"这类关系，不用这些数） |

### C-6 `tests/test_33_write_back.py`（22 例）

| 锚点 | 旧 | 新 | 为什么 / 实测 |
|---|---|---|---|
| 源动作 | `gt.require(*WITNESS_REL)` | `SHIPPED_SOURCE` = shrinkable-tail.vmd | 需要"末帧的骨键删掉后范围真的变小、且新末帧只能由形态段给出" |
| `EDIT_FRAME` | 518 | **620** | 实测：这份样机的末帧，上面真的有键 |
| 末帧那两条骨键 | センター + **右足ＩＫ** | センター + **頭** | 实测：末帧 620 上的骨名就是这两个（旧名字 右足ＩＫ 在新样机里不存在） |
| 重算后的末帧 `expected_end` | 515 | **615** | 实测：`max(剩下的骨键 ∪ 形态键) = max(600, 615) = 615`；而且本文件那条"新末帧**必须**等于形态段的最高帧"的正控在 content-rich（0 形态键）上**做不到**，现在重新成立（覆盖恢复） |
| 空操作那一帧 | 493 | **518** | 实测：センター 的键在 480..540 上逐 2 帧一条 ⇒ 493 上**没有**键（旧的 493 是旧资产的键位），518 上有 |
| 骨键条数断言 | `len(parsed["bones"]) > 1000` | `== 111` | 实测；从"够多就行"**收紧**成精确值（不是放宽） |
| 产物字节数下界 | `> 100000` | `> 10000` | 实测：删掉两条 111 字节记录后的产物 = 12508 − 222 = **12286** ⇒ 下界取 10000（仍是"真的写了产物"，不是"逐位等于源"那种空判据） |

### C-7 `tests/test_35_inserted_curve_rule.py`（5 例）

| 锚点 | 旧 | 新 | 为什么 / 实测 |
|---|---|---|---|
| 动作 / 模型 | 那份第三方动作见证 + 那份第三方模型见证 | `content-rich.vmd` + `content-rich.pmx` | 不再读被清除的副本 |
| 右邻帧 `right_frame` | 20 | **50** | 实测：左腕 的键在 0,50,100,… ⇒ 帧 10 的左右邻居是 0 与 50 |
| 左邻帧 / 骨 / 插入帧 | 0 / 左腕 / 10 | **未改** | 实测成立 |
| 曲线本身 | 两个调用点逐字节对账（无字面量） | **未改** | 实测：两条键的曲线互不相同、也都不是 MMD 默认曲线（模块自己的 `test_the_pins_are_not_vacuous` 打印实测值） |

### C-8 `tests/test_36_session_honesty.py`（8 例）

| 锚点 | 旧 | 新 | 为什么 / 实测 |
|---|---|---|---|
| 载体自检那一半的源 | 那份第三方动作见证 | `CONTENT_MOTION` = content-rich.vmd（逐字节可复现 ⇒ `identical=true`） | 实测：`carrier.matches_source = true` |
| 活范围那一半的源 | 那份第三方动作见证 | `TAIL_MOTION` = shrinkable-tail.vmd | 需要"注入删掉末帧骨键 ⇒ 活范围真的收缩" |
| 装载记录 / 活值 | 518 / 515 | **620 / 615** | 实测（同上） |
| 播放区间 / 擦洗帧 | 514-516 / 516 | **614-616 / 616** | 实测：616 > 615 ⇒ 必须被点名拒绝；614 在范围内 |
| 面板两个末帧 | end 515 / load_end 518 | **615 / 620** | 实测 |
| 日志那一行 | `timeline_end 518 -> 515` | `timeline_end 620 -> 615` | 实测（实现自己打的） |
| `edit_records_after` | 2 | **2（未改）** | 实测：注入走唯一的写回缝，会话的编辑记录 +2 |

## §D ★ 主判据 ★ 第三方副本缺席 ⇒ 8 个模块 + 相关模块全绿、`[SKIP-CENSUS]` 0 条

★ **没有**动共享的 `<主检出>/.dsh/ground/` ★：整场模拟在**仓库外的副本树** `D:\Koracan\source\cpp\mmdm-absent-t55b`
上做（`cp -rp` 整份检出 + 现场；副本里 `.git` 不存在 ⇒ 定位器的"主检出"那条候选不可用，`tools/dsh_root.py` 自己打印
`fatal: not a git repository` —— 也就是说副本**只能**靠自己的 `.dsh/`）。

* 副本里的现场：`.dsh/tda`（miku.pmx）、`.dsh/lamb`、`.dsh/ground` **原样拷入**，然后把第三方副本**改名**：
  `那份第三方模型见证/ → 那份第三方模型见证.MOVED`、`那份第三方动作见证 → 那份第三方动作见证.MOVED`、`那份第三方烘焙见证 → 那份第三方烘焙见证.MOVED`、
  `_recon/ → _recon.MOVED`、`oracle/ → oracle.MOVED`（`ls` 实录见票面 Comments）。
* 副本里的被测二进制 = **t55b 本树真构建**出来的那一份，**逐字节相同**（`sha256 mmdm.exe = ac3d35f8…32b7`、
  `mmdm_gui.exe = f180e580…e31e`；副本的 `.ninja_deps`/`.ninja_log` 一并拷入 ⇒ 陈旧守卫**自然通过**，
  **没有**用 `--allow-stale-binary`）。
* 跑法：`<python> tests/run_all.py --mmdm build/mmdm.exe --pattern "test_XX_*.py"`（Qd 经 `.dsh/qt` junction 解析）。

| 模块 | 用例数 | 结果 | SKIP-CENSUS | rc |
|---|---|---|---|---|
| `test_17_undo.py` | 20 | OK | 0 条 | 0 |
| `test_18_keyframing_loop.py` | 24 | OK | 0 条 | 0 |
| `test_20_project_file.py` | 21 | OK | 0 条 | 0 |
| `test_32_motion_edit.py` | 26 | OK | 0 条 | 0 |
| `test_33_write_back.py` | 22 | OK | 0 条 | 0 |
| `test_35_inserted_curve_rule.py` | 5 | OK | 0 条 | 0 |
| `test_36_session_honesty.py` | 8 | OK | 0 条 | 0 |
| `test_37_refuse_ik_solved_keys.py` | 15 | OK | 0 条 | 0 |
| `test_02_fixtures.py` | 19 | OK | 0 条 | 0 |
| `test_55_fixture_shape.py` | 19 | OK | 0 条 | 0 |
| `test_fixture_channel_discipline.py` | 16 | OK | 0 条 | 0 |
| `test_23_vmd_key_order.py` | 10 | OK | 0 条 | 0 |
| `test_25_interleaved_tracks.py` | 10 | OK | 0 条 | 0 |
| `test_41_fold_agrees_with_the_session.py` | 9 | OK | 0 条 | 0 |
| **合计** | **224** | **全绿** | **0 条** | **0** |

原始输出（每个模块的最后 4 行，逐字）在 `build/absent-run.log`（副本树内，仓库外）；形态是：

```
Ran 20 tests in 28.902s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
rc=0
```

## §E 两条会动的反证（判据有牙）

### E-1 留着**一条**第三方依赖 ⇒ 缺席模拟必须红

在**同一个副本**里把 `tests/test_36_session_honesty.py` 的一行改回旧形状（`TAIL_MOTION = gt.require("那份第三方动作见证")` +
重新 `import ground_truth as gt`）：

```
ground_truth.GroundTruthBroken: 真值现场在（…\mmdm-absent-t55b\.dsh\ground），但这次要用的文件不在：
…\mmdm-absent-t55b\（已移除的本机第三方见证现场）。真值现场 = …（后面是**全部候选**与 `$MMDM_GROUND_DIR` 的指引）
…
Ran 1 test in 0.001s
FAILED (errors=1)
[SKIP-CENSUS] 跳过 0 条
[FAIL] 1 个用例，1 个失败/出错
rc=1
```

★ 三个要点 ★：① 是**红**不是 skip（现场在而文件缺 = 环境坏了，历史上这里曾经静默 skip ⇒ "看起来绿"）；
② 点名里带**全部候选**和补齐办法（"响亮"）；③ 把那一行改回去之后**同一个副本**立刻回到
`Ran 8 tests … OK … 0 条 … rc=0`（绿 ↔ 红 由**那一行**决定 ⇒ 会动）。

### E-2 把新样机的 IK 键从 610 挪回 620（副本上，改的是**字节**）⇒「活范围可收缩」必须红

在副本里把 `assets/fixtures/shrinkable-tail.vmd` 的第三条 IK 记录的帧号 `610 → 620`（IK 段在文件偏移 12414，
第三条记录在 12478；sha256 由 `f86a4ccb…` 变成 `9814ec06…`），三个持有该判据的模块**各自红**：

| 模块 | 红在哪（逐字） |
|---|---|
| `test_55_fixture_shape.py` | `shrinkable-tail.vmd 的 IK 开关键不是 0 关 / 300 开 / 610 关…` + ★ `shrinkable-tail.vmd 的活范围收不小（删掉末帧骨键前后都是 620）—— 末帧上还有别的段的键在钉着它` ★（3 例红，rc=1） |
| `test_33_write_back.py` | `AssertionError: 620 != 615`（重算后的末帧）、`'motion_edit.stale_max_frame' not found in ''`（4 例红，rc=1） |
| `test_36_session_honesty.py` | `AssertionError: 0 != 1 : 注入让活范围缩到 615，播放还必须点名拒绝第 616 帧` 与 `620 != 615`（3 例红，rc=1） |

把字节改回去（sha256 回到 `f86a4ccb…`）⇒ 三个模块**全部回到绿、0 条 skip、rc=0**（会动）。

## §F 窄跑（本树，缺席模拟之前）

| 模式 | 用例数 | 结果 | SKIP-CENSUS |
|---|---|---|---|
| `test_17_*.py` | 20 | OK | 0 条 |
| `test_18_*.py` | 24 | OK | 0 条 |
| `test_20_*.py` | 21 | OK | 0 条 |
| `test_32_*.py` | 26 | OK | 0 条 |
| `test_33_*.py` | 22 | OK | 0 条 |
| `test_35_*.py` | 5 | OK | 0 条 |
| `test_36_*.py` | 8 | OK | 0 条 |
| `test_37_*.py` | 15 | OK | 0 条 |
| `test_02_fixtures.py` / `test_55_fixture_shape.py` / `test_fixture_channel_discipline.py` | 19 / 19 / 16 | OK | 0 条 |

（`tests/run_all.py` 的 `--pattern` 只吃**一个** glob ⇒ 一个一个跑；`--mmdm build/mmdm.exe` 指的是本树真构建的产物。）

## §G 覆盖损失（诚实登记；票 51 已登记过的那几条，这里只补"现在变成什么"）

| 哪一档 | 票 51 之后 | 本票之后 |
|---|---|---|
| `test_20` 的**形态段**字节级往返 | （数量按政策移除）条形态键 ⇒ 覆盖同样多的行 | **1 条**（新样机只放 1 条形态键）—— ★ **变瘦** ★；要恢复需要一份"100+ 形态键"的样机（本票没做，登记在此） |
| `test_20` 的非规范块 / 非法名字段 | （两个计数按政策移除）条 | **99 / 2 条**（判据是"逐条集合相等"，不是"≥N" ⇒ 仍逐条对账；99 > 90、2 = 2） |
| `test_32` 的交错规模 | （三个计数按政策移除） | **119 / 12 / 85** —— 判据只用"段数 > 轨数"与"插入槽位在源记录之后"这类**关系**，所以判据没变瘦，但"扫过的字节"少了很多 |
| `test_32` 载体自检行 | `那份第三方动作见证` + `那份第三方烘焙见证` 两行 | **（数量按政策移除）**（两份第三方副本 → 一份入库样机）—— 覆盖变瘦，登记在此 |
| `test_33` 的"新末帧必须等于形态段最高帧" | 旧资产上成立（515 = 形态键的帧） | **成立且现在是本样机特意撑起来的**（615 = 形态键的帧）—— ★ **覆盖恢复** ★（如果只用 content-rich，这条会因 0 形态键而写不出来 ⇒ 这正是要新样机的原因） |
| `test_17` 的"删掉末帧的键 ⇒ 范围长回去" | （帧号按政策移除）→（帧号按政策移除） | **620 → 615**（同样成立；`pick_delete_target` 的靶子换成 頭@620，差 106 > 50 ⇒ 判据不空转） |
| `test_20`/§C-3 的独立解析器 IK 段 | **没被真的跑过**（旧资产 0 条 IK 键，`offset == len(data)` 碰巧过） | **真的跑了**（3 条 IK 键，步长修对 ⇒ 自校验生效）—— ★ **覆盖恢复（收紧）** ★ |

## §H 纪律自查

* ★ 共享 `.dsh/ground/`：一次都没写 ★（本票所有"缺席模拟"与"改字节"都发生在仓库外的副本树 `D:\Koracan\source\cpp\mmdm-absent-t55b`）。
* `tests/test_55_fixture_shape.py`：既有断言一个字没动（diff 只有 `+`）；`assets/fixtures/content-rich.*` 字节未动。
* 碰了 @src/** ⇒ 本树**真构建**（`tools\build.bat`，`MMDM_QT_ROOT` 显式给出），全程**没用** `--allow-stale-binary`、
  **没有**碰 mtime。
* 没有 merge、没有 push；全量由 tech lead 跑。

---

## Comments —— 55b 实现轮：8 个模块改向库内字节 + 新样机 + 缺席副本上验收

**分支 / 工作树**：`impl/repoint-the-last-eight`，worktree `.dsh/wt/t55b`（基线 `658c1e7` = master）。
**代码 sha**：`69369c7`（上面 §A..§H 的正文就是这个 sha 的内容）；本 Comments 段落在它之后的第二个 commit 上。

**做到哪一步**：★ 收口 ★ —— 8 个模块全绿（本树 141 例 + 相关 3 个模块 54 例 + 冻结线 3 个模块 30 例）、
仓库外缺席副本上 224 例全绿 `[SKIP-CENSUS] 0 条`、两条会动的反证都拿到红的原始输出、本树真构建、
共享 `.dsh/ground/` 一次都没写。

### 本轮真正"发现"的三件事（都不是判据放宽）

1. ★ **`content-rich.vmd` 表达不了"活范围可收缩"** ★：实测 `MMDM_TIMELINE_SHRINK_LAST_FRAME=1` 在它上面
   给 `end_frame 620 live 620 edit_records_after 12`（IK 的关关键在末帧上 ⇒ 派生量被钉住）。
   这是本轮唯一的**阻塞**，按 tech lead 裁决 (A) 新加一份样机解决（逐条落地见 §B）。
2. ★ **`test_20_project_file.py` 的独立解析器里有一个从未被执行过的自校验** ★：IK 段按 6 字节/链节走
   （真布局 21），旧资产一条 IK 键都没有 ⇒ `offset == len(data)` 一直"碰巧"过。换成带 IK 段的样机后它当场红。
   修的是解析器（§C-3）—— 判据本体没动，自校验从"碰巧"变成"真切"。
3. ★ **`test_fixture_channel_discipline` 的名字读出器对非法 CP932 名字段会抛** ★：新样机故意带两条非法名字段
   ⇒ 那条既有判据改用**记录数**（`vmd_model_key_counts`），不再读名字。判据方向没变（骨/形态键不许与相机键同文件）。

### 缺席模拟的现场（仓库外副本 `D:\Koracan\source\cpp\mmdm-absent-t55b`）

```
$ cd <副本>/.dsh/ground && ls
_recon.MOVED  candidates/  collect/  collect2/  collect3/  那份第三方模型见证.MOVED  old-fixtures/
oracle.MOVED  t02c_blender_reexport.py  t02c_list_ops.py
那份第三方烘焙见证.MOVED (（体积数字按政策移除）)  那份第三方动作见证.MOVED (（体积数字按政策移除）)
$ <python> tools/dsh_root.py --sub ground
[OK] ground   D:\Koracan\source\cpp\mmdm-absent-t55b\.dsh\ground
     主检出 = (拿不到)（git rev-parse --show-toplevel --git-common-dir rc=128（fatal: not a git repository））
$ sha256sum <副本>/build/mmdm.exe <t55b>/build/mmdm.exe
ac3d35f8c5268d3561e45ca30db7545f63ae3cc7bf7c265420486c2ef37a32b7   （两份完全相同）
```

★ 副本里的 `mmdm.exe` / `mmdm_gui.exe` 与本树真构建出来的那份**逐字节相同**，而且副本带
`.ninja_deps` / `.ninja_log` ⇒ 陈旧守卫**自然通过**（本轮**一次都没有**用 `--allow-stale-binary`，
也**没有**碰 mtime）。★

### 两条反证的原始输出（逐字）

反证 1（副本里把 `tests/test_36_session_honesty.py` 的一行改回 `gt.require("那份第三方动作见证")`）：

```
ground_truth.GroundTruthBroken: 真值现场在（…\mmdm-absent-t55b\.dsh\ground），但这次要用的文件不在：
…\mmdm-absent-t55b\（已移除的本机第三方见证现场）。（下面列出全部候选 + $MMDM_GROUND_DIR 的指引）
Ran 1 test in 0.001s
FAILED (errors=1)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[FAIL] 1 个用例，1 个失败/出错        ← rc=1（还原那一行之后立刻回到 Ran 8 … OK … rc=0）
```

反证 2（副本里把 `assets/fixtures/shrinkable-tail.vmd` 的第三条 IK 记录帧号 610 → 620）：

```
test_55_fixture_shape.py: shrinkable-tail.vmd 的 IK 开关键不是 0 关 / 300 开 / 610 关…
                          shrinkable-tail.vmd 的活范围收不小（删掉末帧骨键前后都是 620）
                          —— 末帧上还有别的段的键在钉着它        ← 3 例红，rc=1
test_33_write_back.py:    AssertionError: 620 != 615（重算后的末帧）  ← 4 例红，rc=1
test_36_session_honesty.py: AssertionError: 0 != 1 : 注入让活范围缩到 615，播放还必须点名拒绝第 616 帧
                             AssertionError: 620 != 615              ← 3 例红，rc=1
（把字节改回去 ⇒ 三个模块全部回到绿、0 条 skip、rc=0）
```

### 与票 51 / 票 55a 的关系

* 票 51 登记表里这 8 个模块的"覆盖没有了"那几行 ⇒ 现在**除了 `test_20` 的形态段规模（旧值按政策移除 → 1 条）**
  之外全部变成"覆盖已恢复"（§G 逐条登记）。
* 票 55a 的三份新样机**字节未动**（`content-rich.*` 未改一个字节）；本票只**新增**第 4 份
  `shrinkable-tail.vmd`（生成器写出，未手改一个字节）。

