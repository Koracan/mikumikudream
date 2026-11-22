# 05: 曲线算子退休，相机键的删改也改名

**What to build:** `set_key_curve` 从表里消失（曲线只能随键写）；`motion_delete_camera_key` 改名 `camera_delete_key`；算子表版本加一；包内 `PYTHON-API.md` 由表重新渲染，散文源里提到旧名的地方改掉；术语表补"通道"一条，并让"插值曲线"那条说清曲线随键写、随键读；一条决定记录写下这个形状。点名旧名字的既有判据改写或删除。

**Blocked by:** 03, 04

**Status:** ready-for-agent

- [ ] `--api-json` 里没有 `set_key_curve` 与 `motion_delete_camera_key`，有 `camera_delete_key`，`schema` 是新的号
- [ ] 包内文档与散文源里不再出现这两个旧名字
- [ ] 删一条相机键在改名之后照旧工作
- [ ] 表里再没有第二个能改曲线的名字
- [ ] 三档测试绿
