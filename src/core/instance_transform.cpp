// 实例变换的唯一实现（票 05）。语义与拒绝表见头文件与 core/scene.h 的 InstanceTransform 注释。
//
// 这里刻意不引用 eval/math.h 或 Bullet：core 是**最底层**（别人依赖它，它不依赖别人），
// 而实例变换在求值（Mat4）、物理（btTransform）、自检算子（文本）三处都要用。三处都取
// instance_transform_basis() 的同一组浮点值自己拼矩阵，所以「四元数 → 旋转矩阵」只有一份代码。
#include "core/instance_transform.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>

namespace mmdm {
namespace {

// 归一化四元数；长度为 0 时退回单位旋转（解析层已经拒绝 0 长度，这里是直接 set 字段的调用方的兜底）。
void normalized_quaternion(const Vec4& q, float out[4]) {
    const float length2 = q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w;
    if (!(length2 > 0.0f)) {
        out[0] = 0.0f;
        out[1] = 0.0f;
        out[2] = 0.0f;
        out[3] = 1.0f;
        return;
    }
    const float inverse = 1.0f / std::sqrt(length2);
    out[0] = q.x * inverse;
    out[1] = q.y * inverse;
    out[2] = q.z * inverse;
    out[3] = q.w * inverse;
}

std::string number_text(float value) {
    char buffer[32];
    std::snprintf(buffer, sizeof(buffer), "%g", static_cast<double>(value));
    return std::string(buffer);
}

std::string vec3_text(const Vec3& value) {
    return "(" + number_text(value.x) + ", " + number_text(value.y) + ", " + number_text(value.z) + ")";
}

// 把 "a,b,c" 拆成恰好 count 个数字；失败时给出**点名**的原因（写进 error）。
bool split_numbers(const std::string& raw, int count, float* out, std::string& error) {
    std::size_t begin = 0;
    for (int i = 0; i < count; ++i) {
        const std::size_t comma = raw.find(',', begin);
        const std::string token = i == count - 1 ? raw.substr(begin) : raw.substr(begin, comma - begin);
        if (i != count - 1 && comma == std::string::npos) {
            error = "'" + raw + "' has " + std::to_string(i + 1) + " number(s), expected " + std::to_string(count);
            return false;
        }
        char* end = nullptr;
        const float value = std::strtof(token.c_str(), &end);
        if (token.empty() || end == nullptr || *end != '\0' || !std::isfinite(value)) {
            error = "'" + token + "' is not a finite number";
            return false;
        }
        out[i] = value;
        // 最后一段是「剩下的一切」：多写一个逗号会让 strtof 停在 ',' 上，于是上面那条 non-finite 分支
        // 报出 "'3,4' is not a finite number"（多余的数字不会被静默吃掉）。
        begin = comma == std::string::npos ? raw.size() : comma + 1;
    }
    return true;
}

// 缩放的拒绝文本。要点（验收要能一行读出来）：点名**具体的缩放值**、说清它是非均匀还是均匀、
// 说清为什么不支持（不是刚体变换 / 蒙皮矩阵没有通道）、说清拒绝而不是静默的后果。
std::string scale_refusal(std::size_t instance, const Vec3& scale) {
    const bool uniform = scale.x == scale.y && scale.y == scale.z;
    std::string text = "--instance_transform: instance " + std::to_string(instance) + " asks for scale " +
                       vec3_text(scale) +
                       ", and an instance transform is a translation + a rotation quaternion with no scale channel "
                       "at all: " +
                       (uniform ? "even a uniform scale is unsupported here"
                                : "non-uniform scale in particular is unsupported") +
                       ". A non-uniform scale is not a rigid transform (it shears the model), and the skinning "
                       "matrix (BonePose::world x bind-inverse) has no channel that could carry it, so the geometry "
                       "would silently disagree with the rest data. It is refused instead of being silently averaged "
                       "to (1, 1, 1) or truncated to x, because either of those would put the model somewhere the "
                       "caller never asked for and still exit 0. Consequence: nothing was moved. Give scale "
                       "(1, 1, 1) or drop the s= field.";
    return text;
}

}  // namespace

bool instance_transform_is_identity(const InstanceTransform& transform) {
    return transform.is_identity();
}

InstanceTransformBasis instance_transform_basis(const InstanceTransform& transform) {
    InstanceTransformBasis basis;
    basis.translation = transform.translation;
    if (instance_transform_is_identity(transform)) {
        // 精确单位矩阵（1/0 逐位）：「没有 transform」与「单位 transform」必须给出同一串浮点。
        return basis;
    }
    float q[4];
    normalized_quaternion(transform.rotation, q);
    const float x = q[0], y = q[1], z = q[2], w = q[3];
    // 列向量约定下的四元数旋转矩阵（v' = q v q*），行主序。
    basis.rotation[0] = 1.0f - 2.0f * (y * y + z * z);
    basis.rotation[1] = 2.0f * (x * y - w * z);
    basis.rotation[2] = 2.0f * (x * z + w * y);
    basis.rotation[3] = 2.0f * (x * y + w * z);
    basis.rotation[4] = 1.0f - 2.0f * (x * x + z * z);
    basis.rotation[5] = 2.0f * (y * z - w * x);
    basis.rotation[6] = 2.0f * (x * z - w * y);
    basis.rotation[7] = 2.0f * (y * z + w * x);
    basis.rotation[8] = 1.0f - 2.0f * (x * x + y * y);
    return basis;
}

Vec3 instance_transform_point(const InstanceTransform& transform, const Vec3& point) {
    if (instance_transform_is_identity(transform)) return point;
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    const float* r = basis.rotation;
    return Vec3{r[0] * point.x + r[1] * point.y + r[2] * point.z + basis.translation.x,
                r[3] * point.x + r[4] * point.y + r[5] * point.z + basis.translation.y,
                r[6] * point.x + r[7] * point.y + r[8] * point.z + basis.translation.z};
}

Vec3 instance_transform_direction(const InstanceTransform& transform, const Vec3& direction) {
    if (instance_transform_is_identity(transform)) return direction;
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    const float* r = basis.rotation;
    return Vec3{r[0] * direction.x + r[1] * direction.y + r[2] * direction.z,
                r[3] * direction.x + r[4] * direction.y + r[5] * direction.z,
                r[6] * direction.x + r[7] * direction.y + r[8] * direction.z};
}

Vec3 instance_transform_inverse_point(const InstanceTransform& transform, const Vec3& point) {
    if (instance_transform_is_identity(transform)) return point;
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    const float* r = basis.rotation;   // 归一化后的旋转矩阵的逆 = 它的转置（r[row*3+col] -> r[col*3+row]）
    const Vec3 shifted{point.x - basis.translation.x, point.y - basis.translation.y, point.z - basis.translation.z};
    return Vec3{r[0] * shifted.x + r[3] * shifted.y + r[6] * shifted.z,
                r[1] * shifted.x + r[4] * shifted.y + r[7] * shifted.z,
                r[2] * shifted.x + r[5] * shifted.y + r[8] * shifted.z};
}

Vec3 instance_transform_inverse_direction(const InstanceTransform& transform, const Vec3& direction) {
    if (instance_transform_is_identity(transform)) return direction;
    const InstanceTransformBasis basis = instance_transform_basis(transform);
    const float* r = basis.rotation;
    return Vec3{r[0] * direction.x + r[3] * direction.y + r[6] * direction.z,
                r[1] * direction.x + r[4] * direction.y + r[7] * direction.z,
                r[2] * direction.x + r[5] * direction.y + r[8] * direction.z};
}

std::string instance_transform_text(const InstanceTransform& transform) {
    return "translation=" + vec3_text(transform.translation) + " rotation=(" + number_text(transform.rotation.x) +
           ", " + number_text(transform.rotation.y) + ", " + number_text(transform.rotation.z) + ", " +
           number_text(transform.rotation.w) + ")";
}

std::string instance_transform_parse(const std::string& text, std::size_t instance_count,
                                    std::vector<InstanceTransform>& transforms) {
    if (text.empty()) {
        return "--instance_transform was given an empty value: the spec is <index>:t=x,y,z[;r=x,y,z,w][;s=x,y,z] "
               "with entries separated by '|' (e.g. \"1:t=0.85,0,0\"), so no instance was transformed";
    }
    if (instance_count == 0) {
        return "--instance_transform needs at least one model instance in the scene, but this run has none: the "
               "spec would be dropped silently, so it is refused";
    }
    std::vector<char> seen(instance_count, 0);
    std::size_t entry_begin = 0;
    while (true) {
        const std::size_t bar = text.find('|', entry_begin);
        const std::string entry =
            bar == std::string::npos ? text.substr(entry_begin) : text.substr(entry_begin, bar - entry_begin);
        const std::size_t colon = entry.find(':');
        if (colon == std::string::npos) {
            return "--instance_transform: entry '" + entry +
                   "' has no instance index (expected <index>:<fields>, e.g. \"1:t=0.85,0,0\")";
        }
        char* index_end = nullptr;
        const long index = std::strtol(entry.substr(0, colon).c_str(), &index_end, 10);
        if (index_end == nullptr || *index_end != '\0' || entry.substr(0, colon).empty()) {
            return "--instance_transform: '" + entry.substr(0, colon) +
                   "' is not an instance index (expected an integer 0.." + std::to_string(instance_count - 1) +
                   ")";
        }
        if (index < 0 || static_cast<std::size_t>(index) >= instance_count) {
            return "--instance_transform: instance index " + std::to_string(index) + " is out of range: this scene "
                   "has " + std::to_string(instance_count) + " instance(s) (0.." + std::to_string(instance_count - 1) +
                   "), so the entry '" + entry + "' would be dropped silently; it is refused instead";
        }
        if (seen[static_cast<std::size_t>(index)]) {
            return "--instance_transform: instance " + std::to_string(index) +
                   " is given twice (two entries for one instance would silently pick one)";
        }
        seen[static_cast<std::size_t>(index)] = 1;

        InstanceTransform transform = transforms[static_cast<std::size_t>(index)];
        std::vector<std::string> fields;
        const std::string body = entry.substr(colon + 1);
        std::size_t field_begin = 0;   // 相对 body 的下标（不是 entry 的）
        if (body.empty()) {
            return "--instance_transform: entry '" + entry + "' has no fields (expected t=/r=/s=)";
        }
        while (true) {
            const std::size_t semi = body.find(';', field_begin);
            fields.push_back(semi == std::string::npos ? body.substr(field_begin) : body.substr(field_begin, semi - field_begin));
            if (semi == std::string::npos) break;
            field_begin = semi + 1;
        }
        bool has_scale = false;
        Vec3 scale{1.0f, 1.0f, 1.0f};
        bool has_translation = false, has_rotation = false;
        for (const std::string& field : fields) {
            const std::size_t equals = field.find('=');
            if (equals == std::string::npos) {
                return "--instance_transform: field '" + field + "' in entry '" + entry +
                       "' is not key=value (expected t= / r= / s=)";
            }
            const std::string key = field.substr(0, equals);
            const std::string raw = field.substr(equals + 1);
            std::string problem;
            if (key == "t") {
                if (has_translation) {
                    return "--instance_transform: field 't' appears twice in entry '" + entry + "'";
                }
                float values[3];
                if (!split_numbers(raw, 3, values, problem)) {
                    return "--instance_transform: field 't' of entry '" + entry + "' needs 3 numbers (x,y,z) but " + problem;
                }
                transform.translation = Vec3{values[0], values[1], values[2]};
                has_translation = true;
            } else if (key == "r") {
                if (has_rotation) {
                    return "--instance_transform: field 'r' appears twice in entry '" + entry + "'";
                }
                float values[4];
                if (!split_numbers(raw, 4, values, problem)) {
                    return "--instance_transform: field 'r' of entry '" + entry + "' needs 4 numbers (x,y,z,w) but " + problem;
                }
                if (!(values[0] != 0.0f || values[1] != 0.0f || values[2] != 0.0f || values[3] != 0.0f)) {
                    return "--instance_transform: instance " + std::to_string(index) + " rotation (0, 0, 0, 0) has "
                           "length 0, which is not a rotation (it cannot be normalised and would silently act as "
                           "the identity): give a non-zero quaternion (x, y, z, w) or drop the r= field";
                }
                transform.rotation = Vec4{values[0], values[1], values[2], values[3]};
                has_rotation = true;
            } else if (key == "s") {
                if (has_scale) {
                    return "--instance_transform: field 's' appears twice in entry '" + entry + "'";
                }
                float values[3];
                if (!split_numbers(raw, 3, values, problem)) {
                    return "--instance_transform: field 's' of entry '" + entry + "' needs 3 numbers (x,y,z) but " + problem;
                }
                scale = Vec3{values[0], values[1], values[2]};
                has_scale = true;
            } else {
                return "--instance_transform: unknown field '" + key + "' in entry '" + entry +
                       "' (expected t / r / s)";
            }
        }
        if (has_scale && (scale.x != 1.0f || scale.y != 1.0f || scale.z != 1.0f)) {
            return scale_refusal(static_cast<std::size_t>(index), scale);
        }
        transforms[static_cast<std::size_t>(index)] = transform;
        if (bar == std::string::npos) break;
        entry_begin = bar + 1;
    }
    return std::string();
}

}  // namespace mmdm
