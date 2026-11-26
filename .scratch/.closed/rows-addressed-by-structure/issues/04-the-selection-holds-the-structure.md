# 04: 选择集与键选择持结构

**What to build:** 骨/形态/控制器的选择集合、主选中、以及键选择的每一格都带结构；键选择的规范字节由结构写。

**Blocked by:** 02

**Status:** resolved

- [x] 选择集与键选择里没有身份文本
- [x] 规范字节写得出来，且同一份输入两次跑出同一个会话身份（值不是承诺，只钉稳定）
- [x] 读数与答案里报的身份文本逐字不变；字段集不变
- [x] 一次选择与多选、主选中、键选择的顺序与去重规则不变

## Comments

- 6ed40003 SelectedKey::row is an identity and the canonical bytes are written from the structure; only the two appearance.view_key digests moved, and the same input twice gives the same digest (bench session_identity).
