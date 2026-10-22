# 13: 探针并进 python 入口

**What to build:** 驱动一扇窗口只剩一条路：`python` 入口（一份脚本 + 真窗口）。`window_probe` 入口消失；`--shot`、`--profile`、菜单状态与 i18n 那几条进程级读数搬过去，判据照旧能判它们。

**Blocked by:** 12.

**Status:** ready-for-agent

- [ ] `window_probe` 这个名字从入口表里消失；拿它来调用的地方给出"没有这个入口"那一档
- [ ] 截图与 profile 两条判据在新入口上仍然红得起来（反证：把截图路径写空、把 profile 换成不存在的名字，各红一次并点名）
- [ ] 菜单状态、i18n、key widgets 那几条读数仍能读到，且与今天逐字节相同
- [ ] 反证：把某一条搬过去的读数删掉，对应判据红并点名少了哪一条
