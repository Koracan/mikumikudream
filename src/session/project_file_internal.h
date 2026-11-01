#if !defined(MMDM_SESSION_LIBRARY)
#error "session/project_file_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_PROJECT_FILE_INTERNAL_H
#define MMDM_SESSION_PROJECT_FILE_INTERNAL_H

#include "session/project_file.h"

#include "io/json_writer.h"
#include "report/digest.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

bool project_hex_decode(const std::string &text, std::string *bytes, std::string *error);
std::string project_hex_encode(const std::string &bytes);
bool project_read(const std::string &text, ProjectDocument *out, std::string *error);
std::string project_relative_reference(const std::string &from_file, const std::string &target);
std::string project_resolve_reference(const std::string &from_file, const std::string &reference);
bool project_write(const ProjectDocument &doc, std::string *out, std::string *error);

namespace project_file_detail {

using mmdm::session::project_hex_decode;
using mmdm::session::project_hex_encode;
using mmdm::session::project_read;
using mmdm::session::project_relative_reference;
using mmdm::session::project_resolve_reference;
using mmdm::session::project_write;
struct JsonNode;
class JsonParser;
struct ObjReader;

constexpr char kHexDigits[] = "0123456789abcdef";

int hex_value(char c);

struct JsonNode {
    enum class Kind { Null, Bool, Number, String, Array, Object };
    Kind kind = Kind::Null;
    bool boolean = false;
    std::string number;
    std::string text;
    std::vector<JsonNode> items;
    std::vector<std::string> keys;
    std::vector<std::string> raws;
    std::vector<JsonNode> values;
    bool inline_array = false;
};

class JsonParser {
  public:
    explicit JsonParser(const std::string &text) : text_(text) {}

    bool parse(JsonNode *out, std::string *error) {
        skip_space();
        if (!parse_value(out, 0, error))
            return fail(error);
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
        if (text_.compare(pos_, size, word) != 0)
            return false;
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

    static constexpr int kMaxDepth = 64;

    bool parse_value(JsonNode *out, int depth, std::string *error) {
        if (depth > kMaxDepth)
            return reject(pos_, "nested too deeply (more than 64 levels)", error);
        skip_space();
        if (pos_ >= text_.size())
            return reject(pos_, "the content ended unexpectedly (a value is missing)", error);
        const char c = text_[pos_];
        if (c == '{')
            return parse_object(out, depth, error);
        if (c == '[')
            return parse_array(out, depth, error);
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
        if (pos_ < text_.size() && text_[pos_] == '-')
            pos_++;
        std::size_t digits = 0;
        while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9') {
            pos_++;
            digits++;
        }
        if (digits == 0)
            return reject(pos_, "no digit in the number (nothing follows the '-')", error);
        if (pos_ < text_.size() && text_[pos_] == '.') {
            pos_++;
            std::size_t frac = 0;
            while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9') {
                pos_++;
                frac++;
            }
            if (frac == 0)
                return reject(pos_, "no digit after the decimal point", error);
        }
        if (pos_ < text_.size() && (text_[pos_] == 'e' || text_[pos_] == 'E')) {
            pos_++;
            if (pos_ < text_.size() && (text_[pos_] == '+' || text_[pos_] == '-'))
                pos_++;
            std::size_t exp = 0;
            while (pos_ < text_.size() && text_[pos_] >= '0' && text_[pos_] <= '9') {
                pos_++;
                exp++;
            }
            if (exp == 0)
                return reject(pos_, "no digit after the exponent", error);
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
        if (!expect('"'))
            return reject(pos_, "a string was expected here (the opening quote is missing)", error);
        out->clear();
        while (true) {
            if (pos_ >= text_.size())
                return reject(pos_, "the string has no closing quote", error);
            const char c = text_[pos_];
            if (c == '"') {
                pos_++;
                return true;
            }
            if (static_cast<unsigned char>(c) < 0x20) {
                return reject(pos_, "the string contains an unescaped control character (JSON does not allow it)",
                              error);
            }
            if (c != '\\') {
                out->push_back(c);
                pos_++;
                continue;
            }
            pos_++;
            if (pos_ >= text_.size())
                return reject(pos_, "nothing follows the escape character", error);
            const char esc = text_[pos_++];
            switch (esc) {
            case '"':
                out->push_back('"');
                break;
            case '\\':
                out->push_back('\\');
                break;
            case '/':
                out->push_back('/');
                break;
            case 'b':
                out->push_back('\b');
                break;
            case 'f':
                out->push_back('\f');
                break;
            case 'n':
                out->push_back('\n');
                break;
            case 'r':
                out->push_back('\r');
                break;
            case 't':
                out->push_back('\t');
                break;
            case 'u': {
                std::uint32_t code = 0;
                if (!hex4(&code, error))
                    return false;
                if (code >= 0xD800 && code <= 0xDBFF) {
                    if (pos_ + 1 < text_.size() && text_[pos_] == '\\' && text_[pos_ + 1] == 'u') {
                        pos_ += 2;
                        std::uint32_t low = 0;
                        if (!hex4(&low, error))
                            return false;
                        if (low < 0xDC00 || low > 0xDFFF) {
                            return reject(pos_, "the second half of the surrogate pair is not a low surrogate", error);
                        }
                        code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
                    } else {
                        return reject(pos_, "the string contains a lone high surrogate (JSON does not allow it)",
                                      error);
                    }
                } else if (code >= 0xDC00 && code <= 0xDFFF) {
                    return reject(pos_, "the string contains a lone low surrogate (JSON does not allow it)", error);
                }
                append_utf8(out, code);
                break;
            }
            default:
                return reject(pos_ - 1, "unrecognised escape sequence", error);
            }
        }
    }

    bool hex4(std::uint32_t *out, std::string *error) {
        if (pos_ + 4 > text_.size())
            return reject(pos_, "\\u escape is missing hexadecimal digits", error);
        std::uint32_t code = 0;
        for (int i = 0; i < 4; i++) {
            const int value = hex_value(text_[pos_ + static_cast<std::size_t>(i)]);
            if (value < 0)
                return reject(pos_ + static_cast<std::size_t>(i),
                              "\\u escape has something that is not a hexadecimal digit", error);
            code = (code << 4) | static_cast<std::uint32_t>(value);
        }
        pos_ += 4;
        *out = code;
        return true;
    }

    bool parse_array(JsonNode *out, int depth, std::string *error) {
        if (!expect('['))
            return reject(pos_, "an array was expected here", error);
        out->kind = JsonNode::Kind::Array;
        skip_space();
        if (expect(']'))
            return true;
        while (true) {
            JsonNode item;
            if (!parse_value(&item, depth + 1, error))
                return false;
            out->items.push_back(std::move(item));
            skip_space();
            if (expect(','))
                continue;
            if (expect(']'))
                return true;
            return reject(pos_, "expected ',' or ']' in the array", error);
        }
    }

    bool parse_object(JsonNode *out, int depth, std::string *error) {
        if (!expect('{'))
            return reject(pos_, "an object was expected here", error);
        out->kind = JsonNode::Kind::Object;
        skip_space();
        if (expect('}'))
            return true;
        while (true) {
            skip_space();
            const std::size_t key_start = pos_;
            std::string key;
            if (!parse_string(&key, error))
                return false;
            skip_space();
            if (!expect(':'))
                return reject(pos_, "expected ':' after the member name", error);
            JsonNode value;
            if (!parse_value(&value, depth + 1, error))
                return false;
            for (const std::string &existing : out->keys) {
                if (existing == key) {
                    return reject(key_start,
                                  "a duplicate member name '" + key +
                                      "' appeared in the same object (the reader does not pick one of them)",
                                  error);
                }
            }
            out->keys.push_back(key);
            out->raws.push_back(text_.substr(key_start, pos_ - key_start));
            out->values.push_back(std::move(value));
            skip_space();
            if (expect(','))
                continue;
            if (expect('}'))
                return true;
            return reject(pos_, "expected ',' or '}' in the object", error);
        }
    }

    const std::string &text_;
    std::size_t pos_ = 0;
    std::size_t where_ = std::string::npos;
    std::string reason_;
};

struct ObjReader {
    const JsonNode *node = nullptr;
    std::string path;

    std::string where(const std::string &key) const { return path + "." + key; }

    const JsonNode *find(const std::string &key) const {
        if (node == nullptr || node->kind != JsonNode::Kind::Object)
            return nullptr;
        for (std::size_t i = 0; i < node->keys.size(); i++) {
            if (node->keys[i] == key)
                return &node->values[i];
        }
        return nullptr;
    }
    bool fail(std::string *message, const std::string &text) const {
        if (message != nullptr)
            *message = text;
        return false;
    }
    bool missing(const std::string &key, std::string *message) const {
        return fail(
            message,
            "required field '" + where(key) +
                "' is missing (a project file with a missing field is always refused: silently using a default would read a load record as a true value)");
    }
    const char *kind_name(const JsonNode &value) const {
        switch (value.kind) {
        case JsonNode::Kind::Null:
            return "null";
        case JsonNode::Kind::Bool:
            return "bool";
        case JsonNode::Kind::Number:
            return "number";
        case JsonNode::Kind::String:
            return "string";
        case JsonNode::Kind::Array:
            return "array";
        case JsonNode::Kind::Object:
            return "object";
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
        if (value == nullptr)
            return missing(key, message);
        if (value->kind != JsonNode::Kind::Number)
            return wrong(key, "an integer", message);
        const std::string &text = value->number;
        bool plain = !text.empty();
        for (char c : text) {
            if (c != '-' && !(c >= '0' && c <= '9'))
                plain = false;
        }
        if (!plain || text == "-")
            return wrong(key, "an integer (no fraction, no exponent)", message);
        char *end = nullptr;
        const long long parsed = std::strtoll(text.c_str(), &end, 10);
        if (end == nullptr || *end != '\0')
            return wrong(key, "an integer representable in 64 bits", message);
        *out = parsed;
        return true;
    }
    bool get_bool(const std::string &key, bool *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr)
            return missing(key, message);
        if (value->kind != JsonNode::Kind::Bool)
            return wrong(key, "true/false", message);
        *out = value->boolean;
        return true;
    }
    bool get_float(const std::string &key, float *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr)
            return missing(key, message);
        if (value->kind != JsonNode::Kind::Number)
            return wrong(key, "a number", message);
        char *end = nullptr;
        const float parsed = std::strtof(value->number.c_str(), &end);
        if (end == nullptr || *end != '\0')
            return wrong(key, "a number", message);
        if (!std::isfinite(parsed))
            return wrong(key, "a finite number", message);
        *out = parsed;
        return true;
    }
    bool get_text(const std::string &key, std::string *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr)
            return missing(key, message);
        if (value->kind != JsonNode::Kind::String)
            return wrong(key, "a string", message);
        *out = value->text;
        return true;
    }
    bool get_text_or_hex(const std::string &key, std::string *out, std::string *message = nullptr) const {
        const JsonNode *plain = find(key);
        const JsonNode *encoded = find(key + "_hex");
        if (plain != nullptr && encoded != nullptr) {
            return fail(
                message,
                "the field '" + where(key) + "' and '" + where(key + "_hex") +
                    "' are both present: the carrier is either-or, and with both present there is no telling which one is the real one");
        }
        if (plain != nullptr)
            return get_text(key, out, message);
        if (encoded == nullptr)
            return missing(key, message);
        if (encoded->kind != JsonNode::Kind::String)
            return wrong(key + "_hex", "a string", message);
        std::string decode_error;
        if (!project_hex_decode(encoded->text, out, &decode_error)) {
            return fail(message, "the field '" + where(key + "_hex") + "' is not a hex byte stream:" + decode_error);
        }
        return true;
    }
    bool get_bytes_hex(const std::string &key, std::string *out, bool *found, std::string *message = nullptr) const {
        *found = false;
        const JsonNode *value = find(key);
        if (value == nullptr)
            return true;
        if (value->kind != JsonNode::Kind::String)
            return wrong(key, "a hex string", message);
        std::string decode_error;
        if (!project_hex_decode(value->text, out, &decode_error)) {
            return fail(message, "the field '" + where(key) + "' is not a hex byte stream:" + decode_error);
        }
        *found = true;
        return true;
    }
    bool numbers(const std::string &key, std::size_t count, float *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr)
            return missing(key, message);
        if (value->kind != JsonNode::Kind::Array || value->items.size() != count) {
            return wrong(key, count == 3 ? "3 numbers" : "4 numbers", message);
        }
        for (std::size_t i = 0; i < count; i++) {
            const JsonNode &item = value->items[i];
            if (item.kind != JsonNode::Kind::Number)
                return wrong(key, "a run of numbers", message);
            char *end = nullptr;
            out[i] = std::strtof(item.number.c_str(), &end);
            if (end == nullptr || *end != '\0' || !std::isfinite(out[i]))
                return wrong(key, "a run of finite numbers", message);
        }
        return true;
    }
    bool get_vec3(const std::string &key, Vec3 *out, std::string *message = nullptr) const {
        float values[3] = {0.0f, 0.0f, 0.0f};
        if (!numbers(key, 3, values, message))
            return false;
        out->x = values[0];
        out->y = values[1];
        out->z = values[2];
        return true;
    }
    bool get_vec4(const std::string &key, Vec4 *out, std::string *message = nullptr) const {
        float values[4] = {0.0f, 0.0f, 0.0f, 0.0f};
        if (!numbers(key, 4, values, message))
            return false;
        out->x = values[0];
        out->y = values[1];
        out->z = values[2];
        out->w = values[3];
        return true;
    }
    bool get_curve(const std::string &key, InterpolationCurve *out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr)
            return missing(key, message);
        if (value->kind != JsonNode::Kind::Array || value->items.size() != 4) {
            return wrong(key, "4 bytes in 0..255", message);
        }
        std::uint8_t *targets[4] = {&out->x1, &out->y1, &out->x2, &out->y2};
        for (int i = 0; i < 4; i++) {
            const JsonNode &item = value->items[static_cast<std::size_t>(i)];
            if (item.kind != JsonNode::Kind::Number)
                return wrong(key, "4 bytes in 0..255", message);
            const std::string &text = item.number;
            bool plain = !text.empty();
            for (char c : text) {
                if (c < '0' || c > '9')
                    plain = false;
            }
            if (!plain)
                return wrong(key, "4 bytes in 0..255 (no fractions, no sign)", message);
            const long long parsed = std::strtoll(text.c_str(), nullptr, 10);
            if (parsed < 0 || parsed > 255)
                return wrong(key, "4 bytes in 0..255", message);
            *targets[i] = static_cast<std::uint8_t>(parsed);
        }
        return true;
    }
    bool get_array(const std::string &key, const JsonNode **out, std::string *message = nullptr) const {
        const JsonNode *value = find(key);
        if (value == nullptr)
            return missing(key, message);
        if (value->kind != JsonNode::Kind::Array)
            return wrong(key, "an array", message);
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

void add_member(JsonNode *object, const std::string &key, JsonNode value);
void add_text_or_hex(JsonNode *object, const std::string &key, const std::string &bytes);
void add_unknowns(JsonNode *object, const std::vector<ProjectUnknownMember> &unknown);
void add_vec3(JsonNode *object, const std::string &key, const Vec3 &value);
void add_vec4(JsonNode *object, const std::string &key, const Vec4 &value);
ObjReader at_path(const JsonNode &value, const std::string &path);
bool camera_keys_from_json(const ObjReader &reader, const std::string &key, std::vector<CameraKeyframe> *out,
                           std::string *message);
JsonNode camera_keys_to_json(const std::vector<CameraKeyframe> &keys);
ObjReader child(const ObjReader &parent, const std::string &key, const JsonNode &value);
std::vector<ProjectUnknownMember> collect_unknown(const JsonNode &object, const std::vector<std::string> &known);
bool document_is_finite(const ProjectDocument &doc, std::string *message);
JsonNode j_array();
JsonNode j_bool(bool value);
JsonNode j_float(float value);
JsonNode j_int(long long value);
JsonNode j_object();
JsonNode j_string(const std::string &bytes);
bool motion_from_json(const ObjReader &reader, const JsonNode &value, Motion *out, std::string *message);
JsonNode motion_to_json(const Motion &motion);
bool print_node(const JsonNode &node, int depth, std::string *out, std::string *error);
bool refuse_unknown(const JsonNode &object, const std::vector<std::string> &known, const std::string &path,
                    std::string *message);
bool utf8_is_valid(const std::string &bytes);

}
}
}

#endif
