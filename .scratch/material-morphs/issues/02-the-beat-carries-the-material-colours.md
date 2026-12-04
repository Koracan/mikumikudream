# 这一批字节的每拍那一半多一格材质颜色

Status: resolved

## 要求

材质段只剩形态改不了的格子；那几格颜色进 `ViewportBeatHalf`，两个渲染器从 `RenderInstanceView` 拿到它。
gpu 的每段材质 uniform 随骨流的版本重写颜色那几格（结构、贴图与着色资源仍按资产几何命中）。

## 落点

`cpu_render/material_segment.h` 多了 `MaterialValues`（三个 vec4，与着色器那一块同一个形状）；
装配、`render_frame`、窗口两路与 `RenderCoreInstance` 都多了这一格。

## Answer

已落地，判据见 `spec.md` 的 Testing Decisions。
