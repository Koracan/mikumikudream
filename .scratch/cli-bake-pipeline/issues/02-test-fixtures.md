# 02: 测试样机生成器

**What to build:** 一条命令生成整套极小测试样机（模型 + 动作），后续所有票的回归测试都建立在它们之上。样机由代码写死，因此可以进仓库、可以随代码演进。

**Blocked by:** 01

**Status:** done

- [x] 一条命令生成全部样机，产物放在仓库内可版本化的位置
- [x] 样机集合：单刚体下落、单关节摆动、链式下垂、单条腿 IK、付与链、多模型碰撞对
- [x] 每个样机能被我们自己的读取路径读回，且骨骼层级、刚体、关节、付与、顶点数与写入时逐字段一致
- [x] 另有一个字段级畸变文件，用于触发解析失败与警告路径
- [x] 每个样机的用途在其文件头的说明里写清楚

## Comments

**分支:** `t02-fixtures`（4 个提交，每个都是一个绿点）

- `t02a` `0965002` —— `src/io/` 文件级结构体 + VMD 写侧（真实贝塞尔四条曲线、CP932 15 字节按字节截断、整数帧）+ 自检程序
- `t02b` `26c7504` —— PMX 写侧（2.0/2.1，含软体段）+ `src/fixtures/probe.*` 独立字节校验器
- `t02c` `87d5029` —— 7 类样机 + 3 份畸变样本 + `generate_fixtures` 算子（写后自校验）
- `t02d` `4110b43` —— `assets/fixtures/` 落盘（含 manifest.json 与 README 表格）、`.gitattributes`、`tests/test_02_fixtures.py`

**验收命令与实测结果**（全部在 `.dsh/wt/t02` 里跑的）：

```
cmd /c tools\test.bat                     -> TEST=0, Ran 19 tests, OK（票 01 的 11 个 + 本票 8 个）
build\mmdm_io_selftest.exe <dir>          -> 65 OK, 0 FAIL（VMD 58 + PMX 7，含截断/确定性/语义检查）
build\mmdm.exe generate_fixtures --output-dir assets/fixtures
                                          -> 19 行 [OK]，0 行 [FAIL]
diff -r <dir-a> <dir-b>                   -> 干净（两次生成逐位相同）
```

- 样机清单（每个 PMX 的用途同时写在它的 comment 字段、manifest.json 与 assets/fixtures/README.md）：
  `single-body-drop`（3 骨骼/2 刚体）、`single-joint-pendulum`（4/2/1 关节）、`chain-hang`（7/6/5 关节）、
  `single-leg-ik`（6/0，IK + 角度限制）、`append-chain`（5/0，旋转付与 0.6 + 位置付与 0.35 + 超长骨名截断）、
  `collision-pair`（两份 PMX + 一份 VMD，2+2 刚体）、`pmx21-soft-body`（2.1：软体 + Flip + Impulse + 2 个追加 UV）。
- 畸变样本：`malformed/truncated-bone.pmx`（骨骼段中间截断）、`malformed/bad-bone-ref.pmx`（刚体指向不存在的骨骼）、
  `malformed/bad-vmd-counts.vmd`（键数与字节不符）。三者都由校验器按预期拒绝并给出理由（不是崩溃）。
- 分层契约：`src/io/` 只有文件级结构体（不依赖内部场景模型），VMD 结构体注释里明确写了 ADR-0004 的边界。

**与 plan 的偏离：**

1. plan §5 的算子表里 `generate_fixtures` 只有 `--output-dir`；本票严格遵守，没有加参数。
   为达成「畸变文件必须被字节解析器报错」这条验收，畸变样本在**同一条命令里**生成并当场断言（打印
   `[OK] malformed/... rejected as expected: <理由>`），因此不需要额外的算子或参数。
2. 顺手在 `assets/fixtures/.gitattributes` 里把 `*.pmx` / `*.vmd` 标成 `binary`（`-text`），`manifest.json`/`README.md` 标 `-text`：
   `core.autocrlf=true` 会在入库/checkout 时改字节，票 03 拿 manifest 的 sha256 对账就会全错。
   该文件只作用于 `assets/fixtures/` 目录，没有碰顶层 `.gitattributes`（不存在）或 `.gitignore`。
3. 校验器落在 `src/fixtures/probe.*`（本票自己的目录），`src/io/selftest/` 里的自检程序链接它；
   这样写侧与校验侧是两套独立实现，且没有第二份解析器副本。
4. 写侧**不写** SDEF/QDEF 蒙皮与材质形态（type 8）：写侧报错而不是静默降级；票 03 的读侧需要时再补。

**字节布局的实证**（写在 `src/io/README.md`）：

- 真实模型 `.dsh/ground/hutao/hutao.pmx`（1.27 MB / 159 刚体）按本票的 PMX 布局从字节 0 走到末尾 `1276754 / 1276754 OK`；
- 真实 MMD 产物 `.dsh/ground/tok.vmd`（2028 个骨骼键）用于实证 64 字节插值块布局：默认曲线按本票的 4x16 行公式逐字节复现。


**从版本库 checkout 出来的树上的复验**（`core.autocrlf=true`，二进制产物最容易被它改掉）：

```
git worktree add --detach <abs> 4110b43
cd <abs> && cmd /c tools\test.bat        -> TEST=0, Ran 19 tests, OK
cd <abs> && build\mmdm_io_selftest.exe   -> 65 OK, 0 FAIL
for f in assets/fixtures/**; do git cat-file blob HEAD:$f | cmp - $f; done
                                          -> 18/18 BLOB-OK（checkout 出来的字节与提交里的 blob 完全一致）
python: manifest.json 的 15 条 sha256 与 checkout 出来的文件 -> 0 mismatches
```

证明 `.gitattributes` 的 `-text` 起了作用：`*.pmx` / `*.vmd` 入库与 checkout 都没有换行转换，
票 03 可以放心拿 manifest.json 的 sha256 对账。


### 补丁 1：软体段索引宽度缺陷（集成期由票 03 抓到，已修）

**症状**：`pmx21-soft-body.pmx` 对第三方解析器来说是坏的 —— nanoem「consumed only 2927 of 2944」。
**根因**：写侧在 `put_soft_body` 里把软体的 `material_index` 硬编码成 4 字节，而头部声明
`material_index_size = 1`（文件自相矛盾）。
**修复**（`1057d4a`，本票分支）：

- `src/io/pmx_file.cpp:279` 改为 `w.index(body.material_index, w.setting.material_index_size, ...)`。
- **同类审计**（写侧所有变宽索引字段，全部走 `w.index(...)` + 头部声明的宽度）：
  - 顶点蒙皮骨骼索引 `pmx_file.cpp:77/80/81/86`（BDEF1/2/4）
  - 材质纹理/toon 索引 `108/109/115`
  - 骨骼 parent/tail/付与親/IK 目标/IK 链接 `126/130/135/145/151`
  - 形态索引 `172`(group)、`179`(vertex)、`186`(bone)、`198`(uv)、`205`(flip)、`212`(impulse)
  - 显示枠元素 `232`(骨)、`234`(形态)
  - 刚体骨 `242`、关节两端刚体 `261/262`、软体 `material_index` 279、软体 anchor `315/316`、pinned `321`
  - 面索引 `370`、头部宽度字段本身 `349`
  - `texture_index_size=1` 而材质只引用 1 个纹理是**正常的**，未改。
- **校验器不再共享写侧假设**：`src/fixtures/probe.cpp` 的软体 `material_index` 也改成按头部声明解析，
  并且解析结束强制 `offset == length`（读完必须刚好到文件尾）。
- **负向样机（回归锁）**，两者都必须被校验器拒绝（已实测）：
  - `malformed/width-mismatch.pmx`：头部把 `material_index_size` 声明成 4、字段只写 1 字节 →
    `at byte 2940 (soft_bodies[0].pin_vertex): needs 2 bytes but only 1 of 2941 remain`；
  - `malformed/old-soft-body-width-bug.pmx`：**修复前的缺陷形状**（声明 1 字节、实际写 4 字节）→
    `at byte 2923 (soft_bodies[0].anchor_count): unreasonable`。
  后者就是「校验器真的会失败」的证明：同样的字节形状在修复后必然报错，不会再永远绿。
- **端到端交叉验证**（用票 03 树里的 `mmdm inspect`，底层是 nanoem）：
  - 旧文件（`4110b43`）：`[FAIL] ... nanoem consumed only 2927 of 2944 bytes`（复现集成期的失败）
  - 新文件（`1057d4a`）：读完 2941 字节，`soft_bodies[0]` = `material 0, group 1, mask 65535, cluster_count 3,
    total_mass 1, margin 0.01, anchor_count 2, pinned_vertex_count 2`，与 spec 逐字段一致；
    并按票 03 的要求发出 `pmx21.soft_body` / `pmx21.flip_morph` / `pmx21.impulse_morph` 三条警告。

### 补丁 2：相机轨与 IK 开关键（票 03 的实测缺口）

- **每一份 VMD 现在都有 3 个相机关键帧**（帧 0 / 中间帧 / 末帧，按 fixture 的末帧取中：30 帧的样机是 0/15/30，
  60 帧的是 0/30/60）。位置与旋转都随帧变化；中段键用**非默认**距离 `-40.0` 与视野角 `45`；
  相机键的 24 字节插值块（6 条曲线 x 4 字节，与骨骼的 64 字节滑动块结构不同）在多个通道上非默认值。
  被断言的具体是 `collision-pair.vmd`：帧号 `[0, 15, 30]`、距离 `-40.0`、视野角 `45`、插值块 != 默认块。
- **帧 0 的 IK 关闭键**：`single-leg-ik.vmd` 是「帧 0 关 → 帧 15 开 → 帧 30 关」（正是票 06 烘焙要写的形状）；
  其余每份 VMD 也都有 IK 键（帧 0 开 + 末帧关）。
- `manifest.json` 的每份 VMD 条目新增 `key_frames`（bone/morph/camera/ik 的帧号列表），
  `assets/fixtures/README.md` 的表格也多了「关键帧」一列 —— 读侧可以直接对帧号列表断言。
- 测试 `tests/test_02_fixtures.py` 用 **Python 直接按字节**解析 VMD 的相机/IK 段做逐字段断言
  （不经过 C++ 校验器），并校验解析结束时恰好读完文件。

**本补丁之后的验收（`1057d4a`）**：

```
cmd /c tools\test.bat                  -> TEST=0, Ran 22 tests, OK
mmdm generate_fixtures --output-dir assets/fixtures -> 21 行 [OK]，0 行 [FAIL]
git worktree add --detach <abs> 1057d4a && 在那棵树里：
  cmd /c tools\test.bat                -> Ran 22 tests, OK
  build\mmdm_io_selftest.exe           -> 65 OK, 0 FAIL
  git cat-file blob HEAD:<f> | cmp - <f> -> 20 个二进制产物 0 mismatch（core.autocrlf=true）
  manifest.json 的 sha256 对账            -> 0 mismatch（15 个条目前缀 + 5 份畸变）
```

