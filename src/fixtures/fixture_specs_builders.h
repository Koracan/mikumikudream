#pragma once

#include "io/pmx_file.h"
#include "io/vmd_file.h"
#include "cstdint"
#include "string"

namespace mmdm {
namespace fixtures {

inline constexpr const char *kLegacyCameraViolation =
    "a model motion carrying a 3-key camera segment: the bytes are frozen (registered, never regenerated)";

void make_tube(io::PmxFile &model, int first_bone, int bone_count, float height);
io::PmxBone make_bone(const std::string &name, const std::string &name_en, std::int32_t parent, float x, float y,
                      float z);
void add_material(io::PmxFile &model, const std::string &name, std::int32_t index_count);
void add_root_frame(io::PmxFile &model, bool with_exp);
io::PmxMorphVertexOffset vtx_offset(std::int32_t index, float x, float y, float z);
void add_test_vertex_morph(io::PmxFile &model);
io::VmdBezier curve(std::uint8_t x1, std::uint8_t y1, std::uint8_t x2, std::uint8_t y2);
io::VmdBoneKey bone_key(const std::string &name, std::uint32_t frame, float x, float y, float z);
std::string original_bone_name(const io::PmxFile &model, const std::string &name_en);
std::string legacy_camera_violation_with_ik();
void add_camera_track(io::VmdFile &vmd, std::uint32_t last_frame);
io::VmdFile make_host_motion(const std::string &model_name, const std::string &bone, std::uint32_t last_frame,
                             float step_x, float degrees_per_frame);

}
}
