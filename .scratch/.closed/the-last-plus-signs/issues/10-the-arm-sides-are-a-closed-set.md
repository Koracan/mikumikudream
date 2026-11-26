# 10: IK 的左右两侧换闭集

**What to build:** IK 两侧从文本换成闭集（枚举加名字表）：约束名、目标控制器名、极向量控制器名由名字表给出；派生存储读它时不读长度。

**Blocked by:** 04

**Status:** resolved

- [x] 两侧在内部是闭集；名字仍与改前逐字一致（约束名、控制器名）
- [x] 拒绝里点名的仍是"哪一侧"
- [x] 派生存储的预算读枚举；同一场景的派生存储命中行为不变
- [x] 加一侧时没答的处编译不过

## Comments

- 453207c2 the IK sides are the closed set ArmSide with one name table; the constraint, target and pole names and the refusal texts are byte-identical, the derived store's budget reads the enum (its value moved, its hits did not), and a third side is a compile error.
