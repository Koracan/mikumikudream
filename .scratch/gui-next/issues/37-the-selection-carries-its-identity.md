# 37: 选择集合自带 identity（候选票，未派）

**What to build:** 把 Selection / KeySelection 里的容器换成持久化向量，收益有两条，不是一条。

**Why（用户定的）**：

1. **n 次 add 从 O(n²) 变 O(n)**：普通 vector 每次算子调用复制整个容器是 O(n)；持久化向量免去全量复制。代价是常数大得多，小 n 上更慢。
2. **自带 identity，不用再算**：View 现在每次构造都算三个 identity（compute / compute_frame_key / compute_picture_key），其中 compute 会把整个 selection 写进 canonical bytes 再哈希——O(n)。持久化向量带着自己的哈希，父节点哈希它那一格就够，不用再走一遍。

**Evidence（我量的，CLI，miku.pmx + lamb-long.vmd）**：

```
选中   10 键：一次 add 19.1 µs
选中  100 键：一次 add 25.8 µs
选中  500 键：一次 add 91.1 µs
set_frame：选中 1 键 16.0 µs / 200 键 18.6 µs
```

第二条那 2.6 µs 的增量就是「构造 View 时把选择写进 canonical bytes 再哈希」。

**Blocked by:** 33

**Status:** candidate（不是现在做）

## 什么时候才该动

- 一次框选（N 次 add）的总耗时被量到超过一帧（16.7 ms）；或
- set_frame / 任何写 View 的门被量到随选择线性增长而逼近 20 µs。

两条都由票 34 的 bench 盯着。在那之前不动：常数更大，小 n 上白亏。

## 判据（真要做时）

- [ ] 一次 add 在 10/100/500/2000 键上的耗时不再随 n 增长（给表，与上面那张对照）。
- [ ] View 构造不再为 selection 走一遍 canonical bytes：给 set_frame 在 1 / 200 / 2000 键上的耗时对照。
- [ ] identity 的取值不许变：同一份选择算出来的 identity 与换结构之前逐字节相同（持久化只换算法，不换身份）。这条是硬判据——identity 进得了项目文件与投影比对，变了就是把世界改了一遍。
- [ ] readings/16–36 全过；像素基线不变。

## 不许碰

identity 的定义与取值、投影比对的语义、算子表。
