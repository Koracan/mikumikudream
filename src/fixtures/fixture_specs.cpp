#include "fixtures/fixture_specs.h"

#include "core/sha256.h"
#include "io/text_encoding.h"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {
namespace {

std::string truncate_name(const std::string &utf8, std::size_t limit) {
    const std::string code = io::utf8_to_ansi(utf8);
    if (code.size() <= limit)
        return utf8;
    return io::ansi_to_utf8(code.substr(0, io::cp932_prefix_bytes(code, limit)));
}

}

std::string sha256_hex(const std::vector<std::uint8_t> &data) {
    Sha256 hash;
    if (!data.empty())
        hash.update(data.data(), data.size());
    return hash.hex_digest();
}

Counts counts_of(const io::PmxFile &model) {
    Counts c;
    c.vertices = model.vertices.size();
    c.indices = model.indices.size();
    c.materials = model.materials.size();
    c.bones = model.bones.size();
    c.morphs = model.morphs.size();
    c.frames = model.frames.size();
    c.rigid_bodies = model.rigid_bodies.size();
    c.joints = model.joints.size();
    c.soft_bodies = model.soft_bodies.size();
    return c;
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

}
}
