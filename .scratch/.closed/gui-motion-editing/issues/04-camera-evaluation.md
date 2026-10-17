# 04: 相机求值

**What to build:** 相机键第一次能被解算——语义参数与视图/投影矩阵分成两个互不依赖的函数。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 按时间轴帧号采样出 MMD 语义的相机参数：距离、眼位置、旋转、FOV、透视开关
- [x] 语义参数与 VMD 相机轨往返逐字节一致（含插值块）
- [x] 语义参数到视图矩阵与投影矩阵是**独立的纯函数**，用解析解断言
- [x] 两个函数分开：改了矩阵函数不会影响导出的语义参数
- [x] 一个 CLI 出口能看到逐帧相机参数（导出或 dump）

## Comments

### 交付物

* `src/eval/camera.h` + `src/eval/camera.cpp`（新建）：`CameraParameters`（MMD 语义：帧号 / look_at /
  angle / distance / fov / perspective + 派生的 eye）与 `camera_view_projection(camera, aspect)`
  （纯函数，只读输入）。界限是硬的：语义层里**没有任何**矩阵/投影约定的量，矩阵函数只读语义参数。
* `src/eval/motion_sampler.{h,cpp}`（**只追加**，96 行全是新增；既有骨骼/形态/IK 采样一字未动）：
  `SampledCamera sample_camera(const std::vector<CameraKeyframe>&, FrameIndex)`，复用同一批语义函数
  （`locate_span` 的区间定位与常数外推、`vmd_bezier_eval` 的控制点 (x/127, y/127) + y 不反转 +
  落在键上时直接给键值），曲线归属取**右端点（目标键）**，与骨骼侧同源。
* `src/eval/camera_dump_operator.cpp`（新建，算子 `camera_dump`）：逐帧语义参数 -> JSONL/CSV；
  `--aspect` 只在行尾追加 view/projection；`--rewrite <out.vmd>` 把相机**关键帧**写回 camera-only VMD。
* `tests/test_04c_camera.py`（新建，18 个用例）。
* `src/eval/CMakeLists.txt` 没动（`file(GLOB CONFIGURE_DEPENDS)` 自动收新 .cpp）。

### 核实过：「眼位置」怎么算（票面明确要求去核实，不许照直觉写）

结论：`eye = look_at + R(angle) * (0, 0, distance)`，`R = Rx(x)*Ry(y)*Rz(z)`
（复用 `eval/math.h` 的 `quat_from_euler_xyz`，与骨骼欧拉同源），`distance` 取 VMD **原值**
（真实产物里为负）。等价写法：相机世界矩阵 `W = T(look_at) * R(angle) * T(0,0,distance)`，
`eye` 是它的平移列，`view` 是它的刚体逆。

证据（四条，前三条是外部实现的独立实现，第四条是本仓真实数据）：

1. saba `MMDCamera.cpp`（本仓的语义参考，ADR-0002 / plan 第 10 节）：
   `view = translate(0,0,abs(distance)); view = rot*view; m_eye = vec3(view[3]) + cam.m_interest`
   ⇒ 结构就是 interest 加一个 R 转出来的偏移（取 abs 正对应「VMD 里 distance 为负」）。
   它内部是右手系（到处 InvZ），把 z 取反的镜像剥掉后 `Ry(ry)*Rz(-rz)*Rx(rx)` 化为 `Rx*Ry*Rz`。
2. three.js `MMDLoader.js::buildCameraAnimation`（r140 第 1815-1822 行）：
   `position.set(0,0,-distance); euler.set(-rot[0],-rot[1],-rot[2]); position.add(center); position.applyQuaternion(q)`
   —— 在 three 的右手 z 镜像空间里**逐项**等于上式的镜像，反推回 MMD 就是同一条公式。
3. nanoem 的 .pmm 相机 `third_party/nanoem/vendor/nanoem/ext/document.c:768`：
   `distance = position.z - look_at.z`（距离 = eye 相对 look_at 的 Z 偏移）；`:5539` 的
   `SetDistance` 同样只改 `position.z`；`:554` 的键值默认 -45。
4. 符号由本仓真实数据定：`.dsh/ground/oracle/oracle.jsonl`（MMD v9.32 + MMDBridge 1.2.4，那份第三方模型见证 + 那份第三方动作见证）
   frame 0 里 `左足首` z=+0.1375、`左つま先` z=-0.7808（脚尖朝 -Z），`左目` z=-3.6300 比
   `頭` z=-2.8661 更负 ⇒ **模型面朝 -Z**；而真实 MMD 相机产物
   （`.dsh/ground/collect2/cam-authored*.vmd`）的 `distance` 全为负（-45 / -51 / -57）。
   默认相机要看得见脸 ⇒ 眼必须在 -Z 侧 ⇒ 只有上式成立；写成 `eye = look_at - R*(0,0,distance)`
   （等价于把符号取反）默认相机就跑到模型背后：`cam-authored-2.vmd` 的帧 0 是
   `angle=(0,0,0), distance=-45`，上式给 eye=(0,10,-45)，取反会给 (0,10,+45)。
   （nanoem 的 .pmm document 相机自相矛盾：`:691` 默认 `position.z=+45` 与 `:554` 的 -45
   符号相反，所以只用它钉「距离 = Z 偏移」这个语义，符号取上面这条。）

### 验收证据

1. 全量：`cmd //c "tools\test.bat"` ⇒ `Ran 502 tests` / `OK (skipped=5)` /
   `[OK] 502 个用例全部通过`（基线 484 ⇒ 502 = 484 + 本票 18）。5 条 skip 全是 saba-harness 交叉验证
   （本机没装 `.dsh/vendor/saba-harness`），日志逐条打了理由。
2. 往返逐字节：
   * **整文件** `cmp`：`assets/fixtures/camera-only.vmd`（0 骨/0 形态/0 灯光/0 自阴影）
     读入 -> `--rewrite` -> 逐字节相同。
   * **相机段**（2 键 x 61 字节，含 24 字节插值块）：真实 MMD 产物 `cam-authored-2.vmd` 逐字节相同
     （sha256 与票 24 冻结值一致）。注意**整文件不可能相同**，两条原因都写成了断言：
     ① 它的模型名字段是 CP932「カメラ・照明」+ NUL + MMD 留下的残串 `on Data`（20 字节定长），
     我们的模型名是 C 字符串，NUL 之后不存在；② 它带 1 条灯光 + 1 条自阴影段（49 字节），而
     `core/scene.h` 的 `Motion` 里没有灯光/自阴影通道，写侧写 0 条（12 字节）。
     差字节恰好 12 个，多一个都会红。
   * `cam-authored.vmd`（5 键，**文件里是乱序的 0,15,7,26,30**）：读写后按帧号一一对应时 61 字节记录
     与 24 字节插值块逐字节相同，但**落盘顺序**变成升序 —— 因为 nanoem 解析 VMD 时对相机键做了
     `qsort`（`third_party/nanoem/vendor/nanoem/nanoem.c:5384`），文件顺序在读入那一刻就丢了。
     要消掉这条差异得改 `src/io/`（不在本票可写范围），已按「逐键逐字节 + 键集合相同」断言并记账。
3. 采样解析解（4 组 + 2 条外推，手算期望写在用例里）：
   * 键上（`cam-authored.vmd` 帧 0）：`eye=(-25.444342,15.222302,50.862529)` + view 的 16 个元素解析解；
   * 线性段（帧 4 = 帧 0 与帧 7 的 4/7 线性插值）、另一段（帧 28 = 帧 26 与帧 30 的中点）；
   * 非默认贝塞尔段（`cam-authored-2.vmd` 帧 5：右端点 X 曲线 (0,127,127,0) 的反 S ⇒ look_at.x=11.2818，
     线性插值只会给 5.8875 —— 差 5.4，容差 1e-4 之下不可能混淆）；
   * **透视关掉**（把样机 `camera-only.vmd` 帧 0 的投影字节改成 1）：正交投影
     `proj[5]=2/((25/45)*|distance|)`、`proj[0]=2/(height*aspect)`、`w'=1`；
     且帧 7（左端点 off、右端点 on）必须仍是 off ⇒ 「开关不插值、取左端点」也被钉住。
4. 两个函数独立的反证（三次运行，原始输出见 `build/logs/t04-red-horizontal.log` 与
   `t04-green-reverted.log`）：把 `src/eval/camera.cpp` 的投影约定从垂直 FOV 改成水平
   （`proj[0]=f`、`proj[5]=f*aspect`）后重建 ⇒ `FAILED (failures=1)`，红的**只有**
   `test_view_and_projection_matrices_match_the_analytic_solutions`
   （`got 3.7320509 want 2.099278579257494`），而语义侧的 17 条（解析解、往返、`--aspect`
   前后逐字节相同）**全绿**；改回垂直约定后 `Ran 18 tests` / `OK`。
5. 逐帧出口：`mmdm camera_dump --motion .dsh/ground/collect2/cam-authored.vmd --output cam.jsonl`
   ⇒ 31 行（帧 0..30）；帧 0 一行：
   `{"frame":0,"distance":-51,"look_at":[-8.35992146,7.09252644,3.501899],"angle":[-0.170000002,2.79999948,0],"eye":[-25.4443436,15.2223015,50.8625259],"fov":30,"perspective":true}`
   （`--aspect` 时行尾追加 `"view":[16]`、`"projection":[16]`；`--format csv`
   同字段一列一个分量。）0 相机键是**失败**（rc=1 + 点名），不是「0 行、rc=0」：rc 是判定，不是「跑完了」
   （`src/report/flag_scope.cpp:104` 的同一条纪律），空转成功会被读成「这份相机动作解算过了」。

### 没做成 / 没证到（不许当成已验证）

* **MMD 相机欧拉的合成次序**：本机跑不了 MMD 渲染，没有可跑的判据。单轴取值三源一致，但 `rx` 与
  `rz` 同时非零时 saba（`Ry*Rz(-)*Rx`）与 mmd_tools（Blender 的 YXZ 欧拉）不一致；本票取
  `Rx*Ry*Rz`（与 three.js 的镜像关系逐项吻合、与本仓骨骼同源）。视口（票 14）第一次出画面时
  应当拿一张真实相机动作复核这一次序。
* **插值曲线的归属**：相机没有逐帧 oracle。mmd_tools 的相机导入侧用**目标（右）键**的曲线
  （`core/vmd/importer.py:712-717`，与骨骼侧 `:546-547` 同一写法），而 saba 的相机控制器用
  **左端点**的曲线（`VMDCameraAnimation.cpp`）。本票跟 mmd_tools（也是票面指定的「同一套语义」）走，
  反例已登记在 `src/eval/motion_sampler.cpp` 的注释里。
* **整文件逐字节往返**只在「相机动作是 camera-only、模型名字段没有 NUL 之后的残串、没有灯光/自阴影段」
  三条同时成立时可达；两份真实 MMD 产物都不满足后两条（原因见上）。灯光/自阴影段进不了内部模型
  （`core/scene.h` 的 `Motion` 没有这两个通道），要整文件保真得改 `src/io/`（不在本票范围）。
* **相机键顺序**：nanoem 读入时 `qsort`（`nanoem.c:5384`），乱序文件写回后变升序。CONTEXT.md 的
  「无损兼容」要求「不重排序」，所以这是一条**已知的信息损失**；修它要动 `src/io/` 或另存原始字节。
* **平行投影的高度常数 25/45** 来自 mmd_tools 的 Blender 驱动器表达式（`core/camera.py::addDrivers`），
  不是 MMD 自己的可观测值；真实相机动作里也没有 `projection=1` 的样本（测试里那份是我们翻字节造出来的）。
* **裁剪面 near=1.25 / far=500** 同为 mmd_tools 的换算（`clip_end=500*scale`、Blender 默认
  `clip_start=0.1`），属于渲染细节，没在 MMD 里验证过。

### 2026-09-28（票 26 之后）

* 上面那 5 条 skip 的根因与修法见票 26：saba oracle harness 的**配方**进了 git（`tools/saba_harness/**`），
  取回是一条命令（见 `docs/build/vendor-refs.md` §5）；本机现在是 `Ran 721 tests / OK`、`[SKIP-CENSUS] 0 条`。
* 其中唯一依赖**第三方资产**的那条（`test_witness_baked_walk_is_within_bounded_residual`）搬到了
  `tests/test_out_of_tree_witness_oracle.py`（**仓库外档**）—— 干净克隆上仍会 skip，这是设计如此。
* saba oracle 的定位改走 `tools/vendor_refs.py`（票 01/02 的**唯一**实现），不再手拼 `.dsh/vendor/...`；
  `$MMDM_SABA_DUMP` 仍可覆盖，但**显式指错 ⇒ 红**（不再是静默 skip）。
* 判据与容差一字未改（1e-3 / 1% / 3e-3 / 1e-2）；重建版 oracle 的实测数字与旧基线对照见票 26 的表。
