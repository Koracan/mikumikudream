#include "format/project_codec.h"

#include "format/project_format.h"
#include "format/project_layout.h"
#include "io/json_reader.h"
#include "io/json_writer.h"
#include "io/text_builder.h"

#include <cmath>
#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace format {

namespace {

int hex_value(char c) {
    if (c >= '0' && c <= '9')
        return c - '0';
    if (c >= 'a' && c <= 'f')
        return c - 'a' + 10;
    if (c >= 'A' && c <= 'F')
        return c - 'A' + 10;
    return -1;
}

void append_hex(io::TextBuilder &out, std::string_view bytes) {
    for (char raw : bytes) {
        const unsigned char byte = static_cast<unsigned char>(raw);
        out.push(kHexDigits[byte >> 4]);
        out.push(kHexDigits[byte & 0x0F]);
    }
}

bool decode_hex(std::string_view text, std::string *out, std::string *error) {
    if (text.size() % 2 != 0) {
        *error = "the length " + std::to_string(text.size()) + " is odd (every byte needs two hex digits)";
        return false;
    }
    out->clear();
    out->reserve(text.size() / 2);
    for (std::size_t i = 0; i < text.size(); i += 2) {
        const int high = hex_value(text[i]);
        const int low = hex_value(text[i + 1]);
        if (high < 0 || low < 0) {
            *error = "the pair '" + std::string(text.substr(i, 2)) + "' is not hexadecimal";
            return false;
        }
        out->push_back(static_cast<char>((high << 4) | low));
    }
    return true;
}

bool utf8_is_valid(std::string_view bytes) {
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

//   The text encoding's writer: a member per line in table order, two spaces of indent, LF, and the wrapper that says
//   which format the file is before the document starts. A member whose bytes are not UTF-8 takes the same name with
//   the _hex suffix, which is this encoding's mapping and not part of the document.
class TextEncoder : public Encoder {
  public:
    bool begin_document() override {
        out_.literal("{\n  \"format\": ");
        json::append_quoted(out_, format_number());
        scopes_.push_back(Scope{true, false, false});
        return true;
    }

    bool end_document() override {
        out_.literal("\n}\n");
        return true;
    }

    bool begin_object(const Path &at) override {
        if (!open(at, nullptr))
            return false;
        out_.push('{');
        scopes_.push_back(Scope{true, true, false});
        return true;
    }

    bool end_object() override { return close(true); }

    bool begin_array(const Path &at, std::size_t) override {
        if (!open(at, nullptr))
            return false;
        out_.push('[');
        scopes_.push_back(Scope{false, true, false});
        return true;
    }

    bool end_array() override { return close(false); }

    bool begin_inline_array(const Path &at, std::size_t) override {
        if (!open(at, nullptr))
            return false;
        out_.push('[');
        scopes_.push_back(Scope{false, true, true});
        return true;
    }

    bool end_inline_array() override {
        scopes_.pop_back();
        out_.push(']');
        return true;
    }

    bool integer(const Path &at, long long value) override {
        if (!open(at, nullptr))
            return false;
        json::append_integer(out_, value);
        return true;
    }

    bool real(const Path &at, float value) override {
        if (!std::isfinite(value)) {
            error_ = "the field '" + at.text() +
                     "' is not a finite float (NaN or infinity): a text file cannot hold one, so the project is"
                     " refused rather than written with a 0 in its place";
            return false;
        }
        if (!open(at, nullptr))
            return false;
        json::append_number(out_, static_cast<double>(value));
        return true;
    }

    bool flag(const Path &at, bool value) override {
        if (!open(at, nullptr))
            return false;
        out_.literal(value ? "true" : "false");
        return true;
    }

    bool text(const Path &at, const std::string &bytes) override { return spell(at, bytes); }

    bool bytes(const Path &at, std::string_view bytes) override { return spell(at, bytes); }

    bool named(const Path &at, const ClosedSet &names, int ordinal) override {
        if (ordinal < 0 || static_cast<std::size_t>(ordinal) >= names.count) {
            error_ = "the field '" + at.text() + "' carries the ordinal " + std::to_string(ordinal) +
                     ", which is none of the names this set spells";
            return false;
        }
        if (!open(at, nullptr))
            return false;
        json::append_quoted(out_, names.names[ordinal]);
        return true;
    }

    const std::string &error() const override { return error_; }

    std::string take() { return out_.take(); }

  private:
    struct Scope {
        bool object = false;
        bool first = true;
        bool inline_array = false;
    };

    bool spell(const Path &at, std::string_view bytes) {
        const bool plain = utf8_is_valid(bytes);
        if (!open(at, plain ? nullptr : "_hex"))
            return false;
        if (plain) {
            json::append_quoted(out_, bytes);
            return true;
        }
        out_.push('"');
        append_hex(out_, bytes);
        out_.push('"');
        return true;
    }

    bool open(const Path &at, const char *suffix) {
        Scope &scope = scopes_.back();
        if (scope.inline_array) {
            if (!scope.first)
                out_.literal(", ");
            scope.first = false;
            return true;
        }
        if (!scope.first)
            out_.push(',');
        scope.first = false;
        out_.push('\n');
        indent(scopes_.size());
        if (scope.object) {
            if (suffix == nullptr) {
                json::append_quoted(out_, at.name());
            } else {
                std::string name(at.name());
                name += suffix;
                json::append_quoted(out_, name);
            }
            out_.literal(": ");
        }
        return true;
    }

    bool close(bool object) {
        const Scope scope = scopes_.back();
        scopes_.pop_back();
        if (!scope.first) {
            out_.push('\n');
            indent(scopes_.size());
        }
        out_.push(object ? '}' : ']');
        return true;
    }

    void indent(std::size_t depth) {
        for (std::size_t i = 0; i < depth * 2; i++)
            out_.push(' ');
    }

    io::TextBuilder out_;
    std::vector<Scope> scopes_;
    std::string error_;
};

//   The text encoding's reader: it holds the tree the repository's one JSON parser built, and refuses at the level it
//   is standing on anything the table for that level does not name.
class TextDecoder : public Decoder {
  public:
    explicit TextDecoder(const std::string &text) : text_(text) {}

    bool begin_document() override {
        std::string parse_error;
        if (!json::parse(text_, &root_, &parse_error)) {
            error_ = "the text is not JSON:" + parse_error;
            return false;
        }
        if (!root_.is_object()) {
            error_ = "the top level is not an object, so it says neither which format the file is nor where the"
                     " document starts";
            return false;
        }
        Scope scope;
        scope.node = &root_;
        scope.object = true;
        scope.consumed.assign(root_.object.size(), 0);
        scopes_.push_back(std::move(scope));

        const std::size_t format = index_of("format");
        if (format == npos) {
            error_ = "this text has no 'format' member at the top level: a project file says which format it is"
                     " before the document starts, and a file that does not is not read as the current format (an"
                     " older root, which held the document itself, has no reader in this version)";
            return false;
        }
        const json::Value &value = root_.object[format].second;
        if (!value.is_string()) {
            error_ = "the member 'format' is not a string, and a format number is spelled as one";
            return false;
        }
        if (std::string_view(value.text) != format_number()) {
            error_ = "the file says format '" + value.text + "' and this build writes and reads '" +
                     std::string(format_number()) +
                     "': a format number names one layout, and a file whose layout is another one is refused rather"
                     " than guessed at";
            return false;
        }
        scopes_.back().consumed[format] = 1;
        return true;
    }

    bool end_document() override {
        if (scopes_.size() != 1) {
            error_ = "internal error: the document ended inside a member";
            return false;
        }
        if (!refuse_unconsumed(std::string()))
            return false;
        scopes_.clear();
        return true;
    }

    bool begin_object(const Path &at) override {
        const json::Value *node = locate(at);
        if (node == nullptr)
            return false;
        if (!node->is_object())
            return wrong_type(at, "an object", *node);
        Scope scope;
        scope.node = node;
        scope.object = true;
        scope.consumed.assign(node->object.size(), 0);
        scopes_.push_back(std::move(scope));
        return true;
    }

    bool end_object(const Path &at) override {
        if (scopes_.size() < 2 || !scopes_.back().object) {
            error_ = "internal error: no object is open at '" + at.text() + "'";
            return false;
        }
        if (!refuse_unconsumed(at.text()))
            return false;
        scopes_.pop_back();
        return true;
    }

    bool begin_array(const Path &at, std::size_t *count) override {
        const json::Value *node = locate(at);
        if (node == nullptr)
            return false;
        if (!node->is_array())
            return wrong_type(at, "an array", *node);
        *count = node->array.size();
        Scope scope;
        scope.node = node;
        scopes_.push_back(std::move(scope));
        return true;
    }

    bool end_array() override {
        if (scopes_.size() < 2 || scopes_.back().object) {
            error_ = "internal error: no array is open";
            return false;
        }
        scopes_.pop_back();
        return true;
    }

    bool begin_inline_array(const Path &at, std::size_t count) override {
        const json::Value *node = locate(at);
        if (node == nullptr)
            return false;
        if (!node->is_array())
            return wrong_type(at, "an array", *node);
        if (node->array.size() != count) {
            error_ = "the field '" + at.text() + "' wants " + std::to_string(count) +
                     " numbers on one line, and it"
                     " holds " +
                     std::to_string(node->array.size());
            return false;
        }
        Scope scope;
        scope.node = node;
        scopes_.push_back(std::move(scope));
        return true;
    }

    bool end_inline_array() override { return end_array(); }

    bool integer(const Path &at, const Rules &rules, long long *out) override {
        const json::Value *node = locate(at);
        if (node == nullptr)
            return false;
        if (!node->is_number() || !node->integral) {
            return wrong_type(at, "an integer (no fraction, no exponent, and one that fits in 64 bits)", *node);
        }
        const long long value = node->integer;
        if (rules.bounded && (value < rules.minimum || value > rules.maximum)) {
            error_ = "the field '" + at.text() + "' is " + std::to_string(value) + ", and this format allows " +
                     std::to_string(rules.minimum) + ".." + std::to_string(rules.maximum);
            return false;
        }
        if (rules.positive && !(value > 0)) {
            error_ = "the field '" + at.text() + "' is " + std::to_string(value) + ", and it must be greater than 0";
            return false;
        }
        *out = value;
        return true;
    }

    bool real(const Path &at, const Rules &rules, float *out) override {
        const json::Value *node = locate(at);
        if (node == nullptr)
            return false;
        if (!node->is_number())
            return wrong_type(at, "a number", *node);
        const float value = static_cast<float>(node->number);
        if (!std::isfinite(value)) {
            error_ = "the field '" + at.text() +
                     "' is not a finite float: a number no float can hold is refused rather than read as infinity";
            return false;
        }
        if (rules.positive && !(value > 0.0f)) {
            error_ = "the field '" + at.text() + "' is " + json::number(value) + ", and it must be greater than 0";
            return false;
        }
        *out = value;
        return true;
    }

    bool flag(const Path &at, bool *out) override {
        const json::Value *node = locate(at);
        if (node == nullptr)
            return false;
        if (!node->is_bool())
            return wrong_type(at, "true or false", *node);
        *out = node->boolean;
        return true;
    }

    bool text(const Path &at, std::string *out) override { return spell(at, out); }

    bool bytes(const Path &at, std::string *out) override { return spell(at, out); }

  private:
    bool spell(const Path &at, std::string *out) {
        Scope &scope = scopes_.back();
        if (!scope.object) {
            error_ = "internal error: '" + at.text() + "' is not a member of an object";
            return false;
        }
        const std::size_t plain = index_of(at.name());
        std::string hex_name(at.name());
        hex_name += "_hex";
        const std::size_t encoded = index_of(hex_name);
        if (plain != npos && encoded != npos) {
            error_ = "the field '" + at.text() + "' and '" + at.text() +
                     "_hex' are both present: the carrier is"
                     " either-or, and with both present there is no telling which one is the real one";
            return false;
        }
        if (plain != npos) {
            const json::Value &node = scope.node->object[plain].second;
            if (!node.is_string())
                return wrong_type(at, "a string", node);
            *out = node.text;
            scope.consumed[plain] = 1;
            return true;
        }
        if (encoded == npos) {
            error_ = "required field '" + at.text() +
                     "' is missing (a project file with a missing member is always refused: silently using a default"
                     " would read a load record as a true value)";
            return false;
        }
        const json::Value &node = scope.node->object[encoded].second;
        if (!node.is_string()) {
            error_ = "the field '" + at.text() + "_hex' wants a hex string, and it holds " + kind_name(node);
            return false;
        }
        std::string decode_error;
        if (!decode_hex(node.text, out, &decode_error)) {
            error_ = "the field '" + at.text() + "_hex' is not a hex byte stream:" + decode_error;
            return false;
        }
        scope.consumed[encoded] = 1;
        return true;
    }

  public:
    bool named(const Path &at, const ClosedSet &names, int *ordinal) override {
        const json::Value *node = locate(at);
        if (node == nullptr)
            return false;
        if (!node->is_string())
            return wrong_type(at, "one of the names this member holds", *node);
        for (std::size_t i = 0; i < names.count; i++) {
            if (node->text == names.names[i]) {
                *ordinal = static_cast<int>(i);
                return true;
            }
        }
        std::string allowed;
        for (std::size_t i = 0; i < names.count; i++) {
            allowed += (i == 0 ? "" : " / ");
            allowed += names.names[i];
        }
        error_ = "the field '" + at.text() + "' = '" + node->text + "' is not recognised (only " + allowed + " are)";
        return false;
    }

    const std::string &error() const override { return error_; }

  private:
    static constexpr std::size_t npos = static_cast<std::size_t>(-1);

    struct Scope {
        const json::Value *node = nullptr;
        bool object = false;
        std::vector<char> consumed;
    };

    std::size_t index_of(std::string_view name) const {
        const Scope &scope = scopes_.back();
        for (std::size_t i = 0; i < scope.node->object.size(); i++) {
            if (std::string_view(scope.node->object[i].first) == name)
                return i;
        }
        return npos;
    }

    const json::Value *locate(const Path &at) {
        if (scopes_.empty()) {
            error_ = "internal error: no level is open at '" + at.text() + "'";
            return nullptr;
        }
        Scope &scope = scopes_.back();
        if (!scope.object) {
            if (!at.is_element() || at.index() >= scope.node->array.size()) {
                error_ = "internal error: '" + at.text() + "' names no element of the array above it";
                return nullptr;
            }
            return &scope.node->array[at.index()];
        }
        const std::size_t at_index = index_of(at.name());
        if (at_index == npos) {
            error_ = "required field '" + at.text() +
                     "' is missing (a project file with a missing member is always refused: silently using a default"
                     " would read a load record as a true value)";
            return nullptr;
        }
        scope.consumed[at_index] = 1;
        return &scope.node->object[at_index].second;
    }

    bool refuse_unconsumed(const std::string &prefix) {
        const Scope &scope = scopes_.back();
        for (std::size_t i = 0; i < scope.node->object.size(); i++) {
            if (scope.consumed[i] != 0)
                continue;
            const std::string &name = scope.node->object[i].first;
            const std::string path = prefix.empty() ? name : prefix + "." + name;
            if (const char *why = gone_member_reason(name)) {
                error_ = "the field '" + path + "' is not read: " + why + " - delete that member to open this project";
            } else if (prefix.empty()) {
                error_ = "the field '" + path +
                         "' is not recognised at the top level: a project file's root holds exactly 'format' and"
                         " 'project', and the document lives under 'project' - delete that member, or open the file"
                         " with the version that wrote it";
            } else {
                error_ = "the field '" + path +
                         "' is not recognised: this level holds only the members its table names, and a member no"
                         " table names is refused rather than silently dropped - delete that member to open this"
                         " project";
            }
            return false;
        }
        return true;
    }

    static const char *kind_name(const json::Value &value) {
        switch (value.kind) {
        case json::Value::Kind::Null:
            return "null";
        case json::Value::Kind::Bool:
            return "true or false";
        case json::Value::Kind::Number:
            return "a number";
        case json::Value::Kind::String:
            return "a string";
        case json::Value::Kind::Array:
            return "an array";
        case json::Value::Kind::Object:
            return "an object";
        }
        return "?";
    }

    bool wrong_type(const Path &at, const char *want, const json::Value &value) {
        error_ = "the field '" + at.text() + "' wants " + want + ", and it holds " + kind_name(value);
        return false;
    }

    const std::string &text_;
    json::Value root_;
    std::vector<Scope> scopes_;
    std::string error_;
};

}

bool write_text(const ProjectDocument &doc, std::string *out, std::string *error) {
    TextEncoder encoder;
    if (!write_document(encoder, doc)) {
        if (error != nullptr)
            *error = encoder.error();
        return false;
    }
    *out = encoder.take();
    return true;
}

bool read_text(const std::string &text, ProjectDocument *out, std::string *error) {
    TextDecoder decoder(text);
    ProjectDocument doc;
    if (!read_document(decoder, &doc)) {
        if (error != nullptr)
            *error = decoder.error();
        return false;
    }
    *out = std::move(doc);
    return true;
}

}
}
