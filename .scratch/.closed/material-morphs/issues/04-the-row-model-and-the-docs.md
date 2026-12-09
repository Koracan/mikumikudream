# 行模型与文档跟着改

Status: resolved

## 要求

`morph_type_changes_picture(MorphType::Material)` 说 true：它现在真的改画面（gpu 那一张）。
决定记录 `docs/adr/0025`；词汇表补「材质颜色」，改「材质段」与「那一批字节」。

## 落点

`row_model` 那一格的读数是判据能看见的那一半：样机那条材质形态在读数里是 `changes_the_picture: true`。

## Answer

已落地，判据见 `spec.md` 的 Testing Decisions。
