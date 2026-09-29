#include "fixtures/probe.h"

#include "io/text_encoding.h"

#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>

namespace mmdm {
namespace fixtures {
namespace {

std::string str_of(double v) {
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%.9g", v);
    return buf;
}
std::string str_of(int v) { return std::to_string(v); }
std::string str_of(unsigned v) { return std::to_string(v); }
std::string str_of(bool v) { return v ? "true" : "false"; }
std::string str_of(const std::string& v) { return "\"" + v + "\""; }

// 只按字节走的读取器：越界/数据不合理一律置 bad + 写明原因，绝不未定义行为。
struct Reader {
    const std::vector<std::uint8_t>& d;
    std::size_t o = 0;
    bool bad = false;
    std::string err;
    const char* section = "header";
    std::size_t item = 0;

    explicit Reader(const std::vector<std::uint8_t>& bytes) : d(bytes) {}

    std::string where(const char* field) const {
        return std::string(section) + "[" + std::to_string(item) + "]." + field;
    }
    void fail(const char* field, const std::string& why) {
        if (bad) return;
        bad = true;
        err = "at byte " + std::to_string(o) + " (" + where(field) + "): " + why;
    }
    bool need(std::size_t n, const char* field) {
        if (o + n > d.size()) {
            fail(field, "needs " + std::to_string(n) + " bytes but only " +
                        std::to_string(d.size() > o ? d.size() - o : 0) + " of " + std::to_string(d.size()) +
                        " remain (truncated?)");
            return false;
        }
        return true;
    }
    std::uint8_t u8(const char* field) {
        if (!need(1, field)) return 0;
        return d[o++];
    }
    std::uint16_t u16(const char* field) {
        if (!need(2, field)) return 0;
        const std::uint16_t v = static_cast<std::uint16_t>(d[o] | (d[o + 1] << 8));
        o += 2;
        return v;
    }
    std::uint32_t u32(const char* field) {
        if (!need(4, field)) return 0;
        std::uint32_t v = 0;
        for (int i = 0; i < 4; ++i) v |= std::uint32_t(d[o + std::size_t(i)]) << (8 * i);
        o += 4;
        return v;
    }
    std::int32_t i32(const char* field) { return static_cast<std::int32_t>(u32(field)); }
    float f32(const char* field) {
        const std::uint32_t bits = u32(field);
        float v = 0.0f;
        std::memcpy(&v, &bits, 4);
        return v;
    }
    void skip(std::size_t n, const char* field) {
        if (need(n, field)) o += n;
    }
    void vec(float* out, int n, const char* field) {
        for (int i = 0; i < n; ++i) out[i] = f32(field);
    }
    std::int32_t index(int size, const char* field) {
        if (size == 1) {
            const std::uint8_t v = u8(field);
            return v == 0xff ? -1 : static_cast<std::int32_t>(v);
        }
        if (size == 2) {
            const std::uint16_t v = u16(field);
            return v == 0xffff ? -1 : static_cast<std::int32_t>(v);
        }
        if (size == 4) return i32(field);
        fail(field, "unsupported index size " + std::to_string(size));
        return -1;
    }
    std::string text(std::uint8_t encoding, const char* field) {
        const std::int32_t n = i32(field);
        if (n < 0) {
            fail(field, "negative string length " + std::to_string(n));
            return std::string();
        }
        if (!need(static_cast<std::size_t>(n), field)) return std::string();
        const std::string raw(reinterpret_cast<const char*>(&d[o]), static_cast<std::size_t>(n));
        o += static_cast<std::size_t>(n);
        return encoding == 0 ? io::utf16le_to_utf8(raw) : raw;
    }
    // VMD 的定长文本字段：截到第一个 0 字节，再按 CP932 解回 UTF-8。
    std::string fixed_text(std::size_t field_size, const char* field) {
        if (!need(field_size, field)) return std::string();
        std::size_t n = 0;
        while (n < field_size && d[o + n] != 0) ++n;
        const std::string raw(reinterpret_cast<const char*>(&d[o]), n);
        o += field_size;
        return io::ansi_to_utf8(raw);
    }
};

bool check_index_size(const std::uint8_t size, const char* what, std::string* err) {
    if (size == 1 || size == 2 || size == 4) return true;
    if (err != nullptr) *err = std::string("header: ") + what + " must be 1, 2 or 4 (got " + std::to_string(size) + ")";
    return false;
}

// ---- 逐字段比对的小工具 ----
template <typename T>
void eq(std::vector<std::string>& p, const std::string& ctx, const char* what, const T& got, const T& want) {
    if (!(got == want)) p.push_back(ctx + "." + what + ": got " + str_of(got) + ", want " + str_of(want));
}

void eq_floats(std::vector<std::string>& p, const std::string& ctx, const char* what, const float* got,
               const float* want, int n) {
    for (int i = 0; i < n; ++i) eq(p, ctx, (std::string(what) + "[" + std::to_string(i) + "]").c_str(), got[i], want[i]);
}

// 定长名字段的**原字节**（票 25 / 55b）：spec 里带 raw_name_field 的记录，判据是「写出的那 15 个字节
// 逐字节等于 spec 的」—— 而不是「解码出来的名字相等」：那种样机的名字段**故意不是合法 CP932**
// （我们的读侧必须把原字节原样带走），解码结果本来就不是判据。反方向也判得住：spec 声明了原字节、
// 文件里却没带（读出来是空）⇒ 这条红。
std::string hex_of_bytes(const std::vector<std::uint8_t>& bytes) {
    static const char* kDigits = "0123456789abcdef";
    std::string out;
    out.reserve(bytes.size() * 2);
    for (std::uint8_t value : bytes) {
        out.push_back(kDigits[(value >> 4) & 0x0f]);
        out.push_back(kDigits[value & 0x0f]);
    }
    return out;
}

template <typename T>
bool eq_size(std::vector<std::string>& p, const std::string& ctx, const char* what, const std::vector<T>& got,
             const std::vector<T>& want) {
    if (got.size() == want.size()) return true;
    p.push_back(ctx + "." + what + ": count got " + std::to_string(got.size()) + ", want " + std::to_string(want.size()));
    return false;
}

const std::size_t kMaxReasonableCount = 20'000'000;

}  // namespace

bool read_file_bytes(const std::string& path, std::vector<std::uint8_t>& out, std::string* err) {
    std::ifstream file(std::filesystem::path(io::utf8_to_wide(path)), std::ios::binary);
    if (!file) {
        if (err != nullptr) *err = "cannot open: " + path;
        return false;
    }
    file.seekg(0, std::ios::end);
    const std::streamoff size = file.tellg();
    file.seekg(0, std::ios::beg);
    out.resize(static_cast<std::size_t>(size < 0 ? 0 : size));
    if (!out.empty()) file.read(reinterpret_cast<char*>(out.data()), std::streamsize(out.size()));
    return true;
}

// ============================ PMX ============================

bool parse_pmx(const std::vector<std::uint8_t>& bytes, io::PmxFile& out, std::string* err) {
    if (bytes.size() < 4 || bytes[0] != 'P' || bytes[1] != 'M' || bytes[2] != 'X' || bytes[3] != ' ') {
        if (err != nullptr) *err = "bad magic (expected \"PMX \")";
        return false;
    }
    Reader r(bytes);
    r.o = 4;
    out.version = r.f32("version");
    const std::uint8_t setting_count = r.u8("setting.count");
    out.setting.encoding = static_cast<io::PmxEncoding>(r.u8("setting.encoding"));
    out.setting.additional_uv = r.u8("setting.additional_uv");
    out.setting.vertex_index_size = r.u8("setting.vertex_index_size");
    out.setting.texture_index_size = r.u8("setting.texture_index_size");
    out.setting.material_index_size = r.u8("setting.material_index_size");
    out.setting.bone_index_size = r.u8("setting.bone_index_size");
    out.setting.morph_index_size = r.u8("setting.morph_index_size");
    out.setting.rigidbody_index_size = r.u8("setting.rigidbody_index_size");
    for (std::uint8_t i = 8; i < setting_count; ++i) r.skip(1, "setting.extra");
    if (r.bad) { if (err != nullptr) *err = r.err; return false; }
    if (setting_count < 8) { if (err != nullptr) *err = "header: setting count < 8"; return false; }
    if (out.version != 2.0f && out.version != 2.1f) {
        if (err != nullptr) *err = "unsupported PMX version " + str_of(double(out.version));
        return false;
    }
    if (static_cast<int>(out.setting.encoding) > 1) { if (err != nullptr) *err = "header: bad encoding"; return false; }
    if (out.setting.additional_uv > 4) { if (err != nullptr) *err = "header: additional_uv > 4"; return false; }
    if (!check_index_size(out.setting.vertex_index_size, "vertex_index_size", err) ||
        !check_index_size(out.setting.texture_index_size, "texture_index_size", err) ||
        !check_index_size(out.setting.material_index_size, "material_index_size", err) ||
        !check_index_size(out.setting.bone_index_size, "bone_index_size", err) ||
        !check_index_size(out.setting.morph_index_size, "morph_index_size", err) ||
        !check_index_size(out.setting.rigidbody_index_size, "rigidbody_index_size", err))
        return false;

    const std::uint8_t enc = static_cast<std::uint8_t>(out.setting.encoding);
    r.section = "model_info";
    out.model_name = r.text(enc, "model_name");
    out.model_name_en = r.text(enc, "model_name_en");
    out.model_comment = r.text(enc, "model_comment");
    out.model_comment_en = r.text(enc, "model_comment_en");

    r.section = "vertices";
    const std::int32_t vertex_count = r.i32("count");
    if (vertex_count < 0 || std::size_t(vertex_count) > kMaxReasonableCount) { r.fail("count", "unreasonable vertex count"); }
    out.vertices.clear();
    for (std::int32_t i = 0; i < vertex_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::PmxVertex v;
        r.vec(v.position, 3, "position");
        r.vec(v.normal, 3, "normal");
        r.vec(v.uv, 2, "uv");
        v.additional_uv.resize(std::size_t(out.setting.additional_uv) * 4);
        for (float& value : v.additional_uv) value = r.f32("additional_uv");
        const std::uint8_t type = r.u8("skinning_type");
        v.skinning.type = static_cast<io::PmxSkinningType>(type);
        switch (type) {
            case 0:
                v.skinning.bone_index[0] = r.index(out.setting.bone_index_size, "skinning.bone_index");
                break;
            case 1:
                v.skinning.bone_index[0] = r.index(out.setting.bone_index_size, "skinning.bone_index[0]");
                v.skinning.bone_index[1] = r.index(out.setting.bone_index_size, "skinning.bone_index[1]");
                v.skinning.bone_weight[0] = r.f32("skinning.bone_weight");
                v.skinning.bone_weight[1] = 1.0f - v.skinning.bone_weight[0];
                break;
            case 2:
            case 4:
                for (int k = 0; k < 4; ++k)
                    v.skinning.bone_index[k] = r.index(out.setting.bone_index_size, "skinning.bone_index");
                for (int k = 0; k < 4; ++k) v.skinning.bone_weight[k] = r.f32("skinning.bone_weight");
                break;
            case 3:
                v.skinning.bone_index[0] = r.index(out.setting.bone_index_size, "skinning.bone_index[0]");
                v.skinning.bone_index[1] = r.index(out.setting.bone_index_size, "skinning.bone_index[1]");
                v.skinning.bone_weight[0] = r.f32("skinning.bone_weight");
                v.skinning.bone_weight[1] = 1.0f - v.skinning.bone_weight[0];
                r.vec(v.skinning.sdef_c, 3, "sdef_c");
                r.vec(v.skinning.sdef_r0, 3, "sdef_r0");
                r.vec(v.skinning.sdef_r1, 3, "sdef_r1");
                break;
            default:
                r.fail("skinning_type", "unknown skinning type " + std::to_string(type));
                break;
        }
        v.edge = r.f32("edge");
        out.vertices.push_back(v);
    }

    r.section = "indices";
    r.item = 0;
    const std::int32_t index_count = r.i32("count");
    if (index_count < 0 || std::size_t(index_count) > kMaxReasonableCount) r.fail("count", "unreasonable index count");
    out.indices.clear();
    for (std::int32_t i = 0; i < index_count && !r.bad; ++i)
        out.indices.push_back(r.index(out.setting.vertex_index_size, "vertex_index"));

    r.section = "textures";
    const std::int32_t texture_count = r.i32("count");
    if (texture_count < 0 || std::size_t(texture_count) > kMaxReasonableCount) r.fail("count", "unreasonable texture count");
    out.textures.clear();
    for (std::int32_t i = 0; i < texture_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        out.textures.push_back(r.text(enc, "texture"));
    }

    r.section = "materials";
    const std::int32_t material_count = r.i32("count");
    if (material_count < 0 || std::size_t(material_count) > kMaxReasonableCount) r.fail("count", "unreasonable material count");
    out.materials.clear();
    for (std::int32_t i = 0; i < material_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::PmxMaterial m;
        m.name = r.text(enc, "name");
        m.name_en = r.text(enc, "name_en");
        r.vec(m.diffuse, 4, "diffuse");
        r.vec(m.specular, 3, "specular");
        m.specularity = r.f32("specularity");
        r.vec(m.ambient, 3, "ambient");
        m.draw_flag = r.u8("draw_flag");
        r.vec(m.edge_color, 4, "edge_color");
        m.edge_size = r.f32("edge_size");
        m.diffuse_texture_index = r.index(out.setting.texture_index_size, "diffuse_texture_index");
        m.sphere_texture_index = r.index(out.setting.texture_index_size, "sphere_texture_index");
        m.sphere_mode = r.u8("sphere_mode");
        m.common_toon = r.u8("common_toon");
        m.toon_texture_index = m.common_toon != 0 ? static_cast<std::int32_t>(r.u8("toon_texture_index"))
                                                  : r.index(out.setting.texture_index_size, "toon_texture_index");
        m.memo = r.text(enc, "memo");
        m.index_count = r.i32("index_count");
        out.materials.push_back(m);
    }

    r.section = "bones";
    const std::int32_t bone_count = r.i32("count");
    if (bone_count < 0 || std::size_t(bone_count) > kMaxReasonableCount) r.fail("count", "unreasonable bone count");
    out.bones.clear();
    for (std::int32_t i = 0; i < bone_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::PmxBone bone;
        bone.name = r.text(enc, "name");
        bone.name_en = r.text(enc, "name_en");
        r.vec(bone.position, 3, "position");
        bone.parent_index = r.index(out.setting.bone_index_size, "parent_index");
        bone.layer = r.i32("layer");
        bone.flags = r.u16("flags");
        if ((bone.flags & io::pmx_bone_flag::kTailIsBone) != 0)
            bone.tail_bone_index = r.index(out.setting.bone_index_size, "tail_bone_index");
        else
            r.vec(bone.tail_offset, 3, "tail_offset");
        if ((bone.flags & (io::pmx_bone_flag::kAppendRotate | io::pmx_bone_flag::kAppendMove)) != 0) {
            bone.append_parent_index = r.index(out.setting.bone_index_size, "append_parent_index");
            bone.append_weight = r.f32("append_weight");
        }
        if ((bone.flags & io::pmx_bone_flag::kFixedAxis) != 0) r.vec(bone.fixed_axis, 3, "fixed_axis");
        if ((bone.flags & io::pmx_bone_flag::kLocalAxis) != 0) {
            r.vec(bone.local_axis_x, 3, "local_axis_x");
            r.vec(bone.local_axis_y, 3, "local_axis_y");
        }
        if ((bone.flags & io::pmx_bone_flag::kExternalParent) != 0) bone.external_key = r.i32("external_key");
        if ((bone.flags & io::pmx_bone_flag::kIk) != 0) {
            bone.ik_target_bone_index = r.index(out.setting.bone_index_size, "ik_target_bone_index");
            bone.ik_loop = r.i32("ik_loop");
            bone.ik_angle_limit = r.f32("ik_angle_limit");
            const std::int32_t link_count = r.i32("ik_link_count");
            if (link_count < 0 || std::size_t(link_count) > kMaxReasonableCount)
                r.fail("ik_link_count", "unreasonable IK link count");
            for (std::int32_t k = 0; k < link_count && !r.bad; ++k) {
                io::PmxIkLink link;
                link.bone_index = r.index(out.setting.bone_index_size, "ik_link.bone_index");
                link.angle_limit = r.u8("ik_link.angle_lock") == 1;
                if (link.angle_limit) {
                    r.vec(link.limit_min, 3, "ik_link.limit_min");
                    r.vec(link.limit_max, 3, "ik_link.limit_max");
                }
                bone.ik_links.push_back(link);
            }
        }
        out.bones.push_back(bone);
    }

    r.section = "morphs";
    const std::int32_t morph_count = r.i32("count");
    if (morph_count < 0 || std::size_t(morph_count) > kMaxReasonableCount) r.fail("count", "unreasonable morph count");
    out.morphs.clear();
    for (std::int32_t i = 0; i < morph_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::PmxMorph morph;
        morph.name = r.text(enc, "name");
        morph.name_en = r.text(enc, "name_en");
        morph.category = static_cast<io::PmxMorphCategory>(r.u8("category"));
        const std::uint8_t type = r.u8("type");
        morph.type = static_cast<io::PmxMorphType>(type);
        const std::int32_t offset_count = r.i32("offset_count");
        if (offset_count < 0 || std::size_t(offset_count) > kMaxReasonableCount) r.fail("offset_count", "unreasonable");
        for (std::int32_t k = 0; k < offset_count && !r.bad; ++k) {
            switch (type) {
                case 0: {
                    io::PmxMorphGroupOffset o;
                    o.morph_index = r.index(out.setting.morph_index_size, "group.morph_index");
                    o.weight = r.f32("group.weight");
                    morph.group_offsets.push_back(o);
                    break;
                }
                case 1: {
                    io::PmxMorphVertexOffset o;
                    o.vertex_index = r.index(out.setting.vertex_index_size, "vertex.vertex_index");
                    r.vec(o.offset, 3, "vertex.offset");
                    morph.vertex_offsets.push_back(o);
                    break;
                }
                case 2: {
                    io::PmxMorphBoneOffset o;
                    o.bone_index = r.index(out.setting.bone_index_size, "bone.bone_index");
                    r.vec(o.translation, 3, "bone.translation");
                    r.vec(o.rotation, 4, "bone.rotation");
                    morph.bone_offsets.push_back(o);
                    break;
                }
                case 3:
                case 4:
                case 5:
                case 6:
                case 7: {
                    io::PmxMorphUvOffset o;
                    o.vertex_index = r.index(out.setting.vertex_index_size, "uv.vertex_index");
                    r.vec(o.offset, 4, "uv.offset");
                    morph.uv_offsets.push_back(o);
                    break;
                }
                case 9: {
                    io::PmxMorphFlipOffset o;
                    o.morph_index = r.index(out.setting.morph_index_size, "flip.morph_index");
                    o.value = r.f32("flip.value");
                    morph.flip_offsets.push_back(o);
                    break;
                }
                case 10: {
                    io::PmxMorphImpulseOffset o;
                    o.rigidbody_index = r.index(out.setting.rigidbody_index_size, "impulse.rigidbody_index");
                    o.local = r.u8("impulse.local") != 0;
                    r.vec(o.velocity, 3, "impulse.velocity");
                    r.vec(o.torque, 3, "impulse.torque");
                    morph.impulse_offsets.push_back(o);
                    break;
                }
                default:
                    r.fail("type", "unsupported morph type " + std::to_string(type));
                    break;
            }
        }
        out.morphs.push_back(morph);
    }

    r.section = "frames";
    const std::int32_t frame_count = r.i32("count");
    if (frame_count < 0 || std::size_t(frame_count) > kMaxReasonableCount) r.fail("count", "unreasonable frame count");
    out.frames.clear();
    for (std::int32_t i = 0; i < frame_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::PmxFrame frame;
        frame.name = r.text(enc, "name");
        frame.name_en = r.text(enc, "name_en");
        frame.special_flag = r.u8("special_flag");
        const std::int32_t element_count = r.i32("element_count");
        if (element_count < 0 || std::size_t(element_count) > kMaxReasonableCount) r.fail("element_count", "unreasonable");
        for (std::int32_t k = 0; k < element_count && !r.bad; ++k) {
            io::PmxFrameElement element;
            element.target = r.u8("element.target");
            element.index = element.target == 0 ? r.index(out.setting.bone_index_size, "element.bone_index")
                                                 : r.index(out.setting.morph_index_size, "element.morph_index");
            frame.elements.push_back(element);
        }
        out.frames.push_back(frame);
    }

    r.section = "rigid_bodies";
    const std::int32_t rigid_count = r.i32("count");
    if (rigid_count < 0 || std::size_t(rigid_count) > kMaxReasonableCount) r.fail("count", "unreasonable rigid body count");
    out.rigid_bodies.clear();
    for (std::int32_t i = 0; i < rigid_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::PmxRigidBody body;
        body.name = r.text(enc, "name");
        body.name_en = r.text(enc, "name_en");
        body.bone_index = r.index(out.setting.bone_index_size, "bone_index");
        body.group = r.u8("group");
        body.mask = r.u16("mask");
        body.shape = static_cast<io::PmxShape>(r.u8("shape"));
        r.vec(body.size, 3, "size");
        r.vec(body.position, 3, "position");
        r.vec(body.rotation, 3, "rotation");
        body.mass = r.f32("mass");
        body.move_damping = r.f32("move_damping");
        body.rotation_damping = r.f32("rotation_damping");
        body.restitution = r.f32("restitution");
        body.friction = r.f32("friction");
        body.mode = static_cast<io::PmxPhysicsMode>(r.u8("mode"));
        out.rigid_bodies.push_back(body);
    }

    r.section = "joints";
    const std::int32_t joint_count = r.i32("count");
    if (joint_count < 0 || std::size_t(joint_count) > kMaxReasonableCount) r.fail("count", "unreasonable joint count");
    out.joints.clear();
    for (std::int32_t i = 0; i < joint_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::PmxJoint joint;
        joint.name = r.text(enc, "name");
        joint.name_en = r.text(enc, "name_en");
        joint.type = static_cast<io::PmxJointType>(r.u8("type"));
        joint.rigidbody_a = r.index(out.setting.rigidbody_index_size, "rigidbody_a");
        joint.rigidbody_b = r.index(out.setting.rigidbody_index_size, "rigidbody_b");
        r.vec(joint.position, 3, "position");
        r.vec(joint.rotation, 3, "rotation");
        r.vec(joint.translation_limit_min, 3, "translation_limit_min");
        r.vec(joint.translation_limit_max, 3, "translation_limit_max");
        r.vec(joint.rotation_limit_min, 3, "rotation_limit_min");
        r.vec(joint.rotation_limit_max, 3, "rotation_limit_max");
        r.vec(joint.spring_translation, 3, "spring_translation");
        r.vec(joint.spring_rotation, 3, "spring_rotation");
        out.joints.push_back(joint);
    }

    if (out.version == 2.1f) {
        r.section = "soft_bodies";
        const std::int32_t soft_count = r.i32("count");
        if (soft_count < 0 || std::size_t(soft_count) > kMaxReasonableCount) r.fail("count", "unreasonable soft body count");
        out.soft_bodies.clear();
        for (std::int32_t i = 0; i < soft_count && !r.bad; ++i) {
            r.item = static_cast<std::size_t>(i);
            io::PmxSoftBody body;
            body.name = r.text(enc, "name");
            body.name_en = r.text(enc, "name_en");
            body.shape = r.u8("shape");
            // 按头部声明的宽度解析 —— 绝不复制写侧的宽度假设。
            body.material_index = r.index(out.setting.material_index_size, "material_index");
            body.group = r.u8("group");
            body.mask = r.u16("mask");
            body.flags = r.u8("flags");
            body.blink_distance = r.i32("blink_distance");
            body.cluster_count = r.i32("cluster_count");
            body.total_mass = r.f32("total_mass");
            body.collision_margin = r.f32("collision_margin");
            body.aero_model = r.i32("aero_model");
            body.vcf = r.f32("vcf");
            body.dp = r.f32("dp");
            body.dg = r.f32("dg");
            body.lf = r.f32("lf");
            body.pr = r.f32("pr");
            body.vc = r.f32("vc");
            body.df = r.f32("df");
            body.mt = r.f32("mt");
            body.chr = r.f32("chr");
            body.khr = r.f32("khr");
            body.shr = r.f32("shr");
            body.ahr = r.f32("ahr");
            body.srhr_cl = r.f32("srhr_cl");
            body.skhr_cl = r.f32("skhr_cl");
            body.sshr_cl = r.f32("sshr_cl");
            body.sr_splt_cl = r.f32("sr_splt_cl");
            body.sk_splt_cl = r.f32("sk_splt_cl");
            body.ss_splt_cl = r.f32("ss_splt_cl");
            body.v_it = r.i32("v_it");
            body.p_it = r.i32("p_it");
            body.d_it = r.i32("d_it");
            body.c_it = r.i32("c_it");
            body.lst = r.f32("lst");
            body.ast = r.f32("ast");
            body.vst = r.f32("vst");
            const std::int32_t anchor_count = r.i32("anchor_count");
            if (anchor_count < 0 || std::size_t(anchor_count) > kMaxReasonableCount) r.fail("anchor_count", "unreasonable");
            for (std::int32_t k = 0; k < anchor_count && !r.bad; ++k) {
                io::PmxSoftBodyAnchor anchor;
                anchor.rigidbody_index = r.index(out.setting.rigidbody_index_size, "anchor.rigidbody_index");
                anchor.vertex_index = r.index(out.setting.vertex_index_size, "anchor.vertex_index");
                anchor.near_mode = r.u8("anchor.near") != 0;
                body.anchors.push_back(anchor);
            }
            const std::int32_t pin_count = r.i32("pin_vertex_count");
            if (pin_count < 0 || std::size_t(pin_count) > kMaxReasonableCount) r.fail("pin_vertex_count", "unreasonable");
            for (std::int32_t k = 0; k < pin_count && !r.bad; ++k)
                body.pinned_vertices.push_back(r.index(out.setting.vertex_index_size, "pin_vertex"));
            out.soft_bodies.push_back(body);
        }
    }

    if (r.bad) {
        if (err != nullptr) *err = r.err;
        return false;
    }
    if (r.o != bytes.size()) {
        if (err != nullptr)
            *err = "trailing bytes: consumed " + std::to_string(r.o) + " of " + std::to_string(bytes.size());
        return false;
    }
    return true;
}

// ============================ VMD ============================

bool parse_vmd(const std::vector<std::uint8_t>& bytes, io::VmdFile& out, std::string* err) {
    static const char kSignature[] = "Vocaloid Motion Data 0002";
    if (bytes.size() < 30 || std::memcmp(bytes.data(), kSignature, 25) != 0) {
        if (err != nullptr) *err = "bad signature (expected \"Vocaloid Motion Data\")";
        return false;
    }
    Reader r(bytes);
    r.o = 30;
    r.section = "header";
    out.version = bytes[24] == '0' && bytes[25] == '0' && bytes[26] == '0' && bytes[27] == '1' ? 1 : 2;
    out.model_name = r.fixed_text(20, "model_name");

    r.section = "bone_keys";
    const std::int32_t bone_count = r.i32("count");
    if (bone_count < 0 || std::size_t(bone_count) > kMaxReasonableCount) r.fail("count", "unreasonable bone key count");
    out.bone_keys.clear();
    for (std::int32_t i = 0; i < bone_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::VmdBoneKey key;
        // 名字段的**原字节**（票 55b）：本解析器原样交出那 15 个字节。为什么要单独一格：VMD 的定长
        // 名字段**不一定**是合法 CP932，而「解码再编码回去」不保证是同一批字节 —— spec 声明了原字节的
        // 记录，compare_vmd 就逐字节比这一格（比「解码出来的名字相等」强）。
        const std::size_t name_at = r.o;
        key.bone_name = r.fixed_text(15, "bone_name");
        if (name_at + 15 <= bytes.size()) {
            key.raw_name_field.assign(bytes.begin() + static_cast<std::ptrdiff_t>(name_at),
                                      bytes.begin() + static_cast<std::ptrdiff_t>(name_at) + 15);
        }
        key.frame = r.u32("frame");
        r.vec(key.position, 3, "position");
        r.vec(key.rotation, 4, "rotation");
        // 64 字节插值块：按「通道」反解（写侧是按行写的，两个方向独立）。
        const std::size_t base = r.o;
        r.skip(64, "interpolation");
        for (int c = 0; c < 4; ++c) {
            const std::size_t p = base + std::size_t(c) * 16;
            if (p + 12 >= bytes.size()) break;
            key.curve[c].x1 = bytes[p + 0];
            key.curve[c].y1 = bytes[p + 4];
            key.curve[c].x2 = bytes[p + 8];
            key.curve[c].y2 = bytes[p + 12];
        }
        out.bone_keys.push_back(key);
    }

    r.section = "morph_keys";
    const std::int32_t morph_count = r.i32("count");
    if (morph_count < 0 || std::size_t(morph_count) > kMaxReasonableCount) r.fail("count", "unreasonable morph key count");
    out.morph_keys.clear();
    for (std::int32_t i = 0; i < morph_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::VmdMorphKey key;
        key.morph_name = r.fixed_text(15, "morph_name");
        key.frame = r.u32("frame");
        key.weight = r.f32("weight");
        out.morph_keys.push_back(key);
    }

    r.section = "camera_keys";
    const std::int32_t camera_count = r.i32("count");
    if (camera_count < 0 || std::size_t(camera_count) > kMaxReasonableCount) r.fail("count", "unreasonable camera key count");
    out.camera_keys.clear();
    for (std::int32_t i = 0; i < camera_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::VmdCameraKey key;
        key.frame = r.u32("frame");
        key.distance = r.f32("distance");
        r.vec(key.position, 3, "position");
        r.vec(key.rotation, 3, "rotation");
        for (int c = 0; c < 6; ++c) {
            key.curve[c].x1 = r.u8("curve.x1");
            key.curve[c].y1 = r.u8("curve.y1");
            key.curve[c].x2 = r.u8("curve.x2");
            key.curve[c].y2 = r.u8("curve.y2");
        }
        key.fov_degrees = r.i32("fov");
        key.projection = r.u8("projection");
        out.camera_keys.push_back(key);
    }

    r.section = "light_keys";
    const std::int32_t light_count = r.i32("count");
    if (light_count < 0 || std::size_t(light_count) > kMaxReasonableCount) r.fail("count", "unreasonable light key count");
    out.light_keys.clear();
    for (std::int32_t i = 0; i < light_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::VmdLightKey key;
        key.frame = r.u32("frame");
        r.vec(key.color, 3, "color");
        r.vec(key.position, 3, "position");
        out.light_keys.push_back(key);
    }

    r.section = "self_shadow";
    const std::int32_t self_shadow_count = r.i32("count");
    if (self_shadow_count != 0) {
        r.fail("count", "self shadow data is not supported (count " + std::to_string(self_shadow_count) + ")");
    }

    r.section = "ik_keys";
    const std::int32_t ik_count = r.i32("count");
    if (ik_count < 0 || std::size_t(ik_count) > kMaxReasonableCount) r.fail("count", "unreasonable ik key count");
    out.ik_keys.clear();
    for (std::int32_t i = 0; i < ik_count && !r.bad; ++i) {
        r.item = static_cast<std::size_t>(i);
        io::VmdIkKey key;
        key.frame = r.u32("frame");
        key.visible = r.u8("visible") != 0;
        const std::int32_t entry_count = r.i32("ik_count");
        if (entry_count < 0 || std::size_t(entry_count) > kMaxReasonableCount) r.fail("ik_count", "unreasonable");
        for (std::int32_t k = 0; k < entry_count && !r.bad; ++k) {
            io::VmdIkEnable entry;
            entry.bone_name = r.fixed_text(20, "ik_name");
            entry.enabled = r.u8("ik_enable") != 0;
            key.ik_enables.push_back(entry);
        }
        out.ik_keys.push_back(key);
    }

    if (r.bad) {
        if (err != nullptr) *err = r.err;
        return false;
    }
    if (r.o != bytes.size()) {
        if (err != nullptr)
            *err = "trailing bytes: consumed " + std::to_string(r.o) + " of " + std::to_string(bytes.size());
        return false;
    }
    return true;
}

// ============================ 比对与语义检查 ============================

bool compare_pmx(const io::PmxFile& g, const io::PmxFile& w, std::vector<std::string>& p) {
    eq(p, "pmx", "version", g.version, w.version);
    eq(p, "pmx.setting", "encoding", static_cast<int>(g.setting.encoding), static_cast<int>(w.setting.encoding));
    eq(p, "pmx.setting", "additional_uv", int(g.setting.additional_uv), int(w.setting.additional_uv));
    eq(p, "pmx.setting", "vertex_index_size", int(g.setting.vertex_index_size), int(w.setting.vertex_index_size));
    eq(p, "pmx.setting", "texture_index_size", int(g.setting.texture_index_size), int(w.setting.texture_index_size));
    eq(p, "pmx.setting", "material_index_size", int(g.setting.material_index_size), int(w.setting.material_index_size));
    eq(p, "pmx.setting", "bone_index_size", int(g.setting.bone_index_size), int(w.setting.bone_index_size));
    eq(p, "pmx.setting", "morph_index_size", int(g.setting.morph_index_size), int(w.setting.morph_index_size));
    eq(p, "pmx.setting", "rigidbody_index_size", int(g.setting.rigidbody_index_size), int(w.setting.rigidbody_index_size));
    eq(p, "pmx", "model_name", g.model_name, w.model_name);
    eq(p, "pmx", "model_name_en", g.model_name_en, w.model_name_en);
    eq(p, "pmx", "model_comment", g.model_comment, w.model_comment);
    eq(p, "pmx", "model_comment_en", g.model_comment_en, w.model_comment_en);

    if (eq_size(p, "pmx", "vertices", g.vertices, w.vertices))
        for (std::size_t i = 0; i < g.vertices.size(); ++i) {
            const std::string c = "vertices[" + std::to_string(i) + "]";
            const io::PmxVertex& a = g.vertices[i];
            const io::PmxVertex& b = w.vertices[i];
            eq_floats(p, c, "position", a.position, b.position, 3);
            eq_floats(p, c, "normal", a.normal, b.normal, 3);
            eq_floats(p, c, "uv", a.uv, b.uv, 2);
            eq(p, c, "additional_uv.size", unsigned(a.additional_uv.size()), unsigned(b.additional_uv.size()));
            if (a.additional_uv.size() == b.additional_uv.size())
                for (std::size_t k = 0; k < a.additional_uv.size(); ++k)
                    eq(p, c, ("additional_uv[" + std::to_string(k) + "]").c_str(), a.additional_uv[k], b.additional_uv[k]);
            eq(p, c, "skinning.type", int(a.skinning.type), int(b.skinning.type));
            eq(p, c, "skinning.bone_index[0]", a.skinning.bone_index[0], b.skinning.bone_index[0]);
            eq(p, c, "skinning.bone_index[1]", a.skinning.bone_index[1], b.skinning.bone_index[1]);
            eq(p, c, "skinning.bone_index[2]", a.skinning.bone_index[2], b.skinning.bone_index[2]);
            eq(p, c, "skinning.bone_index[3]", a.skinning.bone_index[3], b.skinning.bone_index[3]);
            eq_floats(p, c, "skinning.bone_weight", a.skinning.bone_weight, b.skinning.bone_weight, 4);
            // SDEF 的 C/R0/R1（比 BDEF2 多 9 个 float）。**必须逐字段比**：只比 type 的话，
            // 「写侧漏写了这 36 字节」会让后面所有顶点错位，而错位有可能被下一次 count 恰好抵消，
            // 于是「type 对上了」变成假绿。本轮的 sdef-skin.pmx 就靠这条把 9 个 float 锁住。
            eq(p, c, "skinning.sdef_c[0]", a.skinning.sdef_c[0], b.skinning.sdef_c[0]);
            eq(p, c, "skinning.sdef_c[1]", a.skinning.sdef_c[1], b.skinning.sdef_c[1]);
            eq(p, c, "skinning.sdef_c[2]", a.skinning.sdef_c[2], b.skinning.sdef_c[2]);
            eq(p, c, "skinning.sdef_r0[0]", a.skinning.sdef_r0[0], b.skinning.sdef_r0[0]);
            eq(p, c, "skinning.sdef_r0[1]", a.skinning.sdef_r0[1], b.skinning.sdef_r0[1]);
            eq(p, c, "skinning.sdef_r0[2]", a.skinning.sdef_r0[2], b.skinning.sdef_r0[2]);
            eq(p, c, "skinning.sdef_r1[0]", a.skinning.sdef_r1[0], b.skinning.sdef_r1[0]);
            eq(p, c, "skinning.sdef_r1[1]", a.skinning.sdef_r1[1], b.skinning.sdef_r1[1]);
            eq(p, c, "skinning.sdef_r1[2]", a.skinning.sdef_r1[2], b.skinning.sdef_r1[2]);
            eq(p, c, "edge", a.edge, b.edge);
        }
    if (eq_size(p, "pmx", "indices", g.indices, w.indices))
        for (std::size_t i = 0; i < g.indices.size(); ++i)
            eq(p, "pmx.indices[" + std::to_string(i) + "]", "value", g.indices[i], w.indices[i]);
    if (eq_size(p, "pmx", "textures", g.textures, w.textures))
        for (std::size_t i = 0; i < g.textures.size(); ++i) eq(p, "textures[" + std::to_string(i) + "]", "path", g.textures[i], w.textures[i]);

    if (eq_size(p, "pmx", "materials", g.materials, w.materials))
        for (std::size_t i = 0; i < g.materials.size(); ++i) {
            const std::string c = "materials[" + std::to_string(i) + "]";
            const io::PmxMaterial& a = g.materials[i];
            const io::PmxMaterial& b = w.materials[i];
            eq(p, c, "name", a.name, b.name);
            eq(p, c, "name_en", a.name_en, b.name_en);
            eq_floats(p, c, "diffuse", a.diffuse, b.diffuse, 4);
            eq_floats(p, c, "specular", a.specular, b.specular, 3);
            eq(p, c, "specularity", a.specularity, b.specularity);
            eq_floats(p, c, "ambient", a.ambient, b.ambient, 3);
            eq(p, c, "draw_flag", int(a.draw_flag), int(b.draw_flag));
            eq_floats(p, c, "edge_color", a.edge_color, b.edge_color, 4);
            eq(p, c, "edge_size", a.edge_size, b.edge_size);
            eq(p, c, "diffuse_texture_index", a.diffuse_texture_index, b.diffuse_texture_index);
            eq(p, c, "sphere_texture_index", a.sphere_texture_index, b.sphere_texture_index);
            eq(p, c, "sphere_mode", int(a.sphere_mode), int(b.sphere_mode));
            eq(p, c, "common_toon", int(a.common_toon), int(b.common_toon));
            eq(p, c, "toon_texture_index", a.toon_texture_index, b.toon_texture_index);
            eq(p, c, "memo", a.memo, b.memo);
            eq(p, c, "index_count", a.index_count, b.index_count);
        }

    if (eq_size(p, "pmx", "bones", g.bones, w.bones))
        for (std::size_t i = 0; i < g.bones.size(); ++i) {
            const std::string c = "bones[" + std::to_string(i) + "]";
            const io::PmxBone& a = g.bones[i];
            const io::PmxBone& b = w.bones[i];
            eq(p, c, "name", a.name, b.name);
            eq(p, c, "name_en", a.name_en, b.name_en);
            eq_floats(p, c, "position", a.position, b.position, 3);
            eq(p, c, "parent_index", a.parent_index, b.parent_index);
            eq(p, c, "layer", a.layer, b.layer);
            eq(p, c, "flags", int(a.flags), int(b.flags));
            eq(p, c, "tail_bone_index", a.tail_bone_index, b.tail_bone_index);
            eq_floats(p, c, "tail_offset", a.tail_offset, b.tail_offset, 3);
            eq(p, c, "append_parent_index", a.append_parent_index, b.append_parent_index);
            eq(p, c, "append_weight", a.append_weight, b.append_weight);
            eq_floats(p, c, "fixed_axis", a.fixed_axis, b.fixed_axis, 3);
            eq_floats(p, c, "local_axis_x", a.local_axis_x, b.local_axis_x, 3);
            eq_floats(p, c, "local_axis_y", a.local_axis_y, b.local_axis_y, 3);
            eq(p, c, "external_key", a.external_key, b.external_key);
            eq(p, c, "ik_target_bone_index", a.ik_target_bone_index, b.ik_target_bone_index);
            eq(p, c, "ik_loop", a.ik_loop, b.ik_loop);
            eq(p, c, "ik_angle_limit", a.ik_angle_limit, b.ik_angle_limit);
            if (eq_size(p, c, "ik_links", a.ik_links, b.ik_links))
                for (std::size_t k = 0; k < a.ik_links.size(); ++k) {
                    const std::string lc = c + ".ik_links[" + std::to_string(k) + "]";
                    eq(p, lc, "bone_index", a.ik_links[k].bone_index, b.ik_links[k].bone_index);
                    eq(p, lc, "angle_limit", a.ik_links[k].angle_limit, b.ik_links[k].angle_limit);
                    eq_floats(p, lc, "limit_min", a.ik_links[k].limit_min, b.ik_links[k].limit_min, 3);
                    eq_floats(p, lc, "limit_max", a.ik_links[k].limit_max, b.ik_links[k].limit_max, 3);
                }
        }

    if (eq_size(p, "pmx", "morphs", g.morphs, w.morphs))
        for (std::size_t i = 0; i < g.morphs.size(); ++i) {
            const std::string c = "morphs[" + std::to_string(i) + "]";
            const io::PmxMorph& a = g.morphs[i];
            const io::PmxMorph& b = w.morphs[i];
            eq(p, c, "name", a.name, b.name);
            eq(p, c, "name_en", a.name_en, b.name_en);
            eq(p, c, "category", int(a.category), int(b.category));
            eq(p, c, "type", int(a.type), int(b.type));
            if (eq_size(p, c, "group_offsets", a.group_offsets, b.group_offsets))
                for (std::size_t k = 0; k < a.group_offsets.size(); ++k) {
                    eq(p, c, "group.morph_index", a.group_offsets[k].morph_index, b.group_offsets[k].morph_index);
                    eq(p, c, "group.weight", a.group_offsets[k].weight, b.group_offsets[k].weight);
                }
            if (eq_size(p, c, "vertex_offsets", a.vertex_offsets, b.vertex_offsets))
                for (std::size_t k = 0; k < a.vertex_offsets.size(); ++k) {
                    eq(p, c, "vertex.vertex_index", a.vertex_offsets[k].vertex_index, b.vertex_offsets[k].vertex_index);
                    eq_floats(p, c, "vertex.offset", a.vertex_offsets[k].offset, b.vertex_offsets[k].offset, 3);
                }
            if (eq_size(p, c, "bone_offsets", a.bone_offsets, b.bone_offsets))
                for (std::size_t k = 0; k < a.bone_offsets.size(); ++k) {
                    eq(p, c, "bone.bone_index", a.bone_offsets[k].bone_index, b.bone_offsets[k].bone_index);
                    eq_floats(p, c, "bone.translation", a.bone_offsets[k].translation, b.bone_offsets[k].translation, 3);
                    eq_floats(p, c, "bone.rotation", a.bone_offsets[k].rotation, b.bone_offsets[k].rotation, 4);
                }
            if (eq_size(p, c, "uv_offsets", a.uv_offsets, b.uv_offsets))
                for (std::size_t k = 0; k < a.uv_offsets.size(); ++k) {
                    eq(p, c, "uv.vertex_index", a.uv_offsets[k].vertex_index, b.uv_offsets[k].vertex_index);
                    eq_floats(p, c, "uv.offset", a.uv_offsets[k].offset, b.uv_offsets[k].offset, 4);
                }
            if (eq_size(p, c, "flip_offsets", a.flip_offsets, b.flip_offsets))
                for (std::size_t k = 0; k < a.flip_offsets.size(); ++k) {
                    eq(p, c, "flip.morph_index", a.flip_offsets[k].morph_index, b.flip_offsets[k].morph_index);
                    eq(p, c, "flip.value", a.flip_offsets[k].value, b.flip_offsets[k].value);
                }
            if (eq_size(p, c, "impulse_offsets", a.impulse_offsets, b.impulse_offsets))
                for (std::size_t k = 0; k < a.impulse_offsets.size(); ++k) {
                    eq(p, c, "impulse.rigidbody_index", a.impulse_offsets[k].rigidbody_index, b.impulse_offsets[k].rigidbody_index);
                    eq(p, c, "impulse.local", a.impulse_offsets[k].local, b.impulse_offsets[k].local);
                    eq_floats(p, c, "impulse.velocity", a.impulse_offsets[k].velocity, b.impulse_offsets[k].velocity, 3);
                    eq_floats(p, c, "impulse.torque", a.impulse_offsets[k].torque, b.impulse_offsets[k].torque, 3);
                }
        }

    if (eq_size(p, "pmx", "frames", g.frames, w.frames))
        for (std::size_t i = 0; i < g.frames.size(); ++i) {
            const std::string c = "frames[" + std::to_string(i) + "]";
            const io::PmxFrame& a = g.frames[i];
            const io::PmxFrame& b = w.frames[i];
            eq(p, c, "name", a.name, b.name);
            eq(p, c, "name_en", a.name_en, b.name_en);
            eq(p, c, "special_flag", int(a.special_flag), int(b.special_flag));
            if (eq_size(p, c, "elements", a.elements, b.elements))
                for (std::size_t k = 0; k < a.elements.size(); ++k) {
                    eq(p, c, "element.target", int(a.elements[k].target), int(b.elements[k].target));
                    eq(p, c, "element.index", a.elements[k].index, b.elements[k].index);
                }
        }

    if (eq_size(p, "pmx", "rigid_bodies", g.rigid_bodies, w.rigid_bodies))
        for (std::size_t i = 0; i < g.rigid_bodies.size(); ++i) {
            const std::string c = "rigid_bodies[" + std::to_string(i) + "]";
            const io::PmxRigidBody& a = g.rigid_bodies[i];
            const io::PmxRigidBody& b = w.rigid_bodies[i];
            eq(p, c, "name", a.name, b.name);
            eq(p, c, "name_en", a.name_en, b.name_en);
            eq(p, c, "bone_index", a.bone_index, b.bone_index);
            eq(p, c, "group", int(a.group), int(b.group));
            eq(p, c, "mask", int(a.mask), int(b.mask));
            eq(p, c, "shape", int(a.shape), int(b.shape));
            eq_floats(p, c, "size", a.size, b.size, 3);
            eq_floats(p, c, "position", a.position, b.position, 3);
            eq_floats(p, c, "rotation", a.rotation, b.rotation, 3);
            eq(p, c, "mass", a.mass, b.mass);
            eq(p, c, "move_damping", a.move_damping, b.move_damping);
            eq(p, c, "rotation_damping", a.rotation_damping, b.rotation_damping);
            eq(p, c, "restitution", a.restitution, b.restitution);
            eq(p, c, "friction", a.friction, b.friction);
            eq(p, c, "mode", int(a.mode), int(b.mode));
        }

    if (eq_size(p, "pmx", "joints", g.joints, w.joints))
        for (std::size_t i = 0; i < g.joints.size(); ++i) {
            const std::string c = "joints[" + std::to_string(i) + "]";
            const io::PmxJoint& a = g.joints[i];
            const io::PmxJoint& b = w.joints[i];
            eq(p, c, "name", a.name, b.name);
            eq(p, c, "name_en", a.name_en, b.name_en);
            eq(p, c, "type", int(a.type), int(b.type));
            eq(p, c, "rigidbody_a", a.rigidbody_a, b.rigidbody_a);
            eq(p, c, "rigidbody_b", a.rigidbody_b, b.rigidbody_b);
            eq_floats(p, c, "position", a.position, b.position, 3);
            eq_floats(p, c, "rotation", a.rotation, b.rotation, 3);
            eq_floats(p, c, "translation_limit_min", a.translation_limit_min, b.translation_limit_min, 3);
            eq_floats(p, c, "translation_limit_max", a.translation_limit_max, b.translation_limit_max, 3);
            eq_floats(p, c, "rotation_limit_min", a.rotation_limit_min, b.rotation_limit_min, 3);
            eq_floats(p, c, "rotation_limit_max", a.rotation_limit_max, b.rotation_limit_max, 3);
            eq_floats(p, c, "spring_translation", a.spring_translation, b.spring_translation, 3);
            eq_floats(p, c, "spring_rotation", a.spring_rotation, b.spring_rotation, 3);
        }

    if (eq_size(p, "pmx", "soft_bodies", g.soft_bodies, w.soft_bodies))
        for (std::size_t i = 0; i < g.soft_bodies.size(); ++i) {
            const std::string c = "soft_bodies[" + std::to_string(i) + "]";
            const io::PmxSoftBody& a = g.soft_bodies[i];
            const io::PmxSoftBody& b = w.soft_bodies[i];
            eq(p, c, "name", a.name, b.name);
            eq(p, c, "name_en", a.name_en, b.name_en);
            eq(p, c, "shape", int(a.shape), int(b.shape));
            eq(p, c, "material_index", a.material_index, b.material_index);
            eq(p, c, "group", int(a.group), int(b.group));
            eq(p, c, "mask", int(a.mask), int(b.mask));
            eq(p, c, "flags", int(a.flags), int(b.flags));
            eq(p, c, "blink_distance", a.blink_distance, b.blink_distance);
            eq(p, c, "cluster_count", a.cluster_count, b.cluster_count);
            eq(p, c, "total_mass", a.total_mass, b.total_mass);
            eq(p, c, "collision_margin", a.collision_margin, b.collision_margin);
            eq(p, c, "aero_model", a.aero_model, b.aero_model);
            eq_floats(p, c, "aero(vcf,dp,dg,lf,pr,vc,df,mt,chr,khr,shr,ahr)",
                      &a.vcf, &b.vcf, 12);
            eq(p, c, "v_it", a.v_it, b.v_it);
            eq(p, c, "p_it", a.p_it, b.p_it);
            eq(p, c, "d_it", a.d_it, b.d_it);
            eq(p, c, "c_it", a.c_it, b.c_it);
            eq_floats(p, c, "shape_params(lst,ast,vst)", &a.lst, &b.lst, 3);
            if (eq_size(p, c, "anchors", a.anchors, b.anchors))
                for (std::size_t k = 0; k < a.anchors.size(); ++k) {
                    eq(p, c, "anchor.rigidbody_index", a.anchors[k].rigidbody_index, b.anchors[k].rigidbody_index);
                    eq(p, c, "anchor.vertex_index", a.anchors[k].vertex_index, b.anchors[k].vertex_index);
                    eq(p, c, "anchor.near_mode", a.anchors[k].near_mode, b.anchors[k].near_mode);
                }
            if (eq_size(p, c, "pinned_vertices", a.pinned_vertices, b.pinned_vertices))
                for (std::size_t k = 0; k < a.pinned_vertices.size(); ++k)
                    eq(p, c, "pinned_vertex", a.pinned_vertices[k], b.pinned_vertices[k]);
        }
    return p.empty();
}

bool compare_vmd(const io::VmdFile& g, const io::VmdFile& w, std::vector<std::string>& p) {
    eq(p, "vmd", "version", g.version, w.version);
    eq(p, "vmd", "model_name", g.model_name, w.model_name);
    if (eq_size(p, "vmd", "bone_keys", g.bone_keys, w.bone_keys))
        for (std::size_t i = 0; i < g.bone_keys.size(); ++i) {
            const std::string c = "bone_keys[" + std::to_string(i) + "]";
            const io::VmdBoneKey& a = g.bone_keys[i];
            const io::VmdBoneKey& b = w.bone_keys[i];
            if (b.raw_name_field.empty()) {
                eq(p, c, "bone_name", a.bone_name, b.bone_name);
            } else {
                eq(p, c, "bone_name_field", hex_of_bytes(a.raw_name_field), hex_of_bytes(b.raw_name_field));
            }
            eq(p, c, "frame", a.frame, b.frame);
            eq_floats(p, c, "position", a.position, b.position, 3);
            eq_floats(p, c, "rotation", a.rotation, b.rotation, 4);
            for (int ch = 0; ch < 4; ++ch) {
                const std::string cc = c + ".curve[" + std::to_string(ch) + "]";
                eq(p, cc, "x1", int(a.curve[ch].x1), int(b.curve[ch].x1));
                eq(p, cc, "y1", int(a.curve[ch].y1), int(b.curve[ch].y1));
                eq(p, cc, "x2", int(a.curve[ch].x2), int(b.curve[ch].x2));
                eq(p, cc, "y2", int(a.curve[ch].y2), int(b.curve[ch].y2));
            }
        }
    if (eq_size(p, "vmd", "morph_keys", g.morph_keys, w.morph_keys))
        for (std::size_t i = 0; i < g.morph_keys.size(); ++i) {
            const std::string c = "morph_keys[" + std::to_string(i) + "]";
            eq(p, c, "morph_name", g.morph_keys[i].morph_name, w.morph_keys[i].morph_name);
            eq(p, c, "frame", g.morph_keys[i].frame, w.morph_keys[i].frame);
            eq(p, c, "weight", g.morph_keys[i].weight, w.morph_keys[i].weight);
        }
    if (eq_size(p, "vmd", "camera_keys", g.camera_keys, w.camera_keys))
        for (std::size_t i = 0; i < g.camera_keys.size(); ++i) {
            const std::string c = "camera_keys[" + std::to_string(i) + "]";
            const io::VmdCameraKey& a = g.camera_keys[i];
            const io::VmdCameraKey& b = w.camera_keys[i];
            eq(p, c, "frame", a.frame, b.frame);
            eq(p, c, "distance", a.distance, b.distance);
            eq_floats(p, c, "position", a.position, b.position, 3);
            eq_floats(p, c, "rotation", a.rotation, b.rotation, 3);
            for (int ch = 0; ch < 6; ++ch)
                eq(p, c, ("curve[" + std::to_string(ch) + "].x1").c_str(), int(a.curve[ch].x1), int(b.curve[ch].x1));
            eq(p, c, "fov_degrees", a.fov_degrees, b.fov_degrees);
            eq(p, c, "projection", int(a.projection), int(b.projection));
        }
    if (eq_size(p, "vmd", "light_keys", g.light_keys, w.light_keys))
        for (std::size_t i = 0; i < g.light_keys.size(); ++i) {
            const std::string c = "light_keys[" + std::to_string(i) + "]";
            eq(p, c, "frame", g.light_keys[i].frame, w.light_keys[i].frame);
            eq_floats(p, c, "color", g.light_keys[i].color, w.light_keys[i].color, 3);
            eq_floats(p, c, "position", g.light_keys[i].position, w.light_keys[i].position, 3);
        }
    if (eq_size(p, "vmd", "ik_keys", g.ik_keys, w.ik_keys))
        for (std::size_t i = 0; i < g.ik_keys.size(); ++i) {
            const std::string c = "ik_keys[" + std::to_string(i) + "]";
            eq(p, c, "frame", g.ik_keys[i].frame, w.ik_keys[i].frame);
            eq(p, c, "visible", g.ik_keys[i].visible, w.ik_keys[i].visible);
            if (eq_size(p, c, "ik_enables", g.ik_keys[i].ik_enables, w.ik_keys[i].ik_enables))
                for (std::size_t k = 0; k < g.ik_keys[i].ik_enables.size(); ++k) {
                    eq(p, c, "ik.bone_name", g.ik_keys[i].ik_enables[k].bone_name, w.ik_keys[i].ik_enables[k].bone_name);
                    eq(p, c, "ik.enabled", g.ik_keys[i].ik_enables[k].enabled, w.ik_keys[i].ik_enables[k].enabled);
                }
        }
    return p.empty();
}

bool validate_pmx(const io::PmxFile& m, std::vector<std::string>& p) {
    const auto bones = static_cast<std::int32_t>(m.bones.size());
    const auto vertices = static_cast<std::int32_t>(m.vertices.size());
    const auto textures = static_cast<std::int32_t>(m.textures.size());
    const auto materials = static_cast<std::int32_t>(m.materials.size());
    const auto morphs = static_cast<std::int32_t>(m.morphs.size());
    const auto rigids = static_cast<std::int32_t>(m.rigid_bodies.size());
    if (m.indices.size() % 3 != 0) p.push_back("indices: count is not a multiple of 3");
    for (std::size_t i = 0; i < m.indices.size(); ++i)
        if (m.indices[i] < 0 || m.indices[i] >= vertices)
            p.push_back("indices[" + std::to_string(i) + "]: vertex index " + std::to_string(m.indices[i]) +
                        " is out of range (vertex count " + std::to_string(vertices) + ")");
    for (std::size_t i = 0; i < m.vertices.size(); ++i) {
        const io::PmxSkinning& s = m.vertices[i].skinning;
        const int n = s.type == io::PmxSkinningType::BDef1 ? 1 : (s.type == io::PmxSkinningType::BDef4 ||
                                                                        s.type == io::PmxSkinningType::QDef
                                                                    ? 4
                                                                    : 2);
        for (int k = 0; k < n; ++k)
            if (s.bone_index[k] < 0 || s.bone_index[k] >= bones)
                p.push_back("vertices[" + std::to_string(i) + "].skinning.bone_index[" + std::to_string(k) + "]: " +
                            std::to_string(s.bone_index[k]) + " is out of range (bone count " + std::to_string(bones) + ")");
    }
    for (std::size_t i = 0; i < m.materials.size(); ++i) {
        const io::PmxMaterial& mat = m.materials[i];
        if (mat.diffuse_texture_index >= textures)
            p.push_back("materials[" + std::to_string(i) + "].diffuse_texture_index out of range");
        if (mat.sphere_texture_index >= textures)
            p.push_back("materials[" + std::to_string(i) + "].sphere_texture_index out of range");
    }
    for (std::size_t i = 0; i < m.bones.size(); ++i) {
        const io::PmxBone& b = m.bones[i];
        const std::string c = "bones[" + std::to_string(i) + "]";
        if (b.name.empty()) p.push_back(c + ".name is empty");
        if (b.parent_index >= bones) p.push_back(c + ".parent_index " + std::to_string(b.parent_index) + " out of range");
        if (b.parent_index == static_cast<std::int32_t>(i)) p.push_back(c + ".parent_index points at itself");
        if ((b.flags & io::pmx_bone_flag::kTailIsBone) != 0 && (b.tail_bone_index < 0 || b.tail_bone_index >= bones))
            p.push_back(c + ".tail_bone_index out of range");
        if ((b.flags & (io::pmx_bone_flag::kAppendRotate | io::pmx_bone_flag::kAppendMove)) != 0 &&
            (b.append_parent_index < 0 || b.append_parent_index >= bones))
            p.push_back(c + ".append_parent_index " + std::to_string(b.append_parent_index) +
                        " out of range (bone count " + std::to_string(bones) + ")");
        if ((b.flags & io::pmx_bone_flag::kIk) != 0) {
            if (b.ik_target_bone_index < 0 || b.ik_target_bone_index >= bones)
                p.push_back(c + ".ik_target_bone_index out of range");
            for (std::size_t k = 0; k < b.ik_links.size(); ++k)
                if (b.ik_links[k].bone_index < 0 || b.ik_links[k].bone_index >= bones)
                    p.push_back(c + ".ik_links[" + std::to_string(k) + "].bone_index out of range");
        }
    }
    for (std::size_t i = 0; i < m.morphs.size(); ++i) {
        const std::string c = "morphs[" + std::to_string(i) + "]";
        if (m.morphs[i].name.empty()) p.push_back(c + ".name is empty");
        for (const io::PmxMorphVertexOffset& o : m.morphs[i].vertex_offsets)
            if (o.vertex_index < 0 || o.vertex_index >= vertices) p.push_back(c + ".vertex_offset out of range");
        for (const io::PmxMorphUvOffset& o : m.morphs[i].uv_offsets)
            if (o.vertex_index < 0 || o.vertex_index >= vertices) p.push_back(c + ".uv_offset out of range");
        for (const io::PmxMorphBoneOffset& o : m.morphs[i].bone_offsets)
            if (o.bone_index < 0 || o.bone_index >= bones) p.push_back(c + ".bone_offset out of range");
        for (const io::PmxMorphGroupOffset& o : m.morphs[i].group_offsets)
            if (o.morph_index < 0 || o.morph_index >= morphs) p.push_back(c + ".group_offset out of range");
        for (const io::PmxMorphFlipOffset& o : m.morphs[i].flip_offsets)
            if (o.morph_index < 0 || o.morph_index >= morphs) p.push_back(c + ".flip_offset out of range");
    }
    for (std::size_t i = 0; i < m.frames.size(); ++i)
        for (const io::PmxFrameElement& e : m.frames[i].elements)
            if (e.target == 0 && (e.index < 0 || e.index >= bones))
                p.push_back("frames[" + std::to_string(i) + "]: bone element out of range");
    for (std::size_t i = 0; i < m.rigid_bodies.size(); ++i) {
        const io::PmxRigidBody& r = m.rigid_bodies[i];
        if (r.bone_index < 0 || r.bone_index >= bones)
            p.push_back("rigid_bodies[" + std::to_string(i) + "].bone_index " + std::to_string(r.bone_index) +
                        " is out of range (bone count " + std::to_string(bones) + ")");
        if (r.group > 15) p.push_back("rigid_bodies[" + std::to_string(i) + "].group > 15");
    }
    for (std::size_t i = 0; i < m.joints.size(); ++i) {
        const io::PmxJoint& j = m.joints[i];
        for (int side = 0; side < 2; ++side) {
            const std::int32_t index = side == 0 ? j.rigidbody_a : j.rigidbody_b;
            if (index < 0 || index >= rigids)
                p.push_back("joints[" + std::to_string(i) + "].rigidbody_" + std::string(side == 0 ? "a" : "b") + " " +
                            std::to_string(index) + " is out of range (rigid body count " + std::to_string(rigids) + ")");
        }
    }
    for (std::size_t i = 0; i < m.soft_bodies.size(); ++i) {
        const io::PmxSoftBody& s = m.soft_bodies[i];
        if (s.material_index < 0 || s.material_index >= materials)
            p.push_back("soft_bodies[" + std::to_string(i) + "].material_index out of range");
        for (const io::PmxSoftBodyAnchor& a : s.anchors) {
            if (a.rigidbody_index < 0 || a.rigidbody_index >= rigids)
                p.push_back("soft_bodies[" + std::to_string(i) + "].anchor.rigidbody_index out of range");
            if (a.vertex_index < 0 || a.vertex_index >= vertices)
                p.push_back("soft_bodies[" + std::to_string(i) + "].anchor.vertex_index out of range");
        }
        for (std::int32_t v : s.pinned_vertices)
            if (v < 0 || v >= vertices) p.push_back("soft_bodies[" + std::to_string(i) + "].pinned_vertex out of range");
    }
    return p.empty();
}

bool validate_vmd(const io::VmdFile& m, std::vector<std::string>& p) {
    for (std::size_t i = 0; i < m.bone_keys.size(); ++i)
        if (m.bone_keys[i].bone_name.empty()) p.push_back("bone_keys[" + std::to_string(i) + "].bone_name is empty");
    for (std::size_t i = 0; i < m.morph_keys.size(); ++i)
        if (m.morph_keys[i].morph_name.empty()) p.push_back("morph_keys[" + std::to_string(i) + "].morph_name is empty");
    return p.empty();
}

}  // namespace fixtures
}  // namespace mmdm
