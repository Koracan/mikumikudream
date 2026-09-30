# 08: manifest、报告与确定性

**What to build:** 让每一次烘焙都可追溯、可断言——「稳定」与「可复现」变成数字，而不是感觉。

**Blocked by:** 06, 07

**Status:** done（t08a + t08b；t08b 交付真 manifest 端到端、H1 稳定性统计与判定、h2.json 接进报告）

- [x] 每份产物附带 manifest：输入资产的路径与哈希、物理 profile 名与版本、子步数 N、Bullet 版本、工具版本、坐标与单位约定（t08a 的 `report/manifest.h` + 06/07 的写出；t08b 的 `--compose` 把一次端到端运行的输入/输出合成一份）
- [x] 一条命令产出报告：H1 不变量统计（位移上界、碰撞组内持续重叠、相邻帧速度上界）与判定结果（t08b：`report --artifacts <manifest> --output <report.json>`，七条判据全部可被反证）
- [x] 同一输入 + 同一二进制连跑两次，产物与 manifest 逐位相同（t06 的 bake 产物/manifest 逐位断言 + t08a 的 `tools/check_determinism.py` 三次实测 + t08b 的 `test_compose_is_deterministic`）
- [x] 报告与 manifest 是机器可读的，供 09 消费（报告 JSON 里有 `h1.criteria[]` 与 `h2.{status,verdict,criteria[]}`；09 的 `h2.json` 已接进来）
- [x] 报告在失败时给出非零退出码（H1 FAIL -> rc=1；`--verify` 任一哈希不符 -> rc=1；两条都有反例用例）
## Comments

### t08a（本段交付：manifest 写出/校验 + report 算子骨架 + 确定性比较器）

- 分支 `t08-report`（worktree `.dsh/wt/t08`，基于 `impl/cli-bake-pipeline` HEAD `edf4c65`）。
- 提交：`ab446f2`（t08a1 manifest 库）、`8ff093c`（t08a2 report 算子）、`370da0c`（t08a3 比较器 + 27 个用例）、`c1239b8`（t08a4 读侧类型校验）。
  **本票仍未完成**：票面第 2 条 H1 不变量统计需要票 06 的烘焙产物，留给下一段（t08b），本段没有开始做。
- 验收命令与实测数字：
  - 作者树：`cmd /c tools\test.bat` → `[OK] 100 个用例全部通过`（既有 73 + 本段新增 27；票 01/02/03/07 全绿）。
  - 从版本库 checkout 出来的树（plan §7）：`git worktree add --detach .dsh/wt/checkout-t08a4 c1239b8`
    然后在那个目录里跑 `cmd /c tools\test.bat` → `Ran 100 tests in 16.082s` / `OK` / `[OK] 100 个用例全部通过`、`[OK] tests`。
    同一棵树上再手工验一遍哈希通路：`report --write-manifest` 写出的 `outputs[0].sha256` = `cbafbf3714cbfe07346dc687baf31361fd4ade2464a1efbc28e7f6d2490b5892`，
    与 Python `hashlib.sha256(mesh.abc)` **逐位一致**；`report --verify` rc 0 + `[OK] report --verify: all sha256 digests and byte counts match`；
    把 ABC 的第 64 字节翻一位后 `report --verify` 给出 `outputs[0] role=mesh_abc … sha256 mismatch: expected cbafbf37…, actual 1d88d57a…`，rc 1。

#### `report` 算子的参数模式（本段的实现选择，票面要求写在这里）

plan §5 把 `report` 的参数冻结为 `--artifacts/--output`（H1 与 H2 报告的入口，属 t08b）。本段先立骨架，实现三个**参数模式**：

| 模式 | 行为 | 退出码 |
|---|---|---|
| `report --manifest <m.json>` | 人类可读摘要：工具/Bullet 版本、conventions（含 unit/fps）、timeline（fps/start/end/frames）、physics（profile 名+版本+sha256+substeps+gravity）、逐条 input/output 的 role/路径/sha256/字节数、warning 数；`[OK]` 收尾 | 0（读不了 manifest 才非 0） |
| `report --verify <m.json>` | 逐条**重算** inputs 与 outputs 的 sha256 与字节数并比对；全部一致 → rc 0 + `[OK]`；任一不一致 → rc 1 并逐条列出 `哪一条/role/路径/期望值/实际值` | 0 / 1（票面「报告在失败时给出非零退出码」的落地） |
| `report --write-manifest <out.json>` | 写侧的 CLI 缝：`--inputs/--outputs role=path[,role=path...]`、`--profile`（必需）、`--profile-name/--profile-version`、`--substeps`、`--gravity`、`--fps/--start/--end`、`--operators`、`--stamp 1` | 0 / 1 |

- `--format json` 时 **stdout 只有一份 JSON**（与票 03 的 `inspect` 同约定）；失败时人读 `[FAIL]` 行只走 stderr，rc 仍非零。
- CLI 的参数解析器（票 01）不支持裸开关，所以写时间戳要写 `--stamp 1`（`--stamp` 单独出现会被判成「缺值」）。
- 票 06/07 将来**直接调** `report/manifest.h` 的 `make_entry/write_manifest`（`report --write-manifest` 只是给 CLI 缝测试用的前端，不是给烘焙流程用的）。

#### `tools/check_determinism.py`：正反三次实测（一个不会失败的检查不是证据）

两个 run 目录各跑一次给定命令 → 逐文件 sha256；默认豁免 JSON 顶层字段 `generated_at_utc`（plan §6.1 硬要求 1），`--no-ignore-json-fields` 可关掉豁免。

| # | 命令 | 实测 |
|---|---|---|
| 1（正例） | 真管线：`mmdm abc_selftest` + `mmdm report --write-manifest … --stamp 1`（驱动脚本把两次的 stamp 改写成不同值） | `[OK] deterministic: 5 file(s) identical (1 exempted field note(s))`，rc 0 |
| 2（反例 A） | 同 1，但加 `--no-ignore-json-fields` | `[FAIL] 1 file(s) differ … manifest.json: sha256 32d3faf0… != 04064009…`，rc 1 |
| 3（反例 B） | 故意不确定的命令：`python -c "…write(str(time.time_ns()))" {out}/stamp.txt` | `[FAIL] … stamp.txt: sha256 1cfbfcbd… != 8451e5e2…`，rc 1 |

这三条同时是 `tests/test_08_manifest.py::DeterminismCheckerTest` 的用例（另加一条「文件只出现在一个 run 里」→ `run1 only` 报错）。
细节：`generated_at_utc` 只到秒，两次运行若落在同一秒，manifest 连 stamp 都逐位相同 —— 所以正例的驱动脚本显式把两次 stamp 改写成不同值，才能稳定压到「豁免」这条路径。

#### 票 06/07 作为写入方必须知道的约定

- 字段顺序固定：`schema, tool, bullet, conventions, timeline, physics, inputs, outputs, operators[, generated_at_utc]`；紧凑 JSON（单行 + 结尾换行）；算子参数按 key 排序。
- entry 路径一律正斜杠；**校验/摘要**时相对路径的解析顺序是「manifest 所在目录 → 当前工作目录」（manifest 是跟着产物一起走的文档，cwd 只作兜底；见下面的 t08a 补记 t08a6）。
- 写侧自洽校验（不满足直接拒绝写，绝不落半截文件）：`timeline.frames == end - start + 1`、`profile_name` 非空、`profile_version >= 1`、`profile_sha256` 为 64 位小写十六进制、`substeps >= 1`。
- `sha256_file` 是自研流式实现（1 MiB 一块，不整读内存；VMD 13.7 MB / ABC 更大都行）。正确性由 `test_sha256_matches_python_across_padding_and_chunk_boundaries` 对 11 种尺寸（0/1/55/56/63/64/65/1000/1048576/1048577/1200000）与 Python `hashlib` 独立对账。

#### 偏离 / 需要 tech lead 拍板的事

1. ~~`tool.name` 照抄 plan §6.1 示例的 `"mikimikudream"`~~ —— **已按 tech lead 要求改为 `"MikuMikuDream"`**（见下面的 t08a 补记 t08a5）。
2. `src/report/CMakeLists.txt` 除了 `mmdm_core` 还链了 `mmdm_io`（复用 `io/json_writer.h` 的转义，避免第二份 UTF-8 清洗实现）和 `bullet276`（`bt_bullet_version` 取自真正链接进来的 Bullet，带 `static_assert(BT_BULLET_VERSION == 276)`）。
3. `--verify` 不只查 outputs，也查 inputs（manifest 记 inputs 的哈希本来就是为了可复现性）。
4. 摘要里的「警告数」= 磁盘上能**便宜**看出的问题（文件缺失 / 字节数不符），不做全量哈希（那是 `--verify` 的活）。

#### 没有硬证据的部分

- H1 统计（票面第 2 条）**没做**：需要票 06 的烘焙产物（bake 的 VMD + 逐帧骨骼/刚体状态）。
- 「烘焙产物 + manifest」的端到端没跑：票 06 未落地。本段用的是票 07 的 `abc_selftest` 产物（真产物）与手写 manifest 两条路。
- 无头 Blender 往返（票 07 的 `tools/blender_abc_check.bat`）本段未复跑。
### t08a 补记（合并进集成分支后的两处改动）

tech lead 把 t08a 合并进 `impl/cli-bake-pipeline`（`87818a4`）后要求两处改动。分支已 rebase 到 `87818a4`（代码提交原样并入集成分支，reb 后只剩票面与本补记的提交）。

- `9a5dd46` **t08a5**：`tool.name` 由 plan §6.1 示例里的 `mikimikudream` 改为 **`MikuMikuDream`**；并且不再是第二处字面量——`src/report/CMakeLists.txt` 把顶层的 `${PROJECT_NAME}` / `${PROJECT_VERSION}` / `${CMAKE_BUILD_TYPE}` 注入成 `MMDM_TOOL_NAME` / `MMDM_VERSION` / `MMDM_BUILD_KIND`，§6.1 的 tool 段三者都与顶层 `project(MikuMikuDream VERSION 0.1.0)` **同源**（顶层改版本，manifest 跟着变）。实测：`tool = {"name": "MikuMikuDream", "version": "0.1.0", "build_kind": "Release"}`。
- `a415a49` **t08a6**：entry 相对路径解析顺序改为 **manifest 所在目录优先、cwd 兜底**（原先反了）。理由：manifest 是跟着产物一起走的文档，它写的 path 就是「我旁边这个文件」；cwd 优先会让「换个目录跑 --verify」核到另一个同名文件（甚至别处的旧产物还报 OK），与可复现/可追溯相反。

**判别用例 + 反证（实测）**：新增 `tests/test_08_manifest.py::RelativePathResolutionTest`——真产物与 manifest 放在 `sub/`，父目录（= `--verify` 的 cwd）放一个同名但内容不同的诱饵，在父目录里跑 `--verify` → 必须 rc 0 且摘要 `warnings (0)`。
把实现改回 cwd 优先后重建，这条用例**真的失败**：`outputs[0] role=mesh_abc mesh.abc: sha256 mismatch: expected 0d75f464…, actual 352eadd5… (bytes mismatch: expected 3513, actual 320)`（核到了 cwd 里的 320 字节诱饵）；改回 manifest 优先后全绿。另一条 `test_cwd_is_still_used_as_a_fallback` 钉住兜底路径仍然有效。

改动后的验收：

- 作者树 `cmd /c tools\test.bat` → `Ran 104 tests` / `OK` / `[OK] 104 个用例全部通过`（集成分支带来的既有用例 75 + 本票 test_08 的 29）。
- 从版本库 checkout 的树：`git worktree add --detach .dsh/wt/checkout-t08a6 a415a49` → 在该树里 `cmd /c tools\test.bat` → `Ran 104 tests in 17.162s` / `OK` / `[OK] 104 个用例全部通过`；该树里 `test_08_manifest` 的用例 29 个全绿。
- 同一棵 checkout 树上手工复核两条改动：
  - `grep -o '"tool":{[^}]*}' sub/manifest.json` → `"tool":{"name":"MikuMikuDream","version":"0.1.0","build_kind":"Release"}`；
  - 父目录放 320 字节同名诱饵、在父目录里跑 `report --verify sub/manifest.json` → `[OK] report --verify: all sha256 digests and byte counts match`，rc 0（核的是 manifest 旁边的 3513 字节真产物）；把真产物改坏一位后同一条命令 rc 1，报的正是子目录那一份：`expected 6373087c…, actual a6d1298a…`。

本票当时仍为 `in-progress`：H1 不变量统计（票面第 2 条）等票 06 落地后由 t08b 做 —— **t08b 已完成，见下**。

### t08b（本段交付：真 manifest 端到端 + H1 稳定性统计 + h2.json 接进报告）

- 分支 `t08-report`（worktree `.dsh/wt/t08`）。先把集成分支并进来：`git merge impl/cli-bake-pipeline` →
  `16d2983`（干净合并，无冲突；集成分支当时 HEAD 为 `d8499c6`，含 t06 bake、t07b export_abc、t05 物理、t10 插值）。
- 提交：`987eeb8`（t08b1 compose）、`abe502e`（t08b2 H1）、`0e7d989`（t08b3 H2）。
- 改动全部落在本票拥有的路径：`src/report/**`（新增 `paths.{h,cpp}`、`compose.{h,cpp}`、`h1.{h,cpp}`、`h2.{h,cpp}`，
  改 `report_operator.cpp` 与 `CMakeLists.txt`）、`tests/test_08_e2e.py`、`tests/test_08_h1.py`、`tests/test_08_h2.py`、
  `tools/verify_manifest_e2e.py`。**没有**碰 `src/core|io|eval|physics|bake|export|fixtures|cli`、顶层 CMakeLists、
  `cmake/**`、`third_party/**`、别的票的测试。

#### 1) 真 manifest 端到端：一次运行一份覆盖全部输入/输出的 manifest.json

`report --compose <out.json> --from <bake/manifest.json>,<abc.manifest.json>`：上游各自写在自己输出目录里，
合成一份 plan §6.1 的 manifest。三条规则都实现并被反例钉住：

1. **五段共享字段必须逐字段一致**（tool / bullet / conventions / timeline / physics）——矛盾直接拒绝，
   绝不给「随便挑一份」的结果；
2. **每条 entry 重新哈希**并与上游记录比对（合成因此也是一个校验器）；
3. **路径重定位**成「相对新 manifest 自己的目录」的相对路径——于是 `report --verify` 在一个空的、别的 cwd 里
   也能从 manifest 所在目录解析通过（先 manifest 目录、后 cwd，这条顺序是 t08a6 定的）。

一条命令的验收驱动 `tools/verify_manifest_e2e.py`（bake → export_abc → compose → 别的空 cwd 里 --verify →
report --artifacts）。**实测（作者树 `0e7d989`）**：

```
[OK] bake (rc=0)
[OK] export_abc (rc=0)
[OK] compose (rc=0)
[OK] verify_from_other_cwd (rc=0)
[OK] verify_absolute_from_empty_cwd (rc=0)
[OK] report_artifacts (rc=0)
{"schema":"mmdm.e2e/1","ok":true,"manifest_bytes":1589,
 "manifest_sha256":"adedc59459220191b05a85e9c29129b1e99282b79e141f5e7b362319e49bce4c",
 "sections_present":["tool","bullet","conventions","timeline","physics","inputs","outputs","operators"],
 "sections_missing":[],"roles":["baked_motion","mesh_abc","model","motion"],
 "operators":["bake","export_abc"],
 "physics":{"profile_name":"stable","profile_version":1,
   "profile_sha256":"c27318185837fa461efc813be4a55147881ee35f863b88e429d4fea26ff5fa8a","substeps":2,"gravity":[0,-98,0]},
 "absolute_paths":[],"unresolved_from_manifest_dir":[],
 "h1_verdict":"PASS","h2_status":"NOT_EXECUTED","h2_verdict":"NOT_EXECUTED"}
```

★ 口径（2026-09-30 追记）★ 下面那行 `profile_sha256`（= `profiles/stable.json` 的 sha256）是**当时的检出字节**（CRLF 时代）：**历史转抄、不是判据**。
这类字节今天由 ADR-0016 的**逐路径行尾规则**决定；同一份内容在不同 `core.autocrlf` 下检出的字节不同 —— 这正是行尾政策那一轮要消灭的那件事，所以这种 raw 值**既复算不出来、也不该拿来当判据**（要按字节判它，先给它一条规则）。
合成的那份 manifest（作者树）长这样（字段顺序是冻结的）：

```
{"schema":"mmdm.manifest/1","tool":{"name":"MikuMikuDream","version":"0.1.0","build_kind":"Release"},
 "bullet":{"version":"2.76","bt_bullet_version":276},
 "conventions":{"coordinate_system":"mmd","handedness":"left","up_axis":"y","unit":"mmd_unit_8cm","fps":30},
 "timeline":{"fps":30,"start":0,"end":30,"frames":31},
 "physics":{"profile_name":"stable","profile_version":1,"profile_sha256":"c2731818…","substeps":2,"gravity":[0,-98,0]},
 "inputs":[{"role":"model","path":"../../../assets/fixtures/single-body-drop.pmx",…},
           {"role":"motion","path":"../../../assets/fixtures/single-body-drop.vmd",…}],
 "outputs":[{"role":"baked_motion","path":"bake/single-body-drop_baked.vmd",…},
            {"role":"mesh_abc","path":"mesh.abc",…}],
 "operators":[{"name":"bake","params":{…}},{"name":"export_abc","params":{…}}]}
```

`report --verify` 的实测：在空目录 `build/t08b-probe/elsewhere` 里跑 `report --verify ../e2e/manifest.json` →
`{"mode":"verify","ok":true,"entries_checked":4,"entries_failed":0}` rc=0；再往那个 cwd 里放一个同名诱饵
`bake/single-body-drop_baked.vmd`（内容不同）仍然 rc=0 —— 核的是 manifest 旁边那一份。

反例（都在 `tests/test_08_e2e.py` 里）：上游 physics 段矛盾 → `disagree on physics.profile_sha256`；上游记录的 sha
与磁盘不符 → `does not match the bytes on disk`；上游指着一个不存在的文件 → `cannot re-hash inputs entry`。三条都
rc=1 且**不留下**半截 manifest。合成还是确定的：同一组上游连合成两次逐位相同。

#### 2) H1 稳定性统计（ADR-0001 的硬门槛）：能从产物重算，不是人工看数

`report --artifacts <manifest.json|dir> --output <report.json>`（plan §5 的入口）从 manifest 指到的产物重算：
模型 PMX + bake 出来的 VMD，用票 04 的求值器 + **空物理**重放（bake 的契约就是产物是纯 FK），不读 profile、
不复跑物理、不看日志。等价来源：`--samples <dump_bones.jsonl>`（票 09 消费的同一格式）。

七条判据（观测值 / 阈值 / 规则全部进报告，阈值都可用命令行覆盖，于是每条都能被反证）：

| 判据 | 量什么 | 默认阈值 | 实测（single-body-drop + 自己的动作，frames 0..30，stable/2 子步） |
|---|---|---|---|
| `finite_samples` | 世界矩阵里 NaN/Inf 的分量个数 | 0 | **0** → PASS |
| `displacement_bounded` | max \|p(f)-p(首帧)\| | 4 x 模型尺度 + 1 = 5 | **1.92280388** → PASS |
| `velocity_bounded` | max 相邻帧位移 x fps | \|gravity\| = 98（一秒不受阻的自由落体） | **12.5562644** → PASS |
| `energy_bounded` | Σ 0.5 m \|v-v_rig\|²（质量取自 PMX） | 0.5 x 总质量 x 速度上界² = 4802 | **74.8172607**（末段 0.00548936334）→ PASS |
| `final_velocity_converged` | 末段 25% 帧的最大速度（**相对根骨**） | 0.5 | **0.10477942**（末段绝对峰值 1.6820947）→ PASS |
| `penetration_bounded` | 碰撞刚体对的最深穿透 | 1.0 MMD 单位（≈8 cm） | **0.178900912**（帧 4，落地那一帧）→ PASS |
| `penetration_not_persistent` | 同一对刚体连续「深于容差」的最长帧数 | 容差 0.05、上限 10 帧 | **3 帧** → PASS |

穿透怎么算（可独立复算）：bake 的产物是纯 FK，所以刚体世界变换可以从骨骼世界矩阵反推
（`body = bone_world * offset`，offset 与 `physics_stepper_impl.cpp` 建世界时同一个定义），把每个刚体按
碰撞组/掩码（`1 << group`, `mask`，同 stepper）放进一个**只做碰撞检测**的 `btCollisionWorld`，逐帧
`performDiscreteCollisionDetection()`，读 manifold 点的负距离 —— 用 Bullet 自己的窄相，不是我们另写一套几何。

**独立对账（写进用例）**：用 `dump_bones` 重放同一份 VMD，几何手算「球心 y - 地面骨 y - 0.2」的最大值 = 0.1789，
与报告里的 0.178900912 在 1e-3 内一致。另一条对账：同一份逐帧世界矩阵从 VMD 重放与从 JSONL 读进来，
统计量一致（1e-5）。

「真的会停」的数字：**静置姿态**（不带动作）烘出来的那份，末段速度 **2.91185941e-05** 且绝对=相对（整机没动）——
与票 05 自己那条 `test_sphere_rests_exactly_at_half_height` 的结论一致。带动作时整机被 root 骨平移（−1 y / +0.5 z），
末段**绝对**速度 1.6820947 是整机在动、不是物理没收敛，所以判定用相对根骨的速度（0.10477942）；绝对口径照样报出来，
`--absolute-speed 1` 会把这一条判成 FAIL —— 这个参考系在做实事，不是摆设。

每条判据都能单独变红（`tests/test_08_h1.py` 的六个反例，全部实测 rc=1）：`--converge-limit 0.01` →
`final_velocity_converged FAIL`；`--absolute-speed 1` → 同一条 FAIL（1.6820947）；`--velocity-limit 1` →
`velocity_bounded`（+`energy_bounded`）；`--displacement-limit 0.5` → `displacement_bounded`；`--penetration-limit 0.01` →
`penetration_bounded`；`--penetration-tolerance 0.001 --persistent-frames 2` → `penetration_not_persistent`（实测 12 帧）。
非有限值的反例：把 dump_bones 的 JSONL 里一个分量写成 `1e39`（double 合法、落进引擎的 float32 就是 Inf）→
`non_finite_components >= 1`、`finite_samples` FAIL、rc=1，并且报告把 `stats_usable` 标成 false（非有限平移按 0
记账只为让报告可读，绝不假装统计量还算得准）；同一份 JSONL 不改就 PASS。

#### 3) h2.json 接进报告：未执行是**默认且机器可断言**的状态

`h2.h` / `h2.cpp` 读票 09 的 `h2.json`（接口见 `assets/oracle/README.md` 的 t09a4）。判定是悲观的：
文件不存在 / 读不了 / JSON 不合法 / schema 不是 `mmdm.h2/1` / `h2_executed` 不是 `true` / `summary.verdict`
不是 PASS|FAIL —— **全部 NOT_EXECUTED**；`executed=false` 时 verdict 永远写 `NOT_EXECUTED`，「未执行」不可能被
渲染成 pass。默认路径就是它（本环境采集不了真实 MMD 数据：MMDBridge 是 MMD 的 D3D9 GUI 插件，只在「渲染到 AVI」
期间被调用）。

机器可见证据（默认路径，h2.json 不存在）：

```
report --artifacts <manifest> --format json  的 h2 段：
{"schema":"mmdm.h2/1","status":"NOT_EXECUTED","verdict":"NOT_EXECUTED","executed":false,
 "path":"<manifest 目录>/h2.json",
 "reason":"oracle data was never collected, so the H2 comparison against real MikuMikuDance has not been executed …",
 "detail":"h2.json does not exist at … (nor next to the current working directory)",
 "synthetic":false,"summary":{"criteria_total":0,"passed":0,"failed":0,"not_executed":0},"criteria":[]}

文本模式：
[WARN] H2: not executed -- oracle data was never collected …
[INFO] H2 status NOT_EXECUTED (executed=false, summary.verdict=NOT_EXECUTED): this is the honest default and it is never rendered as pass
```

**负对照（票面要求）**：手工塞一份 `h2_executed=true` / `summary.verdict=FAIL` 的 h2.json → 报告立刻变成
`EXECUTED`/`FAIL` 并列出 `ratio`/`thresholds`；把文件删掉 → 立刻回到 `NOT_EXECUTED`。真通路也跑了两条：用票 09 的
比较器在缺 oracle 时写的 h2.json（rc=3）→ 报告 NOT_EXECUTED；自比那一份（rc=0/PASS、`provenance.synthetic=true`）→
报告 EXECUTED/PASS 并给出「这是合成对照、不是真实 MMD 数据」的警告。

最要紧的一条反例：一份自称 `summary.verdict=PASS`、`criteria` 三条全 PASS、但 `h2_executed=false` 的文件，报告仍然
是 NOT_EXECUTED，而且 `h2.criteria` 是空的（未执行不许带出任何判据）。另外，已执行时的文本里**不出现**
`not executed` / `NOT_EXECUTED` 字样（判据里没有数据的条数写成 `criteria without data`），于是「报告里有没有未执行」
本身就是一个可 grep 的信号。

H2 的 PASS/FAIL **不影响退出码**（rc 只由 H1 决定）：票 09 明说 rc=3 不是错误，H1 才是硬门槛。

#### 4) 测试

新增 `tests/test_08_e2e.py`（14）、`tests/test_08_h1.py`（17）、`tests/test_08_h2.py`（16）= 47 个用例，
连同 t08a 的 29 个，本票一共产出 76 个用例。实测：

- 作者树：`cmd /c tools\test.bat` → `Ran 280 tests` / `OK` / `[OK] 280 个用例全部通过` / `[OK] tests`
  （集成分支既有 233 + t08b1 13 + t08b2 17 + t08b3 17）。
- 从版本库 checkout 出来的树（plan §7）：`git worktree add --detach .dsh/wt/checkout-t08b 0e7d989` → 在该树里
  `cmd /c tools\test.bat` → `Ran 280 tests in 60.818s` / `OK` / `[OK] 280 个用例全部通过` / `[OK] tests`。
  同一个 worktree 再 `git checkout 541659d`（本票最后一个提交 = 本记录）后重跑 → `Ran 280 tests in 58.793s` / `OK` /
  `[OK] 280 个用例全部通过` / `[OK] tests`（541659d 只改本票文件，所以这一遍等价于在最终 HEAD 上复跑）。
- 同一棵 checkout 树上复跑验收驱动：`tools/verify_manifest_e2e.py` rc=0，`sections_missing=[]`、
  `absolute_paths=[]`、`unresolved_from_manifest_dir=[]`、`h1_verdict=PASS`、`h2_status=h2_verdict=NOT_EXECUTED`；
  合成的 manifest `manifest_sha256=db96faf7b88fea0c0f37a04d3d0a79b78e6af508f0d05d782c02266dc23d8307`（与作者树的
  `adedc594…` 不同：驱动传的是**绝对** fixture 路径，两个 worktree 的路径不同 —— 内容口径相同，路径天然不同）；
  在 `build/elsewhere`（空目录）里 `report --verify ../test-tmp/t08-e2e/manifest.json` → `ok=true, entries_checked=4,
  entries_failed=0` rc=0。
- **跨树确定性**：checkout 树里 H1 的 13 个统计量与作者树**逐位相同**（`max_speed=12.5562644`、
  `max_penetration_depth=0.178900912`、`final_segment_max_speed=0.10477942` …）。

#### 与本段相关的实现选择（偏离 / 需要 tech lead 知道）

1. **H2 PASS/FAIL 不改退出码**（rc 只由 H1 决定，见上）。如果希望 CI 对 H2 FAIL 也红，需要加一个开关。
2. **末段收敛默认用「相对根骨」的速度**：带动作的落体样机整机在动（root 骨平移 −1 y / +0.5 z），
   绝对末段速度 1.68 属于整机运动而不是物理不收敛。绝对口径仍然报出来，且 `--absolute-speed 1` 可以要求按绝对
   口径判定（那条会 FAIL）。这是我为了「真的会停」这句话能同时覆盖静置与带动作两种情形做的选择；如果 tech lead
   认为应当只认绝对口径，改一行默认值即可。
3. **阈值是从物理量推出来的、不是凑的**：速度上界 = 一秒不受阻的自由落体（|gravity|）；位移上界 = 4 x 模型尺度 + 1；
   能量上界 = 0.5 x 总质量 x 速度上界²；穿透「算作穿透」的容差 0.05（静止接触的稳态浅穿透不算持续穿透，
   实测静止时球正好停在 y=0.20000）。每个数字都在报告里。
4. `src/report/CMakeLists.txt` 除 `mmdm_core/mmdm_io/bullet276` 外又链了 `mmdm_eval`：H1 的重算与产出走同一条
   求值路径（否则就是「用另一套算法验证自己」）。
5. plan §5 的 `report --artifacts/--output` 是入口；t08a 的 `--manifest/--verify/--write-manifest` 与本段的
   `--compose` 是同一算子的其它模式（参数入口是本票的实现细节，算子名与两个主参数与 plan 一致）。
6. `tools/verify_manifest_e2e.py` 是本票新增的驱动脚本（票面授权 `tools/verify_manifest*.py`）；它跑的是**真**
   bake + export_abc，不依赖 Blender。

#### 没有硬证据的部分（如实列出）

- **真实 MMD 的 H2 数据仍然没有**（本环境不可能采集）。报告里的 H2 通路是用票 09 的合成对照与手工 h2.json
  验的：能证明「接口接通、状态诚实、未执行不可能变成 pass」，**不能**证明「我们的物理像 MMD」。
- H1 的**绝对**末段收敛在带动作的落体样机上不成立（1.6820947），只有相对根骨成立（0.10477942）；静置姿态那一份
  两者都 ≈ 0。这条差异是样机/动作的性质（整机被平移），不是物理缺陷，但我没有去改样机或动作（不在本票范围）。
- 穿透深度是**从骨骼世界矩阵反推刚体**再交给 Bullet 窄相算的，前提是「产物是纯 FK」这条 bake 契约（bake 自己
  的自洽重放 max |dpos| = 2.98e-08 支持它）。它没有和「物理世界里 Bullet 真实的 manifold」逐帧对过账。
- 落地那一帧有 0.1789 的瞬时深穿透（12.56 单位/秒撞上 2 子步）——有界且不持续（3 帧），但如果将来要收紧
  `penetration_limit`，这个数字就是抗性来源。
- 无头 Blender 往返（票 06/07 的 `tools/blender_*`）本段没有复跑。
- 确定性比较器 `tools/check_determinism.py` 本段没有对 compose 产物再跑一遍（有 `test_compose_is_deterministic`
  这条逐位相同的用例兜着）。
### t08b 补记（tech lead 对 t08b 的三条裁决 + `--require-h2` 补丁）

裁决与落地（分支 `t08-report`，提交 `d7c118b` = 裁决 1、`a91ad21` = 裁决 2 + 本补记）：

1. **裁决 1（相对根骨 vs 绝对速度：保持默认，但理由要写在用户可见的文本里）→ 已落地（`d7c118b`）**：
   `report --artifacts` 的文本输出在统计行之后**一定**打印一段 `H1 frame of reference`，内容为：
   末段收敛判的是「每根骨相对根骨 `全ての親` 的速度（rig-relative）」，理由是 ADR-0001 的 H1 判的是**仿真**
   是否稳定、而动作把整机整体平移不是不稳定（绝对口径量到的正是那个平移）；同一段里把绝对峰值
   `1.6820947 mmd units/s` 照样报出来，并说明 `--absolute-speed 1` 可以切成绝对口径。切到绝对口径、
   或模型没有父骨时，这段文字如实改写。JSON 里也有 `h1.rig_relative` / `h1.rig_bone`。
   用例：`test_text_mode_explains_the_frame_of_reference`（断言文本含 ADR-0001 的理由、绝对峰值与开关说明；
   切绝对口径后该条判据 FAIL 且 rc=1）。

2. **裁决 2（H2 不改退出码，但要加开关）→ 已落地（`--require-h2`）**：
   * 默认行为不变：rc 只由 H1 决定（ADR-0001：H1 硬、H2 松）；
   * `--require-h2 1`：**H2 的 FAIL 与 NOT_EXECUTED 都把 rc 打非零**（NOT_EXECUTED 必须挡 —— 「没执行」
     最容易被误当成「没问题」）；
   * 报告 JSON 记下策略：`"require_h2":true|false` + `"exit_code_policy":"h1 only (…)"|"h1 and h2 (--require-h2)"`，
     且 `"ok"` 是最终退出码口径 —— 读的人能分辨「rc=0 是因为没问题」还是「因为没开开关」；
   * 文本模式打印 `exit code policy: …`，被挡下时 stdout/stderr 都有明确的 `[FAIL] --require-h2 is on and H2 is …` 行。
   用例（`tests/test_08_h2.py::H2ExitCodePolicyTest`，7 条，两个方向都有能失败的）：H2 FAIL 不带开关 → rc 0；
   H2 FAIL 带开关 → rc 1；NOT_EXECUTED 带开关 → rc 1；H2 PASS 带开关 → rc 0；`--require-h2 0` 与默认等价；
   `--require-h2 maybe` → rc 1（参数错）；H1 FAIL 不带开关 → rc 1。
   端到端：`tools/verify_manifest_e2e.py` 多跑一步 `report --require-h2 1` 并**期望 rc=1**（默认没有 h2.json），
   摘要里 `require_h2_gate_rc=1`、`require_h2_in_report=false`、`exit_code_policy` 带 `h1 only`。

3. **裁决 3（落地帧 0.1789 的瞬时深穿透：接受）→ 保留为已知特征**：本票的 H1 实测里
   `max_penetration=0.178900912`（帧 4，12.56 单位/秒撞地 + 2 子步），有界、不持续（3 帧，阈值 10），
   阈值 1 内。**将来收紧 `penetration_limit` 时，这个数字就是抗性来源** —— 这句话保留在这里，别删。

补丁后的实测：`tests/test_08_h2.py` 23 个用例、`tests/test_08_h1.py` 18 个、`test_08_*.py` 共 84 个全绿；作者树
`cmd /c tools\test.bat` → `Ran 288 tests in 59.232s` / `OK` / `[OK] 288 个用例全部通过`（集成分支 280 + 本补丁 8：
H1 文本参考系 1 条 + `--require-h2` 7 条）；checkout 树的结果见下一条补记。
补丁后的 checkout 树复跑（`git worktree add --detach .dsh/wt/checkout-t08b`，`git checkout da81721`）：

- `cmd /c tools\test.bat` → `Ran 288 tests in 56.705s` / `OK` / `[OK] 288 个用例全部通过` / `[OK] tests`。
- `tools/verify_manifest_e2e.py` rc=0，摘要：`h1_verdict=PASS`、`h2_status=h2_verdict=NOT_EXECUTED`、
  `require_h2_gate_rc=1`、`require_h2_gate_ok=true`、`require_h2_in_report=false`、
  `exit_code_policy="h1 only (…; pass --require-h2 1 to also gate on it)"`、`manifest_sha256=db96faf7…`；
  七个步骤的 rc = `[('bake',0),('export_abc',0),('compose',0),('verify_from_other_cwd',0),
  ('verify_absolute_from_empty_cwd',0),('report_artifacts',0),('report_require_h2',1)]` —— 最后那一步 1 就是
  `--require-h2` 把默认的 NOT_EXECUTED 挡下来的证据。
### t08c（票 02 样机返工后的重新标定：4 条红，逐条按 (a)/(b) 处置）

**先拿定稿样机**：`git merge impl/cli-bake-pipeline`（`45e284a`，含 t02b 返工与 `f9934b4` 的措辞修正）→
合并提交 `facd6fa`。核对：`assets/fixtures/manifest.json` 的 sha256 =
`76d73a344c6141e2ca43b52b6893f721fbe65330a2ddf3e0fbff4def70158f32`（= tech lead 给的定稿值），
`single-body-drop.pmx` 的 purpose 已是「地面刚体（模式 0，随根骨刚性平移、在**骨架参照系**内静止）」
（不是旧的「静态地面」）。**下面所有数字都是在合并后的树上重新量的**（在 t02b 分支样机上标过的数字作废，
重测结果与票 02 的实测一致）。

提交：`34b252a`（代码 + 4 条用例 + 参考系记账）、`08d6af4`（本记录）。

定稿样机上的实测（`bake 0..30` + `report`，7/7 PASS）：末段相对速度 **0.000723282785**（阈值 0.5）、
绝对末段峰值 **0.701074007**、max_speed **8.97344023**（阈值 98）、max_displacement **0.699999988**（阈值 5）、
落地穿透 **0.0251668841**（帧 3）、最长连续穿透 **0 帧**（默认容差 0.05）/ **2 帧**（容差 0.001）、
静置姿态对照 **1.85326513e-05**。

**1. `test_08_h1.H1ThresholdControlsTest.test_converge_limit` —— (a)，因票 02 的 ①**（地面不再被冻住 +
动作改成整机竖直纯平移 +0.7）：旧反例 `--converge-limit 0.01` 是被**样机缺陷撑大**的（修前末段相对速度
18.8965），修后 7.23282785e-04 判不红。**没有只把上界放松**：改成双向锚定 —— 同一个 limit `0.6`（夹在
7.2e-04 与 0.701 之间）下**相对口径必须 PASS、绝对口径必须 FAIL**；再加 `--converge-limit 0.0001`
（< 观测值）证明相对口径下这条也仍然会红。原因写在用例 docstring 里。

**2. `test_08_h1.H1ThresholdControlsTest.test_persistent_penetration` —— (a)，同一项 ①**（平台迎上来、
相对冲击变软：0.1789 → 0.0251668841，最长连续 3 → 2 帧）。**换成一对照的不变量**（不是把上界放松）：
默认容差 0.05 > 最深穿透 ⇒ 计数必须**恰好 0**；容差 0.001 < 最深穿透 ⇒ 计数必须**数得出来**（实测 2）；
再注入限位 1 帧 ⇒ 必须红。

**3. `test_08_h1.H1FromProductsTest.test_text_mode_explains_the_frame_of_reference` —— (a)，同一项 ①**
（绝对末段峰值 1.6820947 → 0.701074007）。**没有换数字**：改成「**文本里出现的绝对峰值 == 同一份报告
JSON 里的 `final_segment_peak_absolute_speed`**」（正则取数再比），并断言两个口径夹住阈值
（相对 < 0.5 < 绝对）；绝对口径下判定用的数必须**就是**那个峰值。写死数字的文本断言 = 每次样机/参数
变动一颗雷，这颗雷已经拔掉。

**4. `test_08_h2.H2ExitCodePolicyTest.test_h1_fail_still_fails_without_the_switch` —— (b)**：它需要一个
「H1 判 FAIL」的场景，而旧场景（`--converge-limit 0.01`）因 ① 不再成立。改成**注入式**：人工把一份
`dump_bones` 样本 JSONL 的**帧 5 平移 +50 单位**，用 `--samples` 喂进去 ⇒ `displacement_bounded`（上限 5）
与 `velocity_bounded`（50·30 = 1500 > 98）**确定性**变红，与样机当前长什么样**无关**（不再依赖
「某个样机天然会 FAIL」）。

**5. 记账（tech lead 裁定）：参考系的数学事实**写进了两处 —— 判据 `rule` 文本（该条 FAIL 时打印）与一条
**始终打印且进 JSON** 的 note：`relative = |(p[f-1]-p[f]) + (root[f]-root[f-1])| · fps`，世界里**绝对静止**
的刚体其相对速度**恰好等于**根骨速度 ⇒「世界里地面绝对静止」与「相对末段 < 门槛且绝对峰值 > 门槛」
**不可能同时成立**，整机必须一起平移；**想验「世界静止」就不能用相对口径**。用例
`test_the_rig_relative_arithmetic_fact_is_recorded` 把这条钉住（JSON 的 `h1.notes` 与文本都要有）。
（定稿样机自己的 `notes` 里也有这条口径说明，两边一致。）

**没动别人的测试**：合并后全量仍有 9 条红，全部属于票 05/06/07，正是票 02 清单里的第 1-5、8-11 条：
`test_05_physics.ChainHangTest`（3 条）、`test_05_physics.CollisionAcrossInstancesTest`（2 条）、
`test_05_physics.PendulumTest`（1 条）、`test_05_profile.SubstepsTest`（1 条）、`test_06_bake.TestBakeOutputs`（1 条）、
`test_07_export_abc.ExportAbcFixtureTest`（1 条）。按分派纪律我没有改它们。

**本票的实测**：`test_08_*.py` **85 个用例全绿**（`Ran 85 tests in 12.787s` / `OK`）；
作者树全量 `cmd /c tools\test.bat` → `Ran 310 tests` / 9 failures（就是上面那 9 条，与本票无关）。
**从版本库 checkout 的树复跑**（`.dsh/wt/checkout-t08b`，`git checkout 08d6af4`）：`cmd /c tools\test.bat` →
`Ran 310 tests` / 9 failures —— 失败清单与作者树**逐条相同**（全是票 05/06/07 的那 9 条），
`test_08_*` 在 checkout 树上同样一条红都没有（85 个全绿）。
### t08d（A1 适用域模式 + A2「21 帧穿透」查清：假设被否）

**先合并**：`git merge impl/cli-bake-pipeline`（`5c28264`，含 plan §19 与定稿样机）。
提交：`0c6ccb4`（代码 + 用例）、`<t08d2>`（本记录 + checkout 复跑）。

#### A1：`--h1-mode stability|replay`（默认 stability，既有数字一个不动）

- `replay`：`final_velocity_converged` 与 `penetration_not_persistent` 这两条**物理稳定性**判据**不参与判定**，
  但**如实列出**：JSON 里 `h1.mode`、每条 `verdict = NOT_APPLICABLE` + `applicable = false` + `excluded_reason`
  （观测值/阈值/单位/rule 全部照旧保留）；文本里 `[----] H1 criterion <id>: NOT_APPLICABLE (observed X vs limit Y)`
  加一行 `H1 mode: replay -- ...`、一行 `not judged in this mode: <理由>`，总结行变成
  `[OK] H1 PASS (5 of 5 judged criteria pass, 2 not judged in mode 'replay')`。
- **绝不显示成 PASS**：那两条的 verdict 只有 `NOT_APPLICABLE`（既不 PASS 也不 FAIL），文本里也不出现
  `H1 criterion <id>: PASS|FAIL`（用例 `test_text_mode_marks_the_excluded_criteria` 钉住）。
- **阈值一个没放宽**（双向用例，`tests/test_08_h1.py::H1ModeTest`）：
  * 同一份数据（注入「动画不会停」的样本：`落下物` 每帧 +0.05·f 竖直漂移 ⇒ 末段相对 ~1.5）：`stability` → rc 1 /
    FAIL；`replay` → rc 0 / PASS；
  * 再注入超阈值（帧 5 平移 +50）→ `replay` 也 rc 1（`displacement_bounded` + `velocity_bounded` FAIL）；
  * `--velocity-limit 1` 在 `replay` 下照样红（不是「replay 就全放过」）；
  * 默认 == `--h1-mode stability`（两份 JSON 逐字段相同）。
- **旗舰路径实测**（`那份第三方模型见证` + `那份第三方动作见证`，（帧域按政策移除），stable/2，本机 `.dsh/ground`）：
  * `stability`：**FAIL** —— `final_velocity_converged 37.3882051`（限 0.5，worst `右足首` @ frame 9）、
    `penetration_not_persistent 21`（限 10），其余 5 条 PASS；与 plan §19 的表**逐位相同**；
  * `replay`：**PASS**（5/5 判定），那两条 `NOT_APPLICABLE` 且观测值 37.3882051 / 21 仍列出。
  真实资产不在仓库里，所以用例用票 06 的 `find_sample_asset` 约定往上找 `.dsh/ground`，找不到就 skip。
#### A2：21 帧穿透**先查清再定性** —— 假设被否：**不是**零厚度形状造成的

新增诊断（都在报告里，机器可读）：`h1.penetration_pairs[]`（`a`/`b`/`max_depth`/`worst_frame`/`max_run`/
`run_first_frame`/`run_last_frame`/`degenerate`/`degenerate_reasons`/`frames_over_tolerance`）、
`h1.degenerate_shapes[]`、`stats.degenerate_body_count`、`stats.max_persistent_penetration_frames_non_degenerate`；
文本里对 >=2 帧的刚体对逐行列出（含 `[DEGENERATE shape: ...]` 标注）。实测明细（stability，容差 0.05）：

| 刚体对 | 最长连续帧 | 帧区间 | 最深（该对最坏帧） | 涉及退化形状 |
|---|---|---|---|---|
| `下半身 <-> L_belt_0_1` | **21** | 0..20 | 0.469303727（帧 1） | 否 |
| `带避 <-> L_belt_1_1` | **21** | 0..20 | 0.290035337（帧 10） | 否 |
| `下半身 <-> L_belt_1_1` | 20 | 1..20 | 0.502449214（帧 8） | 否 |
| `带避 <-> L_belt_2_1` | 20 | 1..20 | 0.475602061（帧 7） | 否 |
| `下半身 <-> R_belt_1_1` | 12 | 0..11 | 0.292856932（帧 0） | 否 |
| `右足2 <-> R_belt_4_1` | 10 | 0..9 | **0.813557267**（帧 5） | 否 |
| `左脹脛 <-> R_sway_6_0` | 1 | 13 | 0.2426 | **是**（零厚度盒） |
| `左脛 <-> R_sway_6_0` | 1 | 13 | 0.1009 | **是** |

- 那份第三方模型见证 的 **（数量按政策移除）** `R_sway_4_（数字按政策移除）_（数字按政策移除）_（数字按政策移除）_0` 确认是零厚度盒（`box half extent z == 0`），
  但**涉及它们的对最长只有 1 帧**；非退化口径 21 == 全口径 21 ⇒ **21 帧与退化形状无关**。
- 定性：这是真实模型里**身体 <-> 腰带/挂件**的构造性重叠（MMD 模型出厂就把腰带碰撞盒压在身体上），在
  **纯 FK 重放**里没有任何东西把它们推开 —— 它落在 A1 的 `replay` 适用域里（`excluded_reason` 里举的正是这个
  例子），**不是**物理缺陷。**因此没有给退化形状开口子**：判据口径一个字没改，非退化计数只是并列报出的
  诊断量（21 == 21），**也没有放宽任何阈值**。
- `penetration_not_persistent` 的 `rule` 里写清三件事：退化（零厚度）形状**按构造必然重叠**、**仍然计入本
  判据**、但被单独点名（`stats.degenerate_body_count` / `degenerate_shapes` / `penetration_pairs[].degenerate`）
  以便分辨「退化形状的持续」与「真实身体/挂件重叠的持续」；并写下旗舰路径的实测结论。
- 用例：`test_the_21_frame_run_is_named_and_is_not_a_degenerate_shape`（真实数据，skip-guarded：钉住 21 帧那一对、
  7 根退化形状、退化对最长 < 21、非退化口径 == 全口径）、`test_degenerate_shapes_are_counted_and_named`
  （落体样机无退化形状 ⇒ 0，两个口径相同）。

#### 参考系算术事实（跨票口径一致）

「世界里绝对静止的刚体其相对速度恰好等于根骨速度 ⇒『世界静止的地面』与『相对 < 门槛且绝对峰值 > 门槛』不可能
共存」这条现在同时在**三处**、措辞一致：判据 `rule` 文本、**始终打印且进 JSON** 的 `h1.notes`、票 02 样机的
`purpose`/`notes`（`assets/fixtures/manifest.json`）。`--h1-mode replay` 的文本里也照旧打印参考系那一段。

#### 实测

- `tests/test_08_*.py`：**93 个全绿**（含 skip-guarded 的真实数据用例，本机有数据所以真跑了）。
- 作者树 `cmd /c tools\test.bat` → `Ran 318 tests in 69.196s` / `OK` / `[OK] 318 个用例全部通过`。
- checkout 树（`.dsh/wt/checkout-t08b` @`0c6ccb4`）复跑：`cmd /c tools\test.bat` → `Ran 318 tests in 67.899s` /
  `OK` / `[OK] 318 个用例全部通过` / `[OK] tests`。

### reanchor-after-t18：H1 旗舰路径重锚（2026-09-28）

**红的用例**：`tests/test_08_h1.py::H1RealMotionModeTest::test_the_21_frame_run_is_named_and_is_not_a_degenerate_shape`
（红在 `longest["a"] == "下半身"`），属于 **(a) 旧数字过期**：票 18 改了求值语义 ⇒ 重放轨迹变了。

| 量 | 票 18 之前（t08d 的 A2 表） | 票 18 之后（实测） |
|---|---|---|
| 21 帧那一对 | `下半身 <-> L_belt_0_1` **21 帧**，且 `带避 <-> L_belt_1_1` **也 21 帧（并列）** | `带避 <-> L_belt_1_1` **21 帧（唯一）**；`下半身 <-> L_belt_0_1` 降到 **15 帧** |
| 该对的 max_depth | 0.290035337（帧 10） | 0.28993395（帧 2） |
| 退化形状 | 7 根零厚度方块，涉及它们的对最长 3 帧 | 同（最长 3 帧 << 21） |
| 非退化口径 | 21 == 全口径 21 | 同 |

* **21 帧这个数一个没动**：变的只是"被点名的那一对"。
* 顺手补了一条**不变量**：`max_run` 的**第一名必须唯一**。旧表里两对并列 21，`max()` 只是"随手挑一条"
  —— 当时那个名字是**潜伏的假绿**。并列必须红，而不是静默换名字。
* 另加 `run_first_frame/run_last_frame == (0, 20)`（与 `frames_over_tolerance` 两端一致）。
* 同一路径的其它统计量（票 18 之前 → 现在）：max_displacement 7.71 → 7.9484828、
  max_speed 50.68 → 70.6042715、max_kinetic_energy 35477 → 44954.4514、
  final_segment_max_speed 37.39 → 69.6230323、max_penetration_depth 0.8136 → 0.799908459。
  这些数**没有一条被断言钉住**（用例只断言"哪条判据 PASS/FAIL、谁最长、退化形状是谁"），
  所以不构成红；但 **plan §19 里那份表已经过期，需要 owner 更新**（plan 不在本次授权范围内）。

**实测**：`tests/run_all.py --pattern test_08_h1.py`（删掉 `build/test-tmp/t08-h1` 重新烘一遍）→ `Ran 27 tests` / `OK`。

**一条pre-existing 的不确定**：本文件 docstring 写「最长连续穿透 3 -> 2 帧」，当前实测
带动作那一组 `max_persistent_penetration_frames = 0`、静置那一组 `= 3`。我无法判定这句话指的是哪一种口径，
且它不是票 18 造成的（是票 02 返工时的记录），**没有动它**，在此标出来。
