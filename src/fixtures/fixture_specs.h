#pragma once

#include "io/pmx_file.h"
#include "io/vmd_file.h"

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {

extern const char* kLogicalPrefix;

std::string sha256_hex(const std::vector<std::uint8_t>& data);

struct Counts {
    std::size_t vertices = 0, indices = 0, materials = 0, bones = 0, morphs = 0, frames = 0,
                rigid_bodies = 0, joints = 0, soft_bodies = 0;
};

Counts counts_of(const io::PmxFile& model);

std::string truncate_name(const std::string& utf8, std::size_t limit);
io::VmdFile expected_vmd(const io::VmdFile& spec);

enum class VmdSegment : int {
    kNone = -1,
    kBone = 0,
    kMorph = 1,
    kCamera = 2,
    kLight = 3,
    kIk = 4,
};

const char* segment_name(VmdSegment segment);

bool is_optional_segment(VmdSegment segment);

std::vector<VmdSegment> optional_segments_before(VmdSegment segment);

std::vector<VmdSegment> tracks_of(const io::VmdFile& vmd);

std::string channel_discipline_problem(VmdSegment measures, const std::vector<VmdSegment>& tracks);

enum class VmdKind : int {
    kModelMotion = 0,
    kCameraMotion = 1,
};

const char* vmd_kind_name(VmdKind kind);

std::string vmd_class_problem(VmdKind kind, const io::VmdFile& vmd);

struct Fixture {
    std::string id;
    std::string serves;
    io::PmxFile pmx;
    io::VmdFile vmd;
    bool has_pmx = true;
    bool has_vmd = true;
    bool has_second_pmx = false;
    io::PmxFile pmx_second;

    VmdSegment measures = VmdSegment::kNone;
    VmdKind vmd_kind = VmdKind::kModelMotion;
    std::string known_pollution;
};

std::vector<Fixture> make_fixtures();

}
}
