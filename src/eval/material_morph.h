#pragma once

#include "core/model_asset.h"
#include "cpu_render/material_segment.h"

#include <vector>

namespace mmdm {

//   这一拍的材质颜色：资产里那几格的静置值，按资产里形态的先后被权重不为零的材质形态改写，一个材质一格。
//   两种运算就是 PMX 的那两个数（乘算把一格从 1 挪到它给的那个值，加算在它上面加它给的那个值乘权重）。
//   weights 是求值算完组形态之后的那一份：材质形态读的就是它。
void material_values_of(const ModelAsset &asset, const std::vector<float> &weights,
                        std::vector<cpu_render::MaterialValues> *out);

}
