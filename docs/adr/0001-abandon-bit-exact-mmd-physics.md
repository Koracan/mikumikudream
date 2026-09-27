# 放弃对 MMD 物理的逐位忠实

MikuMikuDream 不复刻 MikuMikuDance 的物理求解器到数值等价，只要求"大体效果一致"：不爆炸、不穿透、不抖动，且物理骨骼轨迹的振幅与衰减趋势与参考同量级。理由：MMD 是闭源软件，其物理参数没有规范可依；唯一可用的参考（MMDBridge 的产物）本身是关闭 IK、丢弃插值曲线、帧内顺序由非稳定排序决定的有损投影，逐位对拍既不可达也无意义；而本项目的价值在于可编辑、可复现的烘焙，不在于复刻一个 2009 年引擎的具体数值。

## Considered Options

- **逐位复现 MMD 的物理**：需要逆向一个闭源引擎的全部求解器参数与更新顺序，且因 2.88 重写过 GJK 精度，即使参数全部对齐也无法数值等价。放弃。
- **只求感觉相似、不设任何可断言标准**：会让"差不多"成为永远无法证伪的默认值。放弃，改为下面三条阶梯。

## Consequences

- 验收标准改为：**H1 稳定性（硬门槛，可自动断言）**、**H2 同量级（宽容差，改动物理层时跑）**、**H3 主观不劣（发布前抽查）**。
- **确定性升级为硬需求**：同一二进制 + 同一输入必须产出逐位相同的结果。它是失去"与 MMD 一致"这个外部锚点之后唯一的信任来源。
- 物理内核钉死 **Bullet 2.76**（nanoem 的子模块 `3629df72`，MMD 所用 2.75 的邻代，附其 `cmake/bullet-2.76.diff`）。2.81 之后引入的六项默认值改动（`m_splitImpulse`、`m_splitImpulsePenetrationThreshold`、`m_erp2`、预测接触、`m_restitutionVelocityThreshold`、`m_latencyMotionStateInterpolation`）因此**根本不存在**，原先设想的 `compat` 参数回退清单随之消失。
- 默认 profile 为 `stable`：在 2.76 已有的开关内选取更稳的组合（例如开启 split impulse），可调项缩减为子步数、求解器迭代数、休眠阈值与附加阻尼。
- 合法但极端的刚体参数（`friction = 0`、`restitution = 0`）原样透传；非法的值（如 `angularDamping = 2.0`）由 Bullet 自身的 `setDamping` 夹取到 [0,1]，我们额外记录一条警告。
## 修订（2026-09-28）：Bullet 2.76 的来源改为**官方未打补丁源码 tarball**，不再取自 nanoem 的子模块

**与上文冲突的地方**：Consequences 第 3 条写「物理内核钉死 **Bullet 2.76**（nanoem 的子模块 `3629df72`，…，附其 `cmake/bullet-2.76.diff`）」。
**实际实现与这句不符**：`third_party/bullet-2.76/` 的来源是**官方 2.76 源码 tarball、零补丁**，与 nanoem 的子模块或它的 diff **毫无关系**。
（写法照本仓库 `docs/adr/0002` 与 `docs/adr/0005` 的「修订」段：**原文一个字不删，以此修订为准**。）

**改动原因（三条，都是实施时踩出来的）**：
1. **可独立验证**。tarball 是**一个可钉死的 sha256**：`bullet-2.76.tgz`，6193578 字节，
   sha256 `99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3`。
   而「上游仓库的子模块 + 一份第三方 diff」要求我们信任那份 diff 的来源，且它没有独立锚点。
2. **nanoem 的子模块在我们这里不存在**。ADR-0002 已于 2026-09-28 修订为「读侧取 vendored nanoem（**只取上游 `nanoem/` 子目录**）」，
   我们**没有** clone nanoem 整个仓库、也没有它的 git 历史与子模块 —— 那条路径根本无法复现。
3. **2.76 的技术理由不受影响**（这一条才是本 ADR 的核心）：2.81 之后引入的那六项默认值改动在 2.76 里**依然不存在**，
   `compat` 回退清单依然不需要。改的只是**来源**，不是**版本**。

**这份 vendoring 的证据**（都在仓库里，可复跑）：
- `third_party/bullet-2.76/README.md`：来源 tarball、sha256、覆盖范围（300 个受控文件：115 `.cpp` + 173 `.h` + 3 个根头 + 构建文件）；
- `tools/verify_bullet_vendor.py`：逐文件与 tarball 比对；
- `third_party/bullet-2.76/.gitattributes` 为 `* -text`，**这是必须的**：仓库 `core.autocrlf=true`，
  没有它时 blob 会被归一化成 LF，而 tarball 里是 CRLF（真实发生过一次，21 个文件被改写，靠 `git add --renormalize` 才修回来，见 `.scratch/cli-bake-pipeline/plan.md` §13）。
- 实测结论：**逐字节一致，未打补丁**（在从版本库 checkout 出来的树上复验，不是作者的工作区）。