# 票 15：escape 放掉拖拽之后，画面没有回到键上

**Status:** open

## Problem Statement

按 g 或 r 开一个拖拽、动几下、再按 escape：`viewport_key` 答 `cancelled: true`，但视口里那条链还站在拖拽离开的位置上。键表许诺的是"丢下拖拽举着的候选、什么都不写、画面回到键上"。

## 现在的位置

- `gesture_is_cancelled` 清掉手势与候选，然后 `evaluate_at` 再求值一次。
- 求值那一边 `world_stands_on_frame` 有一条快路：世界已经站在这一帧、这一帧又没有 substep 时，它把姿势就地搬过来而不重建。世界键由值的内容算，手势不在里面，于是清掉手势之后世界仍然报"已经站在这一帧"，拖拽的姿势留在画面上。
- 同一个快路在"左键就地结束拖拽"那条路上市期望的行为（那一次本来就要留住姿势），所以修它要先说清两种结束的区别，不能一刀切。

## 判据怎么写

一条窗口判据：g → 动几下 → escape → 逐骨世界矩阵与动之前相同；同时 `undo_depth` 不变、没有键被写下。今天前半条是红的（`tests/test_102_a_keyboard_drag_follows_the_pointer.py` 里那一条只判了后半条）。

