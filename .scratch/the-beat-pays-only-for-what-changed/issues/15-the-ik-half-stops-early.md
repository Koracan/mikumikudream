# 15: IK 半边先数约束再动手

**What to build:** 先数 controller 来源的约束、为零直接返回；复用求值器自己的采样器；每个控制器每帧只采样一次，goal 与 pole 共用那份采样。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] 只带 model 约束的图：复制整份姿态次数为 0、新建采样器次数为 0（02 那两格）。
- [ ] 带 controller 约束的图：每个控制器每帧采样恰好 1 次（今天 goal 被读两遍）。
- [ ] 语义不变：开关能不能关（`a_switch_can_be_off`）那一族的语义与 outcome、residual 读数逐字相同。
- [ ] 反证：把早退去掉（注入），第一条必红。

## 判不了什么

不判求解迭代的代价。采样器复用只在求值器与 IK 半边之间证明，跨模型不共享。
