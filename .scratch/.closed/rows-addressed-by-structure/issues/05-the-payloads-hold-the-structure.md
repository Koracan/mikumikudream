# 05: 编辑载荷与撤销记录持结构

**What to build:** 写键、删键、移键这些载荷里"哪一行"改成结构，读的时候不再解析；撤销里的一步仍是一格。

**Blocked by:** 04

**Status:** resolved

- [x] 载荷与撤销记录里没有身份文本，也没有解析
- [x] 写键与删键落到同一行同一帧；撤销一步仍只回退一格
- [x] 拒绝里点名的行与改前是同一行
- [x] 答案字段集不变

## Comments

- 1d8fa83c the write and delete payloads read the key's own row and parse nothing; the notes record that this product has no move-key door, so that half of the ticket had nothing to change.
