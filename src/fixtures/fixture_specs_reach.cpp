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
#include "fixtures/fixture_specs_builders.h"
#include "fixtures/fixture_specs_makers.h"
#include "mmd/names.h"

namespace mmdm {
namespace fixtures {

namespace {

const double kReachTiltDegrees = 30.0;

double reach_d_over_l(std::uint32_t frame) {
    const double coarse = 0.005 * double(frame < 60 ? frame : 60);
    const double fine = frame > 60 ? 0.001 * double(frame - 60) : 0.0;
    return 0.60 + coarse + fine;
}

void reach_direction(double out[3]) {
    const double tilt = kReachTiltDegrees * 3.14159265358979323846 / 180.0;
    out[0] = 0.0;
    out[1] = -std::cos(tilt);
    out[2] = std::sin(tilt);
}

struct LegChainGeometry {
    double hip[3] = {0.0, 0.0, 0.0};
    double ik[3] = {0.0, 0.0, 0.0};
    double l1 = 0.0;
    double l2 = 0.0;
};

double reach_distance3(const float a[3], const float b[3]) {
    const double dx = double(a[0]) - double(b[0]);
    const double dy = double(a[1]) - double(b[1]);
    const double dz = double(a[2]) - double(b[2]);
    return std::sqrt(dx * dx + dy * dy + dz * dz);
}

const io::PmxBone *find_bone_by_name_en(const io::PmxFile &model, const char *name_en) {
    for (const io::PmxBone &bone : model.bones)
        if (bone.name_en == name_en)
            return &bone;
    return nullptr;
}

void copy_origin(const io::PmxBone *bone, double out[3]) {
    if (bone == nullptr)
        return;
    out[0] = double(bone->position[0]);
    out[1] = double(bone->position[1]);
    out[2] = double(bone->position[2]);
}

LegChainGeometry read_leg_chain(const io::PmxFile &model, const char *hip_en, const char *knee_en, const char *ankle_en,
                                const char *ik_en) {
    LegChainGeometry chain;
    const io::PmxBone *hip = find_bone_by_name_en(model, hip_en);
    const io::PmxBone *knee = find_bone_by_name_en(model, knee_en);
    const io::PmxBone *ankle = find_bone_by_name_en(model, ankle_en);
    const io::PmxBone *ik = find_bone_by_name_en(model, ik_en);
    copy_origin(hip, chain.hip);
    copy_origin(ik, chain.ik);
    if (hip != nullptr && knee != nullptr)
        chain.l1 = reach_distance3(hip->position, knee->position);
    if (knee != nullptr && ankle != nullptr)
        chain.l2 = reach_distance3(knee->position, ankle->position);
    return chain;
}

io::VmdFile make_reach_sweep_motion(const std::string &model_name, const std::string &ik_bone,
                                    const LegChainGeometry &chain, std::uint32_t last_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    double u[3];
    reach_direction(u);
    const double length = chain.l1 + chain.l2;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const double d = reach_d_over_l(frame) * length;
        const double target[3] = {chain.hip[0] + d * u[0], chain.hip[1] + d * u[1], chain.hip[2] + d * u[2]};
        io::VmdBoneKey key = bone_key(ik_bone, frame, float(target[0] - chain.ik[0]), float(target[1] - chain.ik[1]),
                                      float(target[2] - chain.ik[2]));
        for (int c = 0; c < 4; ++c)
            key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

}

Fixture make_single_leg_ik_near_reach() {
    const Fixture base = make_single_leg_ik();
    Fixture f;
    f.id = "single-leg-ik-near-reach";
    f.has_pmx = false;
    f.serves = "43";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = read_leg_chain(base.pmx, "hip", "knee", "ankle", "leg_ik");
    f.vmd = make_reach_sweep_motion(base.pmx.model_name, original_bone_name(base.pmx, "leg_ik"), chain, 120);
    return f;
}

LegChainGeometry miku_leg_chain() {
    const double kHip[3] = {0.896440029, 11.3646402, -0.337760061};
    const double kKnee[3] = {0.972199976, 6.34978008, -0.0174900591};
    const double kAnkle[3] = {1.01300001, 0.795060158, 0.680529952};
    const double kIk[3] = {1.01300001, 0.795060039, 0.680530012};
    LegChainGeometry chain;
    for (int i = 0; i < 3; ++i) {
        chain.hip[i] = kHip[i];
        chain.ik[i] = kIk[i];
    }
    const auto distance = [](const double a[3], const double b[3]) {
        const double dx = a[0] - b[0], dy = a[1] - b[1], dz = a[2] - b[2];
        return std::sqrt(dx * dx + dy * dy + dz * dz);
    };
    chain.l1 = distance(kHip, kKnee);
    chain.l2 = distance(kKnee, kAnkle);
    return chain;
}

Fixture make_miku_leg_ik_near_reach() {
    Fixture f;
    f.id = "miku-leg-ik-near-reach";
    f.has_pmx = false;
    f.serves = "43";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_reach_sweep_motion(mmd::names::kSampleModelTdaMiku, mmd::names::kMmdBoneLeftLegIk, chain, 120);
    return f;
}

namespace {

void theta_reach_direction(double tilt_degrees, double out[3]) {
    const double tilt = tilt_degrees * 3.14159265358979323846 / 180.0;
    out[0] = 0.0;
    out[1] = -std::cos(tilt);
    out[2] = std::sin(tilt);
}

double theta_reach_d_over_l(std::uint32_t frame) {
    if (frame > 110)
        return 0.96;
    const double coarse = 0.005 * double(frame < 60 ? frame : 60);
    const double fine = frame > 60 ? 0.001 * double(frame - 60) : 0.0;
    return 0.60 + coarse + fine;
}

io::VmdFile make_theta_reach_sweep_motion(const std::string &model_name, const std::string &ik_bone,
                                          const LegChainGeometry &chain, double tilt_degrees,
                                          std::uint32_t last_frame) {
    io::VmdFile vmd;
    vmd.version = 2;
    vmd.model_name = model_name;
    double u[3];
    theta_reach_direction(tilt_degrees, u);
    const double length = chain.l1 + chain.l2;
    for (std::uint32_t frame = 0; frame <= last_frame; ++frame) {
        const double d = theta_reach_d_over_l(frame) * length;
        const double target[3] = {chain.hip[0] + d * u[0], chain.hip[1] + d * u[1], chain.hip[2] + d * u[2]};
        io::VmdBoneKey key = bone_key(ik_bone, frame, float(target[0] - chain.ik[0]), float(target[1] - chain.ik[1]),
                                      float(target[2] - chain.ik[2]));
        for (int c = 0; c < 4; ++c)
            key.curve[c] = curve(20, 20, 107, 107);
        vmd.bone_keys.push_back(key);
    }
    return vmd;
}

const double kTiltZeroDegrees = 0.0;
const double kTiltTenDegrees = 10.0;

}

Fixture make_single_leg_ik_near_reach_theta10() {
    const Fixture base = make_single_leg_ik();
    Fixture f;
    f.id = "single-leg-ik-near-reach-theta10";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = read_leg_chain(base.pmx, "hip", "knee", "ankle", "leg_ik");
    f.vmd = make_theta_reach_sweep_motion(base.pmx.model_name, original_bone_name(base.pmx, "leg_ik"), chain,
                                          kTiltTenDegrees, 120);
    return f;
}

Fixture make_miku_leg_ik_near_reach_theta3p75() {
    Fixture f;
    f.id = "miku-leg-ik-near-reach-theta3p75";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_theta_reach_sweep_motion(mmd::names::kSampleModelTdaMiku, mmd::names::kMmdBoneLeftLegIk, chain,
                                          kTiltZeroDegrees, 120);
    return f;
}

Fixture make_miku_leg_ik_near_reach_theta6p40() {
    Fixture f;
    f.id = "miku-leg-ik-near-reach-theta6p40";
    f.has_pmx = false;
    f.serves = "43b";
    f.vmd_kind = VmdKind::kModelMotion;
    f.measures = VmdSegment::kNone;
    const LegChainGeometry chain = miku_leg_chain();
    f.vmd = make_theta_reach_sweep_motion(mmd::names::kSampleModelTdaMiku, mmd::names::kMmdBoneLeftLegIk, chain,
                                          kTiltTenDegrees, 120);
    return f;
}
}
}
