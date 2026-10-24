#include "operators/registry.h"

#include "core/sha256.h"
#include "fixtures/probe.h"
#include "io/pmx_file.h"
#include "io/text_encoding.h"
#include "io/vmd_file.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include "fixtures/fixture_specs.h"

#include "fixtures/fixture_specs.h"
#include "fixtures/fixture_specs_makers.h"

namespace mmdm {
namespace fixtures {

std::string sha256_hex(const std::vector<std::uint8_t> &data) {
    Sha256 hash;
    if (!data.empty())
        hash.update(data.data(), data.size());
    return hash.hex_digest();
}

const char *kLogicalPrefix = "assets/fixtures/";

Counts counts_of(const io::PmxFile &m) {
    Counts c;
    c.vertices = m.vertices.size();
    c.indices = m.indices.size();
    c.materials = m.materials.size();
    c.bones = m.bones.size();
    c.morphs = m.morphs.size();
    c.frames = m.frames.size();
    c.rigid_bodies = m.rigid_bodies.size();
    c.joints = m.joints.size();
    c.soft_bodies = m.soft_bodies.size();
    return c;
}

std::string truncate_name(const std::string &utf8, std::size_t limit) {
    const std::string code = io::utf8_to_ansi(utf8);
    if (code.size() <= limit)
        return utf8;
    return io::ansi_to_utf8(code.substr(0, io::cp932_prefix_bytes(code, limit)));
}

io::VmdFile expected_vmd(const io::VmdFile &spec) {
    io::VmdFile out = spec;
    out.model_name = truncate_name(out.model_name, 20);
    for (io::VmdBoneKey &key : out.bone_keys)
        key.bone_name = truncate_name(key.bone_name, 15);
    for (io::VmdMorphKey &key : out.morph_keys)
        key.morph_name = truncate_name(key.morph_name, 15);
    for (io::VmdIkKey &key : out.ik_keys)
        for (io::VmdIkEnable &entry : key.ik_enables)
            entry.bone_name = truncate_name(entry.bone_name, 15);
    return out;
}

const char *segment_name(VmdSegment segment) {
    switch (segment) {
    case VmdSegment::kBone:
        return "bone";
    case VmdSegment::kMorph:
        return "morph";
    case VmdSegment::kCamera:
        return "camera";
    case VmdSegment::kLight:
        return "light";
    case VmdSegment::kIk:
        return "ik";
    case VmdSegment::kNone:
        break;
    }
    return "none";
}

bool is_optional_segment(VmdSegment segment) { return segment == VmdSegment::kCamera || segment == VmdSegment::kLight; }

std::vector<VmdSegment> optional_segments_before(VmdSegment segment) {
    std::vector<VmdSegment> out;
    const std::vector<VmdSegment> order = {VmdSegment::kBone, VmdSegment::kMorph, VmdSegment::kCamera,
                                           VmdSegment::kLight, VmdSegment::kIk};
    for (VmdSegment candidate : order) {
        if (static_cast<int>(candidate) >= static_cast<int>(segment))
            break;
        if (is_optional_segment(candidate))
            out.push_back(candidate);
    }
    return out;
}

std::vector<VmdSegment> tracks_of(const io::VmdFile &vmd) {
    std::vector<VmdSegment> out;
    if (!vmd.bone_keys.empty())
        out.push_back(VmdSegment::kBone);
    if (!vmd.morph_keys.empty())
        out.push_back(VmdSegment::kMorph);
    if (!vmd.camera_keys.empty())
        out.push_back(VmdSegment::kCamera);
    if (!vmd.light_keys.empty())
        out.push_back(VmdSegment::kLight);
    if (!vmd.ik_keys.empty())
        out.push_back(VmdSegment::kIk);
    return out;
}

std::string channel_discipline_problem(VmdSegment measures, const std::vector<VmdSegment> &tracks) {
    if (measures == VmdSegment::kNone)
        return {};
    const std::string name = segment_name(measures);
    if (std::find(tracks.begin(), tracks.end(), measures) == tracks.end())
        return "declares it measures the " + name +
               " segment, but this VMD has no such segment (declaration does not match content)";
    std::string blocking;
    for (VmdSegment candidate : optional_segments_before(measures)) {
        if (std::find(tracks.begin(), tracks.end(), candidate) == tracks.end())
            continue;
        if (!blocking.empty())
            blocking += " / ";
        blocking += segment_name(candidate);
    }
    if (blocking.empty())
        return {};
    return "declares it measures the " + name + " segment, but a non-empty " + blocking +
           " segment precedes it -- measured cause (plan 21.4): a non-empty camera segment makes real MMD stop reading every segment after it, so \"" +
           name + " segment was not read\" would masquerade as \"different semantics\"";
}

const char *vmd_kind_name(VmdKind kind) {
    switch (kind) {
    case VmdKind::kModelMotion:
        return "model_motion";
    case VmdKind::kCameraMotion:
        return "camera_motion";
    }
    return "none";
}

std::string vmd_class_problem(VmdKind kind, const io::VmdFile &vmd) {
    const std::vector<VmdSegment> tracks = tracks_of(vmd);
    const auto has = [&tracks](VmdSegment segment) {
        return std::find(tracks.begin(), tracks.end(), segment) != tracks.end();
    };
    if (kind == VmdKind::kCameraMotion) {
        std::string model_channels;
        for (VmdSegment segment : {VmdSegment::kBone, VmdSegment::kMorph, VmdSegment::kIk}) {
            if (!has(segment))
                continue;
            if (!model_channels.empty())
                model_channels += " / ";
            model_channels += segment_name(segment);
        }
        if (!model_channels.empty())
            return "declares camera motion, but carries the model channels " + model_channels +
                   " -- camera motion and model motion are two separate files in MMD (a model motion must not carry camera frames; "
                   "a camera motion must not carry bone/morph/IK segments)";
        if (!has(VmdSegment::kCamera))
            return "declares camera motion, but has not a single camera key (declaration does not match content)";
        return {};
    }
    std::string optional;
    for (VmdSegment segment : {VmdSegment::kCamera, VmdSegment::kLight}) {
        if (!has(segment))
            continue;
        if (!optional.empty())
            optional += " / ";
        optional += segment_name(segment);
    }
    if (!optional.empty())
        return "declares model motion, but carries the " + optional +
               " segment -- MMD's convention is that camera motion is a separate file (a model motion with camera frames is unreasonable under any reading), "
               "and plan 21.4 measured that a non-empty camera segment makes MMD stop reading every segment after it";
    if (!has(VmdSegment::kBone) && !has(VmdSegment::kMorph))
        return "declares model motion, but both the bone keys and the morph keys are empty (declaration does not match content)";
    return {};
}

std::vector<Fixture> make_fixtures() {
    return {make_single_body_drop(),
            make_single_joint_pendulum(),
            make_chain_hang(),
            make_single_leg_ik(),
            make_append_chain(),
            make_collision_pair(),
            make_pmx21_soft_body(),
            make_append_translate(),
            make_ik_toggle(true, true, "ik-toggle-on"),
            make_ik_toggle(false, true, "ik-toggle-off"),
            make_deform_after_physics(),
            make_sdef_skin(),
            make_pendulum_tilt(),
            make_pendulum_free(),
            make_ik_toggle(true, false, "ik-toggle-on-nocam"),
            make_ik_toggle(false, false, "ik-toggle-off-nocam"),
            make_camera_motion(),
            make_append_keys(),
            make_single_leg_ik_near_reach(),
            make_miku_leg_ik_near_reach(),
            make_single_leg_ik_near_reach_theta10(),
            make_miku_leg_ik_near_reach_theta3p75(),
            make_miku_leg_ik_near_reach_theta6p40(),
            make_content_rich(),
            make_degenerate_clamp(),
            make_two_key_attribution(),
            make_shrinkable_tail(),
            make_chain_pinned(),
            make_chain_hang_under_bend("chain-mode2-hang", io::PmxPhysicsMode::DynamicWithBonePosition),
            make_chain_hang_under_bend("chain-mode1-hang", io::PmxPhysicsMode::Dynamic),
            make_append_physics_host(),
            make_two_material_faces(),
            make_two_material_shared_vertex(),
            make_material_facts(),
            make_two_facing_quads(),
            make_blend_back_to_front(),
            make_blend_front_to_back(),
            make_toon_ramps(),
            make_sphere_maps(),
            make_shading_facts(),
            make_structure_groups()};
}

}
}
