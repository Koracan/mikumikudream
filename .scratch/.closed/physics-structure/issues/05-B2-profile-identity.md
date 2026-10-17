# T05 [B] profile 身份不漂：窗口里用的就是导出的那一份

**类：** B（会改字节）　**状态：** 押后（等 T01–T03 全绿后开工）
**B 类三件套（每条都要交）：** ① 按 `../bytewall/` 的规矩重新 `--record` 一次基线；② 重锚受影响的仓库内 recorded bytes（逐条写理由）；③ 回答"是否改变已有产物语义"——若是，配一条 ADR 修订。

**档位：** 建议做，B 类第二条　**依赖：** T01（世界输入值对象）、`bytewall`

## 症状与证据（**已端到端复现**）
- 用**路径**给窗口一份 profile 副本（`.dsh/tmp/audit/namehole/stable.json`，与仓库那份只差 `gravity=[0,-50,0]`，`name` 仍是 `stable`），然后走菜单导出：
  - 会话：`[PHYSICS] profile=stable origin=file-path`（用我给的那份，重力 −50）；
  - 导出的 bake 日志：`physics profile: D:\...\profiles\stable.json (name 'stable')` 且 `gravity 0/-98/0`（**仓库那份**）。
- 代码路径：`src/gui/timeline.cpp:953`（`meta_.profile = loaded.profile.name`，只留名字）→ `src/gui/app_session.cpp:1418`（`params["profile"] = meta.profile`）→ `src/physics/physics_profile.cpp:412-451`（按名字重解析；找不到就**静默回退内置默认**，只有一条 warn）。
- 工程文件同样只存名字（`src/gui/project_file.cpp:1264-1269`）。
- 完整日志与配方：`../evidence/profile-identity-hole.md`。这违反 ADR-0021 通道登记第 4 条与 ADR-0017 的"不可能漂"。

## 它挡住未来哪种改动
任何"用自定义 profile 做对比/复现"的工作；工程文件的可复现性。

## 不变量与主人
- **不变量**：会话把**解析结果的身份**（路径 + sha256 + 有效值）交给导出；名字查不到一律**拒绝**并点名，除非显式说"用内置"。
- **产生者**：`ResolvedPhysicsInputs`（T01 的 S4）。
- **判据**：①会话用路径 profile ⇒ 导出 manifest 的 `profile_sha256` == 该文件的 sha256；②名字查不到 ⇒ 拒绝且点名（不许静默回退）。
- **说法**：ADR-0021 通道登记第 4 条的加强 + ADR-0017 的修订。

## 验收与三件套
- **重新生成**字节墙。
- **受影响的仓库内 recorded bytes**：`tests/test_65_physics_in_the_window.py:366-373`/`:591-594`（它今天靠 CLI 侧硬编码 `--substeps 2` 手动补偿）、`tests/test_05_profile.py:176-252` 的 `MMDM_PROFILES_DIR` 回退臂、`tests/test_65_physics_in_the_window.py:673-689`（工程里写不存在的 profile）——逐条重锚并写理由。
- **是否改变已有产物语义**：**是**，必须配 ADR 修订。

## Comments

- **已交付并并进 master**：`78cb961`（merge `c08f5a6`）。会话把**解析到的那一份的身份**（路径 + 该文件字节的 sha256）交给导出；`bake` 收 `--profile-sha256` 逐位校验、不匹配点名拒绝、一个字节都不写；名字查不到一律点名拒绝；"用内置"必须是显式拼写（`stable`/`builtin`/`builtin-mmd`，名单一份、`main.cpp` 共用）；`none` 在只认 Profile 的入口上点名拒绝并指向该入口自己的开关。
- 墙 17/0（默认输入下的成功产物逐字节不变）；**语义是变的**（交接身份 / 未知名字 / `none` 的口径），说法写进 ADR-0021 第 4 条修订 + ADR-0017 修订（T08 第 3 部分，`98f7889`）。
- 重锚的既有断言（逐条理由写在用例里）：`test_65` 的导出臂（名字 → 会话解析到的路径 + 指纹）；`test_05_profile` 两条回退臂 → 点名拒绝 + 一条内置拼写正控；`test_19` 的 `bake --physics off --profile none` 去掉重复的 `--profile none`；`test_70` 那条"失败算子必须点名"的触发器换成"模型文件在装载后被改写"（判的东西不变）。票里点名的 `test_65` 预滚臂与"工程缺 profile 路径"臂查明后**不需要**重锚（只比产品）。
- 执行者自证修正：`test_06` 的"指纹对不上"臂第一版是**空转**的（副本与仓库那份逐字节相同），已改成"同名不同值"。
- 判官独立复验：干净树按 `2fb3aa9` 从零构建、墙 17/0（`cbea8f0d51e0`）、`test_65`(34)/`test_05_profile`(28)/`test_20`(22)/`test_29`(27)/`test_06_bake`(13) 全绿。

