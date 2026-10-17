# T15：同一套引擎数学只有一处实现（A 类 —— 字节中立）

本文件归档三样东西：形状判据的**先红原文**与红臂、每一步的**墙读数**、以及"要删的东西"的
不可达/可达证据（含一条**不许删**的反例）。结论：合并成功的那一份是逐位等价的；可行性的
double 三件**折不进** float（墙点名，逐值 diff 在下）。

## 1. 形状判据：`tests/test_81_engine_math_single_implementation.py`

判什么：物理层的四件引擎数学各只许有**登记的那一处**，且那一处必须写明两份实现共享的乘积顺序
（`ry * rx * rz`；顺序漂移与"又抄一份"同样是坏法）。四件 = float 欧拉->矩阵、double 欧拉->矩阵、
旋转矩阵->欧拉（转置取元素）、double 四元数->矩阵。扫描面 = `src/**/*.{cpp,h}`，注释与字符串字面量
不算实现；`third_party/**` 是 vendor（Bullet 自带的 `btMatrixToEulerXYZ` 只能调用），不在扫描面上。

### 先红（合并前那棵树，原始输出摘录）

```
FAIL: test_each_engine_math_has_exactly_the_registered_site
AssertionError: Lists differ: [] != ['src/physics/bullet_physics_stepper.cpp:5...
src/physics/bullet_physics_stepper.cpp:52 欧拉朝向 -> 旋转矩阵（float）：const btMatrix3x3 rx(btQuaternion(btVector3(1.0f, 0.0f, 0.0f), euler_rad.x));（抄写）
src/physics/bullet_physics_stepper.cpp:53 欧拉朝向 -> 旋转矩阵（float）：const btMatrix3x3 ry(btQuaternion(btVector3(0.0f, 1.0f, 0.0f), euler_rad.y));（抄写）
src/physics/bullet_physics_stepper.cpp:54 欧拉朝向 -> 旋转矩阵（float）：const btMatrix3x3 rz(btQuaternion(btVector3(0.0f, 0.0f, 1.0f), euler_rad.z));（抄写）
src/report/h1.cpp:43 欧拉朝向 -> 旋转矩阵（float）：const btMatrix3x3 rx(btQuaternion(btVector3(1.0f, 0.0f, 0.0f), euler_rad.x));（抄写）
src/report/h1.cpp:44 欧拉朝向 -> 旋转矩阵（float）：const btMatrix3x3 ry(btQuaternion(btVector3(0.0f, 1.0f, 0.0f), euler_rad.y));（抄写）
src/report/h1.cpp:45 欧拉朝向 -> 旋转矩阵（float）：const btMatrix3x3 rz(btQuaternion(btVector3(0.0f, 0.0f, 1.0f), euler_rad.z));（抄写）
src/physics/math.h:1 欧拉朝向 -> 旋转矩阵（float）：登记的实现不在扫描面上（文件被删了或被改名了）（登记）
```

（同一跑还把可行性 double 的三件按登记项报出来了：`:70` 四元数->矩阵、`:84/:88/:90/:93/:98` 转置取元素
分解、`:146-151` double 欧拉->矩阵 —— 它们在**登记的那一处**里，所以合并后不再是命中。）

### 转绿（合并后）

```
Ran 6 tests in 5.674s
OK
```

### 红臂三条（不动工作树：真实文件的内存副本）

| 红臂 | 做法 | 必须点名 |
|---|---|---|
| 在别处再写一份 float 欧拉->矩阵 | 往 `src/physics/physics_probe_operator.cpp` 插轴四元数构造 + `ry * rx * rz` | 插入处 `文件:行` |
| 在别处再抄一份分解 | 往 `src/physics/physics_driver.h` 插 `elem(k)` 转置取元素 + `atan2(-elem(...))` | 插入处 `文件:行` |
| 已登记那处约定漂移 | `src/physics/math.h` 的 `ry * rx * rz` 改成 `ry * rz * rx` | 该行的"约定"命中 |

### 反证三问

1. **改动真的会让被测的那个数变吗**：会 —— 两份实现所在的文件/行号就是被测对象，插入一段实现
   让命中集合从"登记的一处"变成两处；漂移臂让约定 token 消失。判据在两臂上都报出了具体 `文件:行`。
2. **只动了被测的那一样吗**：是 —— 三条臂各只改**一个**真实文件的文本（复制到内存），
   其他文件原样；控制组（未打补丁的真实树）在同一跑里绿。
3. **不写这段代码，判据会红吗**：会 —— 合并前那棵树本来就红（上面"先红"原文，点名
   `bullet_physics_stepper.cpp:52` 与 `report/h1.cpp:43`）。也就是说这条判据不是"新增一个恒绿枚举"，
   它抓住过真实存在的重复。

## 2. 墙读数（A 类：`--check` 必须 18 条 0 条不同）

| 步骤 | exe sha256（前 12） | `[CHECK]` |
|---|---|---|
| 起点（未改的 master 树） | `b0cca3a5c735` | 比较 18 条产物，**0** 条不同 |
| commit 1：引擎数学合并到 `src/physics/math.h` | `f546ce8d3424` | 比较 18 条产物，**0** 条不同 |
| commit 2：Unknown 模式分支删掉 + 形状收成具名兜底 | `942d30760329` | 比较 18 条产物，**0** 条不同 |
| 反证：可行性的 double 欧拉->矩阵换成共享 float 实现 | `189fd67b04c5` | 比较 18 条产物，**2** 条不同（红） |
| 反证还原之后 | `0ca98f87cc34` | 比较 18 条产物，**0** 条不同（转绿） |

### 反证那 2 条不同（逐条产物 + 逐值）

```
[FAIL] bake/fixture-pendulum/stable   bake-fixture\manifest.json   86d50118fc58 -> 499153a8e121
[FAIL] bake/real-miku-bow/stable      bake-real\manifest.json      5f481f92be55 -> 5969712456ce
```

变的正是 manifest 里的 feasibility 读数（`worst_excess`，`json::number` 逐位打印）：

| 产物 | 基线（double，逐位） | 反证（换成 float 路径） |
|---|---|---|
| bake-fixture manifest | `0.00634207242` | `0.00634209415` |
| bake-fixture manifest | `0.00506666215` | `0.00506668512` |
| bake-real manifest | `0.180716805` | `0.1807168` |
| bake-real manifest | `0.180751232` | `0.180751227` |

**结论**：可行性的三件 double（`mmd_rotation_matrix` / `quat_to_matrix` / `matrix_to_euler_xyz`）
与 Bullet 的 float 那一套**逐位不可互换**，所以判据按"每件各一处 + 同一约定"判，而不是要求两份
文本相同；这也是判据里登记了**两个**实现文件的理由。故意没有合并它们，理由就是上面这 4 个数字
（判官可复跑：改 `mmd_rotation_matrix` 为 `rotation_matrix_mmd` + 转 double，墙就红在这两份 manifest 上）。

## 3. "要删的东西"：可达性证据与裁决

### 3.1 Unknown 模式 / Unknown 形状（从文件不可达）

生产路径上的场景只有两条来源：

| 来源 | 字节 -> 枚举 | 之后 |
|---|---|---|
| `src/io/pmx_reader.cpp:459-469`（PMX/PMD 的刚体字节） | 形状不在 sphere/box/capsule -> `RigidBodyShape::Unknown`；模式不在 0/1/2 -> `RigidBodyMode::Unknown` | :623-634 **拒绝整份资产**（`return false`，不产出场景） |
| `src/physics/physics_probe_operator.cpp:119-139`（合成场景 make_body） | 每个调用点显式给 Box/Sphere/Capsule 与模式 0/1/2 | :154-311 没有一处把 Unknown 传下去 |

全树没有第二处生产调用方；没有测试构造过带 Unknown 的场景（`tests/oracle_common.UNKNOWN` 是
provenance 哨兵，与物理无关）。已有的 `tests/test_78_physics_fences.py` 的 `ReaderRefusalTest`
判的就是这个形态：形状字节 3 ⇒ 读侧 rc=1 拒绝、没有报告；红臂是把字节改回 1 又读得进来。

**裁决**：

- 模式那一条 `|| rb.mode == RigidBodyMode::Unknown` —— **删掉了**（现在 `bullet_physics_stepper.cpp:745`
  只判 `FollowBone`）。删了之后没有任何"看起来会走到"的分支，也没有空指针风险。
- 形状那条 **不能删**（如实回报，不硬删）：枚举里有 `Unknown`，删掉 `default:` 之后 Unknown 落到
  switch 之外，`shape` 是空指针，下面 `shape->calculateLocalInertia(mass, inertia)`（:740）与建
  `btRigidBody` 会崩。所以把它收成 `case RigidBodyShape::Unknown:`（:689）的**具名**兜底：
  不再是 catch-all（`default` 会把"将来新增的枚举值"也吞掉），并写明"从文件走不到、判据该看读侧
  那条拒绝"。两条都字节中立（墙 0 条不同）—— 它们只在文件被读侧拒绝之后才会走到。

### 3.2 死常量：休眠阈值 / `body_active`

票面说法是"休眠阈值在 `disable_deactivation=true` 时不起作用 ⇒ `body_active` 在所有出厂 profile 里
是常量"。实测**前半句对、后半句只在出厂 profile 上对**：

```
three-modes 场景，同一个 exe，只换 profile 的一个字段（--frames 240 --bones 0）：
stable（出厂，disable_deactivation=true, 阈值 0.01 / 0.1deg） samples= 960 body_active_false=   0
disable_deactivation=false（阈值同上）                       samples= 960 body_active_false= 960
disable_deactivation=false + 两个阈值都 0                    samples= 960 body_active_false= 480
```

第三条就是**反例**：阈值一改成 0，两个动力学刚体就再也睡不着（0 速度不满足 `|v| < 0`），
只剩两个不可动体是 false ⇒ **阈值在这些 profile 里是活的、决定结果**。而 `disable_deactivation`
是 loader 接受的字段（`src/physics/physics_profile.cpp:322`），还被算进世界输入水印
（`src/physics/physics_inputs.h:133`：`disable_deactivation ? 1 : 0` 进 hash）。所以按票面规则
"若发现它可达，不许删" —— **一个字节都没动**，如实回报并给出上面这组反例。

### 3.3 `world_built()`

票面那条**已经不存在了**：全树 grep 0 命中；`git log -S "world_built" --all` 指到 `c89fd94`
（"T01b (S6)：审计正文不再被静默截断 + 与代码矛盾的注释 / **一段死代码**"），那条提交删掉了
`Impl::world_built()` 与它的声明。本票没有再动。

## 4. 验收读数

- 全量档（`python tests/run_all.py --tier full`，先跑过 `mise run pack --build-only` 让打包前置阶段有包可交）：
  **通过 1855 / 失败 0 / 出错 0 / 跳过 0 / 未判定 0**，结果文件
  `build/test-results/20261003T045408Z-full-j8.txt`（本票新模块 `test_81` 在里面 6/6 ok）。
- 快档（受影响的两个面）：`--pattern "test_0[58]_*" --tier fast` ⇒ 通过 183 / 失败 0 / 出错 0 / 跳过 0。
- 最终树上的墙：`[CHECK] 比较 18 条产物，0 条不同；exe sha256 0ca98f87cc34`（这份 exe 的源就是
  commit 1 + commit 2 的树；本文件只是文档，不参与构建）。

## 5. 没做 / 不确定

- 可行性 double 三件**没有**合并（上面的墙反证）。票面"三份重复的引擎数学"里那三份 double 仍然
  是三处独立的实现，只是各自只有一处、且判据钉住它们共享的乘积顺序。
- `src/eval/math.cpp` 的 `quat_from_euler_xyz` / `euler_xyz_from_quat` 是**另一套约定**
  （`rx * ry * rz`，配 IK 的角度限制与万向锁消歧用的 hint），不是同一件数学，本判据的扫描面不含它，
  也没有动它。如果判官认为它算"同一套"，那需要一张 B 类票（改它会动 IK 的产物字节）。
- `third_party/**`（Bullet）一个字节没动。
