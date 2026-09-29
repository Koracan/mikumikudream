# 票 06/07 端到端验收可行性侦察（Blender 5.2.1 + mmd_tools）

侦察时间：2026-09-28 · 侦察范围：只读测试资产、只写 `.dsh\vendor\`（`.dsh` 已被 `.gitignore:1` 忽略，主仓库工作树未动）
所有脚本与实测产物：`D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\blender-recon\`

## 0. 结论速览

| 问题 | 实测结论 |
|---|---|
| mmd_tools 支持 Blender 5.x 吗 | **支持**。扩版本 **MMD Tools v4.5.14**（extensions.blender.org 上的 `mmd_tools`，`blender_version_min = "4.2.0"`，无上限；上游 README 兼容表写 "Blender 4.2-5.2 → v4.x (latest)"）。在 Blender 5.2.1 LTS 上实测可用 |
| 需要的 Blender 版本 | 4.2 起；本机 5.2.1 LTS（Python 3.13.13）已实测通过 |
| 安装方式 | **只能走扩展（extension）**：`extensions.blender.org` 仓库，落盘到 `%APPDATA%\Blender Foundation\Blender\5.2\extensions\blender_org\mmd_tools`。旧式 `scripts/addons` 在 5.2 已不存在；PyPI 无 mmd_tools（`mmd-tools` / `mmd_tools` 均 404） |
| 模块名 / 算子名 | `import bl_ext.blender_org.mmd_tools`；算子命名空间仍是 `bpy.ops.mmd_tools.*`（`import_model` / `import_vmd` / `export_vmd` / `export_pmx` …） |
| 后台模式能 import 吗 | 能。`--background` 且用户偏好里扩展已启用时自动可用；`--factory-startup` 下模块可 import 但算子**未注册**，需 `bpy.ops.preferences.addon_enable(module="bl_ext.blender_org.mmd_tools")` |
| 后台模式能导入 PMX 吗 | 能。`那份第三方模型见证` → （数量按政策移除）骨骼、mesh+morphs，用时 **2.（数量按政策移除）** |
| 后台模式能应用 VMD 吗 | 能。`那份第三方动作见证` → action `那份第三方动作见证_bone`（（数字按政策移除） fcurve / （数量按政策移除） / 帧 （帧域按政策移除）），用时 **0.7–0.（数量按政策移除）**；`那份第三方烘焙见证`（逐帧稠密）→ （数量按政策移除） / 用时 **16.（数量按政策移除）** |
| 逐帧世界矩阵导出 | 能。519 帧 × 294 骨骼全量导出 **14.9 s**（含导入），JSONL 29 MB，附逐帧 sha256 digest |
| 可复现性 | 两次独立运行 120/120 帧 digest 完全一致（确定性 OK）；但**跨配置比对不能用 digest 相等**，要用容差比较（§4.4） |
| `bpy.ops.wm.alembic_import`（票 07） | **可用**，`--background` 下 export→import 往返实测通过（注意 5.2 删掉了 `apply_modifiers` / `always_add_cache` 两个参数名） |

**没有卡死项**：票 06/07 的「Blender + mmd_tools 作为参照侧」这条路是通的。真正需要提前处理的只有 3 类语义差异（见 §6）。

---

## 1. 环境事实（实测）

```cmd
> "D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe" --version
Blender 5.2.1 LTS
        build date: 2026-08-25
        build commit: 9e2066aef7ef
        build branch: blender-v5.2-release
        build platform: Windows
        build type: Release
```

后台探针（`probe_env.py`）输出摘录：

```json
{
  "version_string": "5.2.1 LTS",
  "python": "3.13.13",
  "background": true,
  "online_access": false,
  "executable": "D:\\Koracan\\Blender\\Blender\\blender-5.2.1-windows-x64\\blender.exe",
  "repos": [
    {"name": "extensions.blender.org", "module": "blender_org",
     "directory": "C:\\Users\\korac\\AppData\\Roaming\\Blender Foundation\\Blender\\5.2\\extensions\\blender_org",
     "remote_url": "https://extensions.blender.org/api/v1/extensions/"},
    {"name": "User Default", "module": "user_default",
     "directory": "C:\\...\\Blender\\5.2\\extensions\\user_default"},
    {"name": "System", "module": "system",
     "directory": "D:\\Koracan\\Blender\\Blender\\blender-5.2.1-windows-x64\\5.2\\extensions\\system"}
  ],
  "has_alembic_import": true,
  "has_alembic_export": true
}
```

要点：
- `D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\5.2\scripts\addons` **不存在**（`ls` 直接 No such file or directory）；只有 `5.2\scripts\addons_core`（bl_pkg / cycles / io_scene_* / rigify …）与 `5.2\extensions\system`。→ **5.x 只能装扩展，不能像 3.x 那样往 addons 目录丢代码**。
- `online_access` 在 `--background` 下默认 **false**，任何 repo sync / 在线安装前必须先 `bpy.context.preferences.system.use_online_access = True`（`bpy.app.online_access` 是只读的，不能赋值）。

### 1.1 mmd_tools 现状（本机）

```
C:\Users\korac\AppData\Roaming\Blender Foundation\Blender\5.2\extensions\blender_org\mmd_tools\
  blender_manifest.toml   <- id = "mmd_tools", version = "4.5.14", type = "add-on",
                             blender_version_min = "4.2.0",
                             wheels = ["./wheels/opencc_python_reimplemented-0.1.7-py2.py3-none-any.whl"]
```

该目录在侦察开始时**已存在**（扩展 zip 内保留的上游构建时间戳 9/14 15:46），但当时随包 wheel 未安装到位：`import bl_ext.blender_org.mmd_tools` 会在 `operators/model_validation.py:11 from opencc import OpenCC` 处 `ModuleNotFoundError`，而 mmd_tools 的 `auto_load.py` 会 import 全部子模块 ⇒ **整个扩展不可用**。
随后执行了一次幂等的 `repo_sync` + `package_install`（`ensure_mmd_tools.py`，输出 `STATUS Reinstalled "mmd_tools"`，版本仍是 4.5.14，路径未变），wheel 落到：

```
C:\Users\korac\AppData\Roaming\Blender Foundation\Blender\5.2\extensions\.local\lib\python3.13\site-packages\opencc\__init__.py
```

即：**扩展本体 + 随包 wheel 必须成对安装**（Blender 的扩展安装器负责 wheel，手动拷贝目录不会自动装 wheel）。

---

## 2. 安装方式（三种，实测口径）

1. **扩展仓库（唯一受支持，推荐）** —— 已装好。复现命令（headless，幂等）：
   ```cmd
   "D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe" --background --factory-startup ^
     --python "D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\blender-recon\ensure_mmd_tools.py"
   ```
   实测输出：
   ```
   [mmdtools] online_access: True
   [mmdtools] repo_index: 0
   STATUS Refreshing extensions list for "extensions.blender.org"...
   STATUS Reinstalled "mmd_tools"
   [mmdtools] install: {'FINISHED'}
   [mmdtools] IMPORT OK, version = 4.5.14 package = bl_ext.blender_org.mmd_tools
   [mmdtools] opencc OK: C:\...\extensions\.local\lib\python3.13\site-packages\opencc\__init__.py
   [mmdtools] enabled addons contain mmd_tools: ['bl_ext.blender_org.mmd_tools']
   ```
   关键点：`repo_index=1`（User Default，`remote_url=""`）会直接 `FATAL_ERROR remote URL doesn't begin with a known prefix`；必须用 `repo_index=0`（blender_org）或传 `repo_directory`。
   对应 API：`bpy.ops.extensions.repo_sync(repo_index=0)` → `bpy.ops.extensions.package_install(repo_index=0, pkg_id="mmd_tools", enable_on_install=True)` → `bpy.ops.wm.save_userpref()`。
2. **手动 clone 到用户扩展目录**（离线/锁版本时）——可行但**必须自己处理 wheel**：
   把 `mmd_tools\*` 内容（zip 根 = `mmd_tools/` 内容，含 `blender_manifest.toml`）放到
   `C:\Users\korac\AppData\Roaming\Blender Foundation\Blender\5.2\extensions\user_default\mmd_tools\`，
   再把 `wheels\opencc_python_reimplemented-0.1.7-py2.py3-none-any.whl` 解开到
   `...\extensions\.local\lib\python3.13\site-packages\`（或任意在 `sys.path` 上的目录），否则整个扩展 import 失败（§1.1）。源码参考副本已 clone 到 `.dsh\vendor\mmd_tools_src`（17 MB，HEAD `29d1478`，2026-09-02）。
3. **pip / `scripts\addons`**——**不可用**：PyPI 无该包（`https://pypi.org/pypi/mmd-tools/json` = 404，`mmd_tools` 同为 404）；5.2 没有 `scripts\addons` 目录，老式「Install from Disk」路径已废弃。

---

## 3. 后台模式启用状态（决定 CI 用什么命令行）

`check_headless_state.py` 两次运行：

```cmd
A) blender.exe --background --factory-startup --python check_headless_state.py
STATE_JSON {"background": true, "factory_startup": true, "blender": "5.2.1 LTS",
            "extension_enabled": false, "addons_with_mmd": [],
            "import_model_registered": false,
            "import_model_error": "KeyError('get_rna_type(\"MMD_TOOLS_OT_import_model\") not found')",
            "import_name_works": true, "mmd_tools_version": "4.5.14"}

B) blender.exe --background --python check_headless_state.py
STATE_JSON {"background": true, "factory_startup": false, "blender": "5.2.1 LTS",
            "extension_enabled": true, "addons_with_mmd": ["bl_ext.blender_org.mmd_tools"],
            "import_model_registered": true,
            "import_model_props": ["rna_type","filepath","files","directory","filter_glob","types","scale",
              "clean_model","remove_doubles","import_adduv2_as_vertex_colors","fix_bone_order","fix_ik_links",
              "ik_loop_factor","apply_bone_fixed_axis","rename_bones","use_underscore","dictionary",
              "bone_disp_mode","use_mipmap","sph_blend_factor","spa_blend_factor","log_level","save_log"],
            "import_name_works": true, "mmd_tools_version": "4.5.14"}
```

结论/坑：
- `--factory-startup` 下扩展**未启用**，但 `import bl_ext.blender_org.mmd_tools` 仍能成功（扩展目录在 `sys.path` 上）——这会骗过「import 成功就算装好」的检查。**而且 `bpy.ops.mmd_tools.import_model` 这种属性访问不会报错，只有调用时才 `AttributeError: could not be found`**，检测要用 `EXTENSION_MODULE in bpy.context.preferences.addons` 或 `bpy.ops.mmd_tools.import_model.get_rna_type()`。
- 本侦察脚本已做自愈（`dump_bone_world_matrices.py` 里 `ensure_mmd_tools_enabled()`），因此两种命令行都能跑；推荐 CI 用 `--factory-startup + 脚本内 addon_enable`（不依赖用户偏好）。

---

## 4. 票 06 骨架实测：PMX → VMD → 逐帧世界矩阵

脚本：`D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\blender-recon\dump_bone_world_matrices.py`

```cmd
"D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe" --background --factory-startup ^
  --python "D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\blender-recon\dump_bone_world_matrices.py" ^
  -- --pmx "D:\Koracan\source\cpp\mikumikudream\（已移除的本机第三方见证现场）" ^
     --vmd "D:\Koracan\source\cpp\mikumikudream\（已移除的本机第三方见证现场）" ^
     --out "D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\blender-recon\out_full" ^
     --start 1 --end 519
```

输出摘录（`out_full`，实测 wall time `real 0m14.894s`）：

```
[dump] mmd_tools already enabled in this session          (或 addon_enable: {'FINISHED'})
[dump] blender: 5.2.1 LTS mmd_tools: 4.5.14
INFO:root:Update IK of ひざ.L: 40 -> 200
INFO:root:Update IK of 足首.L: 40 -> 200
INFO:root: Finished importing the model in 1.821136 seconds.
Info: Imported MMD model from "D:\...\那份第三方模型见证"
[dump] import_model: {'FINISHED'} types: ['ARMATURE', 'MESH', 'MORPHS'] 2.5s
WARNING:root:WARNING: not found bone HB_0_1 (1 frames)          <- 见 §4.2
Info: Imported VMD: "那份第三方动作见证"
[dump] import_vmd: {'FINISHED'} root: 那份第三方模型见证 armature: 那份第三方模型见证的骨架对象 0.（数量按政策移除）
[dump] bones: 294 frames: 1 -> 519 step 1
[dump] frame 1 digest 27efea50ad617f76
[dump] frame 519 digest 7015af548adbc45c
[dump] total_digest: f5ab785ca2d9b082c1a4a5e952cb6d863cf05206b0016cee8768fa7429ea4400
[dump] wrote: ...\out_full\pose_world_matrices.jsonl        (29,028,046 bytes)
[dump] wrote: ...\out_full\pose_world_summary.json           (81 KB)
```

产物格式（`world = armature_object.matrix_world @ pose_bone.matrix`，与票 06 口径一致）：

```
pose_world_matrices.jsonl   每帧一行：{"frame":1,"armature_matrix_world":[16],"digest":"...",
                                        "bones":[{"n":"センター","j":"センター","m":[16 个 %.6f]}, ...]}
pose_world_summary.json     meta（blender/mmd_tools 版本、fps=30、动作名/fcurve 数/骨骼名表/帧域）
                            + 逐帧 sha256 digest + total_digest（拿来快速比对）
pose_world_matrices.csv     仅 --csv 时输出，frame,bone_index,bone_name,bone_name_j,m00..m33
```

CSV 头两行实样：

```
frame,bone_index,bone_name,bone_name_j,m00,...,m33
0,0,操作中心,操作中心,1.000000,0.000000,0.000000,0.000000,0.000000,0.000000,-1.000000,0.000000,...
0,2,センター,センター,1.000000,0.000000,-0.000000,0.056000,...
```

### 4.1 用了哪些参数（票 06 要照抄的部分）

- `bpy.ops.mmd_tools.import_model(filepath=..., scale=0.08, types={'MESH','ARMATURE','MORPHS'}, clean_model=True)`
  `scale` 默认 **0.08**，模型与动作必须用同一个 scale。
- 动作施加：`import_vmd` 作用在**当前选中的对象**上（选 root 空物体 ⇒ 骨骼+表情；选 armature ⇒ 仅骨骼）。骨架对象名 `那份第三方模型见证的骨架对象`，root 空物体名 `那份第三方模型见证`。
  `bpy.ops.mmd_tools.import_vmd(filepath=..., scale=0.08, margin=0, bone_mapper="PMX", create_new_action=True, update_scene_settings=True, use_nla=False)`
- 逐帧：`scene.frame_set(f)` + `bpy.context.view_layer.update()` 后读 `armature.matrix_world @ pose_bone.matrix`。
- 本脚本不会调 `bpy.ops.wm.read_factory_settings()`（那会重置偏好并把扩展踢掉），改用「手工删对象」清场。

### 4.2 实测到的骨骼映射真相（票 06 必须按这个写比对键）

导入后骨架 **294 根骨**，但：

- `pose_bone.mmd_bone.name_j`（= PMX 日文原名）**非空且唯一的是 251 个**；有 **44 根是 mmd_tools 自己造的 dummy 骨（`name_j == ""`）**，例如 `_dummy_足首D.L`、`_dummy_ひざD.L`。
- **138 根骨的 Blender 骨名 ≠ PMX 原名**（`rename_bones=True` 的 L/R 后缀与英文/日文改造），例如 `足.L ← 左足`、`ひざ.L ← 左ひざ`。
  ⇒ 比对键必须用 `mmd_bone.name_j`，并且**过滤掉 `name_j == ""` 的 dummy 骨**；不要用 Blender 骨名。

测试动作与模型的匹配度（`compare_vmd_pmx_bone_names.py` 纯 Python 解析 VMD）：

```
那份第三方动作见证            : （数量按政策移除）骨骼轨道 / （数字按政策移除） 关键帧 / 帧 （帧域按政策移除）
                    匹配模型骨骼 108 条（1770 帧）· 未匹配 258 条（258 帧，各 1 帧的哑轨道）
                    未匹配例：HB_*, PF_*, QB_*, LS1_*, 左胸先, 右X_*_1, ｳﾝﾏﾂ ...
那份第三方烘焙见证: （数量按政策移除）骨骼轨道 / （数字按政策移除） 关键帧 / 帧 （帧域按政策移除）
                    匹配模型骨骼 239 条（123280 帧）· 未匹配 0 条
```

⇒ **验收首选 `那份第三方烘焙见证`**（（比率数字按政策移除） 命中、逐帧稠密），`那份第三方动作见证` 只覆盖 （数量按政策移除）骨（它显然是给别的模型做的动作），用它比对要显式限定在 （数量按政策移除）交集骨上。
`那份第三方烘焙见证` 实测：action `那份第三方烘焙见证_bone`，（数量按政策移除）骨被动画化，帧域 （帧域按政策移除），导入耗时 **16.（数量按政策移除）**（稠密键）。

### 4.3 确定性 / 物理

- 确定性：同一命令跑第二遍（`out_rerun`，帧 1..120），与 `out_full` 逐帧 digest **120/120 完全一致**（`compare_dumps.py` 输出 `common frames: 120 identical: 120 differing: 0`）。
- 物理：`--physics`（`types` 加 `'PHYSICS'`）导入成功（3.0 s，含刚体/关节），帧 1..3 的骨骼 digest 与不带物理的版本**完全一致**——即「导入刚体」本身不改变姿态求值，除非再跑 `bpy.ops.mmd_tools.ptcache_rigid_body_bake`。建议验收默认关物理，需要物理比对时单独做一个 bake 变体。

### 4.4 帧对齐与"digest 精度"两个坑（验收脚本必须处理）

**(a) mmd_tools 的 VMD 帧 = Blender 帧 + `scene.frame_current`**（源码 `core/vmd/importer.py:501`：`frame = k.frame_number + self.__frame_start + self.__frame_margin`）。
Blender 新场景默认 `frame_current = 1`，所以 `那份第三方动作见证` 的 0..（数量按政策移除）落到 Blender 的 （帧域按政策移除）（实测 action `frame_range = [1, （数字按政策移除）]`）。
两种对齐方式都验证过：

```cmd
:: 默认：blender frame = vmd frame + 1
... dump_bone_world_matrices.py -- --pmx ... --vmd ... --out out_smoke --start 0 --end 3
:: 1:1 对齐：导入前 scene.frame_set(0)
... dump_bone_world_matrices.py -- --pmx ... --vmd ... --out out_align --start 0 --end 4 --align-vmd-frames
```

实测 `out_smoke` 的 frame 1/2 与 `out_align` 的 frame 0/1 digest 完全相同（`smoke f1==align f0: True`、`smoke f2==align f1: True`），action 帧域分别 `[1,519]` / `[0,518]`——即映射就是简单的 ±1，`--align-vmd-frames` 可让 Blender 帧号 = VMD 帧号。
**建议票 06 统一在导入前 `scene.frame_set(0)`（margin=0），比对帧号就是 VMD 帧号，省掉 ±1 的心智负担。**

**(b) 1e-6 级浮点噪声会掀翻 digest**：`out_smoke` f3 与 `out_align` f2 是同一条 VMD 帧，但 294 根骨里有 3 根差了正好 1e-6（`中指１.R`、`WeaponR`、`手捩3.R`，来自 `--precision 6` 的取整边界）：

```
$ python diff_frames.py out_smoke/pose_world_matrices.jsonl out_align/pose_world_matrices.jsonl 3 2
frame A=3 vs B=2 : bones differing: 3 of 294
   中指１.R                    1.0000000000287557e-06
   WeaponR                  1.000000000001e-06
   手捩3.R                    1.000000000001e-06
```

⇒ **验收判定用容差比较**（`compare_pose_jsonl.py`），不要用「digest 相等」当唯一判据；`--precision 6` 只适合"同一条命令重跑"的自洽性检查。实测同源数据在 `--precision 4` 下 `--tol 0` 也完全一致（`bone samples over tol: 0`），容差比较在 `--tol 1e-5` 下 **0/294 骨骼超差**：

```
$ python compare_pose_jsonl.py out_smoke/pose_world_matrices.jsonl out_align/pose_world_matrices.jsonl --shift -1 --tol 1e-5
matched frames: 3 | bone samples over tol: 0
worst deviation: 1.000e-06 on 中指１.R at frames (3, 2)
exit=0
```

---

## 5. 票 07：后台模式 Alembic 实测

`bpy.ops.wm.alembic_export` / `bpy.ops.wm.alembic_import` 都存在（探针 `has_alembic_import: true`），脚本 `alembic_roundtrip.py`：

```cmd
"D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe" --background --factory-startup ^
  --python "...\blender-recon\alembic_roundtrip.py" -- --out "...\blender-recon\out_abc"
```

```
[abc] has alembic_export: True alembic_import: True
[abc] dropping unsupported alembic args: ['apply_modifiers']     <- 5.2 已无此参数
[abc] alembic_export: {'FINISHED'} 0.0s bytes: 6605
[abc] dropping unsupported alembic args: ['always_add_cache']    <- 5.2 已无此参数
[abc] alembic_import: {'FINISHED'} 0.0s
[abc] objects after import: [('Camera','CAMERA'), ('Cube','MESH'), ('Light','EMPTY')]
[abc] frame 0:  {"Cube": [0.0, 0.0, 0.0], ...}
[abc] frame 10: {"Cube": [1.0, 0.0, 0.0], ...}
```

结论：ABC 编解码器在 5.2.1 headless 下完整可用（导出 11 帧动画 6605 bytes，回收后 Cube 的位移动画逐帧正确）。
票 07 注意两点：
1. **参数名变了**：`apply_modifiers`、`always_add_cache` 在 5.2 不存在，硬传会 `TypeError: Converting py args to operator properties:: keyword "..." unrecognized`；写死参数前先按 `get_rna_type().properties` 过滤（`alembic_roundtrip.py` 里的 `supported()` 可复用）。
2. `selected=False` 的导出会把整个场景（含相机/灯）写进 ABC；如果票 07 只关心模型，用 `selected=True` + 选中对象，或 `bpy.data.objects` 白名单。

---

## 6. 卡点/风险清单（都不是"跑不通"，是"比不齐"）

1. **扩展启用状态是最容易踩的坑**：`--factory-startup` 下「import 成功 ≠ 算子可用」，见 §3。脚本已自愈；若换机器/Docker，记得扩展本体 + wheel 都要在。
2. **骨名要用 `mmd_bone.name_j`，且过滤 44 根 `name_j=""` 的 dummy 骨**；不能直接用 Blender 骨名（138 根不一致），也不能假设骨数等于 PMX 骨数（294 vs 251）。
3. **IK 语义不同**：导入日志 `Update IK of ひざ.L: 40 -> 200`——mmd_tools 用 Blender 的 IK 约束重放 MMD IK，迭代次数 = PMX `loopCount` × `ik_loop_factor`（默认 **5**）。上游 README 的 Known Issues 也明确写了「Blender 的 IK 解算器与 MMD 不同，腿/手臂等 IK 骨的姿态会有可见差异」。⇒ 验收容差必须为 IK 链（膝/足首/つま先）预留，或把这些骨排除在严格相等之外。
4. **追加回転/捩 骨**：mmd_tools 用「Additional Transform」约束实现，不是纯 FK。若我们的 FK 重放要逐位一致，得复刻该约束链。
5. **坐标与尺度**：MMD Y-up → Blender Z-up 的转换被烘进骨骼 rest 矩阵（实测 root 骨 `操作中心` 的 pose 矩阵含 `[0,0,-1; 0,1,0]` 旋转），armature 对象自身 `matrix_world` 是单位阵；模型/动作 scale 一律 0.08。要比对时务必用同一约定（`matrix_world @ pose_bone.matrix`，或在 armature 空间比 `pose_bone.matrix`）。
6. **物理**：Blender 侧 Bullet 约束比 MMD 的 Bullet 2.75 硬，物理驱动的骨（胸/裙等）不要纳入严格比对；需要时用 `ptcache_rigid_body_bake` 单独产出再比。
7. **磁盘**：全量 519×294 的 JSONL = 29 MB。建议比对脚本用「逐帧 digest + 只在失败帧落全量」的策略；本次 `out_full\pose_world_matrices.jsonl`（29 MB）可随时删除重生成（15 s）。

> 替代验证路径（备用，不必要但保留）：如果将来 Blender 侧不可用，票 06 仍可退化为「我们自己的读取器 + 纯 FK 重放 vs 我们自己的 bake 输出」的双向自洽比对；但那样就没有第三方参照系，无法发现 mmd_tools 这类实现差异。降级 Blender 4.x 便携版**不需要**——5.2.1 实测已通过。

---

## 7. 留给后续 ticket 的脚本（都在 `.dsh\vendor\blender-recon\`）

| 文件 | 用途 |
|---|---|
| `dump_bone_world_matrices.py` | **票 06 比对脚本骨架**：PMX+VMD → 逐帧 `matrix_world @ pose_bone.matrix` → JSONL/CSV/summary+digest；自愈扩展启用；`--start/--end/--step/--scale/--physics/--csv/--precision` |
| `compare_dumps.py` | 两份 `pose_world_summary.json` 的逐帧 digest 比对（同命令重跑的自洽性检查） |
| `compare_pose_jsonl.py` | **票 06 验收判定入口**：两份 JSONL 的逐帧逐骨容差比较（`--shift` 处理帧偏移、`--tol` 容差、超差返回 exit code 1） |
| `diff_frames.py` | 快速打印「某一帧两个 dump 有哪些骨差多少」（调试用） |
| `compare_vmd_pmx_bone_names.py` | 纯 Python 解析 VMD 骨骼轨道 vs 模型骨名（判断「这个动作到底覆盖了几根骨」） |
| `ensure_mmd_tools.py` | 幂等安装/启用/卸载扩展（`-- --uninstall`），打印版本与 opencc 状态 |
| `check_headless_state.py` | 打印「本次命令行是否真的启用了 mmd_tools」 |
| `alembic_roundtrip.py` | 票 07：ABC 导出→回收→逐帧读回，并按版本过滤算子参数 |
| `probe_env.py` / `list_ops.py` / `inspect_names.py` / `parse_index.py` | 环境探针、`bpy.ops.mmd_tools.*` 全量算子清单、骨名重复/改名统计、扩展 index 解析 |
| `install_ext.py` | 最初那次仓库安装尝试的原始记录（含 repo_index 踩坑证据） |

参考产物：`out_smoke`（那份第三方动作见证 帧 （帧域按政策移除），含 CSV）、`out_full`（那份第三方动作见证 帧 （帧域按政策移除） 全量，（体积数字按政策移除），可删）、`out_rerun`（确定性复跑，只留 summary）、`out_align` / `out_p4_default` / `out_p4_align`（帧对齐与精度实验）、`out_baked`（那份第三方烘焙见证 帧 （帧域按政策移除））、`out_physics`（带物理帧 （帧域按政策移除））、`out_abc`（ABC 往返 JSON + `cube_test.abc`）。
另有只读源码副本 `.dsh\vendor\mmd_tools_src`（17 MB，HEAD `29d1478cf4385945b1c011d4c1e6adda7ad7cf70`，2026-09-02）。

## 8. 未改动项

- 主仓库工作树未动（`.dsh` 由 `.gitignore:1` 忽略，`git status --porcelain .dsh` 为空）；测试资产（`那份第三方模型见证`/`那份第三方动作见证`）只读访问，未写入。
- 仓库外只做了一件有状态的事：`...\extensions\blender_org\mmd_tools` 幂等重装（同版本 4.5.14 覆盖）+ 安装其 wheel + 写 `userpref.blend`（把扩展标记为已启用）。
