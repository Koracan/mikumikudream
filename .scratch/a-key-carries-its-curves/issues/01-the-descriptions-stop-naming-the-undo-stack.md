# 01: 算子描述不再讲撤销栈

**What to build:** 发布出去的那一格文字（每条算子的 summary 与参数说明，也就是 `--api-json` 里那两格）只讲这次调用对会话值做了什么、答复里有什么。撤销、历史、格、步、作用域这些词从描述里消失；`no_op` 的说法是"键已经正好是这些数，什么都没写"。只有历史那三条（`undo`、`redo`、`push_checkpoint`）自己的描述可以提历史，因为那是它们的主题。行为一个字节都不改，只有文字改；拒绝句不在这一张的射程里。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 读一遍 `--api-json`：除历史那三条之外，没有任何一条 summary 或参数说明还在讲撤销、历史、格、步、作用域
- [x] `motion_set_key`、`camera_set_key`、`delete_key`、`keypose` 这几条在新口径下仍然说清自己做什么、`no_op` 是什么意思
- [x] 没有为这件事新增判据（文字由人读一遍确认）

## Comments

这张票在批次开始前就由 main 上的 ed22d46d 做完了：68 条算子里只剩 undo、redo、push_checkpoint 自己的描述还提历史。基线二进制与收口二进制两份 --api-json 都核过。
