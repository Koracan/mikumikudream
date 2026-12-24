module;

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

module mmdm.eval;

import mmdm.cpu_render;

namespace mmdm {
namespace {

using cpu_render::MaterialValues;

float clamped(float value) { return std::max(0.0f, std::min(1.0f, value)); }

//   乘算：1 是"这一格没被改写"，权重 1 时整份到它给的那个值，于是中间那一段是两者之间的插值。
//   加算：权重 1 时加满它给的那个值。这两种运算是 PMX 材质形态的那两个数。
void fold(MaterialValues *values, const MorphMaterialOffset &offset, float weight) {
    const bool add = offset.operation == 1;
    const auto cell = [add, weight](float base, float given) {
        return add ? base + given * weight : base * (1.0f + (given - 1.0f) * weight);
    };
    const float diffuse[3] = {offset.diffuse.x, offset.diffuse.y, offset.diffuse.z};
    const float ambient[3] = {offset.ambient.x, offset.ambient.y, offset.ambient.z};
    const float specular[3] = {offset.specular.x, offset.specular.y, offset.specular.z};
    for (int i = 0; i < 3; i++) {
        values->diffuse[i] = clamped(cell(values->diffuse[i], diffuse[i]));
        values->ambient[i] = clamped(cell(values->ambient[i], ambient[i]));
        values->specular[i] = clamped(cell(values->specular[i], specular[i]));
    }
    values->diffuse[3] = clamped(cell(values->diffuse[3], offset.diffuse_opacity));
    //   高光的幂不进 0..1 那一档：它是一个幂，几十也合法。
    values->specular[3] = cell(values->specular[3], offset.specular_power);
}

}

void material_values_of(const ModelAsset &asset, const std::vector<float> &weights,
                        std::vector<cpu_render::MaterialValues> *out) {
    out->assign(asset.materials.size(), MaterialValues{});
    for (std::size_t i = 0; i < asset.materials.size(); i++) {
        const Material &material = asset.materials[i];
        MaterialValues &values = (*out)[i];
        values.diffuse[0] = material.diffuse.x;
        values.diffuse[1] = material.diffuse.y;
        values.diffuse[2] = material.diffuse.z;
        values.diffuse[3] = material.diffuse.w;
        values.ambient[0] = material.ambient.x;
        values.ambient[1] = material.ambient.y;
        values.ambient[2] = material.ambient.z;
        values.specular[0] = material.specular.x;
        values.specular[1] = material.specular.y;
        values.specular[2] = material.specular.z;
        values.specular[3] = material.specular_power;
    }
    for (std::size_t m = 0; m < asset.morphs.size() && m < weights.size(); m++) {
        const float weight = weights[m];
        if (weight == 0.0f)
            continue;
        const Morph &morph = asset.morphs[m];
        if (morph.type != MorphType::Material)
            continue;
        for (const MorphMaterialOffset &offset : morph.materials) {
            if (offset.material < 0 || static_cast<std::size_t>(offset.material) >= out->size())
                continue;
            fold(&(*out)[static_cast<std::size_t>(offset.material)], offset, weight);
        }
    }
}

}
