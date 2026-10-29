# 15: 0 份模型的会话，话说得和我有模型时一样

**What to build:** 票 14 把"与模型无关的读数"收成同形状了，但**话**还没跟上：窗口面板、状态行、探针那几条读数里，0 份模型仍然被写成一个空名字或"还没有"的口气。这一票只收这些措辞与那几处仍按"退化"排版的格子。

**Blocked by:** 14

**Status:** claimed

- [ ] `properties_state` 不再印空名字（`model ''`）：没有模型时说的是"没有模型"这件事本身
- [ ] `properties_pose` 那类"no model yet …"的口气改掉（"没有模型"是事实，不是还没到）
- [ ] 状态行 / 时间视图 / 结构视图在 0 份模型时与带模型时**同一套格子**（该有的行都在，值说"没有"）
- [ ] 反证：把某一处改回"空名字"或"yet"的口吻，判据必红

## 今天的样子（我复核时撞见的原文）

    panels=properties_state="model ''|第 0 帧 / 末帧 0（装载记录 0）|撤销 0/0；未选中骨|0 根骨"
    properties_pose="no model yet: this scene holds 0 model instance(s) - import a PMX or open a project that carries one"
    structure_kind="工程"

## 判不了什么

一份模型才有的那几样东西的"值"（骨名、形态名、几何）。它们不存在，不是空串。
