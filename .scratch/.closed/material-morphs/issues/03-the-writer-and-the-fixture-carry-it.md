# 写侧与样机：材质形态有字节可写、有样机可判

Status: resolved

## 要求

PMX 写侧补上材质形态（漫反射是 rgba 四格）；语言的 `morph_material` 记录与 `type=material` 一起进来；
`fixtures/specs/material-morph.spec` 登记为一份样机。

## 落点

写侧那一格原来的「写侧不支持」退场；样机的两份材质里只有一份被改写，于是图上两块颜色分得开。

## Answer

已落地，判据见 `spec.md` 的 Testing Decisions。
