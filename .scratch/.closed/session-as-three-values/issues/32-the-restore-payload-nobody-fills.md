# 32: `BoneKeyRestore` 没有持有人

**What to build:** 实验 E1 读数：`BoneKeyRestore`（撤销载荷里那份"原样恢复记录"）**全仓没有一处给它赋值**，于是 `motion_restore_record` 永远回 "carries no restore payload"。撤销**今天不是按记录恢复的**——ADR 0010 第 3 行说的那条路，代码里没有走。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] 先量：(s        ) => Q + s + QBoneKeyRestore(s        ) => Q + s + Q / (s        ) => Q + s + QMorphKeyRestore(s        ) => Q + s + Q 的写者、读者、以及 (s        ) => Q + s + Qmotion_restore_record(s        ) => Q + s + Q 的每条调用点，贴原文
- [ ] 若确无写者：删掉这份载荷与它的分支（它是死代码，不是"以后要用"），并**同时**改 ADR 0010 第 3 行那个说法——撤销今天怎么恢复，按实测写
- [ ] 若真有写者被我漏掉：写清它在哪、为什么 E1 的 grep 没看到
- [ ] 判据：撤销之后姿态、画面与字节与写之前相同（沿用今天那条，别新造）；删掉载荷后它必须仍绿
- [ ] 三样绿；件数净增减 ≤ 0

## Comments

E1 原文：「另：(s        ) => Q + s + QBoneKeyRestore(s        ) => Q + s + Q 今天没有任何持有人——全仓没有一处给它赋值，(s        ) => Q + s + Qmotion_restore_record(s        ) => Q + s + Q 永远回 "carries no restore payload"。」

若这条成立，它是 ADR 0010 与代码之间最硬的一处矛盾：**文档说按记录恢复，代码里那份记录从来是空的**。这与票 25 同类——文档写着的形状，代码没有。

