# 物理「预滚」机制事实勘查（adr-mechanics-facts）

Status: 事实勘查报告（不含建议、不含方案）
Baseline: HEAD `26626c3`（主检出与工作树同一 commit）
Worktree: `.dsh/wt/adr-mechanics`，分支 `impl/physics-adr-mechanics`
（创建命令：`git worktree add -b impl/physics-adr-mechanics .dsh/wt/adr-mechanics HEAD`）

## 0. 标注约定与实测环境

每条三档标注：

* **【直读】** = 源码/实测直读（给了 file:line 或命令 + 原始输出）
* **【推断】** = 由直读事实推断
* **【无法裁决】** = 本仓无法裁决

实测环境（本节所有「实测」都出自这里）：

* 二进制：`build/mmdm.exe`（Release，3360256 bytes，2026-10-02 12:48）、`build/mmdm_gui.exe`
* 运行 GUI 二进制需要 `PATH` 上带 `.dsh/qt/6.11.2/msvc2022_64/bin` 且 `QT_QPA_PLATFORM=offscreen`；
  不设 PATH 时 `rc=127`、日志为空（本机实测）。
* 所有实测输出写在 `.dsh/wt/adr-mechanics/.recon/`（未跟踪，不进提交）。
* 本报告只新增这一个文件；没有改任何被跟踪的源码/测试/assets/docs/其它 `.scratch`，没有动主检出的 `build/`。

---

## 1. profile 的机制

### 1.1 schema：有哪些字段、哪些必填、有没有 schema 版本号或 profile 版本概念

**文件清单【直读】** `ls profiles/` →

```
README.md
stable.json
```

**顶层键共 13 个【直读】** `profiles/stable.json:1-41`；loader 的已知键清单是
`src/physics/physics_profile.cpp:341-344`：

```
schema, name, version, notes, frame_rate, substeps, gravity, solver, erp, erp2, sleeping,
additional_damping, joints
```

**子对象键【直读】** `profiles/stable.json:7-40` + `src/physics/physics_profile.cpp:282, 294-295, 313-314, 331-332, 338`：

| 对象 | 键 |
|---|---|
| `substeps` | `default`, `allowed` |
| `solver` | `iterations`, `split_impulse`, `split_impulse_penetration_threshold` |
| `sleeping` | `linear_threshold`, `angular_threshold_deg`, `disable_deactivation` |
| `additional_damping` | `enabled`, `factor`, `linear_threshold_sqr`, `angular_threshold_sqr` |
| `joints` | `disable_collisions_between_linked_bodies` |

**schema 版本号【直读】** 是一个字符串常量，只做相等比较，没有迁移/兼容分支：

* `src/physics/physics_profile.cpp:18`：`const char* const kPhysicsProfileSchema = "mmdm.physics.profile/1";`
* 校验：`src/physics/physics_profile.cpp:202-204`（不等就报 `schema must be "mmdm.physics.profile/1", got "…"`）
* 声明：`src/physics/physics_profile.h:37`

**profile 版本【直读】** `version` 是**字符串**（`stable.json:4` = `"1.0.0"`），全仓只有两处消费它，
且都只取**前导整数**：

* `src/bake/bake_operator.cpp:83`（`leading_int`）、`:964-970` → `manifest.physics.profile_version`；
  取不到整数就发 `bake.profile_version_without_number` 并记 1。
* `src/export/export_abc_operator.cpp:75`（`leading_integer`）、`:429-434` → 取不到整数直接 **FAIL**。
* manifest 侧只要求 `>= 1`：`src/report/manifest.cpp:186-189`。

**【直读】** 除「必须有前导整数且 >= 1」之外，`version` 没有任何别的语义：没有任何代码把
`version` 与字段集/字段值关联，也没有任何代码在写入产物时比较「profile 文件是否变过」。

**哪些字段必填【直读】** 全部必填，包括 `notes`：

* `src/physics/physics_profile.cpp:41-50`（`require_member`）→
  `"<path>.<key> is missing: every profile field must be explicit (the loader does not fall back to Bullet's engine defaults)"`
* `notes` 也走 `read_string`：`src/physics/physics_profile.cpp:256`
* `src/physics/physics_profile.h:40-44` 注释：`notes`「必须写明『附加阻尼与子步数 N 不可复合』」
  （对应判据 `tests/test_05_profile.py:104-109`）

**值域校验【直读】** `src/physics/physics_profile.cpp:201-233`：`name` 非空、`frame_rate > 0`、
`substeps.allowed` 非空且每项 >= 1、`substeps.default ∈ allowed`、`solver.iterations >= 1`、
`erp ∈ (0,1]`、`erp2 ∈ [0,1]`、两个 sleeping 阈值 >= 0、`additional_damping.factor ∈ (0,1]`、
两个 damping 阈值 >= 0。

### 1.2 装载路径：`--profile <name|path>` 怎么解析

**判定「是路径还是名字」【直读】** `src/physics/physics_profile.cpp:379-382`：

```cpp
const bool looks_like_path = name_or_path.find('/') != std::string::npos ||
                             name_or_path.find('\\') != std::string::npos;
const bool has_json_suffix = name_or_path.size() > 5 &&
                             name_or_path.compare(name_or_path.size() - 5, 5, ".json") == 0;
```

即：**含 `/` 或 `\\` ⇒ 按路径**；否则按名字（名字尾部 `.json` 被剥掉）。名字走 ②③④，路径只有 ①。
`src/physics/physics_profile.h:85-87` 的注释与 `profiles/README.md:6-19` 是同一份口径。

| 顺序 | 规则 | 命中时 | 未命中时 |
|---|---|---|---|
| ① | 值本身是存在的文件 | `Origin::FilePath` + `[INFO] physics profile: <path> (name '…', schema …, substeps default … allowed …)`（`physics_profile.cpp:352-368, 384-394`） | **error**，不回退：`physics profile path does not exist: … (a value with a path separator is treated as a path: a typo must not silently fall back to the built-in default)`（`:385-389`） |
| ② | `$MMDM_PROFILES_DIR/<name>.json` | `Origin::EnvProfilesDir`（`:400-406`） | `[WARN] MMDM_PROFILES_DIR is set to '<dir>' but <candidate> does not exist; continuing with the next lookup step`（`:407-409`） |
| ③ | `<exe dir>/../profiles/<name>.json` | `Origin::ExeRelativeProfilesDir`（`:412-423`） | `[INFO] physics profile '<name>': no profiles/<name>.json next to the executable (checked <path>)`（`:424-425`） |
| ④ | 内置默认（`builtin_physics_profile()`） | `Origin::BuiltinDefault` | `[WARN] unknown physics profile '…': … using the built-in default, NOT a named profile …`（`:428-435`） |

`origin_name()` 的四个字符串【直读】`src/physics/physics_profile.cpp:150-158`：
`builtin-default` / `file-path` / `MMDM_PROFILES_DIR` / `exe-relative-profiles`。
空值报错：`:374-377`。`resolve_physics_profile()` 读环境变量：`:454-457`。

**不同前端对「未知名字」的处理不同【直读】**：

* CLI 的 `bake` / `dump_bones` / `eval_probe` / `physics_probe` / `export_abc` 走
  `resolve_physics_profile()` ⇒ **WARN + 内置默认**。
* `export_abc` 额外拒绝「解析到内置默认」：`src/export/export_abc_operator.cpp:305-311`
  （理由：manifest 必须记**真实文件**的 sha）。
* GUI 的 `--profile` 在**解析期**就拒绝未知名字/不存在的路径，`rc=2`：
  `src/gui/main.cpp:384-409`；文档化的例外只有 `stable / builtin / builtin-mmd`（`:399-407`）。

**实测原始输出**（`--profile` 四种情形，`physics_probe --synthetic three-modes --frames 3`）：

```
===== A: unknown profile name (rc=0) =====
[INFO] physics profile 'does-not-exist-yet': no profiles/does-not-exist-yet.json next to the executable (checked D:\Koracan\source\cpp\mikumikudream\profiles\does-not-exist-yet.json)
[WARN] unknown physics profile 'does-not-exist-yet': no does-not-exist-yet.json found (checked the executable directory's ../profiles/ and MMDM_PROFILES_DIR); using the built-in default, NOT a named profile -- the results are then explained by the binary only, not by a file in the repo. Pass --profile <path/to/profile.json> or put does-not-exist-yet.json under profiles/.
[INFO] profile=stable origin=builtin-default named_profile=no substeps N=2 dt=1/(30*2) frames=3 start=0 ...

===== B: path that does not exist (rc=1) =====
[FAIL] physics profile path does not exist: some/where/missing.json (a value with a path separator is treated as a path: a typo must not silently fall back to the built-in default)

===== C: unknown key  extra.json (rc=0) =====
[INFO] physics profile: D:/…/.recon/extra.json (name 'stable', schema mmdm.physics.profile/1, substeps default 2 allowed [1, 2, 4])
[WARN] profile.solver.bogus is not a known profile field and is ignored (typo?)
[WARN] profile.not_a_field is not a known profile field and is ignored (typo?)

===== D: missing field  missing.json（删掉 erp）(rc=1) =====
[FAIL] profile.erp is missing: every profile field must be explicit (the loader does not fall back to Bullet's engine defaults)

===== E: bad schema  badschema.json (rc=1) =====
[FAIL] schema must be "mmdm.physics.profile/1", got "nope/2"
```

未知键的实现【直读】`src/physics/physics_profile.cpp:131-146`（`report_unknown_keys`，只写 `log`，
不写 `errors`），所以「未知键 ⇒ 继续跑」；每层对象各调用一次（`:282, 294-295, 313-314, 331-332, 338, 341-344`）。
未知键是**大小写敏感**的字符串比较（`:135-140`）。

### 1.3 有没有「profile 指纹/版本」进产物或在 result 里出现

**进产物（manifest.json）【直读】** `src/report/manifest.h:59-69` + `src/bake/bake_operator.cpp:963-990`：

* `physics.profile_name` = `profile.name`
* `physics.profile_version` = `leading_int(profile.version)`
* `physics.profile_sha256`：
  * profile 来自文件 ⇒ `sha256_file(profile.source_path)`（`bake_operator.cpp:979-983`）
  * 内置默认 ⇒ `sha256_text(builtin_profile_canonical_text(profile))`（`:985-989`，文本构造在 `:169-194`）
    + `[WARN] bake.profile_sha256_from_builtin: …`

**实测：内置与文件即便数值等价，sha 也不同【直读】**

```
builtin physics={"profile_name":"stable","profile_version":1,"profile_sha256":"09d6a2f89c99050df7cf6a8aa9518951a1acd595a6f1235fb1bc61d29501b04e","substeps":2,"gravity":[0,-98,0],"start_frame":0}
file    physics={"profile_name":"stable","profile_version":1,"profile_sha256":"c27318185837fa461efc813be4a55147881ee35f863b88e429d4fea26ff5fa8a","substeps":2,"gravity":[0,-98,0],"start_frame":10}
same sha? false
```

（`sha256sum profiles/stable.json` = `c2731818…`，与 manifest 里那份文件来源的 sha 逐字符相同。）

**进 result【直读】**：

* `physics_probe` 的 JSON：`src/physics/physics_probe_operator.cpp:786-794` 写
  `profile{name, schema, version, origin, named_file, frame_rate, substeps_default, substeps_allowed, gravity, notes}`。
* `report` 的日志：`src/report/report_operator.cpp:193-200` 打印 `profile=<name> version=<n> sha256=<64hex> substeps=… gravity=…`。
* `report --write-manifest` 要求 `--profile <file>` 并 hash 它：`src/report/report_operator.cpp:769-791`
  （`profile_version` 默认 1，可用 `--profile-version` 覆盖）。
* `export_abc` 的 manifest：`src/export/export_abc_operator.cpp:428-456`；没有 `--profile` 时
  `profile_name = "none"`、`profile_version = 1`、`profile_sha256 = sha256("none")`、`gravity = [0,0,0]`。
* GUI 时间轴 dump 只有名字与来源，**没有** sha/version：`src/gui/timeline.cpp:1956-1957`
  （`"profile"`、`"profile_origin"`）。
* bake 的 `operators[0].params` 记 `profile`（名字）、`profile_origin`、`substeps`、`start`、`end`、`physics`，
  **不记** sha/version：`src/bake/bake_operator.cpp:1010-1022`。

**指纹的字节口径【直读】** `profiles/.gitattributes`：`stable.json text eol=crlf`；
清单在 `tools/check_recorded_bytes_eol.py:53-54`；判据在 `tests/test_61_recorded_bytes_eol.py:28-29, 112-117`。

### 1.4 加一个字段要不要动版本：现在的规矩

**docs 侧的规矩【直读】** `docs/adr/0009-start-frame-physics-initial-state.md:22-29`：

> `profiles/*.json` 是**冻结的参数集**（每字段必需，改一个字段就要连同 manifest 记一次版本），
> 而起始帧是**每次调用的输入**（`bake --start 10` 与 `--start 0` 用的是同一份 profile）。

同一份 ADR 的 Consequences 也写「起始帧**没有**进 `profiles/*.json`，而是进了求值/物理的运行期上下文
（字段 `start_frame`）」，理由就是「同一份 profile 在两次调用里语义不同 = profile 版的静默改变」。

配套【直读】：

* `CONTEXT.md:99-100`：「物理 Profile：一组仿真与求解器参数…**每一份烘焙产物都必须记录生成它的 Profile 版本**。」
* `docs/adr/0004-bake-collapses-to-pure-fk.md:9`：每份烘焙产物都要带 manifest（含 profile 版本）。
* `CONTEXT.md:121-123`：「起始帧：一次模拟或烘焙的起点帧…它与『帧 0』不是一回事。」

**代码侧的规矩【直读】**：只有「`profile_version` 必须是 >= 1 的整数」这一条被强制
（`manifest.cpp:186-189`、`export_abc_operator.cpp:430-434`）。**没有任何代码**检查「字段变了 version 也得变」，
也没有任何地方读 `version` 的语义部分（只有前导整数）。

**没有先例【直读】** `git log --oneline -- profiles/stable.json` 只有一条：

```
245849c t05a: 具名物理 profile + 单一 Bullet 世界（刚体三模式、关节、定步长）
```

即 `profiles/stable.json` 自创建以来没有被改过一次，所以本仓没有「改字段顺带升 version」的历史可对照。

**加字段会碰到的枚举点（纯事实列举）【直读】**：

* loader 的已知键清单：`physics_profile.cpp:341-344`（顶层）、`:282, 294-295, 313-314, 331-332, 338`（子对象）
* 校验：`physics_profile.cpp:201-233`
* 内置默认的字段赋值：`physics_profile.cpp:182-197`
* **内置 sha 的规范文本手写枚举了字段**：`bake_operator.cpp:169-194`（`notes` **不在**其中）
* `physics_probe` 的 JSON profile 块手写枚举：`physics_probe_operator.cpp:786-814`
* manifest 若要让字段进产物：`manifest.h:59-69` + `manifest.cpp:357-365, 479-515`
* 【推断】新增字段若不进 `builtin_profile_canonical_text()`，则「内置默认的 profile_sha256」不会随该字段变化。

---

## 2. manifest 记什么

### 2.1 与物理有关的字段（逐条）

**结构体【直读】** `src/report/manifest.h:59-69`：

| 字段 | 类型 | 写侧校验 | 说明 |
|---|---|---|---|
| `physics.profile_name` | string | 非空（`manifest.cpp:182-185`） | profile 名字 |
| `physics.profile_version` | long long | `>= 1`（`:186-189`） | `leading_int(profile.version)` |
| `physics.profile_sha256` | string | 64 位小写 hex（`:190-194`） | 文件字节 / 内置规范文本的 sha |
| `physics.substeps` | int | `>= 1`（`:195-198`） | 本次调用实际用的 N（可被 `--substeps` 覆盖） |
| `physics.gravity` | double[3] | 三个都 finite（`:199-204`） | profile 的 gravity |
| `physics.start_frame` | long long | 写侧**不校验**；读侧要求是数字且 `>= 0`（`:506-515`） | 只在 `has_start_frame` 为真时**出现在 JSON 里** |

**JSON 字段顺序固定【直读】** `src/report/manifest.cpp:357-365`：

```cpp
out += ",\"physics\":{\"profile_name\":" + … + ",\"profile_version\":" + … +
       ",\"profile_sha256\":" + … + ",\"substeps\":" + … +
       ",\"gravity\":[" + … + "]";
if (manifest.physics.has_start_frame) {
    out += ",\"start_frame\":" + json::integer(manifest.physics.start_frame);
}
```

**时间轴相关【直读】** `manifest.h:52-57` + `manifest.cpp:353-356`：
`timeline.{fps, start, end, frames}`，写侧校验 `frames == end - start + 1`（`manifest.cpp:177-180`，读侧同：`:472-477`）。
`bullet.{version:"2.76", bt_bullet_version:276}`、`conventions.{coordinate_system,handedness,up_axis,unit,fps}`
也在同一份里（`manifest.h:39-50`）。

**operator 参数【直读】** `src/bake/bake_operator.cpp:1010-1022`：
`operators[0].params` = `{model, motion, profile, profile_origin, substeps, start, end, physics}`。
（`--output-dir` 刻意不记：`:1020-1021`。）

**manifest 文件位置【直读】** `manifest.h:18` `kManifestFileName = "manifest.json"`；
bake 写 `join_path(output_dir, kManifestFileName)`：`bake_operator.cpp:1024`。

### 2.2 起始帧（start_frame）怎么记

* **唯一写入点【直读】** `src/bake/bake_operator.cpp:975-976`：
  ```cpp
  manifest.physics.has_start_frame = true;
  manifest.physics.start_frame = start;
  ```
* **序列化【直读】** `src/report/manifest.cpp:363-365`（可选字段）。
* **读入【直读】** `src/report/manifest.cpp:506-515`：`physics->find("start_frame")`，必须数字，
  `< 0` 报 `must not be negative`。
* **打印【直读】** `src/report/report_operator.cpp:202-210`（带 ADR-0009 的代价说明）。
* **`export_abc` 不写它【直读】** `has_start_frame` 在 `src/` 里只出现在
  `bake_operator.cpp:975`、`manifest.h:67`、`manifest.cpp:363/511`、`report_operator.cpp:202`；
  `tests/test_08_e2e.py:100` 断言 ABC 的 manifest 里没有 `start_frame`。
* **一致性比较不含它【直读】** `src/report/compose.cpp:66-83` 只比
  `profile_name / profile_version / profile_sha256 / substeps / gravity`，
  **没有**比 `start_frame`，也没有比 `timeline.*` 之外的物理项。
* **判据【直读】** `tests/test_03_start_frame_semantics.py:147-160`：`physics.start_frame` 必须写出且等于
  `--start`；同一用例第 159-160 行断言 `manifest.timeline.start` 与它**各自独立**（今天两者总是同一个数，
  因为 bake 用同一个 `start` 同时写两处：`bake_operator.cpp:960, 976`）。
* 其它把它写进结果的地方【直读】：`physics_probe` 的 `run.start_frame`
  （`physics_probe_operator.cpp:795`）、GUI 时间轴 dump 的顶层 `start_frame`
  （`timeline.cpp:1927`，由 `run.start_frame` 出，`timeline.h:142`）。

### 2.3 一个真实 manifest（实测原始输出）

命令：

```bash
build/mmdm.exe bake --model assets/fixtures/single-joint-pendulum.pmx \
  --motion assets/fixtures/single-joint-pendulum.vmd --output-dir <tmp> \
  --start 10 --end 12 --profile profiles/stable.json --substeps 2
```

输出（`rc=0`，节选）：

```json
{"schema":"mmdm.manifest/1","tool":{"name":"MikuMikuDream","version":"0.1.0","build_kind":"Release"},
 "bullet":{"version":"2.76","bt_bullet_version":276},
 "conventions":{"coordinate_system":"mmd","handedness":"left","up_axis":"y","unit":"mmd_unit_8cm","fps":30},
 "timeline":{"fps":30,"start":10,"end":12,"frames":3},
 "physics":{"profile_name":"stable","profile_version":1,
            "profile_sha256":"c27318185837fa461efc813be4a55147881ee35f863b88e429d4fea26ff5fa8a",
            "substeps":2,"gravity":[0,-98,0],"start_frame":10},
 "inputs":[{"role":"model","path":"…/single-joint-pendulum.pmx","sha256":"04ee0891…","bytes":2276},
           {"role":"motion","path":"…/single-joint-pendulum.vmd","sha256":"2aa06659…","bytes":539}],
 "outputs":[{"role":"baked_motion","path":"single-joint-pendulum_baked.vmd","sha256":"aa292581…","bytes":962}],
 "operators":[{"name":"bake","params":{"end":"12","model":"…","motion":"…","physics":"on",
               "profile":"stable","profile_origin":"file-path","start":"10","substeps":"2"}}]}
```

同一份 manifest 对「`--profile` 不给」的情形见 §1.3 的 sha 对比（`09d6a2f8…`，且
`operators[0].params.profile_origin = "builtin-default"`）。

---

## 3. 帧号与求值器的域

### 3.1 类型与「域」的定义

【直读】`src/core/scene.h`：

* `:22` `using FrameIndex = std::int32_t;`
* `:25` `constexpr int kTimelineFPS = 30;`
* `:29-34` `struct Timeline { int fps; FrameIndex start; FrameIndex end; length() = end >= start ? end-start+1 : 0; }`
* `:420-427` `struct PoseChannel { …; FrameIndex frame = -1;  // 这份姿态属于哪一帧（-1 = 未发布；诊断用）}`

### 3.2 求值器/会话能不能寻址到起始帧之前的帧

**求值器自身没有范围检查【直读】** `src/eval/skeleton_evaluator.cpp`：

* `:494` `void SkeletonEvaluator::evaluate(Scene& scene, FrameIndex frame)` —— 函数体里没有任何
  `frame` 的范围判据；`frame` 只被用来（a）采样动作、（b）发布姿态通道、（c）与 `start_frame_` 比、
  （d）传给 `stepper->begin_frame/substep/end_frame`。
* `:471-474` `set_start_frame`：`start_frame_ = frame < 0 ? 0 : frame;`（**负帧被夹到 0**），并置 `start_frame_explicit_ = true`。
* `:476-481` `resolve_start_frame`：
  ```cpp
  if (start_frame_ == kStartFrameAuto || (!start_frame_explicit_ && frame < start_frame_)) {
      start_frame_ = frame;
  }
  return start_frame_;
  ```
  ⇒ 未显式指定时，`start_frame_` 被钉在**第一个被求值的帧**上；显式指定后不再移动。
* `:530-531` 唯一的「起始帧」判据：
  ```cpp
  const FrameIndex start_frame = is_start_frame(frame) ? start_frame_ : resolve_start_frame(frame);
  const bool advance_physics = (frame != start_frame);
  ```
* `:535-542` `for (int substep = 0; advance_physics && substep < substeps_; substep++)`
  ⇒ **只有一个帧（`frame == start_frame_`）不推物理**。
* `start_frame()` / `start_frame_explicit()` / `is_start_frame()`：`src/eval/skeleton_evaluator.h:49-56`；
  哨兵 `kStartFrameAuto = -1`：`:49`。

**`set_start_frame` 的全部调用方【直读】**（`grep set_start_frame src`）：

* `src/bake/bake_operator.cpp:220`（`evaluator.set_start_frame(start)`，来自 `--start`）
* `src/gui/timeline.cpp:974`（`evaluator_->set_start_frame(request_.start_frame)`，来自会话 `--start`）
* 声明：`src/eval/skeleton_evaluator.h:51`

`dump_bones` / `eval_probe` / `viewport_scene` **不调它** ⇒ 走「第一个被求值的帧就是起始帧」。

**会话侧的域【直读】** `src/gui/timeline.cpp:1273-1283`（`TimelineSession::go_to`）：

```cpp
if (frame < static_cast<FrameIndex>(request_.start_frame) ||
    frame > scene_.timeline.end) {
    last_error_ = "[FAIL] timeline: 第 " + … + " 帧不在 [start, end] = [" + … + "] 里（时间轴只有这一段；"
                  "越界的擦洗不许静默夹取。…）";
    sample.cache = "out-of-range";
    …
}
```

即：**会话的显示域就是 `[start, end]`**，下限是 `request_.start_frame`。

**各调用方的负数/下界闸门汇总【直读】**：

| 入口 | 判据 | 位置 |
|---|---|---|
| `bake --start/--end` | `start < 0 \|\| end < 0` ⇒ FAIL | `src/bake/bake_operator.cpp:522` |
| `dump_bones --start/--end` | 同上 | `src/eval/dump_bones_operator.cpp:169` |
| `export_abc --start/--end` | `start < 0 || end < 0` ⇒ FAIL `--start/--end must not be negative` | `src/export/export_abc_operator.cpp:264-272` |
| `camera_dump --start/--end` | 同上 | `src/eval/camera_dump_operator.cpp:239` |
| GUI 视口 `--start/--frame` | `< 0` ⇒ `[FAIL] --start/--frame 不许是负数`；`frame < start` ⇒ FAIL | `src/gui/viewport_cli.cpp:383-395` |
| GUI 时间轴 `--timeline-scrub` | 负数 ⇒ `rc=2` | `src/gui/timeline_cli.cpp:202-207` |
| GUI 时间轴 `go_to` | `frame < start` ⇒ FAIL | `src/gui/timeline.cpp:1273-1283` |
| `physics_probe --start` | **没有**负数检查（只 `parse_int`） | `src/physics/physics_probe_operator.cpp:467-470` |
| manifest 读入 | `physics.start_frame < 0` ⇒ error | `src/report/manifest.cpp:513-515` |
| VMD 读入 | 负帧键 ⇒ `has a negative frame index` | `src/io/vmd_reader.cpp:659-661` |

**实测原始输出【直读】**：

```
=== bake --start -1 ===
rc=1
[FAIL] --start/--end must not be negative

=== dump_bones --start -1 ===
rc=1
[FAIL] --start/--end must not be negative

=== physics_probe --start -5 ===
rc=0
[INFO] profile=stable origin=exe-relative-profiles named_profile=yes substeps N=2 dt=1/(30*2) frames=3 start=-5 steps_expected=6 (ADR-0009: the start frame advances no physics, so N of them are skipped) gravity=(0, -98, 0)
run={"start_frame":-5,"frames":3,"substeps":2,"steps":4,"start_frame_substeps_skipped":2,"start_frame_advanced":false,"step_seconds":0.0166666667,"dt_text":"1/(30*2)"}
frames=[-5,-4,-3]

=== mmdm_gui.exe --timeline-dump … --start 3 --timeline-scrub 1  (rc=1) ===
[FAIL] timeline: 第 1 帧不在 [start, end] = [3, 40] 里（时间轴只有这一段；越界的擦洗不许静默夹取。这里的 end 是**活**范围：装载记录是 40，编辑之后两者会不同）

=== mmdm_gui.exe --timeline-dump … --start 3 --timeline-scrub 3  (rc=0) ===
[INFO] timeline: frame=3 cache=miss key=3 world=-1->3 rewound=no physics_advanced=no bone=d595f3cad7fc0b9d vertex=4eb5d43b63af8ec5 fingerprint=298d20a03eee3aeb evaluations=1
```

**【推断】** 「求值器能不能寻址到 start 之前的帧」在实现层是「能」（没有域检查，`resolve_start_frame` 甚至会把
start 往前挪）；「调用方允许不允许」则是每个入口各自把关：CLI 的 bake/dump_bones/viewport/时间轴都拒绝负帧，
时间轴的会话域是 `[start, end]`，只有 `physics_probe --start` 接受负帧（实测 `start=-5` 跑通）。
`start-K`（K <= start）不落在任何负数闸门上；但它落在「会话域下限 = start」与
「manifest `timeline.start` = 烘的区间起点」这两条语义上。

**运动采样对早于首键的帧【直读】** `src/eval/motion_sampler.cpp:60-95`（`locate_span`）：
没有夹取，只维护 `has_left/has_right` 与 `first`；`MotionSampler::sample(FrameIndex frame, …)` 在 `:137`
起用这个 span。所以任意帧号都能采样（早于首键时退到首键那一侧）。

### 3.3 `bake --start N` 时物理世界从哪一帧建、按什么顺序推进到 N

**调用链【直读】**：

1. `src/bake/bake_operator.cpp:514-526`：解析 `start`/`end`，拒负，`end < start` 报错；
   `frame_count = end - start + 1`。
2. `src/bake/bake_operator.cpp:536-540`：`if (physics_on) stepper = make_bullet_physics_stepper(profile);`
   → `evaluate_range(scene, stepper.get(), substeps, profile.name, start, end, …)`。
3. `src/bake/bake_operator.cpp:213-241`（`evaluate_range`）：
   * `:219` 新建 `SkeletonEvaluator evaluator(stepper, substeps, profile_name)`
   * `:220` `evaluator.set_start_frame(static_cast<FrameIndex>(start))`
   * `:222-223` `for (long long frame = start; frame <= end; frame++) evaluator.evaluate(scene, frame);`
4. `src/eval/skeleton_evaluator.cpp:494-556`（`evaluate`）每帧的顺序：
   `prepare_frame(frame)`（`:523`）→ `evaluate_pass(false)`（`:526`，物理**之前**那一遍）
   → `publish_pose(frame)`（`:528`，把本帧动画姿态写进姿态通道）
   → `stepper->begin_frame(scene, frame)`（`:534`）→ N 次 `substep`（`:535-542`，起始帧 0 次）
   → `stepper->end_frame(scene, frame)`（`:543`）→ `apply_physics_pose()`（`:545`）
   → `evaluate_pass(true)`（`:546`，物理之后那一遍）。
5. `src/physics/bullet_physics_stepper.cpp:830-869`（`begin_frame`）：
   * `:831-835` `if (!impl_->built) { report_ = PhysicsRunReport{}; …; impl_->build(scene, profile_, report_); }`
     ⇒ **世界在第一次 `begin_frame`（= 第一个被求值的帧 = `start`）时建**。
   * `:836-854` `else if (impl_->has_last_frame && frame <= impl_->last_frame)` ⇒ `reset_world()` + `build()`
     + `warn_once("world-rewound", …)`。
   * `:859-868` 每个 `begin_frame` 都用当前姿态通道刷新运动学刚体：`kinematic_state->set_world(bone_world * binding->offset)`。
6. `src/physics/bullet_physics_stepper.cpp:241-293`（`Impl::build`）：
   * `:261-277` `bone_pose` 先按**静置** `skeleton.bones[bone].origin` 填一遍
   * `:279` `refresh_bone_poses(scene)` → `:295-315` 用**姿态通道**（`:304-313`）覆盖 `bone_pose`
   * `:281-285` `build_body(...)` 每根刚体
   * `:286-290` `build_joint(...)`
   * `:292` `built = true`
7. `src/physics/bullet_physics_stepper.cpp:426-434`（`build_body`）：
   ```cpp
   const btTransform rb_mat = have_host_pose ? bone_pose[model_index][rb.bone] * offset
                                             : instance_of(model_index) * rb_mat_model;
   entry.initial_position = to_vec3(rb_mat.getOrigin());
   ```
   `:481-488`：显式 `setLinearVelocity(0)` / `setAngularVelocity(0)` / `clearForces()`，并把这两个值记进报告。
8. 步长【直读】：`src/physics/physics_profile.cpp:177-180`
   ```cpp
   double PhysicsProfile::step_seconds(int substeps_value) const {
       // 时间永远由「整数帧 + 子步号」算出来：这里是一次除法，不做任何累加。
       return 1.0 / (static_cast<double>(frame_rate) * static_cast<double>(substeps_value));
   }
   ```
   求值器侧**不用 profile 的 frame_rate**，用的是常量 `kTimelineFPS`：
   `src/eval/skeleton_evaluator.cpp:483-485` `1.0 / (kTimelineFPS * substeps_)`。
   两者不一致时步进器发 `bad-step-seconds` WARN：`src/physics/bullet_physics_stepper.cpp:886-894`。
9. 自洽核对那几趟 replay **不推物理**【直读】：`src/bake/bake_operator.cpp:774`
   `evaluate_range(replay_scene, nullptr, substeps, std::string(), start, end, false)`。

**顺序总结【直读】**：`start` 帧上「发布姿态 → 建世界（初值 = 该帧姿态 × offset、零速度）→ 0 次 substep →
end_frame（`advanced_this_frame=false` ⇒ 不回写）」，然后 `start+1 … end` 每帧 N 次 substep、每帧 end_frame 回写。
（`end_frame` 的 `if (!advanced) break;`：`bullet_physics_stepper.cpp:915-917`。）

**bake 自己的日志把这段语义写成了字据【直读】** `src/bake/bake_operator.cpp:555-561`（实测输出，`--start 10 --end 12`）：

```
[INFO] bake: start frame 10 (ADR-0009) -- the physics world is rebuilt here from THIS frame's animated pose with zero velocities, and this frame advances no physics: its output is bit-equal to its FK pose, so physics begins on frame 11. The cost is recorded in the manifest: our delivered frame 10 has one physics step less than MMD's render path
[INFO] bake: evaluated frames 10..12 (3 frames) x 4 bones | physics on (profile 'stable', 2 substep(s), 4 step(s), gravity 0/-98/0)
```

（`4 step(s)` = 2 帧 × 2 substep：`start` 帧 0 步。）

**步数不变量【直读】** `src/physics/physics_probe_operator.cpp:651-655`：

```cpp
if (run.steps + run.start_frame_substeps_skipped != static_cast<long long>(frames) * substeps) {
    return fail("internal invariant broken: steps=… + start-frame-skipped=… but frames*N=…");
}
```

对应 `PhysicsDriverResult`/`drive_physics`：`src/physics/physics_driver.h:22-54`（`skip = config.skip_start_frame && frame == config.start_frame`，
`:38-49`；`skip_start_frame` 默认 `true`，`:10-20`）。

**另一条独立的驱动路径【直读】** `physics_probe` 不走求值器，直接 `drive_physics`：
`src/physics/physics_probe_operator.cpp:623-649`（`config.start_frame = start`、`config.frames = frames`）。
它的帮助文本也写着同一件事：`:424-425`「first frame (default 0): the bodies are placed at this frame's pose
with zero velocities, and this frame itself is not advanced」。

### 3.4 有没有「帧号 → 时刻」的既有约定

**有，而且是精确有理数【直读】**：

* `src/gui/timeline.h:27-30`：
  ```cpp
  struct FrameTime {
      long long numerator = 0;            // 时刻 = numerator / denominator（精确有理数）
      int denominator = kTimelineFPS;     // MMD 的时间基：整数帧 + 30fps（core/scene.h 的 kTimelineFPS）
  };
  ```
* `src/gui/timeline.cpp:550-555`：`frame_time(frame)` = `{numerator = frame, denominator = 30}`。
* `src/gui/timeline.cpp:557-567`：`frame_time_seconds_text(frame, time_base)`；
  `kTimeBaseFloat`（`"float-fps"`）那支是**每帧 += 1/fps 的浮点累加**，注释写着「它会漂移，正是
  『帧号 -> 时刻不许依赖浮点 fps』要抓的东西」。
* 启动日志字据：`src/gui/timeline.cpp:976-979`
  ```
  [INFO] timeline: time base: fps=30 整数帧；帧号 -> 时刻 = 帧号/30（有理数，绝不做浮点累加），定时器节拍 33 ms 只影响 Qt 的节拍
  ```
* 常量名与 CLI 白名单【直读】：`timeline.h:34-36`；`timeline_cli.cpp:428-432`（只认这两个值，别的 rc≠0）。
* 判据【直读】：`tests/test_15_timeline.py:321-341`（`test_seconds_is_the_exact_rational_frame_over_fps`、
  `test_large_frame_number_does_not_drift` 用 `--start 100000`）、`:343-366`（`test_float_fps_injection_drifts_and_the_check_catches_it`）。
* `frame_time` 对**任意整数**都有定义（只做一次除法），`timeline.h:32` 的签名是 `FrameIndex`【直读】。

**物理侧的时间与帧号无关【直读】**：

* `src/core/physics_stepper.h:1-2`：「物理侧**不得**自己累加时间 —— 绝不让 Bullet 走 maxSubSteps 那条路，
  每个子步只推进 `context.step_seconds` 这一个固定步长。这是「同输入逐位相同」的前提。」
* `src/core/physics_stepper.h:9-14`：`PhysicsStepContext{ frame, substep_index, substep_count, step_seconds }`。
* `src/physics/physics_driver.h:1`：「时间由 1/(frame_rate*N) 算出来，**不做任何浮点累加**。」
* `CONTEXT.md:117-119`「仿真步长：求值时物理世界推进的固定间隔，为时间轴帧长的 1/N。它与显示帧率完全解耦，
  且永不依赖求解器内部的时间累加。」

**【推断】** 预滚引入帧号 `start-K` 不会撞上「帧号 → 时刻」的数学（`frame_time` 对任何整数都成立，
物理 dt 也完全不看帧号）；会撞上的是**各入口的域判据**（§3.2 的表：负帧被拒、会话域下限 = start、
VMD 不能写负帧、manifest 读入拒负 `start_frame`），以及 `manifest.timeline.{start,frames}` 与
`physics.start_frame` 各自记的是什么（§2.2）。

---

## 4. 求值器的无状态性

### 4.1 求值器是否无状态

**字据（词汇表）【直读】** `CONTEXT.md:37-41`：

> **姿态通道 (Pose Channel)**：场景里承载**当前帧姿态**的那份数据，与静置数据分开存放。
> 求值写它，物理读它…也写它…；**逐帧整体覆盖，不携带历史，因此「从哪一帧开始跑」不改变结果。**

**字据（ADR）【直读】** `docs/adr/0009-start-frame-physics-initial-state.md:14-17`：

* `:15` 「『起始帧』是一个显式概念，与『帧 0』区分开：`bake --start 10` 的物理初态取自**帧 10 的姿态**，不是帧 0 的。」
* `:16` 「**擦洗到任意帧的结果 == 从起始帧连续跑到该帧的结果；帧缓存只是加速，不参与语义。**」
* `:17` 「**oracle 的采集必须走渲染路径、禁止预滚与拖动**，并把『是否做过物理重置』记进 provenance。」

**代码事实：求值器自己的跨帧状态只有两处【直读】** `src/eval/skeleton_evaluator.h:71-83` + `src/eval/skeleton_evaluator.cpp`：

* `start_frame_` / `start_frame_explicit_`（`:471-481`）—— 决定哪一帧不推物理。
* `bind_origins_`（`:494-508`，快照一次；`:562-571` 用于 `skin()`）—— 注释写着「它不再是承重的绕法，只是一份护栏」。
* `results_` 每次 `evaluate` 覆盖（`:548-555`）；`warnings_` 累积但按 code 去重（`:487-492`）。

**代码事实：挂着 stepper 时物理世界跨帧有状态【直读】** `src/physics/bullet_physics_stepper.cpp`：

* `impl_->built` / `impl_->last_frame` / `impl_->world`（`:824-828, 830-869`）；
* 往回走会 `reset_world()` + `build()` 并发 `world-rewound`（`:836-854`）；
* `src/physics/physics_stepper_impl.h:1-3`：「写回也写进姿态通道…让『**同一起始帧连跑两次逐位相同**』成立
  （见 bullet_physics_stepper.cpp 的 world-rewound）。」

**【推断】** 所以「无状态」在本仓的**确切含义**是：*给定同一起始帧与同一帧号，结果逐位相同，与到达该帧的路径无关*；
它不是「`evaluate()` 是 `(scene, frame)` 的纯函数」——物理世界本身是带历史的，不变式靠「从起始帧连续跑」
或「回溯时重建世界」来维持。

**现有判据名（求值器/物理侧）【直读】** `src/eval/eval_probe_operator.cpp`：

| 判据名（原字符串） | 位置 | 它比什么 |
|---|---|---|
| `repeat(fresh stepper, bit-identical)` | `:604-605` | 新 stepper + 新求值器再跑一遍，逐样本逐位比（`compare_passes`，`:547`） |
| `repeat(same stepper, bit-identical after rewind)` | `:612-614` | 复用**同一个** stepper（`bullets_a`）再跑一遍，且要求 `rewound` |
| `physics world is rewound when the frame goes backwards` | `:685` | 复跑同一批帧时步进器报 `world-rewound` |
| `pose channel published every frame` | `:646-649` 附近 | 每帧都发布了姿态通道 |
| `mode-1/2 results reach the evaluation in the same frame` | 同批 checks | 物理结果在同帧到达求值 |

三趟的构造【直读】：`:453-459`（pass1，`evaluator_a` + `bullets_a`）、
`:542-547`（pass2，**全新** `stepper_b` + `evaluator_b`）、`:549-553`（pass3，复用 `bullets_a` + 新 `evaluator_c`）。
`run_pass` 的帧循环：`:205-223`（`frame = start + i`；三个 evaluator 都**没有** `set_start_frame`，
所以起始帧隐式 = `start`）。

**实测原始输出【直读】**（`eval_probe --frames 8`，`rc=0`）：

```
[OK] repeat(fresh stepper, bit-identical): samples=32 differing=0 max|d|=0
[OK] repeat(same stepper, bit-identical after rewind): samples=32 differing=0 max|d|=0 rewound=yes
[OK] physics world is rewound when the frame goes backwards: rewound=yes (the rerun of the same start frame rebuilt the world)
[OK] eval_probe: 8 checks passed (model '単関節振り子', frames 0..7)
```

JSON 里的对应字段（同一份输出）：`repeat_fresh_stepper={"samples":32,"differing":0,"max_abs_diff":0}`、
`repeat_same_stepper={"samples":32,"differing":0,"max_abs_diff":0,"rewound":true}`。

**现有判据名（会话侧）【直读】** `tests/test_15_timeline.py`：

| 用例 | 位置 | 它钉什么 |
|---|---|---|
| `ScrubInvarianceTest::test_same_frame_from_three_paths_is_bit_identical` | `:246-264` | 顺序播放 / 直接跳转 / 先跳后回，三条路同一帧的 `fingerprint` 逐位相同；且回擦必须 `rewound` |
| `::test_every_frame_of_play_equals_a_direct_jump` | `:266-274` | 逐帧播放 == 逐帧直接跳转 |
| `::test_backwards_scrub_recomputes_the_same_bytes` | `:309-318` | 关缓存时回擦重算的字节相同，`frame_mismatch` 全 false |
| `TimelineDumpTest::test_start_frame_does_not_advance_physics` | `:191-203` | 起始帧的 `frames` == `--profile none` 那一份；`physics_advanced` 在起始帧 false、第 1 帧 true |
| `TimelineDumpTest::test_start_frame_is_respected_not_implicitly_zero` | `:204-213` | `--start 0` 与 `--start 3` 擦到第 3 帧必须给出不同指纹 |

**进程内的守卫【直读】**：

* `src/gui/timeline.cpp:1135-1171`（`ensure_evaluation_at`）：重算出来的字节与缓存里那份不同就
  `[FAIL] … 帧缓存只是加速器，两条路必须逐位相同`（`:1152-1162`）。
* `src/gui/timeline.cpp:1326-1337`：同一帧第二次被算出来（回溯之后）与第一次不同 ⇒ `frame_mismatch`，
  文本里点名「ADR-0009 的『任意帧 == 从起始帧连续跑到该帧』当场被违反」。
* `src/gui/timeline.cpp:1113-1126`：往回擦之后步进器若**没有**报 `world-rewound` ⇒
  `timeline.rewind_not_reported` 警告。

### 4.2 帧缓存（frame cache）与它的语义

**位置【直读】**：只在 GUI 会话 `TimelineSession` 里，不在 bake/eval_probe/dump_bones 里。

* `src/gui/timeline.h:70`：`bool frame_cache = true;  // 帧缓存（**只是加速器**；关掉结果逐位相同）`
* `src/gui/timeline.h:351-357`：
  ```cpp
  struct CacheEntry { int frame = 0; TimelineFrameFingerprints frames; std::string edit_sha256; };
  std::map<int, CacheEntry> cache_;   // 键 = cache_key(frame)（注入时会错开一位）
  std::map<FrameIndex, TimelineFrameFingerprints> frames_;   // 每一帧**最后一次**看到的指纹
  ```
* `src/gui/timeline.h:327-328`：`cache_key(frame)`（写入键，永远是帧号本身）与
  `cache_lookup_key(frame)`（查询键，注入 off-by-one 时 = 帧号 - 1）；
  实现 `src/gui/timeline.cpp:1074-1080`。
* 计数器与元数据：`timeline.h:157-161, 260-264`；dump 出去：`timeline.cpp:1949-1964`。

**语义（缓存是纯加速器）【直读】**：

* 命中路径 `src/gui/timeline.cpp:1285-1318`：命中就把缓存里的 `frames`/`edit_sha256` 直接交回；
  若 `found->second.frame != frame` ⇒ `cache_mismatch` + `[FAIL] … 缓存只是加速器：它必须逐位给出
  「连续跑到被请求那一帧」的结果`（`:1296-1304`）。
* 未命中路径 `:1321-1352`：`seek_world` → 取指纹 → 写缓存。
* 反证注入 `off-by-one`：`:985-991`（只认这个值，拼错就 fail）、`:1305-1311`（发 `timeline.cache_corrupt` 警告）；
  判据 `tests/test_15_timeline.py:405-446`（`CacheCorruptionProofTest`）。

**判据【直读】**：

* `tests/test_15_timeline.py:276-291` `test_frame_cache_off_is_bit_identical_and_still_accelerates`
  （开/关缓存逐帧 `frames` 与 `edit_sha256` 相同，关掉时 `cache == "off"`）
* `:293-307` `test_cache_hit_returns_exactly_the_fresh_run_bytes`
  （`5,3,5` 最后一次命中；命中那帧 == 直接跳转；开缓存 `evaluations` 必须**更少**）
* `src/gui/timeline.cpp:1263-1264` 的注释：会话相机现算、不取缓存 ⇒「缓存只是加速器」对它天然成立。

**实测原始输出【直读】**（`--timeline-scrub 5,3,5`，开/关缓存）：

```
--- tl-revisit.json        frame_cache=true  evaluations=10 cache_hits=1 cache_misses=2 rewinds=1
requests=[{"frame":5,"cache":"miss","key":5,"rewound":false,"world":[-1,5],"fp":"9b2b680ea69a77bf"},
          {"frame":3,"cache":"miss","key":3,"rewound":true, "world":[5,3], "fp":"0df1f4773241c65a"},
          {"frame":5,"cache":"hit", "key":5,"rewound":false,"world":[3,3], "fp":"9b2b680ea69a77bf"}]
--- tl-revisit-off.json    frame_cache=false evaluations=12 cache_hits=0 cache_misses=0 rewinds=1
requests=[{"frame":5,"cache":"off","key":0,"rewound":false,"world":[-1,5],"fp":"9b2b680ea69a77bf"},
          {"frame":3,"cache":"off","key":0,"rewound":true, "world":[5,3], "fp":"0df1f4773241c65a"},
          {"frame":5,"cache":"off","key":0,"rewound":false,"world":[3,5], "fp":"9b2b680ea69a77bf"}]
```

（两边的 `fingerprint` 逐字符相同；开缓存省了 2 次 `evaluate()`。）

**ADR-0009 修订里提到帧缓存的那一行【直读】** `docs/adr/0009-start-frame-physics-initial-state.md:16`（见上）。

---

## 5. 现有 profile 的清单

### 5.1 profiles/ 下的文件

【直读】`git ls-files profiles` / `ls profiles/`：只有两个文件

* `profiles/README.md`（口径文档：定位顺序表 `:6-19`、字段→Bullet 成员表 `:21-52`、为什么这套参数 `:54-70`、
  改 profile/改 `--substeps` 的注意 `:72-77`）
* `profiles/stable.json`（唯一的具名 profile）
* `profiles/.gitattributes`（`stable.json text eol=crlf`）

### 5.2 与默认值的逐字段 diff

「默认值」有两个不同的东西【直读】：

1. **内置默认**（`builtin_physics_profile()`，`src/physics/physics_profile.cpp:182-197`，数值在
   `src/physics/physics_profile.h:13-60`）—— 只在 ④ 兜底与自检里用。
2. **结构体成员的默认值**（同头文件）—— 只影响「不经过 loader 直接 `PhysicsProfile{}`」的路径。

| 字段 | `profiles/stable.json` | 内置默认（cpp:182-197 + h:13-60） | 结构体默认 | 差异 |
|---|---|---|---|---|
| `schema` | `mmdm.physics.profile/1` | `kPhysicsProfileSchema`（cpp:185） | 空串 | 一致 |
| `name` | `stable` | `"stable"`（cpp:186） | 空串 | 一致 |
| `version` | `1.0.0` | `"1.0.0"`（cpp:187） | 空串 | 一致 |
| `notes` | 票 05 那段（含「不可复合」推导） | **另一段文字**（cpp:188-189 + `kNonComposableNote` cpp:22-24） | 空串 | **唯一差异**；不进 `builtin_profile_canonical_text`（bake_operator.cpp:169-194）⇒ 不影响 sha/结果 |
| `frame_rate` | 30 | h:46 默认 30 | 30 | 一致 |
| `substeps.default` | 2 | h:47 默认 2 | 2 | 一致 |
| `substeps.allowed` | `[1,2,4]` | h:48 默认 `{1,2,4}` | `{1,2,4}` | 一致 |
| `gravity` | `[0,-98,0]` | h:50 默认同 | 同 | 一致 |
| `solver.iterations` | 10 | h:14 默认 10 | 10 | 一致 |
| `solver.split_impulse` | **false** | **显式置 false**（cpp:192） | **true**（h:15） | 内置与文件一致；结构体默认不同 |
| `solver.split_impulse_penetration_threshold` | -0.02 | h:16 默认 -0.02 | 同 | 一致 |
| `erp` | 0.2 | h:53 默认 0.2 | 同 | 一致 |
| `erp2` | 0.1 | h:54 默认 0.1 | 同 | 一致 |
| `sleeping.linear_threshold` | 0.01 | h:20 默认 0.01 | 同 | 一致 |
| `sleeping.angular_threshold_deg` | 0.1 | h:21 默认 0.1 | 同 | 一致 |
| `sleeping.disable_deactivation` | true | h:22 默认 true | true | 一致 |
| `additional_damping.enabled` | true | h:26 默认 true | true | 一致 |
| `additional_damping.factor` | 0.005 | h:27 默认 0.005 | 同 | 一致 |
| `additional_damping.linear_threshold_sqr` | 0.01 | h:28 默认 0.01 | 同 | 一致 |
| `additional_damping.angular_threshold_sqr` | 0.01 | h:29 默认 0.01 | 同 | 一致 |
| `joints.disable_collisions_between_linked_bodies` | true | h:34 默认 true | true | 一致 |

补充事实【直读】：

* `solver.split_impulse` 的结构体默认是 `true`（`physics_profile.h:15`），而
  `builtin_physics_profile()` 在 `physics_profile.cpp:192` 显式改回 `false`；
  bake 的「不给 `--profile`」那条路**又**改一次（`bake_operator.cpp:475`）。
  `physics_profile.cpp:190-191` 的注释把这件事写成了「唯一一处『内置默认』的定义处」。
* `src/operators/physics_selftest_operator.cpp:96` 用字符串 `"builtin-mmd"` 作 profile 名，
  `--profile` 参数**接受但忽略**（`:77-82`）；它自己造 Bullet 世界，不读任何 profile 文件。
* 各 CLI 的默认 profile 不同【直读】：`bake` 不给 `--profile` ⇒ 内置默认 + WARN
  （`bake_operator.cpp:467-480`）；`physics_probe` 默认 `"stable"`（`physics_probe_operator.cpp:441`）；
  `dump_bones` 默认 `"none"`（`dump_bones_operator.cpp:135-136`）；`export_abc` 不给 `--profile` ⇒
  `none`（`export_abc_operator.cpp:327-329, 445-456`）；GUI 会话默认是具名那一份
  （`docs/adr/0017:46-47`、`src/gui/app_session.cpp:643-649`）。

### 5.3 哪些判据会钉死某个 profile 的字段集

【直读】逐条点名（模块 + 用例）：

**`tests/test_05_profile.py`（物理 profile 的主判据模块）**

* `ProfileFileTest::test_schema_has_every_field_explicitly`（`:73-88`）——
  断言 `sorted(raw.keys())` **恰好等于**那 13 个键，且四个子对象的键集也恰好相等 ⇒ **多一个键、少一个键都红**。
* `ProfileFileTest::test_values_are_the_documented_ones`（`:90-102`）—— 逐值断言。
* `ProfileFileTest::test_notes_explain_the_non_composability_of_additional_damping`（`:104-109`）——
  `notes` 必须含 `不可复合` / `applyDamping` / `pow(1-d,dt1)` / `substeps` 四个片段。
* `ProfileStrictnessTest::test_missing_field_is_an_error`（`:172-177`）—— 删掉 `erp` ⇒
  `profile.erp is missing` + `does not fall back to Bullet's engine defaults`。
* `ProfileStrictnessTest::test_unknown_field_warns_but_still_runs`（`:179-187`）—— 顶层与
  `solver` 各加一个未知键 ⇒ 两条 `is not a known profile field and is ignored (typo?)` 且仍 rc=0。
* `ProfileStrictnessTest::test_bad_schema_is_an_error`（`:189-193`）。
* `ProfileStrictnessTest::test_out_of_range_value_is_an_error`（`:195-199`，`erp=5`）。
* `ProfileResolutionTest::test_exe_relative_profiles_dir_is_the_default_source`（`:113-118`，断言 `origin == "exe-relative-profiles"`）。
* `ProfileResolutionTest::test_explicit_path_wins`（`:120-123`）、
  `::test_env_profiles_dir_is_checked_before_the_executable_directory`（`:125-141`）、
  `::test_env_profiles_dir_without_the_file_warns_then_falls_back`（`:143-149`）、
  `::test_unknown_name_warns_and_uses_the_builtin_default`（`:151-161`）、
  `::test_missing_path_is_an_error_and_never_a_silent_fallback`（`:163-168`）。
* `SubstepsTest`（`:202-...`）—— `substeps.allowed` 与 `--substeps` 的耦合（`steps_after_the_start_frame` 在 `:18-19`）。

**其它模块**

* `tests/test_06_bake.py::test_builtin_default_matches_the_named_stable_profile`（`:415-434`）——
  「不给 `--profile`」与「`--profile profiles/stable.json`」烘出的 VMD **逐字节相同**（`:424-427`），
  且两份 manifest 去掉 `physics`/`operators` 后相等（`:429-434`）⇒ 钉住内置默认与文件数值等价。
* `tests/test_06_bake.py::test_default_profile_warns_it_is_the_builtin_default`（`:403-413`）——
  断言 `operators[0].params.profile_origin == "file-path"`。
* `tests/test_07_export_abc.py:176-181`——`manifest["physics"]["profile_sha256"] == sha256_of(profiles/stable.json)`；
  `:125-126`——`none` 情形的 sha == `sha256(b"none")`；`:265-270`——不存在的 profile 路径必须 FAIL。
* `tests/test_08_manifest.py:118-120`（读回 manifest 的 `profile_name/version/sha256`）、
  `:241-255`（**手写**一份 manifest，`physics` 里恰好这五个字段：name/version/sha256/substeps/gravity）。
* `tests/test_61_recorded_bytes_eol.py:28-29, 112-117` + `tools/check_recorded_bytes_eol.py:47-54`——
  `profiles/stable.json` 的检出字节必须是 CRLF（`expect="crlf"`），改动期望值必须红。
* `tests/test_70_atomic_bake_products.py:599-606`——用正则 `r'"name":\s*"[^"]*"'` **恰好替换一次**，
  替换不到就 `AssertionError("profiles/stable.json 里没有可以改名的 name 字段")` ⇒ 钉住 `name` 字段的写法。
* `tests/test_65_physics_in_the_window.py:546-565`——GUI 的 `--profile` 未知名字/不存在路径必须在**解析期** rc=2 拒绝。
* `tests/test_29_silent_flags.py:237-258`——`export_abc` 不给 `--profile` 时
  `physics.profile_name == "none"`；给了 profile 时 `!= "none"`。
* `tests/test_03_start_frame_semantics.py:75-78, 126-128`、`tests/test_05_physics.py:12`、
  `tests/test_flag_scope_sinks_into_operators.py:15`——都按**路径**把 `profiles/stable.json` 传给 CLI。
* `tests/test_05_profile.py:18-19` 的 `steps_after_the_start_frame(frames, substeps) = (frames - 1) * substeps`
  是「起始帧跳过 N 步」在判据里的口径（ADR-0009 修订 `:33-36` 登记了这次重锚）。

---

## 6. 与预滚直接相关的现存事实（只列事实）

* **仓里「预滚」只出现两次**【直读】`grep 预滚`：
  * `src/physics/bullet_physics_stepper.cpp:481-483`：
    ```cpp
    // 它在这里是为了让「初态 = 该帧动画姿态 + 零速度」在代码里是一个**写明的事实**而不是引擎的默认值 ——
    // 世界会被重建（帧回退 / 同一起始帧重跑，见 begin_frame 的 world-rewound），而"新建"这个前提一旦被
    // 后来的预滚、世界复用或运动状态拷贝打破，少了这一行就会有速度从前一次运行里悄悄带进来，**且无人报错**。
    body->setLinearVelocity(btVector3(0.0f, 0.0f, 0.0f));
    ```
  * `docs/adr/0009-start-frame-physics-initial-state.md:17`：「oracle 的采集必须走渲染路径、**禁止预滚**与拖动」。
* **只有一个帧不推物理**：`frame == start_frame_`（`src/eval/skeleton_evaluator.cpp:530-535`；
  `src/physics/physics_driver.h:38-49`）。⇒ K 帧预滚里必然有 1 帧（第一帧）不推物理。
* **世界建在第一个被求值的帧**：`bullet_physics_stepper.cpp:830-835`；
  世界初值 = 该帧姿态 × offset、零速度：`:426-434, 481-488`。
* **步数不变量**：`steps + start_frame_substeps_skipped == frames * N`
  （`physics_probe_operator.cpp:651-655`；`run.start_frame_substeps_skipped` 进 JSON `:797`）。
* **manifest 的两个 start 今天总是同一个数**：`timeline.start` 与 `physics.start_frame` 都由同一个
  `--start` 写（`bake_operator.cpp:960, 976`）；`tests/test_03_start_frame_semantics.py:159-160` 说两者「各自独立」。
* **`timeline.frames == end - start + 1` 是硬校验**（写 `manifest.cpp:177-180`、读 `:472-477`）——
  产物区间不能与 `timeline.start/end` 脱钩。
* **帧号非负的出口约束**：VMD 读侧拒负键（`vmd_reader.cpp:659-661`）、各 CLI 拒负（§3.2 表）、
  manifest 读侧拒负 `start_frame`（`manifest.cpp:513-515`）。
* **`--substeps` 与 profile 的耦合**：`--substeps` 不在 `allowed` 里只发 WARN（`bake_operator.cpp:505-512`），
  在 `dump_bones`/`eval_probe`/`physics_probe`/`export_abc` 里是 FAIL
  （`dump_bones_operator.cpp:206-211`、`eval_probe_operator.cpp:345-350`、
  `physics_probe_operator.cpp:455-460`、`export_abc_operator.cpp:319-324`）。
* **`profiles/README.md:72-77`**：`--substeps` 必须是 `substeps.allowed` 里的值；附加阻尼与 N 不可复合。

---

## 7. 本仓无法裁决

* **「预滚」这个功能在仓里没有实现、没有参数、没有判据**——全文只有 §6 那两处提及（一处注释、一处 ADR 禁令）。
* **「20 + 20」这两个数在仓里没有任何对应常量**：`grep` 不到与预滚帧数相关的默认值
  （现有默认帧数量级是 `physics_probe --frames 90`：`physics_probe_operator.cpp:423`）。
* **参数该住 profile 还是运行期上下文**：ADR-0009 修订（`:22-29`）给了「冻结参数集 vs 每次调用的输入」
  这一条判据，但那条判据的原文只覆盖「起始帧」，**没有**覆盖「预滚帧数」这个新量 ⇒ 本仓无法裁决它该住哪。
* **「加一个字段要不要动版本」**：规矩只写在 ADR/CONTEXT（§1.4），代码只校验「整数 >= 1」；
  `profiles/stable.json` 自创建以来没改过 ⇒ 本仓既无代码强制、也无历史先例可依。
* **改语义要动多少东西**：本仓有大量逐位记账（`tools/check_recorded_bytes_eol.py`、
  `tools/check_determinism.py`、`assets/**` 的 sha、`tests/test_06_bake.py:390-401` 等），
  但「哪些 sha 会变」只有在实现之后跑一遍才能测 ⇒ 本仓现在无法裁决。
* **真实 MMD 的对应行为**：ADR-0009 `:5` 与 `:40-44` 记录的是「MMD 没有这条约定、预览态不可复现」，
  并明确「拿预览态采集当判据的基准需要单独裁决」⇒ 预滚的语义该对齐谁，本仓无法裁决。
* **saba 的跨帧状态**：ADR-0009 `:65-70` 写着「saba 的节点跨帧有状态（`UpdateNodeAnimation(false)`…），
  真实 MMD 在物理那一步看到的标记骨姿态**很可能是『上一帧的最终姿态』**；我们选了无状态的本帧动画姿态。
  **这是 C5 要拿真值判的问题** —— 票 30 没有跑真实 MMD、没有 oracle 数字，所以这一条**没有被裁决**」。
