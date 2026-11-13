#pragma once

#include "core/merkle.h"

#include "core/model_asset.h"

#include <cstddef>
#include <string>

namespace mmdm {
namespace values {

//   一帧的身份就是"同一份"的全部答案：帧号、起始帧、预览、内容序号、编辑版本、骨数/顶点数。
struct TimelineFrameIdentity {
    FrameIndex frame = 0;
    int start_frame = 0;
    std::string preview;
    //   The view's frame key: the cells of the view that change what this frame evaluates to.
    Identity view;
    long long sequence = 0;
    Identity edit_version;
    std::size_t bones = 0;
    std::size_t vertices = 0;
    std::string text() const;
};

//   那一格廉价水印（姿态）是"这一帧的字节变了没有"的水印，不是内容摘要：它不蒙皮、不喂顶点与骨矩阵。
struct TimelineFrameState {
    bool present = false;
    FrameIndex frame = 0;
    TimelineFrameIdentity identity;
    std::string pose_sha256;
    bool physics_advanced = false;
};

//   点名要一帧的内容摘要时它交出来的那几格：六份流的 sha256、它们的合并，以及喂进去的骨数/顶点数。
struct TimelineFrameDigests {
    std::string bone_sha256;
    std::string world_sha256;
    std::string local_sha256;
    std::string vertex_sha256;
    std::string normal_sha256;
    std::string pose_sha256;
    std::string digest;
    std::size_t bone_count = 0;
    std::size_t vertex_count = 0;
    bool physics_advanced = false;
};

} // namespace values
}
