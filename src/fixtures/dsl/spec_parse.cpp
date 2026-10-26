#include "fixtures/dsl/spec_language.h"

#include "fixtures/probe.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

namespace mmdm {
namespace fixtures {
namespace dsl {
namespace {

std::string number_text(double value) {
    char buffer[40];
    std::snprintf(buffer, sizeof(buffer), "%.9g", value);
    return buffer;
}

bool number_char(char c) { return (c >= '0' && c <= '9') || c == '+' || c == '-' || c == '.' || c == 'e' || c == 'E'; }

bool parse_number(const std::string &text, double *out) {
    if (text.empty())
        return false;
    bool digit = false;
    for (char c : text) {
        if (!number_char(c))
            return false;
        if (c >= '0' && c <= '9')
            digit = true;
    }
    if (!digit)
        return false;
    char *end = nullptr;
    const double value = std::strtod(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

std::string describe(const Value &value) {
    if (value.quoted)
        return "a quoted text";
    if (!value.numbers.empty())
        return std::to_string(value.numbers.size()) + " number(s)";
    return "\"" + value.text + "\"";
}

// 行尾的 # 注释：引号里的 # 是正文。
void strip_comment(std::string &line) {
    bool quoted = false;
    for (std::size_t i = 0; i < line.size(); ++i) {
        const char c = line[i];
        if (c == '"') {
            quoted = !quoted;
        } else if (c == '#' && !quoted) {
            line.resize(i);
            return;
        }
    }
}

bool separator(char c) { return c == ' ' || c == '\t' || c == '\r'; }

std::vector<std::string> split_tokens(const std::string &line) {
    std::vector<std::string> out;
    std::size_t i = 0;
    while (i < line.size()) {
        while (i < line.size() && separator(line[i]))
            ++i;
        if (i >= line.size())
            break;
        const std::size_t start = i;
        bool quoted = false;
        while (i < line.size()) {
            const char c = line[i];
            if (c == '"') {
                quoted = !quoted;
                ++i;
                continue;
            }
            if (!quoted && separator(c))
                break;
            ++i;
        }
        out.push_back(line.substr(start, i - start));
    }
    return out;
}

bool field_name_char(char c) { return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_'; }

bool split_key_value(const std::string &token, std::string *key, std::string *raw, std::string *why) {
    const std::size_t at = token.find('=');
    if (at == std::string::npos || at == 0 || at + 1 >= token.size()) {
        *why = "expected field=<value>, got \"" + token + "\"";
        return false;
    }
    *key = token.substr(0, at);
    for (char c : *key) {
        if (!field_name_char(c)) {
            *why = "a field name is lower-case letters, digits and '_': got \"" + *key + "\"";
            return false;
        }
    }
    *raw = token.substr(at + 1);
    return true;
}

bool parse_value(const std::string &raw, Value *value, std::string *why) {
    value->numbers.clear();
    value->text.clear();
    value->quoted = false;
    if (raw[0] == '"') {
        if (raw.size() < 2 || raw.back() != '"') {
            *why = "a quoted text is closed by a quote on the same token";
            return false;
        }
        value->quoted = true;
        value->text = raw.substr(1, raw.size() - 2);
        return true;
    }
    if (raw[0] == '(') {
        if (raw.size() < 2 || raw.back() != ')') {
            *why = "a tuple is closed by ')' on the same token";
            return false;
        }
        const std::string inner = raw.substr(1, raw.size() - 2);
        std::size_t start = 0;
        while (true) {
            const std::size_t comma = inner.find(',', start);
            const std::string part =
                inner.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
            double number = 0.0;
            if (!parse_number(part, &number)) {
                *why = "a tuple holds numbers separated by commas, got \"" + part + "\"";
                return false;
            }
            value->numbers.push_back(number);
            if (comma == std::string::npos)
                break;
            start = comma + 1;
        }
        return true;
    }
    value->text = raw;
    double number = 0.0;
    if (parse_number(raw, &number))
        value->numbers.push_back(number);
    return true;
}

std::string choice_words(const FieldRow &row) {
    std::string out;
    for (const Choice *choice = row.choices; choice != nullptr && choice->word != nullptr; ++choice)
        out = out.empty() ? std::string(choice->word) : out + ", " + choice->word;
    return out;
}

bool put_numbers(const FieldRow &row, const Value &value, void *base, std::string *why) {
    if (value.quoted || value.numbers.size() != row.count) {
        *why = "takes " + std::to_string(row.count) + " number(s), got " + describe(value);
        return false;
    }
    float *target = static_cast<float *>(row.slot(base));
    for (std::size_t i = 0; i < row.count; ++i)
        target[i] = static_cast<float>(value.numbers[i]);
    return true;
}

template <typename T>
bool put_integers(const FieldRow &row, const Value &value, void *base, std::string *why, const char *what, double low,
                  double high) {
    if (value.quoted || value.numbers.size() != row.count) {
        *why = std::string("takes ") + what + ", got " + describe(value);
        return false;
    }
    for (double raw : value.numbers) {
        if (std::floor(raw) != raw) {
            *why = std::string("takes ") + what + ", got " + number_text(raw);
            return false;
        }
        if (raw < low || raw > high) {
            *why = std::string("is out of range for ") + what + ": " + number_text(raw);
            return false;
        }
    }
    T *target = static_cast<T *>(row.slot(base));
    for (std::size_t i = 0; i < row.count; ++i)
        target[i] = static_cast<T>(value.numbers[i]);
    return true;
}

bool symbol_name(const Value &value, const char *what, const char **name, std::string *why) {
    if (!value.quoted) {
        *why = std::string("a ") + what + " is one quoted symbol, e.g. \"bone.block\"";
        return false;
    }
    *name = lookup_symbol(value.text);
    if (*name == nullptr) {
        *why = "no such symbol: \"" + value.text + "\" (the table has: " + symbol_names() + ")";
        return false;
    }
    return true;
}

bool apply_field(const FieldRow &row, const Value &value, void *base, SpecFile &spec, std::string *why) {
    switch (row.kind) {
    case FieldKind::kFloat:
        return put_numbers(row, value, base, why);
    case FieldKind::kInt32:
        return put_integers<std::int32_t>(row, value, base, why, "one 32-bit integer", -2147483648.0, 2147483647.0);
    case FieldKind::kUInt32:
        return put_integers<std::uint32_t>(row, value, base, why, "one 32-bit unsigned integer", 0.0, 4294967295.0);
    case FieldKind::kUInt16:
        return put_integers<std::uint16_t>(row, value, base, why, "one 16-bit unsigned integer", 0.0, 65535.0);
    case FieldKind::kUInt8:
        return put_integers<std::uint8_t>(row, value, base, why, "one byte", 0.0, 255.0);
    case FieldKind::kName: {
        const char *name = nullptr;
        if (!symbol_name(value, "name", &name, why))
            return false;
        *static_cast<std::string *>(row.slot(base)) = name;
        return true;
    }
    case FieldKind::kText: {
        if (!value.quoted) {
            *why = "a text value is quoted, e.g. \"one bone\"";
            return false;
        }
        *static_cast<std::string *>(row.slot(base)) = value.text;
        return true;
    }
    case FieldKind::kChoice: {
        if (value.quoted || !value.numbers.empty() || row.choices == nullptr) {
            *why = "takes one word, got " + describe(value);
            return false;
        }
        for (const Choice *choice = row.choices; choice->word != nullptr; ++choice) {
            if (value.text == choice->word) {
                *static_cast<std::int32_t *>(row.slot(base)) = choice->value;
                return true;
            }
        }
        *why = "no such word: \"" + value.text + "\" (this field takes: " + choice_words(row) + ")";
        return false;
    }
    case FieldKind::kBone: {
        const char *name = nullptr;
        if (!symbol_name(value, "bone", &name, why))
            return false;
        for (std::size_t i = 0; i < spec.pmx.bones.size(); ++i) {
            if (spec.pmx.bones[i].name == name) {
                *static_cast<std::int32_t *>(row.slot(base)) = static_cast<std::int32_t>(i);
                return true;
            }
        }
        *why = "no bone above this line carries that name (declaration order is write order, so the bone comes first)";
        return false;
    }
    case FieldKind::kBezier: {
        // 四个数就是 VmdBezier 自己那四格（x1 y1 x2 y2），打包成文件里的次序是写侧的事，规格不预先转置。
        if (value.quoted || value.numbers.size() != 4) {
            *why = "takes four whole numbers (x1, y1, x2, y2) in 0..255, got " + describe(value);
            return false;
        }
        for (double raw : value.numbers) {
            if (std::floor(raw) != raw || raw < 0.0 || raw > 255.0) {
                *why = "a curve control point is a whole number in 0..255, got " + number_text(raw);
                return false;
            }
        }
        io::VmdBezier *target = static_cast<io::VmdBezier *>(row.slot(base));
        target->x1 = static_cast<std::uint8_t>(value.numbers[0]);
        target->y1 = static_cast<std::uint8_t>(value.numbers[1]);
        target->x2 = static_cast<std::uint8_t>(value.numbers[2]);
        target->y2 = static_cast<std::uint8_t>(value.numbers[3]);
        return true;
    }
    }
    *why = "this field kind has no writer";
    return false;
}

bool valid_id(const std::string &id) {
    if (id.empty() || id[0] == '.')
        return false;
    for (char c : id) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '_';
        if (!ok)
            return false;
    }
    return true;
}

bool fail(SpecDiagnostic *error, const std::string &path, int line, const std::string &text) {
    if (error != nullptr) {
        error->path = path;
        error->line = line;
        error->text = text;
    }
    return false;
}

}

void emit_quad(SpecFile &spec, const QuadParams &params) {
    const float corners[4][2] = {{-1.0f, -1.0f}, {1.0f, -1.0f}, {1.0f, 1.0f}, {-1.0f, 1.0f}};
    const float uvs[4][2] = {{0.0f, 1.0f}, {1.0f, 1.0f}, {1.0f, 0.0f}, {0.0f, 0.0f}};
    const std::size_t first = spec.pmx.vertices.size();
    for (int i = 0; i < 4; ++i) {
        io::PmxVertex vertex;
        for (int axis = 0; axis < 3; ++axis) {
            vertex.position[axis] = params.center[axis] + params.right[axis] * corners[i][0] * params.half[0] +
                                    params.up[axis] * corners[i][1] * params.half[1];
            vertex.normal[axis] = params.normal[axis];
        }
        vertex.uv[0] = uvs[i][0];
        vertex.uv[1] = uvs[i][1];
        vertex.skinning.type = io::PmxSkinningType::BDef1;
        vertex.skinning.bone_index[0] = params.bone;
        vertex.skinning.bone_weight[0] = 1.0f;
        spec.pmx.vertices.push_back(vertex);
    }
    const std::int32_t a = static_cast<std::int32_t>(first);
    if (params.winding == 0) {
        spec.pmx.indices.insert(spec.pmx.indices.end(), {a + 0, a + 1, a + 2, a + 0, a + 2, a + 3});
    } else {
        spec.pmx.indices.insert(spec.pmx.indices.end(), {a + 2, a + 1, a + 0, a + 3, a + 2, a + 0});
    }
}

bool parse_spec_text(const std::string &path, const std::string &text, SpecFile &out, SpecDiagnostic *error) {
    out = SpecFile{};
    int fixture_line = 0;
    int line_number = 0;
    std::size_t at = 0;
    while (at <= text.size()) {
        std::size_t end = text.find('\n', at);
        if (end == std::string::npos)
            end = text.size();
        std::string line = text.substr(at, end - at);
        at = end + 1;
        ++line_number;
        strip_comment(line);
        const std::vector<std::string> tokens = split_tokens(line);
        if (tokens.empty())
            continue;
        const std::string &head = tokens[0];
        if (head.find('=') != std::string::npos)
            return fail(error, path, line_number,
                        "the first token of a line is a record keyword (" + record_keywords() + "), got \"" + head +
                            "\"");
        if (head == "fixture") {
            if (fixture_line != 0)
                return fail(error, path, line_number,
                            "the fixture line comes once (the first one was line " + std::to_string(fixture_line) +
                                ")");
            if (tokens.size() != 2)
                return fail(error, path, line_number, "fixture takes one id, e.g. fixture one-bone-block");
            if (!valid_id(tokens[1]))
                return fail(error, path, line_number,
                            "a fixture id is lower-case letters, digits, '.' and '-', and it names <id>.pmx and "
                            "<id>.vmd: got \"" +
                                tokens[1] + "\"");
            fixture_line = line_number;
            out.id = tokens[1];
            continue;
        }
        const RecordRow *record = find_record(head);
        if (record == nullptr)
            return fail(error, path, line_number,
                        "unknown record \"" + head + "\" (the language has: " + record_keywords() + ")");
        RecordElement element;
        std::vector<std::uint8_t> named(record->fields.count, 0);
        void *base = record->open(out, element);
        for (std::size_t i = 1; i < tokens.size(); ++i) {
            std::string key;
            std::string raw;
            std::string why;
            if (!split_key_value(tokens[i], &key, &raw, &why))
                return fail(error, path, line_number, head + ": " + why);
            const FieldRow *row = find_field(record->fields, key);
            if (row == nullptr)
                return fail(error, path, line_number,
                            head + ": unknown field \"" + key + "\" (a " + head +
                                " record takes: " + field_names(record->fields) + ")");
            Value value;
            if (!parse_value(raw, &value, &why))
                return fail(error, path, line_number, head + ": " + key + ": " + why);
            if (!apply_field(*row, value, base, out, &why))
                return fail(error, path, line_number, head + ": " + key + ": " + why);
            named[static_cast<std::size_t>(row - record->fields.rows)] = 1;
        }
        if (record->complete) {
            std::string missing;
            for (std::size_t i = 0; i < record->fields.count; ++i)
                if (named[i] == 0)
                    missing =
                        missing.empty() ? record->fields.rows[i].name : missing + ", " + record->fields.rows[i].name;
            if (!missing.empty())
                return fail(
                    error, path, line_number,
                    head + ": this record names every field of its table (nothing is defaulted), missing: " + missing);
        }
        std::string why;
        if (!record->close(out, element, &why))
            return fail(error, path, line_number, head + ": " + why);
    }
    if (out.id.empty())
        return fail(error, path, 1, "no fixture line: the first line names the fixture, e.g. fixture one-bone-block");
    if (!out.has_pmx)
        return fail(error, path, fixture_line, "declares no pmx record: a fixture is a model and a motion");
    if (!out.has_vmd)
        return fail(error, path, fixture_line, "declares no vmd record: a fixture is a model and a motion");
    return true;
}

bool parse_spec_file(const std::string &path, SpecFile &out, SpecDiagnostic *error) {
    std::vector<std::uint8_t> bytes;
    std::string read_error;
    if (!read_file_bytes(path, bytes, &read_error)) {
        if (error != nullptr) {
            error->path = path;
            error->line = 0;
            error->text = read_error;
        }
        return false;
    }
    return parse_spec_text(path, std::string(bytes.begin(), bytes.end()), out, error);
}

}
}
}
