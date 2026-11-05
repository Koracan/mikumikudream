# 14: 声明表少四格

**What to build:** "需要活会话""开出会话""有会话没有""答案带数据"四格删除。空工程不再是"没有会话"，它是工程自己的一格。依赖"没有会话"的判据与死代码一并删除。

**Blocked by:** 05, 13

**Status:** landed（main `ccb98076`）。

- [x] "需要活会话""开出会话"两格删除，声明表照旧装得起来
- [x] "有会话没有"那格读数删除
- [x] "答案带数据"那格删除
- [x] 依赖"没有会话"的判据与死代码删除
- [x] 新开一份工程、空工程下的读数与今天一致

**技术 lead 的独立复核**：
- `--api-json` 升到 `mmdm.api/23`，每行只剩 `name/params/readonly/summary/visible`，`has_session` 与 `answer_carries_data` 各 0 次。
- 空工程读数：`state` 37 → 36 格，唯一差集就是 `has_session`；`row_model` 逐字节一致。
