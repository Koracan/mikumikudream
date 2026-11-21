# 票 17：中键转场只能动一下

**Status:** resolved

## Problem Statement

按住中键拖动视口，只动一帧就停住：第二下、第三下移动都不再生效。

## 根因

把 `view_mouse` 并进 `viewport_pointer` 的时候，锚点那一格每一下移动都被写回"没按着"：

```
dragged.pointer_held = phase == "press";
```

于是按下那一下记成"按着"，紧接着的第一下移动把它写成"没按着"，而从第二下起 `if (phase == "move" && !gesture.pointer_held) return;` 当场把每一次移动都丢掉。世界那一侧没有问题：丢的是这一段自己。

## 改了什么

一句：`pointer_held = phase == "press" || (phase == "move" && held)` —— 移动这一下说"键还按着"，锚点就还是按着的。

## 判据

`tests/test_102_a_drag_follows_the_pointer.py` 的第二段（同一个窗口）：按下中键，移动一下渲染一张，再移动两下渲染一张，两张 PNG 的 sha256 必须不同。把这一句改回去，这一条当场红（实测）。

## Comments

与票 14 同一次报告（"g/r 也不能用"同时说的）。两处都在 `viewport_pointer` 合并进来的那一段里，但根因不同：票 14 断的是"不带按钮的移动到底走不走得下去"，本票断的是"带着按钮的移动只走一下"。

