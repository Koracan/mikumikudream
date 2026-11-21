#pragma once

#include "core/math.h"

#include <QtCore/QSize>

namespace mmdm {
namespace gui {

//   Not every device puts normalised device coordinates the same way up: Direct3D 11 has y up in NDC, Vulkan has it
//   down. The stages are one file per stage for both backends, so this difference is folded into the matrices a frame
//   is built with and never into a shader (ask QRhi::isYUpInNDC(); a backend name is not the fact).
inline Mat4 clip_camera_matrix(const Mat4 &view_projection, bool y_up_in_ndc) {
    if (y_up_in_ndc)
        return view_projection;
    //   The mirror sits in clip space, after the projection: negating the y row negates y/w, which is the NDC y.
    Mat4 mirrored = view_projection;
    for (int column = 0; column < 4; column++)
        mirrored.m[4 + column] = -view_projection.m[4 + column];
    return mirrored;
}

//   Device pixels (x right, y down) to clip space. One matrix for both conventions: the y row carries the sign the
//   convention asks for, so the y-up arm is the matrix this layer has always uploaded and the other arm differs only
//   in those two cells.
inline Mat4 pixel_matrix_of(const QSize &pixels, bool y_up_in_ndc) {
    Mat4 matrix;
    const float width = static_cast<float>(pixels.width());
    const float height = static_cast<float>(pixels.height());
    if (width <= 0.0f || height <= 0.0f)
        return matrix;
    matrix.m[0] = 2.0f / width;
    matrix.m[3] = -1.0f;
    matrix.m[5] = (y_up_in_ndc ? -2.0f : 2.0f) / height;
    matrix.m[7] = y_up_in_ndc ? 1.0f : -1.0f;
    //   深度落在这条线的正中：这一层既不写也不看深度，两个后端的 0..1 都不受影响。
    matrix.m[11] = 0.5f;
    return matrix;
}

} // namespace gui
} // namespace mmdm
