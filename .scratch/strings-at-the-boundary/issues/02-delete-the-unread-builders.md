# 02: 删掉四份没人读的文本构建器

**What to build:** 四个拼 JSON 的入口没有任何调用者，其中一处背后还有四个只被它用到的辅助，而那四个辅助与读数那一份是同一件事的第二份。删掉这些入口与辅助，连同它们的声明。这是迁移前的清账：删掉之后每个待迁移的构建器都确实有人在读。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 四个入口与那四个辅助删净，声明一并删掉，编译通过
- [x] 读数那一份 JSON 构建器成为该形状的唯一一份
- [x] 删掉的代码里没有一个只被它用到的辅助函数被留下

## Comments

- 6be492e1 five entries had no reader, not four: row_model_json, gizmo_transform_json, gizmo_hit_json, phase_totals_json, pick_result_json (and pick_candidates_json with it). Seven helpers died with them.
