#include "operators/project_file.h"

#include "io/json_writer.h"
#include "report/digest.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

#include "operators/project_file_internal.h"

namespace mmdm {
namespace values {

namespace project_file_detail {

int hex_value(char c) {
    if (c >= '0' && c <= '9')
        return c - '0';
    if (c >= 'a' && c <= 'f')
        return c - 'a' + 10;
    if (c >= 'A' && c <= 'F')
        return c - 'A' + 10;
    return -1;
}

bool utf8_is_valid(const std::string &bytes) {
    const auto *p = reinterpret_cast<const unsigned char *>(bytes.data());
    const std::size_t size = bytes.size();
    std::size_t i = 0;
    while (i < size) {
        const unsigned char lead = p[i];
        std::size_t extra = 0;
        std::uint32_t code = 0;
        if (lead < 0x80) {
            i += 1;
            continue;
        }
        if ((lead & 0xE0) == 0xC0) {
            extra = 1;
            code = lead & 0x1Fu;
        } else if ((lead & 0xF0) == 0xE0) {
            extra = 2;
            code = lead & 0x0Fu;
        } else if ((lead & 0xF8) == 0xF0) {
            extra = 3;
            code = lead & 0x07u;
        } else {
            return false;
        }
        if (i + extra >= size)
            return false;
        for (std::size_t k = 1; k <= extra; k++) {
            if ((p[i + k] & 0xC0) != 0x80)
                return false;
            code = (code << 6) | (p[i + k] & 0x3Fu);
        }
        if ((extra == 1 && code < 0x80) || (extra == 2 && code < 0x800) || (extra == 3 && code < 0x10000) ||
            code > 0x10FFFF || (code >= 0xD800 && code <= 0xDFFF)) {
            return false;
        }
        i += extra + 1;
    }
    return true;
}

std::string quote_bytes(const std::string &bytes) {
    std::string out;
    out.reserve(bytes.size() + 2);
    out.push_back('"');
    for (char raw : bytes) {
        const unsigned char c = static_cast<unsigned char>(raw);
        switch (c) {
        case '"':
            out += "\\\"";
            break;
        case '\\':
            out += "\\\\";
            break;
        case '\b':
            out += "\\b";
            break;
        case '\f':
            out += "\\f";
            break;
        case '\n':
            out += "\\n";
            break;
        case '\r':
            out += "\\r";
            break;
        case '\t':
            out += "\\t";
            break;
        default:
            if (c < 0x20) {
                char buffer[8];
                std::snprintf(buffer, sizeof(buffer), "\\u%04x", static_cast<unsigned>(c));
                out += buffer;
            } else {
                out.push_back(raw);
            }
            break;
        }
    }
    out.push_back('"');
    return out;
}

std::string indent_of(int depth) { return std::string(static_cast<std::size_t>(depth) * 2, ' '); }

bool print_node(const JsonNode &node, int depth, std::string *out, std::string *error) {
    const auto fail = [&](const std::string &message) {
        if (error != nullptr)
            *error = message;
        return false;
    };
    switch (node.kind) {
    case JsonNode::Kind::Null:
        *out += "null";
        return true;
    case JsonNode::Kind::Bool:
        *out += node.boolean ? "true" : "false";
        return true;
    case JsonNode::Kind::Number:
        if (node.number.empty())
            return fail("internal error: a number node has no text");
        *out += node.number;
        return true;
    case JsonNode::Kind::String:
        if (!utf8_is_valid(node.text)) {
            return fail(
                "internal error: the string to write is not valid UTF-8 (it should go through the *_hex carrier)");
        }
        *out += quote_bytes(node.text);
        return true;
    case JsonNode::Kind::Array: {
        if (node.items.empty()) {
            *out += "[]";
            return true;
        }
        if (node.inline_array) {
            *out += "[";
            for (std::size_t i = 0; i < node.items.size(); i++) {
                if (i != 0)
                    *out += ", ";
                if (!print_node(node.items[i], depth + 1, out, error))
                    return false;
            }
            *out += "]";
            return true;
        }
        *out += "[\n";
        for (std::size_t i = 0; i < node.items.size(); i++) {
            *out += indent_of(depth + 1);
            if (!print_node(node.items[i], depth + 1, out, error))
                return false;
            *out += (i + 1 == node.items.size()) ? "\n" : ",\n";
        }
        *out += indent_of(depth);
        *out += "]";
        return true;
    }
    case JsonNode::Kind::Object: {
        if (node.keys.empty()) {
            *out += "{}";
            return true;
        }
        *out += "{\n";
        for (std::size_t i = 0; i < node.keys.size(); i++) {
            *out += indent_of(depth + 1);
            if (!node.raws[i].empty()) {
                *out += node.raws[i];
            } else {
                if (!utf8_is_valid(node.keys[i])) {
                    return fail("internal error: the member name to write is not valid UTF-8");
                }
                *out += quote_bytes(node.keys[i]);
                *out += ": ";
                if (!print_node(node.values[i], depth + 1, out, error))
                    return false;
            }
            *out += (i + 1 == node.keys.size()) ? "\n" : ",\n";
        }
        *out += indent_of(depth);
        *out += "}";
        return true;
    }
    }
    return fail("internal error: unrecognised node kind");
}

JsonNode j_bool(bool value) {
    JsonNode node;
    node.kind = JsonNode::Kind::Bool;
    node.boolean = value;
    return node;
}
JsonNode j_number_text(const std::string &text) {
    JsonNode node;
    node.kind = JsonNode::Kind::Number;
    node.number = text;
    return node;
}
JsonNode j_float(float value) { return j_number_text(json::number(value)); }
JsonNode j_int(long long value) { return j_number_text(json::integer(value)); }
JsonNode j_string(const std::string &bytes) {
    JsonNode node;
    node.kind = JsonNode::Kind::String;
    node.text = bytes;
    return node;
}
JsonNode j_hex(const std::string &bytes) {
    JsonNode node;
    node.kind = JsonNode::Kind::String;
    node.text = project_hex_encode(bytes);
    return node;
}
JsonNode j_array() {
    JsonNode node;
    node.kind = JsonNode::Kind::Array;
    return node;
}
JsonNode j_inline(std::vector<JsonNode> items) {
    JsonNode node;
    node.kind = JsonNode::Kind::Array;
    node.items = std::move(items);
    node.inline_array = true;
    return node;
}
JsonNode j_object() {
    JsonNode node;
    node.kind = JsonNode::Kind::Object;
    return node;
}
void add_member(JsonNode *object, const std::string &key, JsonNode value) {
    object->keys.push_back(key);
    object->raws.push_back(std::string());
    object->values.push_back(std::move(value));
}
void add_raw_member(JsonNode *object, const std::string &raw) {
    object->keys.push_back(std::string());
    object->raws.push_back(raw);
    object->values.push_back(JsonNode());
}
void add_vec3(JsonNode *object, const std::string &key, const Vec3 &value) {
    add_member(object, key, j_inline({j_float(value.x), j_float(value.y), j_float(value.z)}));
}
void add_vec4(JsonNode *object, const std::string &key, const Vec4 &value) {
    add_member(object, key, j_inline({j_float(value.x), j_float(value.y), j_float(value.z), j_float(value.w)}));
}
JsonNode j_curve(const InterpolationCurve &curve) {
    return j_inline({j_int(curve.x1), j_int(curve.y1), j_int(curve.x2), j_int(curve.y2)});
}
void add_bytes_hex(JsonNode *object, const std::string &key, const std::string &bytes) {
    add_member(object, key, j_hex(bytes));
}
void add_text_or_hex(JsonNode *object, const std::string &key, const std::string &bytes) {
    if (utf8_is_valid(bytes)) {
        add_member(object, key, j_string(bytes));
    } else {
        add_member(object, key + "_hex", j_hex(bytes));
    }
}
void add_unknowns(JsonNode *object, const std::vector<ProjectUnknownMember> &unknown) {
    for (const ProjectUnknownMember &member : unknown)
        add_raw_member(object, member.text);
}

bool finite_or_fail(const std::string &path, float value, std::string *message) {
    if (std::isfinite(value))
        return true;
    if (message != nullptr) {
        *message =
            "the field '" + path +
            "' is not a finite float (NaN/Inf): JSON cannot hold it, so the project file would rather not write it than" +
            " silently turn it into 0 (the domain is every floating point field that document_is_finite() checks)";
    }
    return false;
}
bool motion_is_finite(const Motion &motion, const std::string &path, std::string *message) {
    if (!finite_or_fail(path + ".preferred_fps", motion.preferred_fps, message))
        return false;
    for (std::size_t t = 0; t < motion.bone_tracks.size(); t++) {
        const BoneTrack &track = motion.bone_tracks[t];
        for (std::size_t k = 0; k < track.keyframes.size(); k++) {
            const BoneKeyframe &key = track.keyframes[k];
            const std::string at = path + ".bone_tracks[" + std::to_string(t) + "].keys[" + std::to_string(k) + "]";
            if (!finite_or_fail(at + ".translation.x", key.translation.x, message))
                return false;
            if (!finite_or_fail(at + ".translation.y", key.translation.y, message))
                return false;
            if (!finite_or_fail(at + ".translation.z", key.translation.z, message))
                return false;
            if (!finite_or_fail(at + ".rotation.x", key.rotation.x, message))
                return false;
            if (!finite_or_fail(at + ".rotation.y", key.rotation.y, message))
                return false;
            if (!finite_or_fail(at + ".rotation.z", key.rotation.z, message))
                return false;
            if (!finite_or_fail(at + ".rotation.w", key.rotation.w, message))
                return false;
        }
    }
    for (std::size_t t = 0; t < motion.morph_tracks.size(); t++) {
        const MorphTrack &track = motion.morph_tracks[t];
        for (std::size_t k = 0; k < track.keyframes.size(); k++) {
            if (!finite_or_fail(path + ".morph_tracks[" + std::to_string(t) + "].keys[" + std::to_string(k) +
                                    "].weight",
                                track.keyframes[k].weight, message)) {
                return false;
            }
        }
    }
    for (std::size_t k = 0; k < motion.camera_keyframes.size(); k++) {
        const CameraKeyframe &key = motion.camera_keyframes[k];
        const std::string at = path + ".camera_keys[" + std::to_string(k) + "]";
        if (!finite_or_fail(at + ".look_at.x", key.look_at.x, message))
            return false;
        if (!finite_or_fail(at + ".look_at.y", key.look_at.y, message))
            return false;
        if (!finite_or_fail(at + ".look_at.z", key.look_at.z, message))
            return false;
        if (!finite_or_fail(at + ".angle.x", key.angle.x, message))
            return false;
        if (!finite_or_fail(at + ".angle.y", key.angle.y, message))
            return false;
        if (!finite_or_fail(at + ".angle.z", key.angle.z, message))
            return false;
        if (!finite_or_fail(at + ".distance", key.distance, message))
            return false;
    }
    return true;
}
bool document_is_finite(const ProjectDocument &doc, std::string *message) {
    for (std::size_t i = 0; i < doc.models.size(); i++) {
        const ProjectModel &model = doc.models[i];
        const std::string at = "scene.models[" + std::to_string(i) + "]";
        if (!finite_or_fail(at + ".transform.translation.x", model.transform.translation.x, message))
            return false;
        if (!finite_or_fail(at + ".transform.translation.y", model.transform.translation.y, message))
            return false;
        if (!finite_or_fail(at + ".transform.translation.z", model.transform.translation.z, message))
            return false;
        if (!finite_or_fail(at + ".transform.rotation.x", model.transform.rotation.x, message))
            return false;
        if (!finite_or_fail(at + ".transform.rotation.y", model.transform.rotation.y, message))
            return false;
        if (!finite_or_fail(at + ".transform.rotation.z", model.transform.rotation.z, message))
            return false;
        if (!finite_or_fail(at + ".transform.rotation.w", model.transform.rotation.w, message))
            return false;
        if (!motion_is_finite(model.motion, at + ".motion", message))
            return false;
    }
    Motion cameras;
    cameras.camera_keyframes = doc.scene_camera_keys;
    if (!motion_is_finite(cameras, "scene", message))
        return false;
    if (!finite_or_fail("scene.physics.gravity.x", doc.gravity.x, message))
        return false;
    if (!finite_or_fail("scene.physics.gravity.y", doc.gravity.y, message))
        return false;
    if (!finite_or_fail("scene.physics.gravity.z", doc.gravity.z, message))
        return false;
    if (!finite_or_fail("viewport.camera_aspect", doc.viewport.camera_aspect, message))
        return false;
    return true;
}

ObjReader child(const ObjReader &parent, const std::string &key, const JsonNode &value) {
    ObjReader out;
    out.node = &value;
    out.path = parent.path + "." + key;
    return out;
}
ObjReader at_path(const JsonNode &value, const std::string &path) {
    ObjReader out;
    out.node = &value;
    out.path = path;
    return out;
}

std::vector<ProjectUnknownMember> collect_unknown(const JsonNode &object, const std::vector<std::string> &known) {
    std::vector<ProjectUnknownMember> out;
    for (std::size_t i = 0; i < object.keys.size(); i++) {
        bool recognized = false;
        for (const std::string &key : known) {
            if (key == object.keys[i]) {
                recognized = true;
                break;
            }
        }
        if (!recognized) {
            ProjectUnknownMember member;
            member.text = object.raws[i];
            out.push_back(member);
        }
    }
    return out;
}

bool refuse_unknown(const JsonNode &object, const std::vector<std::string> &known, const std::string &path,
                    std::string *message) {
    for (std::size_t i = 0; i < object.keys.size(); i++) {
        bool recognized = false;
        for (const std::string &key : known) {
            if (key == object.keys[i]) {
                recognized = true;
                break;
            }
        }
        if (!recognized) {
            if (message != nullptr) {
                *message =
                    "the field '" + path + "." + object.keys[i] +
                    "' is not recognised: the level below motion cannot HOLD an unknown member (the struct has nowhere to put it),"
                    " so reading is refused - rather fail to open than silently drop edit data that is not recognised";
            }
            return false;
        }
    }
    return true;
}

JsonNode camera_key_to_json(const CameraKeyframe &key) {
    JsonNode node = j_object();
    add_member(&node, "frame", j_int(key.frame));
    add_vec3(&node, "look_at", key.look_at);
    add_vec3(&node, "angle", key.angle);
    add_member(&node, "distance", j_float(key.distance));
    add_member(&node, "fov", j_int(key.fov));
    add_member(&node, "perspective", j_bool(key.perspective));
    add_member(&node, "ix", j_curve(key.ix));
    add_member(&node, "iy", j_curve(key.iy));
    add_member(&node, "iz", j_curve(key.iz));
    add_member(&node, "irotation", j_curve(key.irotation));
    add_member(&node, "idistance", j_curve(key.idistance));
    add_member(&node, "ifov", j_curve(key.ifov));
    return node;
}
JsonNode camera_keys_to_json(const std::vector<CameraKeyframe> &keys) {
    JsonNode node = j_array();
    for (const CameraKeyframe &key : keys)
        node.items.push_back(camera_key_to_json(key));
    return node;
}

JsonNode motion_to_json(const Motion &motion) {
    JsonNode node = j_object();
    add_text_or_hex(&node, "target_model_name", motion.target_model_name);
    add_member(&node, "preferred_fps", j_float(motion.preferred_fps));
    if (!motion.raw_model_name_field.empty()) {
        add_bytes_hex(&node, "model_name_field_hex",
                      std::string(motion.raw_model_name_field.begin(), motion.raw_model_name_field.end()));
    }
    JsonNode bone_tracks = j_array();
    for (const BoneTrack &track : motion.bone_tracks) {
        JsonNode item = j_object();
        add_text_or_hex(&item, "name", track.bone_name);
        JsonNode keys = j_array();
        for (const BoneKeyframe &key : track.keyframes) {
            JsonNode record = j_object();
            add_member(&record, "frame", j_int(key.frame));
            add_vec3(&record, "translation", key.translation);
            add_vec4(&record, "rotation", key.rotation);
            add_member(&record, "ix", j_curve(key.ix));
            add_member(&record, "iy", j_curve(key.iy));
            add_member(&record, "iz", j_curve(key.iz));
            add_member(&record, "irotation", j_curve(key.irotation));
            add_member(&record, "physics", j_bool(key.physics_simulation_enabled));
            add_member(&record, "file_record", j_int(key.file_record));
            if (!key.raw_name_field.empty()) {
                add_bytes_hex(&record, "raw_name_field",
                              std::string(key.raw_name_field.begin(), key.raw_name_field.end()));
            }
            if (!key.raw_interpolation.empty()) {
                add_bytes_hex(&record, "raw_interpolation",
                              std::string(key.raw_interpolation.begin(), key.raw_interpolation.end()));
            }
            keys.items.push_back(std::move(record));
        }
        add_member(&item, "keys", std::move(keys));
        bone_tracks.items.push_back(std::move(item));
    }
    add_member(&node, "bone_tracks", std::move(bone_tracks));
    JsonNode morph_tracks = j_array();
    for (const MorphTrack &track : motion.morph_tracks) {
        JsonNode item = j_object();
        add_text_or_hex(&item, "name", track.morph_name);
        JsonNode keys = j_array();
        for (const MorphKeyframe &key : track.keyframes) {
            JsonNode record = j_object();
            add_member(&record, "frame", j_int(key.frame));
            add_member(&record, "weight", j_float(key.weight));
            add_member(&record, "file_record", j_int(key.file_record));
            if (!key.raw_name_field.empty()) {
                add_bytes_hex(&record, "raw_name_field",
                              std::string(key.raw_name_field.begin(), key.raw_name_field.end()));
            }
            keys.items.push_back(std::move(record));
        }
        add_member(&item, "keys", std::move(keys));
        morph_tracks.items.push_back(std::move(item));
    }
    add_member(&node, "morph_tracks", std::move(morph_tracks));
    JsonNode ik_tracks = j_array();
    for (const IkTrack &track : motion.ik_tracks) {
        JsonNode item = j_object();
        add_text_or_hex(&item, "name", track.bone_name);
        JsonNode keys = j_array();
        for (const IkKeyframe &key : track.keyframes) {
            JsonNode record = j_object();
            add_member(&record, "frame", j_int(key.frame));
            add_member(&record, "enabled", j_bool(key.enabled));
            keys.items.push_back(std::move(record));
        }
        add_member(&item, "keys", std::move(keys));
        ik_tracks.items.push_back(std::move(item));
    }
    add_member(&node, "ik_tracks", std::move(ik_tracks));
    JsonNode controller_tracks = j_array();
    for (const ControllerTrack &track : motion.controller_tracks) {
        JsonNode item = j_object();
        add_text_or_hex(&item, "name", track.name);
        add_text_or_hex(&item, "parent_bone", track.parent_bone);
        add_vec3(&item, "rest", track.rest);
        JsonNode keys = j_array();
        for (const ControllerKeyframe &key : track.keyframes) {
            JsonNode record = j_object();
            add_member(&record, "frame", j_int(key.frame));
            add_vec3(&record, "position", key.position);
            add_vec4(&record, "rotation", key.rotation);
            keys.items.push_back(std::move(record));
        }
        add_member(&item, "keys", std::move(keys));
        controller_tracks.items.push_back(std::move(item));
    }
    add_member(&node, "controller_tracks", std::move(controller_tracks));
    add_member(&node, "camera_keys", camera_keys_to_json(motion.camera_keyframes));
    return node;
}

const std::vector<std::string> &camera_key_keys() {
    static const std::vector<std::string> keys = {"frame", "look_at", "angle", "distance",  "fov",       "perspective",
                                                  "ix",    "iy",      "iz",    "irotation", "idistance", "ifov"};
    return keys;
}
bool camera_key_from_json(const ObjReader &object, CameraKeyframe *out, std::string *message) {
    if (!refuse_unknown(*object.node, camera_key_keys(), object.path, message))
        return false;
    long long number = 0;
    if (!object.get_int("frame", &number, message))
        return false;
    out->frame = static_cast<FrameIndex>(number);
    if (!object.get_vec3("look_at", &out->look_at, message))
        return false;
    if (!object.get_vec3("angle", &out->angle, message))
        return false;
    if (!object.get_float("distance", &out->distance, message))
        return false;
    if (!object.get_int("fov", &number, message))
        return false;
    out->fov = static_cast<int>(number);
    if (!object.get_bool("perspective", &out->perspective, message))
        return false;
    if (!object.get_curve("ix", &out->ix, message))
        return false;
    if (!object.get_curve("iy", &out->iy, message))
        return false;
    if (!object.get_curve("iz", &out->iz, message))
        return false;
    if (!object.get_curve("irotation", &out->irotation, message))
        return false;
    if (!object.get_curve("idistance", &out->idistance, message))
        return false;
    if (!object.get_curve("ifov", &out->ifov, message))
        return false;
    return true;
}
bool camera_keys_from_json(const ObjReader &reader, const std::string &key, std::vector<CameraKeyframe> *out,
                           std::string *message) {
    const JsonNode *array = nullptr;
    if (!reader.get_array(key, &array, message))
        return false;
    const std::string path = reader.path + "." + key;
    out->clear();
    out->reserve(array->items.size());
    for (std::size_t i = 0; i < array->items.size(); i++) {
        const std::string at = path + "[" + std::to_string(i) + "]";
        const JsonNode &value = array->items[i];
        if (value.kind != JsonNode::Kind::Object) {
            if (message != nullptr)
                *message = "the field '" + at + "' wants an object";
            return false;
        }
        ObjReader object = at_path(value, at);
        CameraKeyframe parsed;
        if (!camera_key_from_json(object, &parsed, message))
            return false;
        out->push_back(parsed);
    }
    return true;
}

bool motion_from_json(const ObjReader &reader, const JsonNode &value, Motion *out, std::string *message) {
    static const std::vector<std::string> motion_keys = {
        "target_model_name", "target_model_name_hex", "preferred_fps", "model_name_field_hex",
        "bone_tracks",       "morph_tracks",          "ik_tracks",     "controller_tracks",
        "camera_keys"};
    ObjReader object = child(reader, "motion", value);
    if (!refuse_unknown(value, motion_keys, object.path, message))
        return false;
    *out = Motion{};
    if (!object.get_text_or_hex("target_model_name", &out->target_model_name, message))
        return false;
    if (!object.get_float("preferred_fps", &out->preferred_fps, message))
        return false;
    bool has_model_field = false;
    std::string bytes;
    if (!object.get_bytes_hex("model_name_field_hex", &bytes, &has_model_field, message))
        return false;
    if (has_model_field)
        out->raw_model_name_field.assign(bytes.begin(), bytes.end());

    const JsonNode *bone_tracks = nullptr;
    if (!object.get_array("bone_tracks", &bone_tracks, message))
        return false;
    for (std::size_t t = 0; t < bone_tracks->items.size(); t++) {
        const std::string track_path = object.path + ".bone_tracks[" + std::to_string(t) + "]";
        const JsonNode &track_value = bone_tracks->items[t];
        if (track_value.kind != JsonNode::Kind::Object) {
            if (message != nullptr)
                *message = "the field '" + track_path + "' wants an object";
            return false;
        }
        ObjReader track = at_path(track_value, track_path);
        static const std::vector<std::string> track_keys = {"name", "name_hex", "keys"};
        if (!refuse_unknown(track_value, track_keys, track_path, message))
            return false;
        BoneTrack parsed;
        if (!track.get_text_or_hex("name", &parsed.bone_name, message))
            return false;
        const JsonNode *keys = nullptr;
        if (!track.get_array("keys", &keys, message))
            return false;
        for (std::size_t k = 0; k < keys->items.size(); k++) {
            const std::string key_path = track_path + ".keys[" + std::to_string(k) + "]";
            const JsonNode &key_value = keys->items[k];
            if (key_value.kind != JsonNode::Kind::Object) {
                if (message != nullptr)
                    *message = "the field '" + key_path + "' wants an object";
                return false;
            }
            ObjReader key = at_path(key_value, key_path);
            static const std::vector<std::string> key_keys = {
                "frame",       "translation",    "rotation",         "ix", "iy", "iz", "irotation", "physics",
                "file_record", "raw_name_field", "raw_interpolation"};
            if (!refuse_unknown(key_value, key_keys, key_path, message))
                return false;
            BoneKeyframe record;
            long long number = 0;
            if (!key.get_int("frame", &number, message))
                return false;
            record.frame = static_cast<FrameIndex>(number);
            if (!key.get_vec3("translation", &record.translation, message))
                return false;
            if (!key.get_vec4("rotation", &record.rotation, message))
                return false;
            if (!key.get_curve("ix", &record.ix, message))
                return false;
            if (!key.get_curve("iy", &record.iy, message))
                return false;
            if (!key.get_curve("iz", &record.iz, message))
                return false;
            if (!key.get_curve("irotation", &record.irotation, message))
                return false;
            if (!key.get_bool("physics", &record.physics_simulation_enabled, message))
                return false;
            if (!key.get_int("file_record", &number, message))
                return false;
            record.file_record = static_cast<int>(number);
            bool found = false;
            if (!key.get_bytes_hex("raw_name_field", &bytes, &found, message))
                return false;
            if (found)
                record.raw_name_field.assign(reinterpret_cast<const std::uint8_t *>(bytes.data()),
                                             reinterpret_cast<const std::uint8_t *>(bytes.data()) + bytes.size());
            if (!key.get_bytes_hex("raw_interpolation", &bytes, &found, message))
                return false;
            if (found)
                record.raw_interpolation.assign(reinterpret_cast<const std::uint8_t *>(bytes.data()),
                                                reinterpret_cast<const std::uint8_t *>(bytes.data()) + bytes.size());
            parsed.keyframes.push_back(std::move(record));
        }
        out->bone_tracks.push_back(std::move(parsed));
    }

    const JsonNode *morph_tracks = nullptr;
    if (!object.get_array("morph_tracks", &morph_tracks, message))
        return false;
    for (std::size_t t = 0; t < morph_tracks->items.size(); t++) {
        const std::string track_path = object.path + ".morph_tracks[" + std::to_string(t) + "]";
        const JsonNode &track_value = morph_tracks->items[t];
        if (track_value.kind != JsonNode::Kind::Object) {
            if (message != nullptr)
                *message = "the field '" + track_path + "' wants an object";
            return false;
        }
        ObjReader track = at_path(track_value, track_path);
        static const std::vector<std::string> track_keys = {"name", "name_hex", "keys"};
        if (!refuse_unknown(track_value, track_keys, track_path, message))
            return false;
        MorphTrack parsed;
        if (!track.get_text_or_hex("name", &parsed.morph_name, message))
            return false;
        const JsonNode *keys = nullptr;
        if (!track.get_array("keys", &keys, message))
            return false;
        for (std::size_t k = 0; k < keys->items.size(); k++) {
            const std::string key_path = track_path + ".keys[" + std::to_string(k) + "]";
            const JsonNode &key_value = keys->items[k];
            if (key_value.kind != JsonNode::Kind::Object) {
                if (message != nullptr)
                    *message = "the field '" + key_path + "' wants an object";
                return false;
            }
            ObjReader key = at_path(key_value, key_path);
            static const std::vector<std::string> key_keys = {"frame", "weight", "file_record", "raw_name_field"};
            if (!refuse_unknown(key_value, key_keys, key_path, message))
                return false;
            MorphKeyframe record;
            long long number = 0;
            if (!key.get_int("frame", &number, message))
                return false;
            record.frame = static_cast<FrameIndex>(number);
            if (!key.get_float("weight", &record.weight, message))
                return false;
            if (!key.get_int("file_record", &number, message))
                return false;
            record.file_record = static_cast<int>(number);
            bool found = false;
            if (!key.get_bytes_hex("raw_name_field", &bytes, &found, message))
                return false;
            if (found)
                record.raw_name_field.assign(bytes.begin(), bytes.end());
            parsed.keyframes.push_back(std::move(record));
        }
        out->morph_tracks.push_back(std::move(parsed));
    }

    const JsonNode *ik_tracks = nullptr;
    if (!object.get_array("ik_tracks", &ik_tracks, message))
        return false;
    for (std::size_t t = 0; t < ik_tracks->items.size(); t++) {
        const std::string track_path = object.path + ".ik_tracks[" + std::to_string(t) + "]";
        const JsonNode &track_value = ik_tracks->items[t];
        if (track_value.kind != JsonNode::Kind::Object) {
            if (message != nullptr)
                *message = "the field '" + track_path + "' wants an object";
            return false;
        }
        ObjReader track = at_path(track_value, track_path);
        static const std::vector<std::string> track_keys = {"name", "name_hex", "keys"};
        if (!refuse_unknown(track_value, track_keys, track_path, message))
            return false;
        IkTrack parsed;
        if (!track.get_text_or_hex("name", &parsed.bone_name, message))
            return false;
        const JsonNode *keys = nullptr;
        if (!track.get_array("keys", &keys, message))
            return false;
        for (std::size_t k = 0; k < keys->items.size(); k++) {
            const std::string key_path = track_path + ".keys[" + std::to_string(k) + "]";
            const JsonNode &key_value = keys->items[k];
            if (key_value.kind != JsonNode::Kind::Object) {
                if (message != nullptr)
                    *message = "the field '" + key_path + "' wants an object";
                return false;
            }
            ObjReader key = at_path(key_value, key_path);
            static const std::vector<std::string> key_keys = {"frame", "enabled"};
            if (!refuse_unknown(key_value, key_keys, key_path, message))
                return false;
            IkKeyframe record;
            long long number = 0;
            if (!key.get_int("frame", &number, message))
                return false;
            record.frame = static_cast<FrameIndex>(number);
            if (!key.get_bool("enabled", &record.enabled, message))
                return false;
            parsed.keyframes.push_back(record);
        }
        out->ik_tracks.push_back(std::move(parsed));
    }

    //   缺席 = 空：加这一格之前写下的 /2 工程没有它，读进来就是没有控制器（版本不升）。
    const JsonNode *controller_tracks = object.find("controller_tracks");
    if (controller_tracks != nullptr) {
        if (controller_tracks->kind != JsonNode::Kind::Array) {
            if (message != nullptr)
                *message = "the field '" + object.path + ".controller_tracks' wants an array";
            return false;
        }
        for (std::size_t t = 0; t < controller_tracks->items.size(); t++) {
            const std::string track_path = object.path + ".controller_tracks[" + std::to_string(t) + "]";
            const JsonNode &track_value = controller_tracks->items[t];
            if (track_value.kind != JsonNode::Kind::Object) {
                if (message != nullptr)
                    *message = "the field '" + track_path + "' wants an object";
                return false;
            }
            ObjReader track = at_path(track_value, track_path);
            static const std::vector<std::string> track_keys = {"name", "name_hex", "parent_bone", "parent_bone_hex",
                                                                "rest", "keys"};
            if (!refuse_unknown(track_value, track_keys, track_path, message))
                return false;
            ControllerTrack parsed;
            if (!track.get_text_or_hex("name", &parsed.name, message))
                return false;
            if (!track.get_text_or_hex("parent_bone", &parsed.parent_bone, message))
                return false;
            if (!track.get_vec3("rest", &parsed.rest, message))
                return false;
            const JsonNode *keys = nullptr;
            if (!track.get_array("keys", &keys, message))
                return false;
            for (std::size_t k = 0; k < keys->items.size(); k++) {
                const std::string key_path = track_path + ".keys[" + std::to_string(k) + "]";
                const JsonNode &key_value = keys->items[k];
                if (key_value.kind != JsonNode::Kind::Object) {
                    if (message != nullptr)
                        *message = "the field '" + key_path + "' wants an object";
                    return false;
                }
                ObjReader key = at_path(key_value, key_path);
                static const std::vector<std::string> key_keys = {"frame", "position", "rotation"};
                if (!refuse_unknown(key_value, key_keys, key_path, message))
                    return false;
                ControllerKeyframe record;
                long long number = 0;
                if (!key.get_int("frame", &number, message))
                    return false;
                record.frame = static_cast<FrameIndex>(number);
                if (!key.get_vec3("position", &record.position, message))
                    return false;
                if (!key.get_vec4("rotation", &record.rotation, message))
                    return false;
                parsed.keyframes.push_back(record);
            }
            out->controller_tracks.push_back(std::move(parsed));
        }
    }
    return camera_keys_from_json(object, "camera_keys", &out->camera_keyframes, message);
}

}

}
}
