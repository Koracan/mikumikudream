//
//
#include "session/project_file.h"

#include "io/json_writer.h"   // json::number / json::integer（与既有出口同一把尺子：%.9g = float32 逐位往返）
#include "report/digest.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

constexpr char kHexDigits[] = "0123456789abcdef";

int hex_value(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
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
        if (i + extra >= size) return false;
        for (std::size_t k = 1; k <= extra; k++) {
            if ((p[i + k] & 0xC0) != 0x80) return false;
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
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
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

std::string indent_of(int depth) {
    return std::string(static_cast<std::size_t>(depth) * 2, ' ');
}

struct JsonNode {
    enum class Kind { Null, Bool, Number, String, Array, Object };
    Kind kind = Kind::Null;
    bool boolean = false;
    std::string number;             // Number：**原样文本**
    std::string text;               // String：解码后的字节
    std::vector<JsonNode> items;    // Array
    std::vector<std::string> keys;  // Object：成员名（解码后）
    std::vector<std::string> raws;  // Object：读 = 源文件里 "key": value 的**原文**；
                                    //         写 = 非空 ⇒ 原样搬出去（未知字段）
    std::vector<JsonNode> values;   // Object：成员值（raws[i] 非空时写出侧不看它）
    bool inline_array = false;      // 写出：短数值向量写成 [a, b, c]
};

class JsonParser {
public:
    explicit JsonParser(const std::string &text) : text_(text) {}

    bool parse(JsonNode *out, std::string *error) {
        skip_space();
        if (!parse_value(out, 0, error)) return fail(error);
        skip_space();
        if (pos_ != text_.size()) {
            where_ = pos_;
            reason_ = "there is trailing content after the JSON document";
            return fail(error);
        }
        return true;
    }

private:
    bool fail(std::string *error) {
        const std::size_t at = where_ == std::string::npos ? pos_ : where_;
        std::size_t line = 1;
        std::size_t column = 1;
        for (std::size_t i = 0; i < at && i < text_.size(); i++) {
            if (text_[i] == '\n') {
                line++;
                column = 1;
            } else {
                column++;
            }
        }
        if (error != nullptr) {
            *error = "line " + std::to_string(line) + ", column " + std::to_string(column) + ":" + reason_;
        }
        return false;
    }
    bool reject(std::size_t at, const std::string &reason, std::string *error) {
        where_ = at;
        reason_ = reason;
        return fail(error);
    }

    void skip_space() {
        while (pos_ < text_.size()) {
            const char c = text_[pos_];
            if (c == ' ' || c == '\t' || c == '\n' || c == '\r') {
                pos_++;
            } else {
                break;
            }
        }
    }
    bool literal(const char *word) {
        const std::size_t size = std::strlen(word);
        if (text_.compare(pos_, size, word) != 0) return false;
        pos_ += size;
        return true;
    }
    bool expect(char c) {
        if (pos_ < text_.size() && text_[pos_] == c) {
            pos_++;
            return true;
        }
        return false;
    }

    // 嵌套深度上限：一份畸变的输入（成千上万个 '['）不许把读侧爆栈。
    static constexpr int kMaxDepth = 64;

    bool parse_value(JsonNode *out, int depth, std::string *error) {
        if (depth > kMaxDepth) return reject(pos_, "nested too deeply (more than 64 levels)", error);
        skip_space();
        if (pos_ >= text_.size()) return reject(pos_, "the content ended unexpectedly (a value is missing)", error);
        const char c = text_[pos_];
        if (c == '{') return parse_object(out, depth, error);
        if (c == '[') return parse_array(out, depth, error);
        if (c == '"') {
            out->kind = JsonNode::Kind::String;
            return parse_string(&out->text, error);
        }
        const std::size_t start = pos_;
        if (literal("true")) {
            out->kind = JsonNode::Kind::Bool;
            out->boolean = true;
            return true;
        }
        if (literal("false")) {
            out->kind = JsonNode::Kind::Bool;
            out->boolean = false;
            return true;
        }
        if (literal("null")) {
            out->kind = JsonNode::Kind::Null;
            return true;
        }
        pos_ = start;
        if (c == '-' || (c >= '0' && c <= '9')) {
            out->kind = JsonNode::Kind::Number;
            return parse_number(&out->number, error);
        }
        return reject(pos_, std::string("this is not a legal JSON value (encountered '") + c + "')", error);
    }

    bool parse_number(std::string *out, std::string *error) {
        const std::size_t start = pos_;
        if (pos_ < text_.size() && text_[pos_] == '-') pos_++;
        std::size_t digits = 0;
        while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9') {
            pos_++;
            digits++;
        }
        if (digits == 0) return reject(pos_, "no digit in the number (nothing follows the '-')", error);
        if (pos_ < text_.size() && text_[pos_] == '.') {
            pos_++;
            std::size_t frac = 0;
            while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9') {
                pos_++;
                frac++;
            }
            if (frac == 0) return reject(pos_, "no digit after the decimal point", error);
        }
        if (pos_ < text_.size() && (text_[pos_] == 'e' || text_[pos_] == 'E')) {
            pos_++;
            if (pos_ < text_.size() && (text_[pos_] == '+' || text_[pos_] == '-')) pos_++;
            std::size_t exp = 0;
            while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9') {
                pos_++;
                exp++;
            }
            if (exp == 0) return reject(pos_, "no digit after the exponent", error);
        }
        *out = text_.substr(start, pos_ - start);
        return true;
    }

    static void append_utf8(std::string *out, std::uint32_t code) {
        if (code <= 0x7F) {
            out->push_back(static_cast<char>(code));
        } else if (code <= 0x7FF) {
            out->push_back(static_cast<char>(0xC0 | (code >> 6)));
            out->push_back(static_cast<char>(0x80 | (code & 0x3F)));
        } else if (code <= 0xFFFF) {
            out->push_back(static_cast<char>(0xE0 | (code >> 12)));
            out->push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
            out->push_back(static_cast<char>(0x80 | (code & 0x3F)));
        } else {
            out->push_back(static_cast<char>(0xF0 | (code >> 18)));
            out->push_back(static_cast<char>(0x80 | ((code >> 12) & 0x3F)));
            out->push_back(static_cast<char>(0x80 | ((code >> 6) & 0x3F)));
            out->push_back(static_cast<char>(0x80 | (code & 0x3F)));
        }
    }

    bool parse_string(std::string *out, std::string *error) {
        if (!expect('"')) return reject(pos_, "a string was expected here (the opening quote is missing)", error);
        out->clear();
        while (true) {
            if (pos_ >= text_.size()) return reject(pos_, "the string has no closing quote", error);
            const char c = text_[pos_];
            if (c == '"') {
                pos_++;
                return true;
            }
            if (static_cast<unsigned char>(c) < 0x20) {
                return reject(pos_, "the string contains an unescaped control character (JSON does not allow it)", error);
            }
            if (c != '\\') {
                out->push_back(c);
                pos_++;
                continue;
            }
            pos_++;
            if (pos_ >= text_.size()) return reject(pos_, "nothing follows the escape character", error);
            const char esc = text_[pos_++];
            switch (esc) {
            case '"': out->push_back('"'); break;
            case '\\': out->push_back('\\'); break;
            case '/': out->push_back('/'); break;
            case 'b': out->push_back('\b'); break;
            case 'f': out->push_back('\f'); break;
            case 'n': out->push_back('\n'); break;
            case 'r': out->push_back('\r'); break;
            case 't': out->push_back('\t'); break;
            case 'u': {
                std::uint32_t code = 0;
                if (!hex4(&code, error)) return false;
                if (code >= 0xD800 && code <= 0xDBFF) {
                    if (pos_ + 1 < text_.size() && text_[pos_] == '\\' && text_[pos_ + 1] == 'u') {
                        pos_ += 2;
                        std::uint32_t low = 0;
                        if (!hex4(&low, error)) return false;
                        if (low < 0xDC00 || low > 0xDFFF) {
                            return reject(pos_, "the second half of the surrogate pair is not a low surrogate", error);
                        }
                        code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                    } else {
                        return reject(pos_, "the string contains a lone high surrogate (JSON does not allow it)", error);
                    }
                } else if (code >= 0xDC00 && code <= 0xDFFF) {
                    return reject(pos_, "the string contains a lone low surrogate (JSON does not allow it)", error);
                }
                append_utf8(out, code);
                break;
            }
            default: return reject(pos_ - 1, "unrecognised escape sequence", error);
            }
        }
    }

    bool hex4(std::uint32_t *out, std::string *error) {
        if (pos_ + 4 > text_.size()) return reject(pos_, "\\u escape is missing hexadecimal digits", error);
        std::uint32_t code = 0;
        for (int i = 0; i < 4; i++) {
            const int value = hex_value(text_[pos_ + static_cast<std::size_t>(i)]);
            if (value < 0) return reject(pos_ + static_cast<std::size_t>(i), "\\u escape has something that is not a hexadecimal digit", error);
            code = (code << 4) | static_cast<std::uint32_t>(value);
        }
        pos_ += 4;
        *out = code;
        return true;
    }

    bool parse_array(JsonNode *out, int depth, std::string *error) {
        if (!expect('[')) return reject(pos_, "an array was expected here", error);
        out->kind = JsonNode::Kind::Array;
        skip_space();
        if (expect(']')) return true;
        while (true) {
            JsonNode item;
            if (!parse_value(&item, depth + 1, error)) return false;
            out->items.push_back(std::move(item));
            skip_space();
            if (expect(',')) continue;
            if (expect(']')) return true;
            return reject(pos_, "expected ',' or ']' in the array", error);
        }
    }

    bool parse_object(JsonNode *out, int depth, std::string *error) {
        if (!expect('{')) return reject(pos_, "an object was expected here", error);
        out->kind = JsonNode::Kind::Object;
        skip_space();
        if (expect('}')) return true;
        while (true) {
            skip_space();
            const std::size_t key_start = pos_;
            std::string key;
            if (!parse_string(&key, error)) return false;
            skip_space();
            if (!expect(':')) return reject(pos_, "expected ':' after the member name", error);
            JsonNode value;
            if (!parse_value(&value, depth + 1, error)) return false;
            for (const std::string &existing : out->keys) {
                if (existing == key) {
                    return reject(key_start, "a duplicate member name '" + key + "' appeared in the same object (the reader does not pick one of them)",
                                  error);
                }
            }
            out->keys.push_back(key);
            out->raws.push_back(text_.substr(key_start, pos_ - key_start));
            out->values.push_back(std::move(value));
            skip_space();
            if (expect(',')) continue;
            if (expect('}')) return true;
            return reject(pos_, "expected ',' or '}' in the object", error);
        }
    }

    const std::string &text_;
    std::size_t pos_ = 0;
    std::size_t where_ = std::string::npos;
    std::string reason_;
};

bool print_node(const JsonNode &node, int depth, std::string *out, std::string *error) {
    const auto fail = [&](const std::string &message) {
        if (error != nullptr) *error = message;
        return false;
    };
    switch (node.kind) {
    case JsonNode::Kind::Null: *out += "null"; return true;
    case JsonNode::Kind::Bool: *out += node.boolean ? "true" : "false"; return true;
    case JsonNode::Kind::Number:
        if (node.number.empty()) return fail("internal error: a number node has no text");
        *out += node.number;
        return true;
    case JsonNode::Kind::String:
        if (!utf8_is_valid(node.text)) {
            return fail("internal error: the string to write is not valid UTF-8 (it should go through the *_hex carrier)");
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
                if (i != 0) *out += ", ";
                if (!print_node(node.items[i], depth + 1, out, error)) return false;
            }
            *out += "]";
            return true;
        }
        *out += "[\n";
        for (std::size_t i = 0; i < node.items.size(); i++) {
            *out += indent_of(depth + 1);
            if (!print_node(node.items[i], depth + 1, out, error)) return false;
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
                if (!print_node(node.values[i], depth + 1, out, error)) return false;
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
    add_member(object, key,
               j_inline({j_float(value.x), j_float(value.y), j_float(value.z), j_float(value.w)}));
}
JsonNode j_curve(const InterpolationCurve &curve) {
    return j_inline({j_int(curve.x1), j_int(curve.y1), j_int(curve.x2), j_int(curve.y2)});
}
// 二进制字节一律 hex：JSON 字符串对任意字节不是逐字节的。
void add_bytes_hex(JsonNode *object, const std::string &key, const std::string &bytes) {
    add_member(object, key, j_hex(bytes));
}
// 合法 UTF-8 就写逐字节文本，否则写 <key>_hex —— 两条路都必须逐字节，绝不出 U+FFFD。
void add_text_or_hex(JsonNode *object, const std::string &key, const std::string &bytes) {
    if (utf8_is_valid(bytes)) {
        add_member(object, key, j_string(bytes));
    } else {
        add_member(object, key + "_hex", j_hex(bytes));
    }
}
void add_unknowns(JsonNode *object, const std::vector<ProjectUnknownMember> &unknown) {
    for (const ProjectUnknownMember &member : unknown) add_raw_member(object, member.text);
}

bool finite_or_fail(const std::string &path, float value, std::string *message) {
    if (std::isfinite(value)) return true;
    if (message != nullptr) {
        *message = "the field '" + path + "' is not a finite float (NaN/Inf): JSON cannot hold it, so the project file would rather not write it than" +
                   " silently turn it into 0 (the domain is every floating point field that document_is_finite()"
                   " in src/session/project_file.cpp checks)";
    }
    return false;
}
bool motion_is_finite(const Motion &motion, const std::string &path, std::string *message) {
    if (!finite_or_fail(path + ".preferred_fps", motion.preferred_fps, message)) return false;
    for (std::size_t t = 0; t < motion.bone_tracks.size(); t++) {
        const BoneTrack &track = motion.bone_tracks[t];
        for (std::size_t k = 0; k < track.keyframes.size(); k++) {
            const BoneKeyframe &key = track.keyframes[k];
            const std::string at = path + ".bone_tracks[" + std::to_string(t) + "].keys[" +
                                   std::to_string(k) + "]";
            if (!finite_or_fail(at + ".translation.x", key.translation.x, message)) return false;
            if (!finite_or_fail(at + ".translation.y", key.translation.y, message)) return false;
            if (!finite_or_fail(at + ".translation.z", key.translation.z, message)) return false;
            if (!finite_or_fail(at + ".rotation.x", key.rotation.x, message)) return false;
            if (!finite_or_fail(at + ".rotation.y", key.rotation.y, message)) return false;
            if (!finite_or_fail(at + ".rotation.z", key.rotation.z, message)) return false;
            if (!finite_or_fail(at + ".rotation.w", key.rotation.w, message)) return false;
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
        if (!finite_or_fail(at + ".look_at.x", key.look_at.x, message)) return false;
        if (!finite_or_fail(at + ".look_at.y", key.look_at.y, message)) return false;
        if (!finite_or_fail(at + ".look_at.z", key.look_at.z, message)) return false;
        if (!finite_or_fail(at + ".angle.x", key.angle.x, message)) return false;
        if (!finite_or_fail(at + ".angle.y", key.angle.y, message)) return false;
        if (!finite_or_fail(at + ".angle.z", key.angle.z, message)) return false;
        if (!finite_or_fail(at + ".distance", key.distance, message)) return false;
    }
    return true;
}
bool document_is_finite(const ProjectDocument &doc, std::string *message) {
    for (std::size_t i = 0; i < doc.models.size(); i++) {
        const ProjectModel &model = doc.models[i];
        const std::string at = "scene.models[" + std::to_string(i) + "]";
        if (!finite_or_fail(at + ".transform.translation.x", model.transform.translation.x, message)) return false;
        if (!finite_or_fail(at + ".transform.translation.y", model.transform.translation.y, message)) return false;
        if (!finite_or_fail(at + ".transform.translation.z", model.transform.translation.z, message)) return false;
        if (!finite_or_fail(at + ".transform.rotation.x", model.transform.rotation.x, message)) return false;
        if (!finite_or_fail(at + ".transform.rotation.y", model.transform.rotation.y, message)) return false;
        if (!finite_or_fail(at + ".transform.rotation.z", model.transform.rotation.z, message)) return false;
        if (!finite_or_fail(at + ".transform.rotation.w", model.transform.rotation.w, message)) return false;
        if (!motion_is_finite(model.motion, at + ".motion", message)) return false;
    }
    // 场景级相机轨与模型动作同一套字段 ⇒ 借 Motion 走同一份有限性检查（一份实现两处调用）。
    Motion cameras;
    cameras.camera_keyframes = doc.scene_camera_keys;
    if (!motion_is_finite(cameras, "scene", message)) return false;
    if (!finite_or_fail("scene.physics.gravity.x", doc.gravity.x, message)) return false;
    if (!finite_or_fail("scene.physics.gravity.y", doc.gravity.y, message)) return false;
    if (!finite_or_fail("scene.physics.gravity.z", doc.gravity.z, message)) return false;
    if (!finite_or_fail("viewport.camera_aspect", doc.viewport.camera_aspect, message)) return false;
    return true;
}

struct ObjReader {
    const JsonNode *node = nullptr;
    std::string path;

    std::string where(const std::string &key) const { return path + "." + key; }

    const JsonNode *find(const std::string &key) const {
        if (node == nullptr || node->kind != JsonNode::Kind::Object) return nullptr;
        for (std::size_t i = 0; i < node->keys.size(); i++) {
            if (node->keys[i] == key) return &node->values[i];
        }
        return nullptr;
    }
    bool fail(std::string *message, const std::string &text) const {
        if (message != nullptr) *message = text;
        return false;
    }
    bool missing(const std::string &key, std::string *message) const {
        return fail(message, "required field '" + where(key) +
                                 "' is missing (a project file with a missing field is always refused: silently using a default would read a load record as a true value)");
    }
    const char *kind_name(const JsonNode &value) const {
        switch (value.kind) {
        case JsonNode::Kind::Null: return "null";
        case JsonNode::Kind::Bool: return "bool";
        case JsonNode::Kind::Number: return "number";
        case JsonNode::Kind::String: return "string";
        case JsonNode::Kind::Array: return "array";
        case JsonNode::Kind::Object: return "object";
        }
        return "?";
    }
    bool wrong(const std::string &key, const char *want, std::string *message) const {
        const JsonNode *value = find(key);
        return fail(message, "the field '" + where(key) + "' wants " + want + ", got " +
                                 (value == nullptr ? "missing" : kind_name(*value)));
    }
    bool get_int(const std::string &key, long long *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr) return missing(key, message);
        if (value->kind != JsonNode::Kind::Number) return wrong(key, "an integer", message);
        const std::string &text = value->number;
        bool plain = !text.empty();
        for (char c : text) {
            if (c != '-' && !(c >= '0' && c <= '9')) plain = false;
        }
        if (!plain || text == "-") return wrong(key, "an integer (no fraction, no exponent)", message);
        char *end = nullptr;
        const long long parsed = std::strtoll(text.c_str(), &end, 10);
        if (end == nullptr || *end != '\0') return wrong(key, "an integer representable in 64 bits", message);
        *out = parsed;
        return true;
    }
    bool get_bool(const std::string &key, bool *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr) return missing(key, message);
        if (value->kind != JsonNode::Kind::Bool) return wrong(key, "true/false", message);
        *out = value->boolean;
        return true;
    }
    bool get_float(const std::string &key, float *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr) return missing(key, message);
        if (value->kind != JsonNode::Kind::Number) return wrong(key, "a number", message);
        char *end = nullptr;
        const float parsed = std::strtof(value->number.c_str(), &end);
        if (end == nullptr || *end != '\0') return wrong(key, "a number", message);
        if (!std::isfinite(parsed)) return wrong(key, "a finite number", message);
        *out = parsed;
        return true;
    }
    bool get_text(const std::string &key, std::string *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr) return missing(key, message);
        if (value->kind != JsonNode::Kind::String) return wrong(key, "a string", message);
        *out = value->text;
        return true;
    }
    bool get_text_or_hex(const std::string &key, std::string *out, std::string *message = nullptr) const {
        const JsonNode *plain = find(key);
        const JsonNode *encoded = find(key + "_hex");
        if (plain != nullptr && encoded != nullptr) {
            return fail(message, "the field '" + where(key) + "' and '" + where(key + "_hex") +
                                     "' are both present: the carrier is either-or, and with both present there is no telling which one is the real one");
        }
        if (plain != nullptr) return get_text(key, out, message);
        if (encoded == nullptr) return missing(key, message);
        if (encoded->kind != JsonNode::Kind::String) return wrong(key + "_hex", "a string", message);
        std::string decode_error;
        if (!project_hex_decode(encoded->text, out, &decode_error)) {
            return fail(message, "the field '" + where(key + "_hex") + "' is not a hex byte stream:" + decode_error);
        }
        return true;
    }
    bool get_bytes_hex(const std::string &key, std::string *out, bool *found, std::string *message = nullptr) const {
        *found = false;
        const JsonNode *value = find(key);
        if (value == nullptr) return true;
        if (value->kind != JsonNode::Kind::String) return wrong(key, "a hex string", message);
        std::string decode_error;
        if (!project_hex_decode(value->text, out, &decode_error)) {
            return fail(message, "the field '" + where(key) + "' is not a hex byte stream:" + decode_error);
        }
        *found = true;
        return true;
    }
    bool numbers(const std::string &key, std::size_t count, float *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr) return missing(key, message);
        if (value->kind != JsonNode::Kind::Array || value->items.size() != count) {
            return wrong(key, count == 3 ? "3 numbers" : "4 numbers", message);
        }
        for (std::size_t i = 0; i < count; i++) {
            const JsonNode &item = value->items[i];
            if (item.kind != JsonNode::Kind::Number) return wrong(key, "a run of numbers", message);
            char *end = nullptr;
            out[i] = std::strtof(item.number.c_str(), &end);
            if (end == nullptr || *end != '\0' || !std::isfinite(out[i])) return wrong(key, "a run of finite numbers", message);
        }
        return true;
    }
    bool get_vec3(const std::string &key, Vec3 *out, std::string *message = nullptr) const {
        float values[3] = {0.0f, 0.0f, 0.0f};
        if (!numbers(key, 3, values, message)) return false;
        out->x = values[0];
        out->y = values[1];
        out->z = values[2];
        return true;
    }
    bool get_vec4(const std::string &key, Vec4 *out, std::string *message = nullptr) const {
        float values[4] = {0.0f, 0.0f, 0.0f, 0.0f};
        if (!numbers(key, 4, values, message)) return false;
        out->x = values[0];
        out->y = values[1];
        out->z = values[2];
        out->w = values[3];
        return true;
    }
    bool get_curve(const std::string &key, InterpolationCurve *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr) return missing(key, message);
        if (value->kind != JsonNode::Kind::Array || value->items.size() != 4) {
            return wrong(key, "4 bytes in 0..255", message);
        }
        std::uint8_t *targets[4] = {&out->x1, &out->y1, &out->x2, &out->y2};
        for (int i = 0; i < 4; i++) {
            const JsonNode &item = value->items[static_cast<std::size_t>(i)];
            if (item.kind != JsonNode::Kind::Number) return wrong(key, "4 bytes in 0..255", message);
            const std::string &text = item.number;
            bool plain = !text.empty();
            for (char c : text) {
                if (c < '0' || c > '9') plain = false;
            }
            if (!plain) return wrong(key, "4 bytes in 0..255 (no fractions, no sign)", message);
            const long long parsed = std::strtoll(text.c_str(), nullptr, 10);
            if (parsed < 0 || parsed > 255) return wrong(key, "4 bytes in 0..255", message);
            *targets[i] = static_cast<std::uint8_t>(parsed);
        }
        return true;
    }
    bool get_array(const std::string &key, const JsonNode **out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr) return missing(key, message);
        if (value->kind != JsonNode::Kind::Array) return wrong(key, "an array", message);
        *out = value;
        return true;
    }
    const JsonNode *get_object(const std::string &key, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr) {
            missing(key, message);
            return nullptr;
        }
        if (value->kind != JsonNode::Kind::Object) {
            wrong(key, "an object", message);
            return nullptr;
        }
        return value;
    }
};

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

// known 必须把两种承载拼写与全部可选字段都列全：少列一个就会写出两个同名字段（JSON 直接不合法）。
std::vector<ProjectUnknownMember> collect_unknown(const JsonNode &object,
                                                  const std::vector<std::string> &known) {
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

// motion 以下的层在 core 里没有放未知成员的地方 ⇒ 见到不认识的点名拒绝：宁可不打开，也不静默丢掉别人的编辑数据。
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
                *message = "the field '" + path + "." + object.keys[i] +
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
    for (const CameraKeyframe &key : keys) node.items.push_back(camera_key_to_json(key));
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
    // max_frame 不写：它是从键重算的派生量（VMD 里没有这个字段），写一份就是第二份真值。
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
    add_member(&node, "camera_keys", camera_keys_to_json(motion.camera_keyframes));
    return node;
}


const std::vector<std::string> &camera_key_keys() {
    static const std::vector<std::string> keys = {"frame", "look_at", "angle", "distance", "fov",
                                                  "perspective", "ix", "iy", "iz", "irotation",
                                                  "idistance", "ifov"};
    return keys;
}
bool camera_key_from_json(const ObjReader &object, CameraKeyframe *out, std::string *message) {
    if (!refuse_unknown(*object.node, camera_key_keys(), object.path, message)) return false;
    long long number = 0;
    if (!object.get_int("frame", &number, message)) return false;
    out->frame = static_cast<FrameIndex>(number);
    if (!object.get_vec3("look_at", &out->look_at, message)) return false;
    if (!object.get_vec3("angle", &out->angle, message)) return false;
    if (!object.get_float("distance", &out->distance, message)) return false;
    if (!object.get_int("fov", &number, message)) return false;
    out->fov = static_cast<int>(number);
    if (!object.get_bool("perspective", &out->perspective, message)) return false;
    if (!object.get_curve("ix", &out->ix, message)) return false;
    if (!object.get_curve("iy", &out->iy, message)) return false;
    if (!object.get_curve("iz", &out->iz, message)) return false;
    if (!object.get_curve("irotation", &out->irotation, message)) return false;
    if (!object.get_curve("idistance", &out->idistance, message)) return false;
    if (!object.get_curve("ifov", &out->ifov, message)) return false;
    return true;
}
bool camera_keys_from_json(const ObjReader &reader, const std::string &key, std::vector<CameraKeyframe> *out,
                           std::string *message) {
    const JsonNode *array = nullptr;
    if (!reader.get_array(key, &array, message)) return false;
    const std::string path = reader.path + "." + key;
    out->clear();
    out->reserve(array->items.size());
    for (std::size_t i = 0; i < array->items.size(); i++) {
        const std::string at = path + "[" + std::to_string(i) + "]";
        const JsonNode &value = array->items[i];
        if (value.kind != JsonNode::Kind::Object) {
            if (message != nullptr) *message = "the field '" + at + "' wants an object";
            return false;
        }
        ObjReader object = at_path(value, at);
        CameraKeyframe parsed;
        if (!camera_key_from_json(object, &parsed, message)) return false;
        out->push_back(parsed);
    }
    return true;
}

bool motion_from_json(const ObjReader &reader, const JsonNode &value, Motion *out, std::string *message) {
    static const std::vector<std::string> motion_keys = {
        "target_model_name", "target_model_name_hex", "preferred_fps", "model_name_field_hex",
        "bone_tracks",       "morph_tracks",           "ik_tracks",     "camera_keys"};
    ObjReader object = child(reader, "motion", value);
    if (!refuse_unknown(value, motion_keys, object.path, message)) return false;
    *out = Motion{};
    if (!object.get_text_or_hex("target_model_name", &out->target_model_name, message)) return false;
    if (!object.get_float("preferred_fps", &out->preferred_fps, message)) return false;
    bool has_model_field = false;
    std::string bytes;
    if (!object.get_bytes_hex("model_name_field_hex", &bytes, &has_model_field, message)) return false;
    if (has_model_field) out->raw_model_name_field.assign(bytes.begin(), bytes.end());

    const JsonNode *bone_tracks = nullptr;
    if (!object.get_array("bone_tracks", &bone_tracks, message)) return false;
    for (std::size_t t = 0; t < bone_tracks->items.size(); t++) {
        const std::string track_path = object.path + ".bone_tracks[" + std::to_string(t) + "]";
        const JsonNode &track_value = bone_tracks->items[t];
        if (track_value.kind != JsonNode::Kind::Object) {
            if (message != nullptr) *message = "the field '" + track_path + "' wants an object";
            return false;
        }
        ObjReader track = at_path(track_value, track_path);
        static const std::vector<std::string> track_keys = {"name", "name_hex", "keys"};
        if (!refuse_unknown(track_value, track_keys, track_path, message)) return false;
        BoneTrack parsed;
        if (!track.get_text_or_hex("name", &parsed.bone_name, message)) return false;
        const JsonNode *keys = nullptr;
        if (!track.get_array("keys", &keys, message)) return false;
        for (std::size_t k = 0; k < keys->items.size(); k++) {
            const std::string key_path = track_path + ".keys[" + std::to_string(k) + "]";
            const JsonNode &key_value = keys->items[k];
            if (key_value.kind != JsonNode::Kind::Object) {
                if (message != nullptr) *message = "the field '" + key_path + "' wants an object";
                return false;
            }
            ObjReader key = at_path(key_value, key_path);
            static const std::vector<std::string> key_keys = {
                "frame",     "translation",     "rotation",   "ix",           "iy",
                "iz",        "irotation",       "physics",    "file_record",  "raw_name_field",
                "raw_interpolation"};
            if (!refuse_unknown(key_value, key_keys, key_path, message)) return false;
            BoneKeyframe record;
            long long number = 0;
            if (!key.get_int("frame", &number, message)) return false;
            record.frame = static_cast<FrameIndex>(number);
            if (!key.get_vec3("translation", &record.translation, message)) return false;
            if (!key.get_vec4("rotation", &record.rotation, message)) return false;
            if (!key.get_curve("ix", &record.ix, message)) return false;
            if (!key.get_curve("iy", &record.iy, message)) return false;
            if (!key.get_curve("iz", &record.iz, message)) return false;
            if (!key.get_curve("irotation", &record.irotation, message)) return false;
            if (!key.get_bool("physics", &record.physics_simulation_enabled, message)) return false;
            if (!key.get_int("file_record", &number, message)) return false;
            record.file_record = static_cast<int>(number);
            bool found = false;
            if (!key.get_bytes_hex("raw_name_field", &bytes, &found, message)) return false;
            if (found) record.raw_name_field.assign(bytes.begin(), bytes.end());
            if (!key.get_bytes_hex("raw_interpolation", &bytes, &found, message)) return false;
            if (found) record.raw_interpolation.assign(bytes.begin(), bytes.end());
            parsed.keyframes.push_back(std::move(record));
        }
        out->bone_tracks.push_back(std::move(parsed));
    }

    const JsonNode *morph_tracks = nullptr;
    if (!object.get_array("morph_tracks", &morph_tracks, message)) return false;
    for (std::size_t t = 0; t < morph_tracks->items.size(); t++) {
        const std::string track_path = object.path + ".morph_tracks[" + std::to_string(t) + "]";
        const JsonNode &track_value = morph_tracks->items[t];
        if (track_value.kind != JsonNode::Kind::Object) {
            if (message != nullptr) *message = "the field '" + track_path + "' wants an object";
            return false;
        }
        ObjReader track = at_path(track_value, track_path);
        static const std::vector<std::string> track_keys = {"name", "name_hex", "keys"};
        if (!refuse_unknown(track_value, track_keys, track_path, message)) return false;
        MorphTrack parsed;
        if (!track.get_text_or_hex("name", &parsed.morph_name, message)) return false;
        const JsonNode *keys = nullptr;
        if (!track.get_array("keys", &keys, message)) return false;
        for (std::size_t k = 0; k < keys->items.size(); k++) {
            const std::string key_path = track_path + ".keys[" + std::to_string(k) + "]";
            const JsonNode &key_value = keys->items[k];
            if (key_value.kind != JsonNode::Kind::Object) {
                if (message != nullptr) *message = "the field '" + key_path + "' wants an object";
                return false;
            }
            ObjReader key = at_path(key_value, key_path);
            static const std::vector<std::string> key_keys = {"frame", "weight", "file_record",
                                                              "raw_name_field"};
            if (!refuse_unknown(key_value, key_keys, key_path, message)) return false;
            MorphKeyframe record;
            long long number = 0;
            if (!key.get_int("frame", &number, message)) return false;
            record.frame = static_cast<FrameIndex>(number);
            if (!key.get_float("weight", &record.weight, message)) return false;
            if (!key.get_int("file_record", &number, message)) return false;
            record.file_record = static_cast<int>(number);
            bool found = false;
            if (!key.get_bytes_hex("raw_name_field", &bytes, &found, message)) return false;
            if (found) record.raw_name_field.assign(bytes.begin(), bytes.end());
            parsed.keyframes.push_back(std::move(record));
        }
        out->morph_tracks.push_back(std::move(parsed));
    }

    const JsonNode *ik_tracks = nullptr;
    if (!object.get_array("ik_tracks", &ik_tracks, message)) return false;
    for (std::size_t t = 0; t < ik_tracks->items.size(); t++) {
        const std::string track_path = object.path + ".ik_tracks[" + std::to_string(t) + "]";
        const JsonNode &track_value = ik_tracks->items[t];
        if (track_value.kind != JsonNode::Kind::Object) {
            if (message != nullptr) *message = "the field '" + track_path + "' wants an object";
            return false;
        }
        ObjReader track = at_path(track_value, track_path);
        static const std::vector<std::string> track_keys = {"name", "name_hex", "keys"};
        if (!refuse_unknown(track_value, track_keys, track_path, message)) return false;
        IkTrack parsed;
        if (!track.get_text_or_hex("name", &parsed.bone_name, message)) return false;
        const JsonNode *keys = nullptr;
        if (!track.get_array("keys", &keys, message)) return false;
        for (std::size_t k = 0; k < keys->items.size(); k++) {
            const std::string key_path = track_path + ".keys[" + std::to_string(k) + "]";
            const JsonNode &key_value = keys->items[k];
            if (key_value.kind != JsonNode::Kind::Object) {
                if (message != nullptr) *message = "the field '" + key_path + "' wants an object";
                return false;
            }
            ObjReader key = at_path(key_value, key_path);
            static const std::vector<std::string> key_keys = {"frame", "enabled"};
            if (!refuse_unknown(key_value, key_keys, key_path, message)) return false;
            IkKeyframe record;
            long long number = 0;
            if (!key.get_int("frame", &number, message)) return false;
            record.frame = static_cast<FrameIndex>(number);
            if (!key.get_bool("enabled", &record.enabled, message)) return false;
            parsed.keyframes.push_back(record);
        }
        out->ik_tracks.push_back(std::move(parsed));
    }
    return camera_keys_from_json(object, "camera_keys", &out->camera_keyframes, message);
}

}  // namespace


std::string project_hex_encode(const std::string &bytes) {
    std::string out;
    out.reserve(bytes.size() * 2);
    for (unsigned char byte : bytes) {
        out.push_back(kHexDigits[(byte >> 4) & 0x0F]);
        out.push_back(kHexDigits[byte & 0x0F]);
    }
    return out;
}

bool project_hex_decode(const std::string &text, std::string *bytes, std::string *error) {
    const auto fail = [&](const std::string &message) {
        if (error != nullptr) *error = message;
        return false;
    };
    if (bytes == nullptr) return fail("internal error: no receiving buffer");
    if (text.size() % 2 != 0) {
        return fail("the length " + std::to_string(text.size()) + " is odd (every byte needs two hex digits)");
    }
    bytes->clear();
    bytes->reserve(text.size() / 2);
    for (std::size_t i = 0; i < text.size(); i += 2) {
        const int high = hex_value(text[i]);
        const int low = hex_value(text[i + 1]);
        if (high < 0 || low < 0) {
            return fail("line " + std::to_string(i) + " is not hexadecimal from character " + text.substr(i, 2));
        }
        bytes->push_back(static_cast<char>((high << 4) | low));
    }
    return true;
}

const char *project_blob_carrier(const std::string &bytes) { return utf8_is_valid(bytes) ? "text" : "hex"; }

//   两个路径换算（工程文件里"模型引用"那一格就是它们的产物 / 读者）。会话库不链 Qt ⇒ 走
//   std::filesystem：这是**纯路径算术**，不是界面层的读数，所以它不进 HostFacts。
//   与从前那两行（QFileInfo + QDir）逐件事对齐：两边都按**当前目录**取绝对路径、都清理成没有多余
//   分隔符的形状；工程文件里那一格是接口文本 ⇒ 一律写成 '/'（相对的那条与"不同盘根退化成绝对"的
//   那条都一样）；解析那一条交回**本机**分隔符（Windows 上是 '\\'），因为它的读者是文件系统。
std::string project_relative_reference(const std::string &from_file, const std::string &target) {
    const std::filesystem::path from_dir =
        std::filesystem::absolute(from_file).lexically_normal().parent_path();
    const std::filesystem::path absolute = std::filesystem::absolute(target).lexically_normal();
    const std::filesystem::path relative = absolute.lexically_relative(from_dir);
    //   两个根对不上（不同盘）时 relative 是空的 ⇒ 给绝对路径：那一格因此仍然指得到那份文件。
    return (relative.empty() ? absolute : relative).generic_string();
}

std::string project_resolve_reference(const std::string &from_file, const std::string &reference) {
    std::filesystem::path text = std::filesystem::path(reference).lexically_normal();
    if (text.is_absolute()) return text.make_preferred().string();
    const std::filesystem::path from_dir =
        std::filesystem::absolute(from_file).lexically_normal().parent_path();
    std::filesystem::path resolved = (from_dir / text).lexically_normal();
    return resolved.make_preferred().string();
}

bool project_write(const ProjectDocument &doc, std::string *out, std::string *error) {
    const auto fail = [&](const std::string &message) {
        if (error != nullptr) *error = "[FAIL] project: writing the project file failed:" + message;
        return false;
    };
    std::string message;
    if (!document_is_finite(doc, &message)) return fail(message);

    JsonNode root = j_object();
    add_member(&root, "format", j_string(doc.format));

    JsonNode scene = j_object();
    JsonNode models = j_array();
    for (const ProjectModel &model : doc.models) {
        JsonNode item = j_object();
        add_text_or_hex(&item, "reference", model.reference);
        add_text_or_hex(&item, "motion_source", model.motion_source);
        JsonNode transform = j_object();
        add_vec3(&transform, "translation", model.transform.translation);
        add_vec4(&transform, "rotation", model.transform.rotation);
        add_unknowns(&transform, doc.transform_unknown);
        add_member(&item, "transform", std::move(transform));
        add_member(&item, "motion", motion_to_json(model.motion));
        add_unknowns(&item, model.unknown);
        models.items.push_back(std::move(item));
    }
    add_member(&scene, "models", std::move(models));

    JsonNode objects = j_array();
    for (const SceneObject &object : doc.objects) {
        JsonNode item = j_object();
        add_member(&item, "kind",
                   j_string(object.kind == SceneObject::Kind::Accessory ? "accessory" : "model-instance"));
        add_member(&item, "index", j_int(static_cast<long long>(object.index)));
        add_text_or_hex(&item, "name", object.name);
        objects.items.push_back(std::move(item));
    }
    add_member(&scene, "objects", std::move(objects));
    add_member(&scene, "camera_keys", camera_keys_to_json(doc.scene_camera_keys));

    JsonNode timeline = j_object();
    add_member(&timeline, "fps", j_int(doc.fps));
    add_member(&timeline, "start", j_int(doc.start_frame));
    // end / end_live 只是装载记录：活值由会话从键重算，不许被这两个数覆盖。
    add_member(&timeline, "end", j_int(doc.end_record));
    add_member(&timeline, "end_live", j_int(doc.end_live));
    add_unknowns(&timeline, doc.timeline_unknown);
    add_member(&scene, "timeline", std::move(timeline));

    JsonNode physics = j_object();
    add_vec3(&physics, "gravity", doc.gravity);
    add_member(&scene, "physics", std::move(physics));

    add_unknowns(&scene, doc.scene_unknown);
    add_member(&root, "scene", std::move(scene));

    JsonNode viewport = j_object();
    add_member(&viewport, "camera_aspect", j_float(doc.viewport.camera_aspect));
    add_member(&viewport, "frame", j_int(doc.viewport.frame));
    add_unknowns(&viewport, doc.viewport.unknown);
    add_member(&root, "viewport", std::move(viewport));

    JsonNode session = j_object();
    add_text_or_hex(&session, "profile", doc.session.profile);
    add_member(&session, "substeps", j_int(doc.session.substeps));
    add_member(&session, "frame_cache", j_bool(doc.session.frame_cache));
    add_unknowns(&session, doc.session.unknown);
    add_member(&root, "session", std::move(session));

    JsonNode graph = j_object();
    add_member(&graph, "present", j_bool(doc.graph.present));
    if (doc.graph.present) {
        add_text_or_hex(&graph, "format", doc.graph.format);
        add_text_or_hex(&graph, "source", doc.graph.source);
        add_text_or_hex(&graph, "text", doc.graph.bytes);
        add_member(&graph, "bytes", j_int(static_cast<long long>(doc.graph.bytes.size())));
        add_member(&graph, "sha256", j_string(sha256_of_text(doc.graph.bytes)));
    }
    add_unknowns(&graph, doc.graph.unknown);
    add_member(&root, "ik_graph", std::move(graph));

    add_unknowns(&root, doc.unknown);

    std::string text;
    std::string print_error;
    if (!print_node(root, 0, &text, &print_error)) return fail(print_error);
    text += "\n";
    *out = std::move(text);
    if (error != nullptr) error->clear();
    return true;
}

bool project_read(const std::string &text, ProjectDocument *out, std::string *error) {
    const auto fail = [&](const std::string &message) {
        if (error != nullptr) *error = "[FAIL] project: reading the project file failed:" + message;
        return false;
    };
    if (out == nullptr) return fail("internal error: no receiving buffer");

    JsonNode root;
    std::string parse_error;
    if (!JsonParser(text).parse(&root, &parse_error)) return fail(parse_error);
    if (root.kind != JsonNode::Kind::Object) return fail("the top level is not an object");

    ProjectDocument doc;
    ObjReader top = at_path(root, "project");

    // 比本程序新的版本一律拒绝：把未来当今天读会静默丢字段。
    std::string format;
    if (!top.get_text("format", &format)) return fail("required field 'project.format' is missing");
    const std::size_t slash = format.rfind('/');
    if (slash == std::string::npos || format.compare(0, slash, kProjectFormatName) != 0) {
        return fail("format='" + format + "' is not recognised (this program knows '" + kProjectFormatName + "/<version>')");
    }
    const std::string version_text = format.substr(slash + 1);
    bool digits = !version_text.empty();
    for (char c : version_text) {
        if (c < '0' || c > '9') digits = false;
    }
    if (!digits) return fail("format='" + format + " the version in it is not a decimal integer");
    const long long version = std::strtoll(version_text.c_str(), nullptr, 10);
    if (version > kProjectFormatVersion) {
        return fail("the format= of this project file is '" + format + "', which is NEWER than what this program knows ('" + kProjectFormat +
                    "' - version " + std::to_string(version) + " > " +
                    std::to_string(kProjectFormatVersion) +
                    "): reading it is refused - reading a version this program does not know would silently drop the unknown fields it holds");
    }
    if (version < kProjectFormatVersion) {
        return fail("the format= of this project file is '" + format + "', which is NEWER than what this program knows ('" + kProjectFormat +
                    "' is OLDER (version " + std::to_string(version) + " < " +
                    std::to_string(kProjectFormatVersion) +
                    "): there is no upgrade path, so reading it is refused (rather fail to open than silently interpret old bytes by new rules)");
    }
    doc.format = format;

    const JsonNode *scene_value = top.get_object("scene", nullptr);
    if (scene_value == nullptr) return fail("required field 'project.scene' is missing (or it is not an object)");
    ObjReader scene = child(top, "scene", *scene_value);
    static const std::vector<std::string> scene_keys = {"models", "objects", "camera_keys", "timeline",
                                                        "physics"};

    const JsonNode *models = nullptr;
    if (!scene.get_array("models", &models)) return fail("required field 'project.scene.models' is missing (or it is not an array)");
    if (models->items.empty()) {
        return fail("scene.models is empty: a project file needs at least one model instance (a model reference cannot be empty)");
    }
    for (std::size_t i = 0; i < models->items.size(); i++) {
        const std::string path = "project.scene.models[" + std::to_string(i) + "]";
        const JsonNode &value = models->items[i];
        std::string message;
        if (value.kind != JsonNode::Kind::Object) return fail("the field '" + path + "' wants an object");
        ObjReader reader = at_path(value, path);
        ProjectModel model;
        if (!reader.get_text_or_hex("reference", &model.reference, &message)) return fail(message);
        if (model.reference.empty()) return fail(path + ".reference is an empty string: a model reference cannot be empty");
        if (!reader.get_text_or_hex("motion_source", &model.motion_source, &message)) {
            return fail(message);
        }
        const JsonNode *transform_value = reader.get_object("transform", &message);
        if (transform_value == nullptr) return fail(message);
        ObjReader transform = child(reader, "transform", *transform_value);
        static const std::vector<std::string> transform_keys = {"translation", "rotation"};
        doc.transform_unknown = collect_unknown(*transform_value, transform_keys);
        if (!transform.get_vec3("translation", &model.transform.translation, &message)) {
            return fail(message);
        }
        if (!transform.get_vec4("rotation", &model.transform.rotation, &message)) return fail(message);
        const JsonNode *motion = reader.get_object("motion", &message);
        if (motion == nullptr) {
            return fail("the field '" + path + ".motion' is missing or is not an object (the motion itself MUST be embedded in the project file)");
        }
        if (!motion_from_json(reader, *motion, &model.motion, &message)) return fail(message);
        model.unknown = collect_unknown(value, {"reference", "reference_hex", "motion_source",
                                                "motion_source_hex", "transform", "motion"});
        doc.models.push_back(std::move(model));
    }

    const JsonNode *objects = nullptr;
    if (!scene.get_array("objects", &objects)) {
        return fail("required field 'project.scene.objects' is missing (or it is not an array)");
    }
    for (std::size_t i = 0; i < objects->items.size(); i++) {
        const std::string path = "project.scene.objects[" + std::to_string(i) + "]";
        const JsonNode &value = objects->items[i];
        std::string message;
        if (value.kind != JsonNode::Kind::Object) return fail("the field '" + path + "' wants an object");
        ObjReader reader = at_path(value, path);
        static const std::vector<std::string> object_keys = {"kind", "index", "name", "name_hex"};
        if (!refuse_unknown(value, object_keys, path, &message)) return fail(message);
        SceneObject object;
        std::string kind;
        if (!reader.get_text("kind", &kind, &message)) return fail(message);
        if (kind == "model-instance") {
            object.kind = SceneObject::Kind::ModelInstance;
        } else if (kind == "accessory") {
            object.kind = SceneObject::Kind::Accessory;
        } else {
            return fail("the field '" + path + ".kind' = '" + kind +
                        "' is not recognised (only model-instance / accessory are)");
        }
        long long index = 0;
        if (!reader.get_int("index", &index, &message)) return fail(message);
        if (index < 0) return fail("the field '" + path + ".index' is negative");
        object.index = static_cast<std::size_t>(index);
        if (!reader.get_text_or_hex("name", &object.name, &message)) return fail(message);
        doc.objects.push_back(std::move(object));
    }

    {
        std::string message;
        if (!camera_keys_from_json(scene, "camera_keys", &doc.scene_camera_keys, &message)) {
            return fail(message);
        }
    }

    const JsonNode *timeline_value = scene.get_object("timeline", nullptr);
    if (timeline_value == nullptr) return fail("required field 'project.scene.timeline' is missing (or it is not an object)");
    ObjReader timeline = child(scene, "timeline", *timeline_value);
    {
        std::string message;
        static const std::vector<std::string> timeline_keys = {"fps", "start", "end", "end_live"};
        doc.timeline_unknown = collect_unknown(*timeline_value, timeline_keys);
        long long number = 0;
        if (!timeline.get_int("fps", &number, &message)) return fail(message);
        doc.fps = static_cast<int>(number);
        if (!timeline.get_int("start", &number, &message)) return fail(message);
        doc.start_frame = static_cast<int>(number);
        if (!timeline.get_int("end", &number, &message)) return fail(message);
        doc.end_record = static_cast<int>(number);
        if (!timeline.get_int("end_live", &number, &message)) return fail(message);
        doc.end_live = static_cast<int>(number);
    }

    const JsonNode *physics_value = scene.get_object("physics", nullptr);
    if (physics_value == nullptr) return fail("required field 'project.scene.physics' is missing (or it is not an object)");
    {
        ObjReader physics = child(scene, "physics", *physics_value);
        std::string message;
        static const std::vector<std::string> physics_keys = {"gravity"};
        if (!refuse_unknown(*physics_value, physics_keys, physics.path, &message)) return fail(message);
        if (!physics.get_vec3("gravity", &doc.gravity, &message)) return fail(message);
    }

    doc.scene_unknown = collect_unknown(*scene_value, scene_keys);

    const JsonNode *viewport_value = top.get_object("viewport", nullptr);
    if (viewport_value == nullptr) return fail("required field 'project.viewport' is missing (or it is not an object)");
    {
        ObjReader viewport = child(top, "viewport", *viewport_value);
        std::string message;
        static const std::vector<std::string> viewport_keys = {"camera_aspect", "frame"};
        if (!viewport.get_float("camera_aspect", &doc.viewport.camera_aspect, &message)) return fail(message);
        if (!(doc.viewport.camera_aspect > 0.0f)) {
            return fail("viewport.camera_aspect must be a number > 0 (width / height)");
        }
        long long number = 0;
        if (!viewport.get_int("frame", &number, &message)) return fail(message);
        doc.viewport.frame = static_cast<int>(number);
        doc.viewport.unknown = collect_unknown(*viewport_value, viewport_keys);
    }

    const JsonNode *session_value = top.get_object("session", nullptr);
    if (session_value == nullptr) return fail("required field 'project.session' is missing (or it is not an object)");
    {
        ObjReader session = child(top, "session", *session_value);
        std::string message;
        static const std::vector<std::string> session_keys = {"profile", "profile_hex", "substeps",
                                                              "frame_cache"};
        if (!session.get_text_or_hex("profile", &doc.session.profile, &message)) return fail(message);
        long long number = 0;
        if (!session.get_int("substeps", &number, &message)) return fail(message);
        doc.session.substeps = static_cast<int>(number);
        if (!session.get_bool("frame_cache", &doc.session.frame_cache, &message)) return fail(message);
        doc.session.unknown = collect_unknown(*session_value, session_keys);
    }

    // ik_graph 是不透明 blob：这里只搬运字节，绝不解析内容。
    const JsonNode *graph_value = top.get_object("ik_graph", nullptr);
    if (graph_value == nullptr) return fail("required field 'project.ik_graph' is missing (or it is not an object)");
    {
        ObjReader graph = child(top, "ik_graph", *graph_value);
        std::string message;
        static const std::vector<std::string> graph_keys = {"present",   "format",  "format_hex",
                                                            "source",    "source_hex", "text",
                                                            "text_hex",  "bytes",   "sha256"};
        if (!graph.get_bool("present", &doc.graph.present, &message)) return fail(message);
        if (doc.graph.present) {
            if (!graph.get_text_or_hex("format", &doc.graph.format, &message)) return fail(message);
            if (!graph.get_text_or_hex("source", &doc.graph.source, &message)) return fail(message);
            const JsonNode *plain = graph.find("text");
            const JsonNode *encoded = graph.find("text_hex");
            if (plain != nullptr && encoded != nullptr) {
                return fail("the blob carrier of ik_graph must be EXACTLY one of (text / text_hex), both are present");
            }
            if (plain == nullptr && encoded == nullptr) {
                return fail("ik_graph has no blob carrier (text or text_hex): present=true requires content");
            }
            if (plain != nullptr) {
                if (plain->kind != JsonNode::Kind::String) return fail("ik_graph.text wants a string");
                doc.graph.bytes = plain->text;
            } else {
                if (encoded->kind != JsonNode::Kind::String) return fail("ik_graph.text_hex wants a string");
                std::string decode_error;
                if (!project_hex_decode(encoded->text, &doc.graph.bytes, &decode_error)) {
                    return fail("ik_graph.text_hex is not a hex byte stream:" + decode_error);
                }
            }
            long long size = 0;
            if (!graph.get_int("bytes", &size, &message)) return fail(message);
            std::string digest;
            if (!graph.get_text("sha256", &digest, &message)) return fail(message);
            if (size != static_cast<long long>(doc.graph.bytes.size())) {
                return fail("ik_graph.bytes=" + std::to_string(size) + " does not match the actual length of the blob " +
                            std::to_string(doc.graph.bytes.size()) +
                            ": this file contradicts itself, rather not read than silently use a graph of unknown provenance");
            }
            const std::string actual = sha256_of_text(doc.graph.bytes);
            if (digest != actual) {
                return fail("ik_graph.sha256=" + digest + " does not match the actual sha256 of the blob=" + actual +
                            ": this file contradicts itself, rather not read than silently use a graph of unknown provenance");
            }
        }
        doc.graph.unknown = collect_unknown(*graph_value, graph_keys);
    }

    doc.unknown = collect_unknown(root, {"format", "scene", "viewport", "session", "ik_graph"});

    *out = std::move(doc);
    if (error != nullptr) error->clear();
    return true;
}

}  // namespace gui
}  // namespace mmdm
