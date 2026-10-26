Status: resolved

# 第三方边界、外壳、发布与格式（新 0002、0003、0005、0006、0008）

0002 ← 0002：读 nanoem、写自研、求值自 saba；Bullet 2.76 由 `third_party/` 的 tarball 带，nanoem 的物理扩展关掉（删掉 `cmake/bullet-2.76.diff` 那句）。

0003 ← 0003；0005 ← 0005；0006 ← 0006；0008 ← 0008。

判据：条 ≤25 行；0005 指 `THIRD_PARTY_NOTICES` 为唯一出处。

## Answer

0002（13）、0003（9）、0005（13）、0006（7）、0008（7）；删 0002/0003/0005/0006/0008。0002 里 bullet diff 那句改成官方 tarball 加 nanoem 物理扩展关掉。
