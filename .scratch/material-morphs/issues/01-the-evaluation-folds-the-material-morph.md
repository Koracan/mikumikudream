# 求值把材质形态折成这一拍的材质颜色

Status: resolved

## 要求

`material_values_of(asset, weights)`：静置值 + 权重不为零的材质形态，两个运算按 PMX 的那两个数算。
它排在组形态传播之后，结果进 `ModelEvaluation`，与骨骼偏移同一趟。

## 落点

`src/eval/material_morph.{h,cpp}` 是新的一处；`skeleton_evaluator` 的 `apply_morphs` 末尾调它，`collect_one` 与骨矩阵、形态权重一起交出去。

## Answer

已落地，判据见 `spec.md` 的 Testing Decisions。
