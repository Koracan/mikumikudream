# 01 诊断：关节链在动画起始姿态下解体的机制

Status: ready-for-agent
Type: task
Blocked by: —

## 目标

点名下面这条断言的机制，并用测量把它钉死：

> 同一个模型、同一份关节、同一个 profile，**有姿态通道**的那条路径（窗口 / bake）会让被物理驱动的关节链解体，**没有姿态通道**的那条路径（physics_probe）不会。

机制必须能被一行测量区分：给出「改哪一处 ⇒ 哪个数从多少变到多少」，以及「不改那一处 ⇒ 那个数为什么不成立」。猜模型不算，要的是在当前树上跑出来的数字。

## 已知的边界（spec.md 里有全部原始命令与数字）

- 触发条件不是动作幅度，是「起始帧姿态 ≠ 静置」：静置化动作稳，第 0 帧的真姿态崩。
- 求解器容量强烈调制它：iterations 10/100/500 ⇒ 尾尖 y -220.95 / -24.01 / -4.44。
- `しっぽ１`..`しっぽ１３` 的关节是零宽限位盒（lo == hi == (0,0,0)），角弹簧 stiffness 100..300，平移刚度 0。`chain-hang.pmx` 的样机关节是 **±0.05 的限位盒**，形状不同，所以现有样机判据抓不到它（这条也要在回报里证实或推翻）。

## 要试的候选（按证据顺序，不是按猜测顺序）

1. `btGeneric6DofConstraint` 的线性限位是**单侧**的：`btTranslationalLimitMotor::testLimitValue` 只在越界时才给 `m_currentLimit` 非零，`getInfo2` 只在非零时才建那一行。零宽限位盒因此是一个每次都要靠软校正（erp=0.2）拉回的等式；13 节链在 10 次迭代下欠解算 ⇒ 逐关节下沉累积。要测的是：`m_currentLimit` 与 `m_currentLimitError` 的逐帧序列（在两头打印），以及「单步里被求解器消掉多少」。
2. 初始状态不一致：`build_body` 把刚体摆在 `bone_pose(通道) * inverse(静置骨) * rbMat`，而 `build_joint` 用**静置**的 `mmd_transform(joint.origin, joint.orientation)` 造 frame_a/frame_b。两者在起始帧相等时（静置姿态）自洽；姿态通道非静置时这一对还自洽吗？算一遍。
3. 起始姿态带来的穿插：动画姿态下同链非相邻体、以及尾巴与裙/腿之间是否在建世界那一刻就重叠。用接触流形数与接触点深度测，不要用肉眼。
4. 运动学体的速度：`BoneDrivenMotionState` 只写自己那份变换，由 `btDiscreteDynamicsWorld::saveKinematicState` 从 `m_interpolationWorldTransform` 算速度。起始姿态非静置时，第一条子步上运动学体的速度是多少？把它打出来。

## 边界

- 只读 / 只改 `src/physics/**`、`src/eval/**`、`src/core/**`。
- **不许**改 `tests/**`、`assets/fixtures/**`、`src/fixtures/**`、`.scratch/**`。
- 诊断用的临时打印必须在本票收尾前清掉；交给下一条票的必须是一份能编译的干净树。
- 不许把 `profiles/stable.json` 的 `iterations` 抬上去当结论。

## 验收（本票）

一条能重跑的测量，形式是：

```
<命令>  ⇒ <数>   （未改之前 <命令> ⇒ <另一个数>）
```

且这条测量能**区分** spec.md 里那两条路径。把原始输出贴进回报（不是转述）。
