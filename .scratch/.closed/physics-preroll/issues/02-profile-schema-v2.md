# 02: Profile 格式升版 —— 预滚字段与版本

**What to build:** 让物理 Profile 具备"预滚"这个参数，并把这次格式变更做成一次**声明的 breaking change**：参数进 Profile 的字段集（必填，与子步、重力同类），内置默认与仓库里那份 Profile 都补上该字段，格式的 schema 与 version 一并升版，**旧版文件被点名硬拒**（载荷走加载器的相等比较，无迁移逻辑）。这一步的**行为必须完全不变**：仓库里那份 Profile 的新字段取"关闭"值，所以这一票落地后产物字节与所有既有摘要逐位不动。

**Blocked by:** 01（字段的含义与形状由预滚条钉死）

**Status:** done（字段、schema+version 升版、旧版点名拒绝、探针两条通道、判据重锚都落地；**全量档留给 tech lead**，见 Comments）

- [x] 仓库里那份 Profile 带上新字段（值 = 关闭），**产物字节与既有自检摘要逐位不变**（贴改前/改后对照）
- [x] schema 与 version 都升版；旧版 Profile 文件被**点名拒绝**（退出码与消息都点出"这是旧版本、这个构建要新版本"）
- [x] 内置默认的规范文本包含新字段（否则内置来源的指纹不会随它变——这正是我们记账要靠有效值的原因）
- [x] 探针暴露新字段（可与其余参数并列读出）
- [x] 钉住"字段集恰好相等"的那批判据、以及"记录字节与行尾"那条（它记着那份 Profile 的 sha）都重锚到新字段集，并在用例里写明理由
- [ ] 全量档绿（零失败、零跳过）

## Comments

**落地情况：** 代码提交 `1e1ffd5`（字段 / schema+version 升版 / 旧版点名拒绝 / 探针打印行 / 判据重锚），随后同一分支追加一次提交把 `preroll` 加进探针的 JSON `profile` 块、把对应用例的反证扩到两条通道，并写入本文件。**全量档没跑**（tech lead 串行化，避免负载下的假红）：这一条的验收留给他。

### 1. 产物字节与自检摘要（改前 / 改后）

命令（真资产）：

```
build/mmdm.exe bake --model .dsh/tda/miku.pmx --motion .dsh/lamb/lamb-long.vmd \
  --output-dir build/tmp-before|tmp-after2 --start 0 --end 120 --physics on --profile stable --substeps 2
build/mmdm.exe physics_probe --model .dsh/tda/miku.pmx --profile stable --substeps 2 --frames 120 --start 0 --output <dir>/probe.json
```

| 产物 | 改前 | 改后 |
|---|---|---|
| `miku_baked.vmd` | `3a175d0424c778dad0a432128730ca584002e25eb7689219e9890161200846f7` | **同一个** `3a175d04…0846f7`（3040599 字节） |
| `probe.json` | `4cd70689c096b8c6d3e5a1dda187b1f4f1a54222e41a00519e4839eeac32a392` | `e926cb0bedbf8918c931f1016450ee706c3e4200828f1c396cac0b592db652db` |

`probe.json` **必然移动**：它把 `profile.schema` 与 `profile.version` 一起写进了 profile 块，而这一票就是要升这两个。实测差别**只在 profile 块里**（把解析后的 `profile` 去掉，其余部分逐字段相等；改前 3188225 字节、改后 3188268 字节，多出来的 43 字节就是新加的 `preroll` 那一项）。探针的自检摘要行**逐位不变**：

```
[OK] physics_probe: profile=stable frames=120 substeps=2 steps=238 start_frame_skipped=2 bodies=90 joints=69 warnings=0 rest_changed=0
```

唯一移动的"摘要"是 bake 自己那行 `[OK] bake (…, profile 'stable' v2, …)`（原来是 `v1`）：version 升版是这一票要求的，这行跟着走，行里其它字段没动。

### 2. 旧版点名拒绝

```
$ build/mmdm.exe physics_probe --synthetic three-modes --frames 3 --profile <旧版文件>
[FAIL] schema must be "mmdm.physics.profile/2", got "mmdm.physics.profile/1": that is an old profile version and this build wants the new one; an old profile file is refused by name, and there is no migration
[FAIL] profile.preroll is missing: every profile field must be explicit (the loader does not fall back to Bullet's engine defaults)
rc=1
```

schema 的相等比较**从收尾的统一校验挪到了读的阶段**：旧文件同时还缺 `preroll`，而统一校验只在"没有别的错误"时才跑，留在那里的话调用方只会看到"缺字段"，看不到真正的死因（文件是旧版）。没有迁移逻辑。其余几条：缺 `preroll` 对象、缺 `hold_steps`、`blend_steps = -1` 都是 rc=1 且各自点名；`preroll.bogus` 是 `[WARN] … is not a known profile field and is ignored (typo?)` 且仍然 rc=0。

### 3. 内置默认的规范文本包含新字段

用**主检出**那份改前二进制（只读，构建时间 12:48）与改后二进制各烘一次（不给 `--profile`，小样机）：

* 改前 `manifest.physics.profile_sha256 = 09d6a2f89c99050df7cf6a8aa9518951a1acd595a6f1235fb1bc61d29501b04e`
* 改后 `manifest.physics.profile_sha256 = dc41d9e8faaa2fbfa2c392202415016e60d0a72b5d50fcb94de7bc0d90555e5d`

把规范文本按 `%.9g` 的语义重建出来，两份都**逐字节命中**实测值；把新文本里那两行 `preroll.*` 删掉就**不再命中** —— 所以字段确实在文本里，内置来源的指纹现在随它变。

### 4. 探针暴露（两条通道）

```
[INFO] preroll: blend_steps=0 hold_steps=0 (both counted in physics steps; 0 + 0 switches the pre-roll off)
…,"gravity":[0,-98,0],"preroll":{"blend_steps":0,"hold_steps":0},"notes":"具名…
```

用例 `test_the_probe_reads_the_preroll_out_with_the_other_parameters` 钉两条通道：正控是仓库里那份 0/0，反证换成 7 + 3 时**两条通道的数都跟着变**，并逐项点名 profile 块里与它并列的那些键（name / schema / version / origin / named_file / frame_rate / substeps_default / substeps_allowed / gravity / preroll）。

### 5. 判据重锚（理由写进用例）

* `tests/test_05_profile.py`：`test_schema_has_every_field_explicitly`（schema 到 `/2`、顶层 14 键含 `preroll`、`preroll` 的子键恰好两个）、`test_values_are_the_documented_ones`（`0/0` = 关闭，是"逐位不变"的前提）、`test_bad_schema_is_an_error`（新的消息形状）；新增 `ProfileVersionTest`：旧版点名拒绝、`preroll` 对象与两个字段都必填、负步数被拒、探针两条通道读出。
* `tests/test_61_recorded_bytes_eol.py`：新增 `test_vi_the_recorded_profile_carries_the_new_field_set_with_crlf`（理由写在 docstring：字段集长了 ⇒ 被记账的字节换了，行尾规则必须仍然落在它身上，否则 manifest 的 `profile_sha256` 随机器变；含"CRLF 与 LF 的 sha 不同"这条反证）。`tools/check_recorded_bytes_eol.py` 里 `profiles/stable.json` 那条的 `why` 同步写清。
* 与 ticket 03 共用 `tests/test_05_profile.py`：改动都在互不相交的 hunk 里；步数口径的 helper 与那四处步数断言一个字没动。
* 顺带核过、**不需要**重锚的：`tests/test_07_export_abc.py` 的 `profile_sha256` 是从文件本身现算的；`tests/test_08_manifest.py` 手写的那份 manifest 钉的是 **manifest** 的物理字段集，这一票不动 manifest。

### 6. 命令行覆写的交接（ticket 04）

`parse_preroll_override(text, blend_steps, hold_steps, error)` 已放在 `src/physics/physics_profile.h/.cpp`：收 `<blend_steps>,<hold_steps>`，两个十进制非负整数，失败时 `error` 里是整句理由（退出码由调用方决定）。**本票不接线**：没有任何算子调用它；接线、"覆写来源"的记账与那条开关的判据都归 ticket 04。

### 7. 跑了什么

* 窄跑：`test_05_profile.py` 通过 25 / 失败 0 / 跳过 0；`test_61_recorded_bytes_eol.py` 通过 8 / 失败 0 / 跳过 0。
* 碰过的模块：`test_05_physics.py` 30、`test_03_start_frame_semantics.py` 11、`test_29_silent_flags.py` 19、`test_05_instance_transform.py` 18、`test_flag_scope_sinks_into_operators.py` 21、`test_72_joint_limit_guard.py` 8 —— 全部失败 0、跳过 0。
* 快档：`build/test-results/20261002T105854Z-fast-j8.txt` = 通过 1557 / 失败 0 / 出错 0 / 跳过 13。那 13 条全是**便携构建产物不在**这一类前置（`build/portable-build` 缺 `mmdm.exe`/`mmdm_gui.exe`），不是 GUI 跳过：`mmdm_gui.exe` 在场，GUI 模块 rc=0。
* **全量档没跑**（见上）。

