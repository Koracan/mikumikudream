# 05: 每实例变换

**What to build:** 模型实例拥有真正的变换，多角色场景不再靠改静置数据拼出来。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [ ] 实例带平移 + 旋转的 transform；不再有改骨架静置数据的搬移路径
- [ ] 同一 PMX 的两个实例各自变换、互不影响：刚体初值、蒙皮结果、dump 的世界矩阵都经过它
- [ ] 非均匀缩放被**拒绝并报错**（不支持，不是静默接受）
- [ ] 物理世界里两个实例的刚体在不同位置互相碰撞（复现现有 collision-pair 样机的结论）

## tech lead 收尾记账：已合并（merge commit ec568d0），并在 master 上以**逐字节**复核过「恒等变换不许改产物」——12 份 bake + 3 份骨/物理 dump + 4 组 --vertices 顶点流，32 份产物 sha256 全同。
