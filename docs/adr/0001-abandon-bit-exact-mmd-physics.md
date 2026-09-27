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
