# 04: 空文档只有一个门

**What to build:** `open_session` 消失，`new_project` 成为唯一的"开一份空文档"的门，并收一个可选的 `camera_aspect`（不给时与今天逐字节相同）。于是这个格不失去写门，表上也不多一条名字。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `open_session` 从表里消失；调它得到"没有这个名字"
- [ ] 不带参数的 `new_project` 答复与今天逐字节相同（instances / camera_keys / start_frame / max_key_frame / profile / physics）
- [ ] `new_project(camera_aspect=…)` 在这个格上落值，答复能读到它；一个不是宽高比的数（0 或负）被点名拒绝
- [ ] 新开文档后沿着用户能走的路读到那个宽高比（工程文件里那一格）与调进去的值相等
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
